from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import settings
from .db import User, get_db, now

COOKIE = "elitex_session"
TTL = timedelta(days=7)
_ph = PasswordHasher()
DUMMY = _ph.hash("not-a-real-password")


def hash_password(p: str) -> str:
    return _ph.hash(p)


def verify_password(h: str, p: str) -> bool:
    try:
        return _ph.verify(h, p)
    except Argon2Error:
        return False


def make_token(u: User) -> str:
    return jwt.encode({"sub": str(u.id), "v": u.token_version, "exp": now() + TTL}, settings().jwt_secret, algorithm="HS256")


Db = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: Db) -> User:
    try:
        d = jwt.decode(request.cookies.get(COOKIE, ""), settings().jwt_secret, algorithms=["HS256"])
        u = db.get(User, int(d["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        u = None
    if u is None or u.token_version != d.get("v"):
        raise HTTPException(401, "Sign in to continue.")
    return u


Me = Annotated[User, Depends(current_user)]


def owner(u: Me) -> User:
    if u.role != "owner":
        raise HTTPException(403, "Only the owner can do this.")
    return u


Owner = Annotated[User, Depends(owner)]


class RateLimit:
    """Sliding window per client. In memory, so run a single API process (the compose file does)."""

    def __init__(self, n: int, seconds: int, scope: str):
        self.n, self.s, self.scope = n, seconds, scope
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "?"
        t = time.monotonic()
        with self.lock:
            if len(self.hits) > 10_000:
                self.hits.clear()
            q = self.hits[key]
            while q and t - q[0] > self.s:
                q.popleft()
            if len(q) >= self.n:
                raise HTTPException(429, "Too many requests. Wait a minute and try again.")
            q.append(t)

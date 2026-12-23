"""Stores the calendar and answers what is coming.

The calendar is refreshed at most once an hour. If a refresh fails the stored events stay,
and the problem is handed back so the page can say the calendar may be out of date.
"""
from __future__ import annotations

import logging
import time

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db import EventRow
from .sources import Event, fetch_all

log = logging.getLogger("elitex.news")
REFRESH = 3600


def _row(e: Event) -> dict:
    return {"ts": e.ts, "title": e.title[:200], "source": e.source[:80], "url": e.url[:300], "importance": e.importance, "fetched_at": int(time.time())}


def store(db: Session, events: list[Event]) -> int:
    if not events:
        return 0
    rows = [_row(e) for e in events]
    st = insert(EventRow).values(rows)
    db.execute(st.on_conflict_do_update(index_elements=["ts", "title"], set_={"source": st.excluded.source, "url": st.excluded.url, "importance": st.excluded.importance, "fetched_at": st.excluded.fetched_at}))
    db.commit()
    return len(rows)


def age(db: Session) -> int | None:
    newest = db.execute(select(EventRow.fetched_at).order_by(EventRow.fetched_at.desc()).limit(1)).scalar()
    return None if newest is None else int(time.time()) - int(newest)


def refresh(db: Session, force: bool = False) -> list[str]:
    """Returns the problems. An empty list means every source answered."""
    old = age(db)
    if not force and old is not None and old < REFRESH:
        return []
    events, problems = fetch_all()
    if events:
        store(db, events)
    for p in problems:
        log.warning("calendar source failed: %s", p)
    return problems


def load(db: Session, start: int, end: int) -> list[EventRow]:
    return list(db.execute(select(EventRow).where(EventRow.ts >= start, EventRow.ts <= end).order_by(EventRow.ts)).scalars())


def clear(db: Session) -> None:
    db.execute(delete(EventRow))
    db.commit()

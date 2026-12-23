from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field, ValidationError, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from . import backtest as bt
from . import risk as risk_mod
from . import risk_engine
from . import security as sec
from . import trades as tr
from .ai import consensus, explain
from .config import settings
from .db import Analysis, Annotation, CandleRow, RiskLimits, Sync, Trade, User, Verdict
from .engine import multi, next_candle, stats
from .engine import patterns as pat
from .engine.analysis import BIAS, Result, overlays, report, run
from .engine.candle import TF_SECONDS
from .market import service as mk
from .market.provider import ProviderError
from .news import reactions as react
from .news import service as news
from .news.sources import family
from .security import Db, Me, Owner, RateLimit

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("elitex")
Tf = Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]
WINDOW, MIN_BARS, MAX_UPLOAD = 1500, 60, 15_000_000


@asynccontextmanager
async def lifespan(_: FastAPI):
    s, stop = settings(), threading.Event()
    if s.poll and s.twelvedata_api_key:
        threading.Thread(target=mk.poll_forever, args=(stop,), daemon=True, name="poller").start()
    yield
    stop.set()


app = FastAPI(title="ELITE-X API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
              description="XAUUSD chart analysis. Everything here is analysis and education; no endpoint places an order.")


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", "Cache-Control": "no-store"})
    return resp


@app.exception_handler(Exception)
async def crash(request: Request, exc: Exception):
    log.error("unhandled error on %s", request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server. The error was logged."}, 500)


# --- results cache: detectors are pure, so a result is valid for as long as its candles are ---
_cache: OrderedDict[tuple, Result] = OrderedDict()
_cache_lock = threading.Lock()


def result(db, tf: str, bars: int = WINDOW, until: int | None = None) -> Result | None:
    ks = mk.load(db, tf, bars, until)
    if len(ks) < MIN_BARS:
        return None
    key = (tf, hash(tuple(ks)))
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    r = run(ks, tf, settings().trade_cost_usd)
    with _cache_lock:
        _cache[key] = r
        while len(_cache) > 40:
            _cache.popitem(last=False)
    return r


def need(r: Result | None, tf: str) -> Result:
    if r is None:
        raise HTTPException(409, f"There are fewer than {MIN_BARS} closed {tf} candles. Connect Twelve Data or import a CSV file in Settings.")
    return r


# --- accounts ---
login_limit, signup_limit = RateLimit(8, 60, "login"), RateLimit(5, 300, "signup")
heavy, ai_limit = RateLimit(20, 60, "upload"), RateLimit(10, 60, "ai")


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class Signup(Login):
    password: str = Field(min_length=10, max_length=200)
    setup_code: str = Field(default="", max_length=200)


def user_out(u: User) -> dict:
    return {"email": u.email, "role": u.role}


def set_cookie(resp: Response, u: User) -> None:
    resp.set_cookie(sec.COOKIE, sec.make_token(u), max_age=int(sec.TTL.total_seconds()), httponly=True, secure=settings().cookie_secure, samesite="strict", path="/")


@app.get("/api/health")
def health(db: Db):
    db.execute(select(1))
    return {"ok": True}


@app.get("/api/auth/state")
def auth_state(db: Db):
    return {"needs_owner": db.scalar(select(func.count(User.id))) == 0, "needs_code": bool(settings().setup_code)}


@app.post("/api/auth/signup", dependencies=[Depends(signup_limit)])
def signup(x: Signup, db: Db, resp: Response):
    """Creates the owner account. Closed as soon as one exists."""
    code = settings().setup_code
    if code and not sec.jwt.utils.constant_time_compare(x.setup_code, code):
        raise HTTPException(403, "The setup code is wrong.")
    db.execute(select(func.pg_advisory_xact_lock(7241)))  # two simultaneous first signups must not both win
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(403, "An owner account already exists. Sign in instead.")
    u = User(email=x.email.lower(), password_hash=sec.hash_password(x.password), role="owner")
    db.add(u)
    db.commit()
    set_cookie(resp, u)
    return user_out(u)


@app.post("/api/auth/login", dependencies=[Depends(login_limit)])
def login(x: Login, db: Db, resp: Response):
    u = db.scalar(select(User).where(User.email == x.email.lower()))
    ok = sec.verify_password(u.password_hash if u else sec.DUMMY, x.password)
    if not u or not ok:
        raise HTTPException(401, "The email or password is wrong.")
    set_cookie(resp, u)
    return user_out(u)


@app.post("/api/auth/logout")
def logout(u: Me, db: Db, resp: Response):
    u.token_version += 1  # signs out every device
    db.commit()
    resp.delete_cookie(sec.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(u: Me):
    return user_out(u)


# --- market data ---
@app.get("/api/status")
def status(u: Me, db: Db):
    s = settings()
    rows = db.execute(select(CandleRow.tf, func.count(), func.min(CandleRow.ts), func.max(CandleRow.ts)).group_by(CandleRow.tf)).all()
    src = sorted(set(db.scalars(select(CandleRow.source).distinct())))
    errs = {x.tf: x.error for x in db.scalars(select(Sync)) if x.error}
    order = list(TF_SECONDS)
    return {
        "provider": "Twelve Data" if s.twelvedata_api_key else None, "ai": explain.connected(), "market_open": mk.market_open(time.time()),
        "credits_used": mk.used_today(db, "twelvedata"), "credits_limit": s.td_daily_credits,
        "sources": src, "synthetic": "synthetic" in src,
        "timeframes": [{"tf": tf, "count": n, "first": a, "last_close": b + TF_SECONDS[tf]} for tf, n, a, b in sorted(rows, key=lambda r: order.index(r[0]))],
        "errors": errs,
    }


@app.get("/api/chart/{tf}")
def chart(tf: Tf, u: Me, db: Db, until: Annotated[int | None, Query(ge=0)] = None, bars: Annotated[int, Query(ge=100, le=3000)] = WINDOW):
    """Candles, overlays and report together. With `until`, everything is computed as it stood at that moment."""
    if until is None:
        mk.refresh(db, tf, live=True)
    r = need(result(db, tf, bars, until), tf)
    st = db.get(Sync, tf)
    step = TF_SECONDS[tf]
    upcoming = db.scalar(select(func.min(CandleRow.ts)).where(CandleRow.tf == tf, CandleRow.ts > r.candles[-1].ts)) if until is not None else None
    form = mk.forming(db, tf) if until is None else None
    return {
        "candles": [asdict(k) for k in r.candles], "forming": asdict(form) if form and form.ts > r.candles[-1].ts else None,
        "overlays": overlays(r), "report": report(r), "next_until": upcoming + step if upcoming else None, "missing": len(mk.gaps_in(list(r.candles), tf)),
        "error": st.error if st and until is None else None,
    }


@app.get("/api/now/{tf}")
def now_screen(tf: Tf, u: Me, db: Db):
    """One screen: the candle forming now, the price action behind it, and the trade or a wait.

    Every number comes from closed candles and the rules. Nothing here is a prediction, and the app
    places no orders: you take the trade yourself, or you leave it.
    """
    mk.refresh(db, tf, live=True)
    r = need(result(db, tf), tf)
    rep = report(r)
    step = TF_SECONDS[tf]
    last, t = r.candles[-1], len(r.candles) - 1
    form = mk.forming(db, tf)
    form = form if form and form.ts > last.ts else None
    action = consensus.engine_action(rep)
    src = db.scalar(select(CandleRow.source).where(CandleRow.tf == tf, CandleRow.ts == last.ts))

    names = [pat.LABELS.get(p.name, p.name) for p in r.patterns if p.known == t]
    body = abs(last.c - last.o)
    shape = "a long body" if last.range > 0 and body / last.range > 0.66 else "a small body with long wicks" if last.range > 0 and body / last.range < 0.34 else "an ordinary body"
    price_action = f"The last closed {tf} candle is {'up' if last.c > last.o else 'down' if last.c < last.o else 'flat'} with {shape}."
    if names:
        price_action += " It is " + ", ".join(names).lower() + "."

    higher = {}
    for other in ("15m", "1h", "4h"):
        if other != tf and (rr := result(db, other, 600)) is not None:
            higher[other] = BIAS[rr.structure.trend]

    plan = None
    if rep["status"] == "SETUP":
        row = db.get(RiskLimits, u.id)
        lim = risk_engine.Limits(**row.data) if row else risk_engine.Limits()
        if lim.balance > 0:
            entry = sum(rep["entry_zone"]) / 2
            try:
                plan = risk_mod.size(
                    risk_mod.RiskIn(balance=lim.balance, risk_pct=lim.risk_pct, entry=entry, stop=rep["stop_loss"],
                                    targets=[x["price"] for x in rep["take_profit"]], cost=lim.cost, contract_oz=lim.contract_oz, lot_step=lim.lot_step),
                    rep["price"], rep["atr"])
            except ValidationError as e:  # a setup the sizing rules reject is shown without a size, never with a guess
                log.warning("could not size the setup: %s", e)
    return {
        "action": action,
        "tf": tf,
        "report": rep,
        "price_action": price_action,
        "patterns": names,
        "last_closed": {**asdict(last), "closed_at": last.ts + step},
        "forming": ({**asdict(form), "closes_at": form.ts + step, "seconds_left": max(0, form.ts + step - int(time.time()))} if form else None),
        "market_open": mk.market_open(int(time.time())),
        "higher_timeframes": higher,
        "plan": plan,
        "source": {"twelvedata": "Twelve Data", "synthetic": "practice data", "csv": "your imported file"}.get(src or "", src or "unknown"),
        "reminder": "Elite-X places no orders. If you take this trade, you place it yourself.",
    }


@app.get("/api/multi")
def multi_tf(u: Me, db: Db, until: Annotated[int | None, Query(ge=0)] = None):
    out = {tf: r for tf in ("1d", "4h", "1h", "15m", "5m", "1m") if (r := result(db, tf, WINDOW, until))}
    return multi.combine(out)


@app.get("/api/next-candle/{tf}")
def next_candle_lesson(tf: Tf, u: Me, db: Db):
    mk.refresh(db, tf, live=True)
    r = need(result(db, tf, 5000), tf)
    f = mk.forming(db, tf)
    return next_candle.lesson(r, f if f and f.ts > r.candles[-1].ts else None, int(time.time()))


@app.get("/api/stats/{tf}")
def statistics(tf: Tf, u: Me, db: Db):
    r = need(result(db, tf, 20000), tf)
    return {"candles": len(r.candles), "from": r.candles[0].ts, "to": r.candles[-1].ts, "cost": settings().trade_cost_usd,
            "patterns": stats.pattern_stats(r), "setups": stats.setup_stats(r), "hour_claim": stats.hour_claim(r.candles, TF_SECONDS[tf])}


@app.post("/api/candles/import", dependencies=[Depends(heavy)])
def import_candles(u: Owner, db: Db, tf: Annotated[Tf, Form()], file: Annotated[UploadFile, File()], utc_offset: Annotated[int, Form(ge=-720, le=840)] = 0):
    raw = file.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "The file is larger than 15 MB. Split it and import the parts.")
    try:
        ks = mk.import_csv(tr._text(raw), tf, utc_offset)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    # an import fills holes; it never overwrites candles from the live feed
    have = set(db.scalars(select(CandleRow.ts).where(CandleRow.tf == tf, CandleRow.source == "twelvedata")))
    n = mk.store(db, tf, [k for k in ks if k.ts not in have], "csv")
    db.commit()
    return {"imported": n, "skipped": len(ks) - n}


# --- AI explanations and history ---
class ExplainIn(BaseModel):
    tf: Tf
    provider: Literal["claude", "chatgpt"] | None = None
    until: int | None = Field(default=None, ge=0)


def analysis_out(a: Analysis) -> dict:
    return {"id": a.id, "created_at": a.created_at.isoformat(), "tf": a.tf, "data_ts": a.data_ts, "report": a.report, "explanation": a.explanation}


@app.post("/api/analyses", dependencies=[Depends(ai_limit)])
def explain_now(x: ExplainIn, u: Me, db: Db):
    rep = report(need(result(db, x.tf, WINDOW, x.until), x.tf))
    ready = explain.connected()
    provider = x.provider or (ready[0] if ready else None)
    reason = None
    if provider is None:
        reason = "Written by fixed rules. Connect Claude or ChatGPT in Settings for a fuller explanation."
    elif provider not in ready:
        raise HTTPException(409, f"{explain.NAMES[provider]} is not connected. Add its API key on the server.")
    else:
        try:
            mk.bump(db, provider, settings().ai_daily_limit, f"Today's limit for {explain.NAMES[provider]} explanations is reached. This text is written by fixed rules.")
        except ProviderError as e:
            reason = str(e)
    written = explain.rule_based(rep, reason) if reason else explain.ask(rep, provider)
    a = Analysis(user_id=u.id, tf=x.tf, data_ts=rep["data_timestamp"], report=rep, explanation=written)
    db.add(a)
    db.commit()
    return analysis_out(a)


@app.get("/api/analyses")
def analyses(u: Me, db: Db, before: Annotated[int | None, Query(ge=0)] = None):
    q = select(Analysis).where(Analysis.user_id == u.id)
    if before:
        q = q.where(Analysis.id < before)
    return [analysis_out(a) for a in db.scalars(q.order_by(Analysis.id.desc()).limit(30))]


@app.delete("/api/analyses/{id}")
def delete_analysis(id: int, u: Me, db: Db):
    if not db.execute(delete(Analysis).where(Analysis.id == id, Analysis.user_id == u.id)).rowcount:
        raise HTTPException(404, "That analysis no longer exists.")
    db.commit()
    return {"ok": True}


# --- chart annotations ---
class AnnotationIn(BaseModel):
    tf: Tf
    kind: Literal["line", "box", "note"]
    t1: int = Field(ge=0)
    p1: float = Field(gt=0, lt=100_000)
    t2: int | None = Field(default=None, ge=0)
    p2: float | None = Field(default=None, gt=0, lt=100_000)
    text: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def shape(self):
        if self.kind == "box" and (self.t2 is None or self.p2 is None):
            raise ValueError("A box needs two corners.")
        if self.kind == "note" and not self.text.strip():
            raise ValueError("A note needs text.")
        return self


def ann_out(a: Annotation) -> dict:
    return {"id": a.id, "tf": a.tf, "kind": a.kind, **a.data}


# --- two-model verdict ---
def verdict_out(v: Verdict) -> dict:
    return {"id": v.id, "created_at": v.created_at.isoformat(), "tf": v.tf, "data_ts": v.data_ts, "action": v.action, "report": v.report, "consensus": v.consensus}


@app.post("/api/verdicts", dependencies=[Depends(ai_limit)])
def judge(x: ExplainIn, u: Me, db: Db):
    """Both models judge the same report. One missing or disagreeing model means WAIT."""
    rep = report(need(result(db, x.tf, WINDOW, x.until), x.tf))
    s = settings()
    for p in explain.connected():
        mk.bump(db, p, s.ai_daily_limit, f"Today's limit for {explain.NAMES[p]} is reached. Try again tomorrow.")
    out = consensus.run(rep)
    v = Verdict(user_id=u.id, tf=x.tf, data_ts=rep["data_timestamp"], action=out["action"], report=rep, consensus=out)
    db.add(v)
    db.commit()
    return verdict_out(v)


@app.get("/api/verdicts")
def verdicts(u: Me, db: Db, before: Annotated[int | None, Query(ge=0)] = None):
    q = select(Verdict).where(Verdict.user_id == u.id)
    if before:
        q = q.where(Verdict.id < before)
    return [verdict_out(v) for v in db.scalars(q.order_by(Verdict.id.desc()).limit(30))]


@app.delete("/api/verdicts/{id}")
def delete_verdict(id: int, u: Me, db: Db):
    if not db.execute(delete(Verdict).where(Verdict.id == id, Verdict.user_id == u.id)).rowcount:
        raise HTTPException(404, "That verdict no longer exists.")
    db.commit()
    return {"ok": True}


@app.get("/api/annotations/{tf}")
def annotations(tf: Tf, u: Me, db: Db):
    return [ann_out(a) for a in db.scalars(select(Annotation).where(Annotation.user_id == u.id, Annotation.tf == tf).order_by(Annotation.id))]


@app.post("/api/annotations")
def add_annotation(x: AnnotationIn, u: Me, db: Db):
    if db.scalar(select(func.count(Annotation.id)).where(Annotation.user_id == u.id)) >= 500:
        raise HTTPException(409, "You have 500 drawings. Delete some before adding more.")
    a = Annotation(user_id=u.id, tf=x.tf, kind=x.kind, data=x.model_dump(exclude={"tf", "kind"}))
    db.add(a)
    db.commit()
    return ann_out(a)


@app.delete("/api/annotations/{id}")
def delete_annotation(id: int, u: Me, db: Db):
    if not db.execute(delete(Annotation).where(Annotation.id == id, Annotation.user_id == u.id)).rowcount:
        raise HTTPException(404, "That drawing no longer exists.")
    db.commit()
    return {"ok": True}


# --- the user's own trades ---
@app.post("/api/trades/import", dependencies=[Depends(heavy)])
def import_trades(u: Me, db: Db, file: Annotated[UploadFile, File()], utc_offset: Annotated[int, Form(ge=-720, le=840)] = 0):
    raw = file.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "The file is larger than 15 MB. Export a shorter period.")
    try:
        ts, info = tr.parse(file.filename or "", raw, utc_offset)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    new = 0
    for t in ts:
        vals = asdict(t)
        q = insert(Trade).values(user_id=u.id, note="", **vals)
        # re-importing the same export corrects trades (for example a wrong time zone) and keeps notes
        row = db.execute(q.on_conflict_do_update(index_elements=["user_id", "ticket"], set_=vals).returning(Trade.id)).one()
        new += bool(row)
    db.commit()
    return {**info, "saved": new}


@app.get("/api/trades")
def trades(u: Me, db: Db):
    ts = list(db.scalars(select(Trade).where(Trade.user_id == u.id)))
    res = {}
    if ts:
        for tf in ("5m", "4h", "1h"):
            if r := result(db, tf, 20000):
                res[tf] = r
    return tr.analyse(ts, res)


class NoteIn(BaseModel):
    note: str = Field(max_length=2000)


@app.patch("/api/trades/{id}")
def note_trade(id: int, x: NoteIn, u: Me, db: Db):
    t = db.get(Trade, id)
    if not t or t.user_id != u.id:
        raise HTTPException(404, "That trade no longer exists.")
    t.note = x.note
    db.commit()
    return {"ok": True}


@app.delete("/api/trades")
def clear_trades(u: Me, db: Db):
    n = db.execute(delete(Trade).where(Trade.user_id == u.id)).rowcount
    db.commit()
    return {"deleted": n}


# --- backtesting ---
@app.post("/api/backtest", dependencies=[Depends(heavy)])
def backtest(f: bt.Filters, u: Me, db: Db):
    """Replays the app's own setups over stored candles. It places nothing and changes nothing."""
    r = need(result(db, f.tf, 20000, f.end), f.tf)
    return bt.run(r, f)


# --- scheduled releases ---
AHEAD, BACK = 21 * 86400, 400 * 86400


@app.get("/api/news/{tf}")
def calendar(tf: Tf, u: Me, db: Db, refresh: bool = Query(False)):
    """What is scheduled, and what gold did around past releases of the same kind.

    Every event carries the body that published it and a link to its own page. Nothing here is a forecast.
    """
    problems = news.refresh(db, force=refresh)
    now = int(time.time())
    rows = news.load(db, now - BACK, now + AHEAD)
    stale = news.age(db)
    upcoming = [r for r in rows if r.ts >= now][:40]
    past = [r for r in rows if r.ts < now]
    r = result(db, tf, 20000)
    groups = []
    if r is not None:
        by_family: dict[str, list[tuple[int, str]]] = {}
        for e in past:
            if e.importance != "low":
                by_family.setdefault(family(e.title), []).append((e.ts, e.title))
        for name, evs in sorted(by_family.items(), key=lambda kv: -len(kv[1])):
            measured = react.measure(r.candles, tf, evs)
            groups.append({"family": name, "scheduled": len(evs), **react.summarise(measured, tf), "rows": [asdict(m) for m in measured[-20:]]})
    return {
        "upcoming": [{"ts": e.ts, "title": e.title, "source": e.source, "url": e.url, "importance": e.importance} for e in upcoming],
        "recent": [{"ts": e.ts, "title": e.title, "source": e.source, "url": e.url, "importance": e.importance} for e in reversed(past[-10:])],
        "reactions": groups,
        "tf": tf,
        "checked_seconds_ago": stale,
        "problems": problems,
        "candles": None if r is None else {"from": r.candles[0].ts, "to": r.candles[-1].ts, "count": len(r.candles)},
        "sources": [{"name": "US Bureau of Labor Statistics", "url": "https://www.bls.gov/schedule/news_release/"}, {"name": "US Federal Reserve", "url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"}],
    }


@app.delete("/api/news")
def clear_calendar(_: Owner, db: Db):
    news.clear(db)
    return {"ok": True}


# --- account risk ---
def limits_of(db, u: User) -> risk_engine.Limits:
    row = db.get(RiskLimits, u.id)
    return risk_engine.Limits(**row.data) if row else risk_engine.Limits()


def my_trades(db, u: User) -> list[Trade]:
    return list(db.scalars(select(Trade).where(Trade.user_id == u.id)))


@app.get("/api/limits")
def get_limits(u: Me, db: Db):
    return limits_of(db, u).model_dump()


@app.put("/api/limits")
def set_limits(x: risk_engine.Limits, u: Me, db: Db):
    db.merge(RiskLimits(user_id=u.id, data=x.model_dump()))
    db.commit()
    return x.model_dump()


@app.get("/api/risk/status")
def risk_status(u: Me, db: Db):
    return risk_engine.status(limits_of(db, u), my_trades(db, u))


@app.post("/api/risk/check")
def risk_check(x: risk_engine.PlanIn, u: Me, db: Db):
    r = result(db, "5m", WINDOW)
    return risk_engine.check(limits_of(db, u), x, my_trades(db, u), r.candles[-1].c if r else None, r.atr[-1] if r else None)


@app.post("/api/risk")
def risk(x: risk_mod.RiskIn, u: Me, db: Db):
    r = result(db, "5m", WINDOW)
    return risk_mod.size(x, r.candles[-1].c if r else None, r.atr[-1] if r else None)

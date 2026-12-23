"""Keeps stored candles current within the provider's credit limits."""
from __future__ import annotations

import csv
import io
import logging
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import settings
from ..db import CandleRow, Sync, Usage, factory
from ..engine.candle import TF_SECONDS, Candle
from .provider import Provider, ProviderError
from .twelvedata import TwelveData

log = logging.getLogger("elitex.market")
NY = ZoneInfo("America/New_York")
BACKFILL = 5000
POLLED = ("5m", "15m", "30m", "1h", "4h", "1d")  # 1m is fetched only while someone is viewing it
RESERVE = 60  # credits kept back from live-view refreshes so scheduled closes never starve
_minute: deque[float] = deque()
_lock = threading.Lock()


def bump(db: Session, kind: str, limit: int, message: str) -> None:
    """Count one use today. Refuses, without counting, once the limit is reached."""
    day = datetime.now(UTC).date().isoformat()
    row = insert(Usage).values(day=day, kind=kind, count=1)
    done = db.execute(
        row.on_conflict_do_update(index_elements=["day", "kind"], set_={"count": Usage.count + 1}, where=Usage.count < limit).returning(Usage.count)
    ).scalar()
    db.commit()
    if done is None or limit <= 0:
        raise ProviderError(message)


def used_today(db: Session, kind: str) -> int:
    row = db.get(Usage, (datetime.now(UTC).date().isoformat(), kind))
    return row.count if row else 0


def _spend() -> None:
    s = settings()
    with _lock:
        t = time.monotonic()
        while _minute and t - _minute[0] > 61:
            _minute.popleft()
        if len(_minute) >= s.td_minute_credits:
            raise ProviderError("Twelve Data's per-minute limit is in use. Prices refresh again within a minute.")
        _minute.append(t)
    with factory()() as db:
        bump(db, "twelvedata", s.td_daily_credits, "Today's Twelve Data credits are used up. Prices resume after 00:00 UTC.")


_provider: Provider | None = None


def provider() -> Provider:
    global _provider
    if _provider is None:
        _provider = TwelveData(settings().twelvedata_api_key, _spend)
    return _provider


def market_open(ts: float) -> bool:
    """Spot gold trades Sunday 18:00 to Friday 17:00 New York, with a daily break from 17:00 to 18:00."""
    d = datetime.fromtimestamp(ts, NY)
    wd, h = d.weekday(), d.hour
    if wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18):
        return False
    return h != 17


def store(db: Session, tf: str, ks: list[Candle], source: str) -> int:
    if source != "synthetic" and ks:
        # practice data must never sit in the same series as real prices
        db.execute(delete(CandleRow).where(CandleRow.source == "synthetic"))
    for i in range(0, len(ks), 1000):
        stmt = insert(CandleRow).values([{"tf": tf, "ts": k.ts, "o": k.o, "h": k.h, "l": k.l, "c": k.c, "source": source} for k in ks[i : i + 1000]])
        db.execute(stmt.on_conflict_do_update(index_elements=["tf", "ts"], set_={x: stmt.excluded[x] for x in ("o", "h", "l", "c", "source")}))
    return len(ks)


def load(db: Session, tf: str, limit: int, until: int | None = None) -> list[Candle]:
    """Closed candles in time order. `until` keeps only candles that had closed by that moment."""
    q = select(CandleRow.ts, CandleRow.o, CandleRow.h, CandleRow.l, CandleRow.c).where(CandleRow.tf == tf)
    if until is not None:
        q = q.where(CandleRow.ts <= until - TF_SECONDS[tf])
    return [Candle(*r) for r in reversed(db.execute(q.order_by(CandleRow.ts.desc()).limit(limit)).all())]


def refresh(db: Session, tf: str, live: bool = False) -> None:
    """Fetch what is missing. Errors are recorded for the status bar rather than raised."""
    st = db.get(Sync, tf) or Sync(tf=tf, fetched_at=0)
    db.add(st)
    now, step = int(time.time()), TF_SECONDS[tf]
    last = db.scalar(select(func.max(CandleRow.ts)).where(CandleRow.tf == tf, CandleRow.source == "twelvedata"))
    due = last is None or (now >= last + 2 * step + 3 and market_open(now - step))
    if live and not due:
        due = market_open(now) and used_today(db, "twelvedata") < settings().td_daily_credits - RESERVE
    if not due or now - st.fetched_at < 58:
        return
    st.fetched_at = now
    db.commit()  # claim the slot first so parallel requests do not spend twice
    missing = BACKFILL if last is None else min(BACKFILL, (now - last) // step + 3)
    try:
        b = provider().fetch(tf, int(missing))
        store(db, tf, b.closed, provider().name)
        k = b.forming
        st.forming = {"ts": k.ts, "o": k.o, "h": k.h, "l": k.l, "c": k.c} if k else None
        st.error = None
    except ProviderError as e:
        st.error = str(e)
        log.warning("refresh %s: %s", tf, e)
    db.commit()


def forming(db: Session, tf: str) -> Candle | None:
    st = db.get(Sync, tf)
    if not st or not st.forming or st.forming["ts"] + TF_SECONDS[tf] <= time.time():
        return None
    return Candle(**st.forming)


def gaps_in(ks: list[Candle], tf: str) -> list[int]:
    """Open times of missing candles, ignoring hours when gold does not trade."""
    step, out = TF_SECONDS[tf], []
    if step >= 14400:
        return out  # 4h and daily boundaries differ between vendors, so gaps there are not reliable
    for a, b in zip(ks, ks[1:]):
        t = a.ts + step
        while t < b.ts and len(out) < 500:
            if market_open(t) and market_open(t + step - 1):
                out.append(t)
            t += step
    return out


def import_csv(text: str, tf: str, utc_offset_minutes: int) -> list[Candle]:
    """Reads candle exports from MetaTrader 5 or TradingView."""
    head = text.lstrip("\ufeff").splitlines()
    if len(head) < 2:
        raise ValueError("The file has no candle rows.")
    delim = "\t" if "\t" in head[0] else ";" if ";" in head[0] else ","
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delim))
    cols = [x.strip().strip("<>").lower() for x in rows[0]]
    try:
        ix = {n: cols.index(n) for n in ("open", "high", "low", "close")}
    except ValueError:
        raise ValueError("The first row must name the columns, including open, high, low and close.") from None
    date = cols.index("date") if "date" in cols else None
    tcol = cols.index("time") if "time" in cols else None
    if date is None and tcol is None:
        raise ValueError("The file needs a time or date column.")
    out: dict[int, Candle] = {}
    for n, r in enumerate(rows[1:], 2):
        if not any(r):
            continue
        try:
            raw = " ".join(r[i].strip() for i in (date, tcol) if i is not None)
            if raw.isdigit():
                ts = int(raw)
            else:
                d = datetime.fromisoformat(raw.replace(".", "-", 2) if raw[4:5] == "." else raw)
                if d.tzinfo is None:
                    d = d.replace(tzinfo=UTC) - timedelta(minutes=utc_offset_minutes)
                ts = int(d.timestamp())
            k = Candle(ts, *(float(r[ix[x]]) for x in ("open", "high", "low", "close")))
        except (ValueError, IndexError):
            raise ValueError(f"Row {n} could not be read.") from None
        if not (0 < k.l <= min(k.o, k.c) <= max(k.o, k.c) <= k.h):
            raise ValueError(f"Row {n} has a high or low that does not contain its open and close.")
        out[ts] = k
    ks = [out[t] for t in sorted(out)]
    steps = sorted(b.ts - a.ts for a, b in zip(ks, ks[1:]))
    if steps and steps[len(steps) // 2] != TF_SECONDS[tf]:
        raise ValueError(f"These candles are {steps[len(steps) // 2] // 60} minutes apart, which does not match {tf}.")
    return [k for k in ks if k.ts + TF_SECONDS[tf] <= time.time()]


def poll_forever(stop: threading.Event) -> None:
    while not stop.wait(20):
        for tf in POLLED:
            try:
                with factory()() as db:
                    refresh(db, tf)
            except Exception:
                log.exception("poll %s failed", tf)

"""Liquidity levels: swing highs and lows, equal highs and lows, previous-day extremes."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .candle import Candle, pivots

NY = ZoneInfo("America/New_York")


@dataclass(slots=True)
class Level:
    kind: str  # swing | equal | previous_day
    side: int  # +1 liquidity above price (highs), -1 below (lows)
    price: float
    i: int
    known: int
    status: str = "intact"  # intact | swept | broken
    resolved: int | None = None


def trading_day(ts: int) -> int:
    """Gold's trading day rolls at 17:00 New York, which moves with US daylight saving."""
    d = datetime.fromtimestamp(ts, NY)
    return d.toordinal() + (1 if d.hour >= 17 else 0)


def _resolve(cs: Sequence[Candle], lv: Level) -> None:
    s = lv.side
    # a previous-day level is live from the first bar of the new day itself
    for j in range(lv.known + (lv.kind != "previous_day"), len(cs)):
        reach = cs[j].h if s > 0 else cs[j].l
        if s * reach > s * lv.price:
            lv.status = "swept" if s * cs[j].c < s * lv.price else "broken"
            lv.resolved = j
            return


def find_levels(cs: Sequence[Candle], a: Sequence[float], tf_seconds: int, k: int = 5) -> list[Level]:
    out: list[Level] = []
    recent: dict[int, list[Level]] = {1: [], -1: []}
    for p in pivots(cs, k):
        lv = Level("swing", p.side, p.price, p.i, p.known)
        for q in recent[p.side][-4:]:
            if abs(q.price - p.price) <= 0.15 * a[p.known]:
                lv.kind = "equal"
                lv.price = max(q.price, p.price) if p.side > 0 else min(q.price, p.price)
                break
        recent[p.side].append(lv)
        out.append(lv)
    if tf_seconds < 86400:
        days: dict[int, list[int]] = {}
        for i, c in enumerate(cs):
            days.setdefault(trading_day(c.ts), []).append(i)
        keys = sorted(days)
        # skip the first day: its candles may be incomplete
        for d, nxt in zip(keys[1:], keys[2:]):
            idx, first = days[d], days[nxt][0]
            hi, lo = max(idx, key=lambda i: cs[i].h), min(idx, key=lambda i: cs[i].l)
            out.append(Level("previous_day", 1, cs[hi].h, hi, first))
            out.append(Level("previous_day", -1, cs[lo].l, lo, first))
    for lv in out:
        _resolve(cs, lv)
    return out

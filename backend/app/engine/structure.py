"""Market structure, mapped the way the lectures teach it.

* A higher high and its higher low are confirmed only after that high is broken.
* BOS is a close beyond the last confirmed swing in the direction of the trend.
* CHoCH is a close beyond the protected swing (the latest higher low in an uptrend,
  the latest lower high in a downtrend) that also *holds* for the next close.
  A break that does not hold is recorded as a failed break and the trend is unchanged.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .candle import Candle, pivots


@dataclass(frozen=True, slots=True)
class StructureEvent:
    kind: str  # BOS | CHoCH | failed_break
    direction: int
    level: float
    level_i: int  # bar that made the level
    break_i: int
    known: int


@dataclass(frozen=True, slots=True)
class Swing:
    label: str  # HH HL LH LL
    i: int
    price: float
    known: int


@dataclass(slots=True)
class Structure:
    trend: int = 0
    events: list[StructureEvent] = field(default_factory=list)
    swings: list[Swing] = field(default_factory=list)
    protected: tuple[int, float] | None = None  # (bar, price) whose loss would be a CHoCH
    target: tuple[int, float] | None = None  # (bar, price) whose break would be a BOS
    trend_at: list[int] = field(default_factory=list)


def _extreme(cs: Sequence[Candle], a: int, b: int, side: int) -> tuple[int, float]:
    rng = range(a, b + 1)
    i = max(rng, key=lambda j: cs[j].h) if side > 0 else min(rng, key=lambda j: cs[j].l)
    return i, (cs[i].h if side > 0 else cs[i].l)


def analyse(cs: Sequence[Candle], k: int = 3) -> Structure:
    s = Structure()
    pv = pivots(cs, k)
    pi = 0
    first: dict[int, tuple[int, float]] = {}
    last_break = 0
    pending: tuple[int, float] | None = None  # protected level broken at this bar, waiting to hold

    def bos(d: int, lvl: tuple[int, float], t: int) -> None:
        nonlocal last_break
        s.events.append(StructureEvent("BOS", d, lvl[1], lvl[0], t, t))
        s.swings.append(Swing("HH" if d > 0 else "LL", lvl[0], lvl[1], t))
        s.protected = _extreme(cs, lvl[0], t, -d)
        s.swings.append(Swing("HL" if d > 0 else "LH", *s.protected, t))
        s.trend, s.target, last_break = d, None, t

    for t, bar in enumerate(cs):
        while pi < len(pv) and pv[pi].known <= t:
            p = pv[pi]
            pi += 1
            if s.trend == 0:
                first.setdefault(p.side, (p.i, p.price))
            elif p.side == s.trend and p.i >= last_break - k:
                if s.target is None or p.side * p.price > p.side * s.target[1]:
                    s.target = (p.i, p.price)

        if s.trend == 0:
            for d in (1, -1):
                if d in first and d * bar.c > d * first[d][1]:
                    bos(d, first[d], t)
                    break
        else:
            d = s.trend
            assert s.protected is not None
            if pending:
                if d * bar.c < d * s.protected[1]:  # held for a second close
                    lvl = s.protected
                    s.events.append(StructureEvent("CHoCH", -d, lvl[1], lvl[0], pending[0], t))
                    s.protected = _extreme(cs, lvl[0], t, d)
                    s.swings.append(Swing("HH" if d > 0 else "LL", *s.protected, t))
                    s.trend, s.target, last_break = -d, None, t
                else:
                    s.events.append(
                        StructureEvent("failed_break", -d, s.protected[1], s.protected[0], pending[0], t)
                    )
                pending = None
            elif d * bar.c < d * s.protected[1]:
                pending = (t, s.protected[1])
            if s.trend == d and s.target and d * bar.c > d * s.target[1]:
                bos(d, s.target, t)
        s.trend_at.append(s.trend)
    return s

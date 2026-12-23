"""Core candle type and causal helpers.

Every detection in this package records two times:
  anchor  - the bar it is drawn on
  known   - the bar at whose close it first became knowable
Nothing may use a detection before its `known` bar. tests/test_causality.py enforces it.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}


@dataclass(frozen=True, slots=True)
class Candle:
    ts: int  # open time, unix seconds UTC
    o: float
    h: float
    l: float
    c: float

    @property
    def body(self) -> float:
        return abs(self.c - self.o)

    @property
    def range(self) -> float:
        return self.h - self.l

    @property
    def upper(self) -> float:
        return self.h - max(self.o, self.c)

    @property
    def lower(self) -> float:
        return min(self.o, self.c) - self.l

    @property
    def direction(self) -> int:
        return (self.c > self.o) - (self.c < self.o)


def flip(cs: Sequence[Candle], d: int) -> Sequence[Candle]:
    """Mirror prices when d is -1, so bearish logic can reuse the bullish code."""
    return cs if d > 0 else [Candle(k.ts, -k.o, -k.l, -k.h, -k.c) for k in cs]


def atr(cs: Sequence[Candle], n: int = 14) -> list[float]:
    """Average true range using only bars up to and including each index."""
    tr: list[float] = []
    out: list[float] = []
    for i, k in enumerate(cs):
        pc = cs[i - 1].c if i else k.o
        tr.append(max(k.h, pc) - min(k.l, pc))
        out.append(max(fmean(tr[-n:]), 1e-9))
    return out


@dataclass(frozen=True, slots=True)
class Pivot:
    i: int
    price: float
    side: int  # +1 high, -1 low
    known: int


def pivots(cs: Sequence[Candle], k: int) -> list[Pivot]:
    """Fractal swing points. A pivot at i is only known at the close of bar i + k."""
    out: list[Pivot] = []
    for i in range(k, len(cs) - k):
        left, right = cs[i - k : i], cs[i + 1 : i + k + 1]
        if cs[i].h > max(x.h for x in left) and cs[i].h >= max(x.h for x in right):
            out.append(Pivot(i, cs[i].h, 1, i + k))
        if cs[i].l < min(x.l for x in left) and cs[i].l <= min(x.l for x in right):
            out.append(Pivot(i, cs[i].l, -1, i + k))
    out.sort(key=lambda p: (p.known, p.side))
    return out

"""Fair value gaps and inverse fair value gaps.

FVG   three-candle imbalance, known at the close of the third candle.
IFVG  an FVG that failed. Lecture rules: it must fail to an aggressive candle, the move
      through it must leave its own opposite gap over the same prices (imbalance on both
      sides), it must be untouched since, and on low timeframes it must sit at the top or
      bottom of the recent range rather than in the middle.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .candle import Candle

MAX_LIFE = 400


@dataclass(slots=True)
class Gap:
    direction: int
    top: float
    bottom: float
    i: int  # middle candle
    known: int
    tapped: int | None = None
    filled: int | None = None
    failed: int | None = None  # first close beyond the far side
    aggressive_fail: bool = False


@dataclass(slots=True)
class InverseGap:
    direction: int
    top: float
    bottom: float
    i: int  # middle candle of the original gap
    failed_i: int
    known: int
    location: str  # top | middle | bottom of the last 96 bars
    tapped: int | None = None
    invalid: int | None = None

    @property
    def well_placed(self) -> bool:
        return self.location == ("bottom" if self.direction > 0 else "top")


def find_gaps(cs: Sequence[Candle], a: Sequence[float], min_atr: float = 0.1) -> list[Gap]:
    out: list[Gap] = []
    for t in range(2, len(cs)):
        x, z = cs[t - 2], cs[t]
        need = min_atr * a[t]
        if z.l - x.h >= need:
            g = Gap(1, z.l, x.h, t - 1, t)
        elif x.l - z.h >= need:
            g = Gap(-1, x.l, z.h, t - 1, t)
        else:
            continue
        d = g.direction
        near, far = (g.top, g.bottom) if d > 0 else (g.bottom, g.top)
        for j in range(t + 1, min(len(cs), t + MAX_LIFE)):
            k = cs[j]
            reach = k.l if d > 0 else k.h
            if g.tapped is None and d * reach <= d * near:
                g.tapped = j
            if g.filled is None and d * reach <= d * far:
                g.filled = j
            if d * k.c < d * far:
                g.failed = j
                g.aggressive_fail = k.direction == -d and k.body >= 0.55 * k.range and k.range >= 0.9 * a[j]
                break
        out.append(g)
    return out


def _location(cs: Sequence[Candle], t: int, price: float) -> str:
    w = cs[max(0, t - 95) : t + 1]
    lo, hi = min(k.l for k in w), max(k.h for k in w)
    pos = (price - lo) / (hi - lo) if hi > lo else 0.5
    return "top" if pos >= 0.67 else "bottom" if pos <= 0.33 else "middle"


def find_inverse(cs: Sequence[Candle], gaps: Sequence[Gap]) -> list[InverseGap]:
    out: list[InverseGap] = []
    for g in gaps:
        if g.failed is None or not g.aggressive_fail:
            continue
        for o in gaps:
            # the opposite gap must be printed by the same move that broke this one
            if o.direction != -g.direction or not (g.failed - 1 <= o.i <= g.failed + 1):
                continue
            top, bottom = min(g.top, o.top), max(g.bottom, o.bottom)
            if top <= bottom:
                continue
            known = max(g.failed, o.known)
            inv = InverseGap(o.direction, top, bottom, g.i, g.failed, known,
                             _location(cs, known, (top + bottom) / 2))
            d = inv.direction
            near, far = (top, bottom) if d > 0 else (bottom, top)
            for j in range(known + 1, min(len(cs), known + MAX_LIFE)):
                reach = cs[j].l if d > 0 else cs[j].h
                if inv.tapped is None and d * reach <= d * near:
                    inv.tapped = j
                if d * cs[j].c < d * far:
                    inv.invalid = j
                    break
            out.append(inv)
            break
    return out

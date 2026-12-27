"""Order blocks: the last candle against the move, before price leaves in a hurry.

A bullish order block is the last down candle before an up move that both displaces price and
leaves a fair value gap behind it. The bearish one is its mirror. The zone is that candle's full
range, and it is only known at the candle that finishes the displacement, never at the candle itself.

From then on it is followed: fresh until price returns to it, tapped once it does, and broken once a
candle closes through its far side. A zone is a place where price reacted before. It is not a promise.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .candle import Candle
from .gaps import Gap

MAX_LIFE = 400
LOOK = 3  # candles the displacement may take
PUSH = 1.2  # how far price must travel, in average ranges, for the move to count


@dataclass(slots=True)
class OrderBlock:
    direction: int  # +1 bullish zone (price left upwards), -1 bearish
    top: float
    bottom: float
    i: int  # the candle itself
    known: int  # the candle that proved the move
    body_top: float
    body_bottom: float
    tapped: int | None = None
    broken: int | None = None

    @property
    def status(self) -> str:
        return "broken" if self.broken is not None else "tapped" if self.tapped is not None else "fresh"


def find(cs: Sequence[Candle], a: Sequence[float], gaps: Sequence[Gap]) -> list[OrderBlock]:
    """One zone per candle at most, and only where a gap proves the move was one-sided."""
    by_known: dict[int, list[Gap]] = {}
    for g in gaps:
        by_known.setdefault(g.known, []).append(g)
    out: list[OrderBlock] = []
    n = len(cs)
    for i in range(1, n - 1):
        k = cs[i]
        for d in (1, -1):
            if d > 0 and k.c >= k.o:  # a bullish zone is made by a down candle
                continue
            if d < 0 and k.c <= k.o:
                continue
            for j in range(i + 1, min(i + 1 + LOOK, n)):
                move = (cs[j].c - k.h) if d > 0 else (k.l - cs[j].c)
                if move < a[j] * PUSH:
                    continue
                if not any(g.direction == d and i < g.i <= j for g in by_known.get(j, [])):
                    continue  # the move must leave a gap, or it is just a long candle
                out.append(OrderBlock(d, k.h, k.l, i, j, max(k.o, k.c), min(k.o, k.c)))
                break
    for ob in out:
        _follow(cs, ob)
    out.sort(key=lambda x: x.known)
    return out


def _follow(cs: Sequence[Candle], ob: OrderBlock) -> None:
    for t in range(ob.known + 1, min(len(cs), ob.known + MAX_LIFE)):
        c = cs[t]
        if ob.tapped is None and c.l <= ob.top and c.h >= ob.bottom:
            ob.tapped = t
        if ob.direction > 0 and c.c < ob.bottom:
            ob.broken = t
            return
        if ob.direction < 0 and c.c > ob.top:
            ob.broken = t
            return


def live(obs: Sequence[OrderBlock], price: float, keep: int = 6) -> list[OrderBlock]:
    """The unbroken zones nearest the price, which are the only ones worth watching."""
    open_ = [o for o in obs if o.broken is None]
    return sorted(open_, key=lambda o: abs((o.top + o.bottom) / 2 - price))[:keep]

"""Classic chart patterns, found on closed candles only.

Each formation records the bar on which it became knowable, which is the bar that confirmed its
last pivot, never the bar the shape started on. From there it is followed candle by candle:

* forming   - the shape is complete but price has not left it
* confirmed - a candle closed beyond the line that defines it
* failed    - price went the other way, beyond the shape, before that happened
* expired   - neither happened within a fair number of candles

A shape is not a forecast. Elite-X marks it and then reports, honestly, what price did next.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .candle import Candle, Pivot, pivots

K = 3  # a pivot needs this many candles either side, so it is known K bars late
NAMES = {
    "double_top": "Double top",
    "double_bottom": "Double bottom",
    "triple_top": "Triple top",
    "triple_bottom": "Triple bottom",
    "head_and_shoulders": "Head and shoulders",
    "inverse_head_and_shoulders": "Inverse head and shoulders",
    "ascending_triangle": "Ascending triangle",
    "descending_triangle": "Descending triangle",
    "symmetrical_triangle": "Symmetrical triangle",
    "rising_wedge": "Rising wedge",
    "falling_wedge": "Falling wedge",
    "bull_flag": "Bull flag",
    "bear_flag": "Bear flag",
}


@dataclass(slots=True)
class Formation:
    name: str
    direction: int  # the way it points if it confirms: +1 up, -1 down
    points: list[tuple[int, float]]  # the pivots that make the shape, in order
    start: int
    known: int  # the bar that made the shape readable
    base: float  # the line at `known`, in price
    slope: float  # how that line moves per candle
    state: str = "forming"
    resolved: int | None = None
    level: float | None = None  # the price the close went through
    extras: dict = field(default_factory=dict)

    def line_at(self, i: int) -> float:
        return self.base + self.slope * (i - self.known)


def _line(p1: tuple[int, float], p2: tuple[int, float]) -> tuple[float, float]:
    """Price at p1 and the slope per candle through both points."""
    return p1[1], (p2[1] - p1[1]) / (p2[0] - p1[0]) if p2[0] != p1[0] else 0.0


def _at(base: tuple[int, float], slope: float, i: int) -> float:
    return base[1] + slope * (i - base[0])


def _near(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def _follow(cs: Sequence[Candle], f: Formation, beyond: float, life: int) -> None:
    """Walk forward from the bar the shape was readable on, and record what price actually did."""
    end = min(len(cs) - 1, f.known + life)
    for i in range(f.known + 1, end + 1):
        line = f.line_at(i)
        if f.direction > 0:
            if cs[i].c > line:
                f.state, f.resolved, f.level = "confirmed", i, round(line, 2)
                return
            if cs[i].c < beyond:
                f.state, f.resolved, f.level = "failed", i, round(beyond, 2)
                return
        else:
            if cs[i].c < line:
                f.state, f.resolved, f.level = "confirmed", i, round(line, 2)
                return
            if cs[i].c > beyond:
                f.state, f.resolved, f.level = "failed", i, round(beyond, 2)
                return
    if end < len(cs) - 1:
        f.state, f.resolved = "expired", end


def _double_and_triple(cs, a, pv: list[Pivot], out: list[Formation]) -> None:
    """Two or three turns at the same price, with the trough (or peak) between them as the line."""
    for side, two, three in ((1, "double_top", "triple_top"), (-1, "double_bottom", "triple_bottom")):
        same = [p for p in pv if p.side == side]
        other = [p for p in pv if p.side == -side]
        for n in (3, 2):  # a triple is reported in place of the double inside it
            for j in range(len(same) - n + 1):
                group = same[j : j + n]
                tol = a[group[-1].known] * 0.6
                if not all(_near(group[0].price, g.price, tol) for g in group[1:]):
                    continue
                mids = [o for o in other if group[0].i < o.i < group[-1].i]
                if len(mids) < n - 1:
                    continue
                neck = (max(mids, key=lambda m: m.price) if side < 0 else min(mids, key=lambda m: m.price))
                known = max(group[-1].known, neck.known)
                if known >= len(cs):
                    continue
                if any(f.name in (two, three) and f.points[-1][0] == group[-1].i for f in out):
                    continue
                f = Formation(three if n == 3 else two, -side, [(g.i, g.price) for g in group], group[0].i, known,
                              base=neck.price, slope=0.0, extras={"neckline": round(neck.price, 2), "at": neck.i})
                _follow(cs, f, beyond=max(g.price for g in group) if side > 0 else min(g.price for g in group),
                        life=max(20, (group[-1].i - group[0].i) * 2))
                out.append(f)


def _head_and_shoulders(cs, a, pv: list[Pivot], out: list[Formation]) -> None:
    for side, name in ((1, "head_and_shoulders"), (-1, "inverse_head_and_shoulders")):
        same = [p for p in pv if p.side == side]
        other = [p for p in pv if p.side == -side]
        for j in range(len(same) - 2):
            left, head, right = same[j : j + 3]
            tol = a[right.known] * 0.8
            higher = (head.price > left.price + tol and head.price > right.price + tol) if side > 0 else (
                head.price < left.price - tol and head.price < right.price - tol)
            if not higher or not _near(left.price, right.price, a[right.known] * 1.2):
                continue
            t1 = [o for o in other if left.i < o.i < head.i]
            t2 = [o for o in other if head.i < o.i < right.i]
            if not t1 or not t2:
                continue
            p1 = (t1[-1].i, t1[-1].price)
            p2 = (t2[0].i, t2[0].price)
            known = max(right.known, t2[0].known)
            if known >= len(cs):
                continue
            base, slope = p1[1], (p2[1] - p1[1]) / (p2[0] - p1[0])
            f = Formation(name, -side, [(left.i, left.price), (head.i, head.price), (right.i, right.price)], left.i, known,
                          base=base + slope * (known - p1[0]), slope=slope,
                          extras={"neckline": [round(p1[1], 2), round(p2[1], 2)], "head": round(head.price, 2)})
            _follow(cs, f, beyond=head.price, life=max(25, (right.i - left.i) * 2))
            out.append(f)


def _triangles_and_wedges(cs, a, pv: list[Pivot], out: list[Formation]) -> None:
    """Four alternating turns whose two boundary lines converge."""
    for j in range(len(pv) - 3):
        quad = pv[j : j + 4]
        if len({p.side for p in quad}) != 2 or quad[0].side == quad[1].side:
            continue
        highs = [(p.i, p.price) for p in quad if p.side > 0]
        lows = [(p.i, p.price) for p in quad if p.side < 0]
        if len(highs) != 2 or len(lows) != 2:
            continue
        known = max(p.known for p in quad)
        if known >= len(cs):
            continue
        tol = a[known]
        _, hs = _line(*highs)
        _, ls = _line(*lows)
        top, bot = _at(highs[0], hs, known), _at(lows[0], ls, known)
        if top - bot < tol * 0.8:  # too tight to be a shape, or already crossed
            continue
        width = max(p.i for p in quad) - min(p.i for p in quad)
        if width < 6:
            continue
        first = min(p.i for p in quad)
        start_gap = abs(_at(highs[0], hs, first) - _at(lows[0], ls, first))
        if start_gap <= 0 or (top - bot) / start_gap > 0.9:  # the lines must actually come together
            continue
        flat_h, flat_l = abs(hs) * width < tol * 0.5, abs(ls) * width < tol * 0.5
        if flat_h and ls > 0:
            name, d, base, slope = "ascending_triangle", 1, top, hs
        elif flat_l and hs < 0:
            name, d, base, slope = "descending_triangle", -1, bot, ls
        elif hs < 0 and ls > 0:
            name, d, base, slope = "symmetrical_triangle", 0, top, hs
        elif hs > 0 and ls > 0:
            name, d, base, slope = "rising_wedge", -1, bot, ls
        elif hs < 0 and ls < 0:
            name, d, base, slope = "falling_wedge", 1, top, hs
        else:
            continue
        if name == "symmetrical_triangle":
            # it points nowhere until one side goes: follow the upper line, and the lower one as the failure
            f = Formation(name, 1, [(p.i, p.price) for p in quad], first, known, base=top, slope=hs,
                          extras={"upper": round(top, 2), "lower": round(bot, 2), "neutral": True})
            _follow(cs, f, beyond=_at(lows[0], ls, known), life=max(20, width * 2))
            if f.state == "failed":  # a break of the lower line is a confirmation downwards
                f.direction, f.state = -1, "confirmed"
        else:
            f = Formation(name, d, [(p.i, p.price) for p in quad], first, known, base=base, slope=slope,
                          extras={"upper": round(top, 2), "lower": round(bot, 2)})
            _follow(cs, f, beyond=bot if d > 0 else top, life=max(20, width * 2))
        out.append(f)


def _flags(cs: Sequence[Candle], a: Sequence[float], out: list[Formation]) -> None:
    """A fast move, then a shallow drift against it that price leaves the way it came in."""
    n = len(cs)
    i = 12
    while i < n - 1:
        pole_len = 0
        for back in (8, 6, 4):
            move = cs[i].c - cs[i - back].c
            if abs(move) > a[i] * 2.5 and abs(move) > abs(cs[i].h - cs[i].l):
                pole_len = back
                break
        if not pole_len:
            i += 1
            continue
        d = 1 if cs[i].c > cs[i - pole_len].c else -1
        pole = abs(cs[i].c - cs[i - pole_len].c)
        best = None
        for drift in range(3, 11):
            j = i + drift
            if j >= n:
                break
            part = cs[i + 1 : j + 1]
            retrace = (max(x.h for x in part) - cs[i].c) if d > 0 else (cs[i].c - min(x.l for x in part))
            against = (cs[i].c - min(x.l for x in part)) if d > 0 else (max(x.h for x in part) - cs[i].c)
            if retrace > pole * 0.3 or against > pole * 0.62:
                break
            best = j
        if best is None:
            i += 1
            continue
        part = cs[i + 1 : best + 1]
        top, bot = max(x.h for x in part), min(x.l for x in part)
        f = Formation("bull_flag" if d > 0 else "bear_flag", d,
                      [(i - pole_len, cs[i - pole_len].c), (i, cs[i].c)], i - pole_len, best,
                      base=top if d > 0 else bot, slope=0.0,
                      extras={"pole": round(pole, 2), "upper": round(top, 2), "lower": round(bot, 2)})
        _follow(cs, f, beyond=bot if d > 0 else top, life=12)
        out.append(f)
        i = best + 1


def find(cs: Sequence[Candle], a: Sequence[float]) -> list[Formation]:
    if len(cs) < 30:
        return []
    pv = sorted(pivots(cs, K), key=lambda p: p.i)
    out: list[Formation] = []
    _double_and_triple(cs, a, pv, out)
    _head_and_shoulders(cs, a, pv, out)
    _triangles_and_wedges(cs, a, pv, out)
    _flags(cs, a, out)
    out.sort(key=lambda f: (f.known, f.name))
    return out


def live(fs: list[Formation], n: int, fresh: int = 40) -> list[Formation]:
    """What is worth showing beside a live chart: still forming, or settled in the last few candles."""
    return [f for f in fs if f.state == "forming" or (f.resolved is not None and n - 1 - f.resolved <= fresh)]

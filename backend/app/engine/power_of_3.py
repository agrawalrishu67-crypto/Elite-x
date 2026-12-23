"""Power of 3: accumulation, manipulation, distribution.

accumulation  a compressed range with at least two separate touches of both edges
manipulation  price trades beyond one edge, taking the stops there
distribution  a close back inside the range; the setup points away from the swept edge

Entry modules (from the Power of 3 PDF and lectures):
  candlestick  reversal candle or pattern as price re-enters           Regular
  fvg          first tap of a gap left by the distribution move        Regular
  fibonacci    retest of the 0.5-0.618 golden zone                     Regular
  ifvg         first tap of a fresh two-sided inverse gap              A+
Any module becomes A+ when the manipulation also swept a major older high or low.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from math import sqrt

from .candle import Candle
from .gaps import Gap, InverseGap
from .liquidity import Level
from .patterns import LABELS, Pattern
from .setups import Setup, next_open, pick_targets

WINDOWS = (96, 72, 48, 36, 24, 18)
MAX_MANIPULATION = 24
ENTRY_WINDOW = 48


@dataclass(slots=True)
class Range:
    start: int
    end: int  # last bar inside the range so far
    known: int
    high: float
    low: float
    phase: str = "accumulation"  # accumulation | manipulation | distribution | breakout | failed
    swept_side: int = 0
    manipulation_i: int | None = None
    extreme_i: int | None = None
    extreme: float | None = None
    reclaim_i: int | None = None
    major_sweep: float | None = None
    failed_i: int | None = None
    setups: list[Setup] = field(default_factory=list)


def _touches(cs: Sequence[Candle], a: int, b: int, level: float, side: int, tol: float) -> int:
    n, last = 0, -10
    for i in range(a, b + 1):
        if side * (cs[i].h if side > 0 else cs[i].l) >= side * level - tol:
            if i - last >= 4:
                n += 1
            last = i
    return n


def _qualify(cs: Sequence[Candle], a: Sequence[float], t: int, floor: int) -> Range | None:
    for n in WINDOWS:
        s = t - n + 1
        if s < floor:
            continue
        w = cs[s : t + 1]
        hi, lo = max(k.h for k in w), min(k.l for k in w)
        height = hi - lo
        # a random walk covers roughly ATR * sqrt(n); accumulation must be clearly tighter
        if height > 0.75 * a[s] * sqrt(n) or height < 1.5 * a[t] or abs(w[-1].c - w[0].o) > 0.7 * height:
            continue
        tol = 0.2 * height
        if _touches(cs, s, t, hi, 1, tol) >= 2 and _touches(cs, s, t, lo, -1, tol) >= 2:
            return Range(s, t, t, hi, lo)
    return None


def find_ranges(cs: Sequence[Candle], a: Sequence[float], levels: Sequence[Level]) -> list[Range]:
    out: list[Range] = []
    cur: Range | None = None
    floor = 0
    for t, k in enumerate(cs):
        if cur is None:
            cur = _qualify(cs, a, t, floor)
            if cur:
                out.append(cur)
            continue
        height = cur.high - cur.low
        if cur.phase == "accumulation":
            poke = 0.05 * height
            up, down = k.h > cur.high + poke, k.l < cur.low - poke
            if not (up or down):
                cur.end = t
                continue
            if up and down:
                cur.phase, cur.failed_i = "failed", t
                cur, floor = None, t
                continue
            cur.phase, cur.swept_side, cur.manipulation_i = "manipulation", 1 if up else -1, t
            cur.extreme_i, cur.extreme = t, k.h if up else k.l
        s = cur.swept_side
        edge = cur.high if s > 0 else cur.low
        reach = k.h if s > 0 else k.l
        if s * reach > s * cur.extreme:
            cur.extreme_i, cur.extreme = t, reach
        assert cur.manipulation_i is not None
        if s * (cur.extreme - edge) > 1.5 * height or t - cur.manipulation_i >= MAX_MANIPULATION:
            cur.phase, cur.failed_i = "breakout", t
            cur, floor = None, t
        elif s * k.c < s * edge:
            cur.phase, cur.reclaim_i = "distribution", t
            cur.major_sweep = _major_sweep(levels, cur, edge)
            floor, cur = cur.extreme_i, None
    return out


def _major_sweep(levels: Sequence[Level], r: Range, edge: float) -> float | None:
    """An older high or low, outside the range, that the manipulation ran through and gave back."""
    s = r.swept_side
    hit = [
        lv.price
        for lv in levels
        if lv.side == s
        and lv.i < r.start
        and lv.known <= r.manipulation_i
        and s * lv.price >= s * edge
        and s * r.extreme > s * lv.price
        and (lv.resolved is None or lv.resolved >= r.manipulation_i)
    ]
    return max(hit, key=lambda p: s * p) if hit else None


def find_entries(
    cs: Sequence[Candle],
    a: Sequence[float],
    r: Range,
    patterns: Sequence[Pattern],
    gaps: Sequence[Gap],
    inverse: Sequence[InverseGap],
    levels: Sequence[Level],
) -> None:
    if r.reclaim_i is None:
        return
    d = -r.swept_side
    rec, ext_i, ext = r.reclaim_i, r.extreme_i, r.extreme
    last = min(len(cs) - 1, rec + ENTRY_WINDOW)
    for t in range(rec + 1, last + 1):
        if d * (cs[t].l if d > 0 else cs[t].h) < d * ext:
            r.failed_i = t
            r.phase = "failed"
            last = t - 1
            break
    edge_far = r.high if d > 0 else r.low
    edge_near = r.low if d > 0 else r.high
    word = "low" if d > 0 else "high"
    base = [
        f"Accumulation between {r.low:.2f} and {r.high:.2f}",
        f"Manipulation beyond the range {word} to {ext:.2f}",
        f"Candle closed back inside the range past {edge_near:.2f}",
    ]
    if r.major_sweep is not None:
        base.append(f"Major liquidity at {r.major_sweep:.2f} was swept")

    def make(kind: str, anchor: int, t: int, stop: float, why: str, a_plus: bool = False) -> None:
        entry = next_open(cs, t)
        stop = min(d * stop, d * entry - 1.0 * a[t]) * d  # never tighter than one ATR
        r.setups.append(
            Setup(
                "power_of_3", kind, "A+" if a_plus or r.major_sweep is not None else "Regular",
                d, anchor, t, round(entry, 2), round(stop, 2),
                pick_targets(levels, t, d, entry, stop, [(edge_far, f"range {'high' if d > 0 else 'low'}")]),
                [*base, why],
                f"A trade through {stop:.2f}, or a new {word} beyond {ext:.2f}",
                context={"range_start": r.start},
            )
        )

    def lo(t: int) -> float:
        return cs[t].l if d > 0 else cs[t].h

    # candlestick confirmation
    for p in patterns:
        if p.direction == d and p.known >= ext_i and p.known <= min(rec + 3, last) and p.start <= rec:
            t = max(p.known, rec)
            if t <= last:
                make("candlestick", p.known, t, ext - d * 0.15 * a[t], f"{LABELS[p.name]} on the re-entry")
                break
    def first_tap(zones: Sequence[Gap] | Sequence[InverseGap]):
        """The zone tapped earliest in time. Taking list order instead would repaint."""
        ok = []
        for z in zones:
            t = z.tapped
            if z.direction != d or z.known < ext_i or t is None or not rec <= t <= last:
                continue
            if d * cs[t].c >= d * (z.bottom if d > 0 else z.top):
                ok.append(z)
        return min(ok, key=lambda z: (z.tapped, z.known), default=None)

    for kind, z in (("fvg", first_tap([g for g in gaps if g.i >= ext_i])), ("ifvg", first_tap(inverse))):
        if z is None:
            continue
        t, far = z.tapped, z.bottom if d > 0 else z.top
        stop = min(d * far, d * lo(t)) * d - d * 0.25 * a[t]
        name = "gap" if kind == "fvg" else "fresh inverse gap"
        make(kind, z.i, t, stop, f"Tapped the {name} {z.bottom:.2f} to {z.top:.2f} and closed holding it", kind == "ifvg")
    # golden zone of the leg that left the manipulation extreme
    peak = max(d * (cs[j].h if d > 0 else cs[j].l) for j in range(ext_i, rec + 1))
    for t in range(rec + 1, last + 1):
        leg = peak - d * ext
        if leg >= 0.6 * (r.high - r.low):
            half, golden = peak - 0.5 * leg, peak - 0.618 * leg
            if d * lo(t) <= half and d * cs[t].c >= golden:
                make("fibonacci", ext_i, t, d * (golden - 0.35 * a[t]),
                     f"Retraced into the golden zone {min(d*half, d*golden):.2f} to {max(d*half, d*golden):.2f} and closed holding it")
                break
            if d * cs[t].c < golden:
                break
        peak = max(peak, d * (cs[t].h if d > 0 else cs[t].l))
    r.setups.sort(key=lambda x: x.known)

"""Trade-setup record shared by every strategy, plus target selection and outcome tracking."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .candle import Candle
from .liquidity import Level

PIP = 0.10  # lecture convention for XAUUSD: 1 pip = $0.10, so 60 pips = $6.00
MAX_HOLD = 96  # bars after which an unresolved setup is closed at market
MIN_RR = 1.0


@dataclass(slots=True)
class Target:
    price: float
    source: str
    rr: float


@dataclass(slots=True)
class Setup:
    strategy: str  # power_of_3 | breakout_retest
    entry_type: str
    grade: str  # A+ | Regular
    direction: int
    anchor: int
    known: int
    entry: float
    stop: float
    targets: list[Target]
    conditions: list[str]
    invalidation: str
    outcome: str = "open"  # open | target | stop | timeout | waiting
    r: float | None = None
    exit_i: int | None = None
    context: dict = field(default_factory=dict)


def next_open(cs: Sequence[Candle], t: int) -> float:
    """Entries are taken at the open after the signal candle closes, never inside it."""
    return cs[t + 1].o if t + 1 < len(cs) else cs[t].c


def pick_targets(
    levels: Sequence[Level], t: int, d: int, entry: float, stop: float, extra: Sequence[tuple[float, str]]
) -> list[Target]:
    """Next liquidity in the trade direction that was known and still intact at bar t."""
    risk = abs(entry - stop)
    names = {"swing": "swing", "equal": "equal", "previous_day": "previous-day"}
    pool = [(p, s) for p, s in extra]
    for lv in levels:
        if lv.side == d and lv.known <= t and (lv.resolved is None or lv.resolved > t):
            word = ("high" if d > 0 else "low") + ("s" if lv.kind == "equal" else "")
            pool.append((lv.price, f"{names[lv.kind]} {word}"))
    out: list[Target] = []
    for price, src in sorted(pool, key=lambda x: d * x[0]):
        rr = d * (price - entry) / risk
        if rr < MIN_RR or (out and abs(price - out[-1].price) < 0.5 * risk):
            continue
        out.append(Target(round(price, 2), src, round(rr, 2)))
        if len(out) == 3:
            break
    return out


def settle(cs: Sequence[Candle], s: Setup, cost: float) -> None:
    """Walk forward from the entry bar. If one candle spans both stop and target, the stop wins."""
    first = s.known + 1
    if first >= len(cs):
        s.outcome = "waiting"
        return
    risk = abs(s.entry - s.stop)
    d = s.direction
    # a gap through the stop at the open is no trade
    if d * (s.entry - s.stop) <= 0 or not s.targets:
        s.outcome = "timeout"
        s.r, s.exit_i = 0.0, first
        return
    tp = s.targets[0].price
    for j in range(first, min(len(cs), first + MAX_HOLD)):
        k = cs[j]
        if d * (k.l if d > 0 else k.h) <= d * s.stop:
            fill = s.stop if d * k.o > d * s.stop else k.o  # gapped through: fill at the open
            s.outcome, s.r, s.exit_i = "stop", d * (fill - s.entry) / risk, j
            break
        if d * (k.h if d > 0 else k.l) >= d * tp:
            s.outcome, s.r, s.exit_i = "target", d * (tp - s.entry) / risk, j
            break
    else:
        if first + MAX_HOLD <= len(cs):
            j = first + MAX_HOLD - 1
            s.outcome, s.r, s.exit_i = "timeout", d * (cs[j].c - s.entry) / risk, j
    if s.r is not None:
        s.r = round(s.r - cost / risk, 3)

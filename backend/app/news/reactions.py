"""What gold actually did around past releases, measured on the stored candles.

This is a record, not a forecast. Nothing here says what the next release will do.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from ..engine.candle import TF_SECONDS, Candle

BEFORE = 4  # candles of calm measured before the release
AFTER = 12  # candles of reaction measured after it
MIN_EVENTS = 5


@dataclass(frozen=True, slots=True)
class One:
    ts: int
    title: str
    before_range: float  # the widest point of the quiet window, in dollars
    after_range: float
    move: float  # close after the window less the price at the release, in dollars
    direction: str  # up | down | flat
    reversed_first_move: bool


def _at(cs: list[Candle], ts: int, step: int) -> int | None:
    """Index of the candle holding this moment, or None when the data does not cover it."""
    for i, c in enumerate(cs):
        if c.ts <= ts < c.ts + step:
            return i
    return None


def measure(cs: list[Candle], tf: str, events: list[tuple[int, str]]) -> list[One]:
    step = TF_SECONDS[tf]
    out: list[One] = []
    for ts, title in events:
        i = _at(cs, ts, step)
        if i is None or i < BEFORE or i + AFTER >= len(cs):
            continue
        quiet, loud = cs[i - BEFORE : i], cs[i : i + AFTER]
        start = quiet[-1].c
        move = loud[-1].c - start
        first = loud[0].c - loud[0].o
        out.append(
            One(
                ts=ts,
                title=title,
                before_range=round(max(c.h for c in quiet) - min(c.l for c in quiet), 2),
                after_range=round(max(c.h for c in loud) - min(c.l for c in loud), 2),
                move=round(move, 2),
                direction="up" if move > 0.5 else "down" if move < -0.5 else "flat",
                reversed_first_move=bool(first) and (first > 0) != (move > 0),
            )
        )
    return out


def summarise(rows: list[One], tf: str) -> dict:
    """Plain counts. Below MIN_EVENTS it says so and claims nothing."""
    n = len(rows)
    window = f"{AFTER} candles of {tf}"
    if n < MIN_EVENTS:
        return {"events": n, "enough": False, "window": window, "note": f"Only {n} of these releases {'falls' if n == 1 else 'fall'} inside your stored candles. That is too few to say anything, so nothing is claimed here."}
    widening = [r.after_range / r.before_range for r in rows if r.before_range > 0]
    return {
        "events": n,
        "enough": True,
        "window": window,
        "typical_range_after": round(median(r.after_range for r in rows), 2),
        "typical_range_before": round(median(r.before_range for r in rows), 2),
        "times_wider": round(median(widening), 2) if widening else None,
        "up": sum(r.direction == "up" for r in rows),
        "down": sum(r.direction == "down" for r in rows),
        "flat": sum(r.direction == "flat" for r in rows),
        "first_move_reversed": sum(r.reversed_first_move for r in rows),
        "note": f"Measured on {n} past releases in your own stored candles. It says what happened, not what will happen next.",
    }

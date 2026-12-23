"""Breakout and breakdown with retest.

A level breaks on a close, price returns to retest it, then we wait. A close above the
retest candle's high is a buy, a close below its low is a sell. Waiting for one side of the
retest to give way is what filters fake breakouts.
"""
from __future__ import annotations

from collections.abc import Sequence

from .candle import Candle
from .liquidity import Level
from .power_of_3 import Range
from .setups import Setup, next_open, pick_targets

RETEST_WINDOW = 24
TRIGGER_WINDOW = 12


def find_breakouts(
    cs: Sequence[Candle], a: Sequence[float], ranges: Sequence[Range], levels: Sequence[Level]
) -> list[Setup]:
    out: list[Setup] = []
    seen: list[tuple[int, float]] = []
    sources = [(r.known, p, s, "range edge") for r in ranges for p, s in ((r.high, 1), (r.low, -1))]
    sources += [(lv.known, lv.price, lv.side, "equal highs" if lv.side > 0 else "equal lows")
                for lv in levels if lv.kind == "equal"]
    for known, level, side, src in sorted(sources):
        brk = next((t for t in range(known + 1, min(len(cs), known + 200)) if side * cs[t].c > side * level), None)
        if brk is None:
            continue
        ret = None
        for t in range(brk + 1, min(len(cs), brk + RETEST_WINDOW + 1)):
            reach = cs[t].l if side > 0 else cs[t].h
            if side * (level - reach) > 1.0 * a[t]:
                break  # went straight back through: not a retest
            if side * reach <= side * level + 0.25 * a[t]:
                ret = t
                break
        if ret is None:
            continue
        hi, lo = cs[ret].h, cs[ret].l
        for t in range(ret + 1, min(len(cs), ret + TRIGGER_WINDOW + 1)):
            up, down = cs[t].c > hi, cs[t].c < lo
            if not (up or down):
                continue
            d = 1 if up else -1
            if any(abs(t - x) <= 6 and abs(level - y) <= a[t] for x, y in seen):
                break
            seen.append((t, level))
            entry = next_open(cs, t)
            stop = (lo if up else hi) - d * 0.15 * a[t]
            stop = min(d * stop, d * entry - 1.0 * a[t]) * d
            fake = d != side
            out.append(
                Setup(
                    "breakout_retest", "fake_breakout" if fake else "retest", "Regular", d, ret, t,
                    round(entry, 2), round(stop, 2), pick_targets(levels, t, d, entry, stop, []),
                    [
                        f"Close beyond the {src} at {level:.2f}",
                        f"Retest candle {lo:.2f} to {hi:.2f}",
                        f"A candle then closed beyond the retest {'high' if up else 'low'}"
                        + (", so the first breakout failed" if fake else ""),
                    ],
                    f"A trade through {stop:.2f}, the other side of the retest candle",
                    context={"level": level, "break": brk},
                )
            )
            break
    return out

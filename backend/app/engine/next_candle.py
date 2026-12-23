"""Next-candle learning module: what is forming, both scenarios, and what similar candles did."""
from __future__ import annotations

from collections.abc import Sequence
from heapq import nsmallest

from .analysis import Result
from .candle import TF_SECONDS, Candle
from .patterns import LABELS
from .stats import wilson

NEIGHBOURS = 40


def _shape(k: Candle, a: float) -> list[float]:
    r = k.range or 1e-9
    return [(k.c - k.o) / r, k.upper / r, k.lower / r, min(k.range / a, 3) / 2]


def _features(cs: Sequence[Candle], a: Sequence[float], t: int) -> list[float]:
    f = [x for x in _shape(cs[t], a[t])] + [0.6 * x for x in _shape(cs[t - 1], a[t - 1])]
    drift = (cs[t - 1].c - cs[t - 8].c) / a[t]
    f.append(max(-3.0, min(3.0, drift)) / 3)
    return f


def similar(r: Result) -> dict:
    """Nearest past candles by shape and recent drift, and what the following candle did."""
    cs, a = r.candles, r.atr
    t = len(cs) - 1
    if t < 200:
        return {"n": 0, "examples": []}
    want = _features(cs, a, t)
    hist = range(20, t - 1)  # the next candle must already be closed
    near = nsmallest(NEIGHBOURS, hist, key=lambda i: sum((x - y) ** 2 for x, y in zip(want, _features(cs, a, i))))
    up = sum(cs[i + 1].c > cs[i + 1].o for i in near)
    base = sum(cs[i + 1].c > cs[i + 1].o for i in hist) / len(hist)
    lo, hi = wilson(up, len(near))
    ranges = sorted(cs[i + 1].range / a[i] for i in near)
    return {
        "n": len(near), "up": up, "rate_up": up / len(near), "low": lo, "high": hi, "base_up": base,
        "clear": lo > base or hi < base,
        "median_range": round(ranges[len(ranges) // 2] * a[t], 2),
        "examples": [{"ts": cs[i].ts, "next_direction": cs[i + 1].direction, "next_move": round(cs[i + 1].c - cs[i + 1].o, 2)}
                     for i in near[:8]],
    }


def lesson(r: Result, forming: Candle | None, now: int) -> dict:
    cs, t = r.candles, len(r.candles) - 1
    last, a, tf = cs[-1], r.atr[-1], TF_SECONDS[r.tf]
    names = [LABELS[p.name] for p in r.patterns if p.known == t]
    k = forming or last
    rng = k.range or 1e-9
    share = {"body": round(k.body / rng, 3), "upper": round(k.upper / rng, 3), "lower": round(k.lower / rng, 3)}
    who = "Buyers" if k.direction > 0 else "Sellers" if k.direction < 0 else "Neither side"
    read = f"{who} {'are' if forming else 'were'} in control of the body, which is {share['body']:.0%} of the range."
    if share["upper"] >= 0.4:
        read += " The long upper wick shows higher prices were rejected."
    if share["lower"] >= 0.4:
        read += " The long lower wick shows lower prices were rejected."
    if k.range < 0.6 * a:
        read += " The candle is small for current volatility, so read little into it."

    above = min((x.price for x in r.levels if x.side > 0 and x.status == "intact" and x.price > last.h), default=None)
    below = max((x.price for x in r.levels if x.side < 0 and x.status == "intact" and x.price < last.l), default=None)

    def scenario(d: int) -> dict:
        trig, bad, tgt = (last.h, last.l, above) if d > 0 else (last.l, last.h, below)
        w = ("above", "below") if d > 0 else ("below", "above")
        helps, hurts = [], []
        (helps if r.structure.trend == d else hurts).append(f"{r.tf} structure is {'bullish' if r.structure.trend > 0 else 'bearish' if r.structure.trend < 0 else 'neutral'}")
        for p in r.patterns:
            if p.known == t and p.direction:
                (helps if p.direction == d else hurts).append(f"{LABELS[p.name]} on the last candle")
        return {
            "trigger": f"A close {w[0]} {trig:.2f}", "trigger_price": round(trig, 2),
            "path": f"The next untouched liquidity is {tgt:.2f}." if tgt else "No untouched liquidity in that direction in this window.",
            "supports": helps, "against": hurts,
            "invalidated_by": f"A close {w[1]} {bad:.2f}",
        }

    return {
        "timeframe": r.tf,
        "forming": forming is not None,
        "candle": {"ts": k.ts, "o": k.o, "h": k.h, "l": k.l, "c": k.c},
        "seconds_left": max(0, forming.ts + tf - now) if forming else None,
        "share": share, "reading": read, "last_patterns": names,
        "bullish": scenario(1), "bearish": scenario(-1),
        "similar": similar(r),
        "limits": [
            "Nobody can know the next candle. These are conditions to watch, not a forecast.",
            "A forming candle can change completely before it closes. Patterns here use closed candles only.",
            "News such as CPI, NFP and FOMC can overwhelm any pattern.",
            "Similar past candles come from this feed only. Other brokers print different highs and lows.",
        ],
    }

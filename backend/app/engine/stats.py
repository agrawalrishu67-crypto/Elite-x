"""Measured results, always shown beside a baseline and with an uncertainty range."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from math import sqrt

from .analysis import Result
from .candle import Candle
from .patterns import LABELS

HORIZON = 12
MIN_SAMPLE = 30


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    m = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    q = 1 + z * z / n
    return max(0.0, (p + z * z / (2 * n) - m) / q), min(1.0, (p + z * z / (2 * n) + m) / q)


def race(cs: Sequence[Candle], a: Sequence[float], t: int, d: int, horizon: int = HORIZON) -> int | None:
    """+1 if price moves one ATR in direction d before one ATR against, -1 if not, 0 if neither.

    A candle that spans both counts against. None when the future is not complete yet.
    """
    if t + horizon >= len(cs):
        return None
    e = cs[t + 1].o
    for k in cs[t + 1 : t + 1 + horizon]:
        if d * (e - (k.l if d > 0 else k.h)) >= a[t]:
            return -1
        if d * ((k.h if d > 0 else k.l) - e) >= a[t]:
            return 1
    return 0


def pattern_stats(r: Result) -> dict:
    cs, a = r.candles, r.atr
    base = {}
    for d in (1, -1):
        res = [x for t in range(20, len(cs)) if (x := race(cs, a, t, d))]
        base[d] = sum(x > 0 for x in res) / len(res) if res else None
    by: dict[str, list[int]] = defaultdict(list)
    for p in r.patterns:
        if p.direction and (x := race(cs, a, p.known, p.direction)) is not None:
            by[p.name].append(x)
    rows = []
    for name, label in LABELS.items():
        if name == "doji":
            continue
        d = 1 if name.startswith(("bullish", "hammer", "morning")) else -1
        xs = by.get(name, [])
        dec = [x for x in xs if x]
        k, n = sum(x > 0 for x in dec), len(dec)
        lo, hi = wilson(k, n)
        b = base[d]
        verdict = "Too few examples"
        if n >= MIN_SAMPLE and b is not None:
            verdict = "Better than baseline" if lo > b else "Worse than baseline" if hi < b else "No clear difference"
        rows.append({"name": name, "label": label, "direction": d, "signals": len(xs), "decided": n, "wins": k,
                     "rate": k / n if n else None, "low": lo, "high": hi, "baseline": b, "verdict": verdict})
    return {"horizon": HORIZON, "rows": rows,
            "method": f"Reached one ATR in the pattern's direction before one ATR against it, within {HORIZON} candles, entering at the next open."}


def setup_stats(r: Result) -> list[dict]:
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for s in r.setups:
        if s.r is None or not s.targets:
            continue
        groups[(s.strategy, s.entry_type)].append(s.r)
        if s.strategy == "power_of_3":
            groups[(s.strategy, "All " + s.grade)].append(s.r)
    return [{"strategy": k[0], "entry_type": k[1], **summarise(v)} for k, v in sorted(groups.items())]


def summarise(rs: Sequence[float]) -> dict:
    """Expectancy in R with a 95% interval, plus the usual companions."""
    n = len(rs)
    if n == 0:
        return {"n": 0, "wins": 0, "win_rate": None, "win_low": 0, "win_high": 1, "expectancy": None,
                "exp_low": None, "exp_high": None, "profit_factor": None, "max_drawdown": 0, "verdict": "Too few examples"}
    mean = sum(rs) / n
    sd = sqrt(sum((x - mean) ** 2 for x in rs) / (n - 1)) if n > 1 else 0.0
    half = 1.96 * sd / sqrt(n) if n > 1 else None
    gain, loss = sum(x for x in rs if x > 0), -sum(x for x in rs if x < 0)
    eq = peak = dd = 0.0
    for x in rs:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    wins = sum(x > 0 for x in rs)
    lo, hi = wilson(wins, n)
    if n < MIN_SAMPLE or half is None:
        verdict = "Too few examples"
    else:
        verdict = "Positive after costs" if mean - half > 0 else "Negative after costs" if mean + half < 0 else "Not distinguishable from zero"
    return {"n": n, "wins": wins, "win_rate": wins / n, "win_low": lo, "win_high": hi, "expectancy": mean,
            "exp_low": mean - half if half is not None else None, "exp_high": mean + half if half is not None else None,
            "profit_factor": gain / loss if loss else None, "max_drawdown": dd, "verdict": verdict}


def hour_claim(cs: Sequence[Candle], tf_seconds: int) -> dict | None:
    """Tests the lecture claim that an hourly candle's first half usually runs the wrong way.

    If price were a plain random walk, the first 30 minutes would still end opposite to the
    full hour 25% of the time. That is the bar the claim has to clear.
    """
    if tf_seconds > 1800:
        return None
    per = 3600 // tf_seconds
    hours: dict[int, list[Candle]] = defaultdict(list)
    for k in cs:
        hours[k.ts // 3600].append(k)
    n = opposite = 0
    for ks in hours.values():
        if len(ks) != per:
            continue
        first = ks[per // 2 - 1].c - ks[0].o
        whole = ks[-1].c - ks[0].o
        if first and whole:
            n += 1
            opposite += first * whole < 0
    lo, hi = wilson(opposite, n)
    return {"hours": n, "opposite": opposite, "rate": opposite / n if n else None, "low": lo, "high": hi,
            "claimed": 0.70, "random_walk": 0.25}

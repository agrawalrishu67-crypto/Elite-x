"""Combined multi-timeframe context. Disagreement is reported, not averaged away."""
from __future__ import annotations

from .analysis import BIAS, Result, phase, report

ROLE = {"1d": "Main trend", "4h": "Structure and CHoCH", "1h": "Setup", "15m": "Entry", "5m": "Power of 3 entry", "1m": "Fine detail"}


def combine(results: dict[str, Result]) -> dict:
    rows = []
    for tf, r in results.items():
        rep = report(r)
        rows.append({"timeframe": tf, "role": ROLE.get(tf, ""), "bias": rep["market_bias"], "trend": r.structure.trend,
                     "structure": rep["market_structure"], "phase": phase(r)["phase"], "status": rep["status"],
                     "zone": (rep["premium_discount"] or {}).get("name"), "price": rep["price"], "atr": rep["atr"],
                     "closed_at": rep["data_timestamp"]})
    high = [x for x in rows if x["timeframe"] in ("1d", "4h")]
    low = [x for x in rows if x["timeframe"] in ("1h", "15m", "5m")]
    vals = {x["trend"] for x in high if x["trend"]}
    bias = vals.pop() if len(vals) == 1 else 0
    conflicts = []
    if len({x["trend"] for x in high if x["trend"]}) > 1:
        conflicts.append("The daily and 4-hour structures disagree, so there is no higher-timeframe bias.")
    for x in low:
        if bias and x["trend"] and x["trend"] != bias:
            conflicts.append(f"{x['timeframe']} is {BIAS[x['trend']].lower()} against a {BIAS[bias].lower()} higher timeframe. "
                             "It may be a pullback or the start of a reversal; the lectures wait for a higher-timeframe CHoCH.")
    if not rows:
        text = "No timeframe has enough candles yet."
    elif bias:
        agree = sum(x["trend"] == bias for x in low)
        text = f"Higher timeframes are {BIAS[bias].lower()}. {agree} of {len(low)} lower timeframes agree."
    else:
        text = "Higher timeframes give no single direction. Treat lower-timeframe setups with extra caution."
    return {"bias": BIAS[bias], "summary": text, "conflicts": conflicts, "rows": rows}

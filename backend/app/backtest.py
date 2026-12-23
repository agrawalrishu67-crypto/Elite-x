"""Test a filtered set of the app's own setups over a date range.

Nothing new is detected here. It takes the setups the engine already found, keeps the ones
that match the filters, and adds up what they would have done, with costs. The same
look-ahead rules apply: entry at the next open, stop before target when a candle spans both.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .engine.analysis import Result
from .engine.candle import TF_SECONDS
from .engine.setups import Setup
from .engine.stats import MIN_SAMPLE, summarise
from .trades import session


class Filters(BaseModel):
    """Every choice here is one more comparison, which is why the result reports how many you made."""

    tf: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "5m"
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    strategies: list[Literal["power_of_3", "breakout_retest"]] = ["power_of_3", "breakout_retest"]
    entry_types: list[str] = Field(default=[], max_length=8)
    grades: list[Literal["A+", "Regular"]] = ["A+", "Regular"]
    directions: list[Literal["long", "short"]] = ["long", "short"]
    sessions: list[str] = Field(default=[], max_length=4)
    with_trend: bool = False
    min_rr: float = Field(default=0, ge=0, le=20)
    risk_pct: float = Field(default=1, gt=0, le=100)
    balance: float = Field(default=10_000, gt=0, lt=1e9)

    @model_validator(mode="after")
    def order(self):
        if self.start and self.end and self.end <= self.start:
            raise ValueError("The end of the range must come after its start.")
        if not self.strategies or not self.grades or not self.directions:
            raise ValueError("Leaving a whole group of setups out leaves nothing to test.")
        return self


def choices(f: Filters) -> int:
    """How many filter settings differ from testing everything. Each one is a chance to fool yourself."""
    base = Filters(tf=f.tf, start=f.start, end=f.end)
    return sum(getattr(f, k) != getattr(base, k) for k in ("strategies", "entry_types", "grades", "directions", "sessions", "with_trend", "min_rr"))


def keep(r: Result, f: Filters) -> list[Setup]:
    cs, step = r.candles, TF_SECONDS[f.tf]
    out = []
    for s in r.setups:
        if s.r is None or not s.targets or s.outcome in ("open", "waiting"):
            continue
        entry_ts = cs[min(s.known + 1, len(cs) - 1)].ts
        if (f.start and entry_ts < f.start) or (f.end and entry_ts + step > f.end):
            continue
        if s.strategy not in f.strategies or s.grade not in f.grades:
            continue
        if ("long" if s.direction > 0 else "short") not in f.directions:
            continue
        if f.entry_types and s.entry_type not in f.entry_types:
            continue
        if f.sessions and session(entry_ts) not in f.sessions:
            continue
        if f.min_rr and s.targets[0].rr < f.min_rr:
            continue
        if f.with_trend and r.structure.trend_at[s.known] != s.direction:
            continue
        out.append(s)
    return out


def _curve(rows: Sequence[dict], balance: float, risk_pct: float) -> tuple[list[dict], dict]:
    """Money curve at a fixed share of the running balance, which is how the risk page sizes trades."""
    eq, peak, dd, curve = balance, balance, 0.0, []
    for x in rows:
        eq += eq * risk_pct / 100 * x["r"]
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak)
        curve.append({"ts": x["exit_ts"], "value": round(eq, 2)})
    return curve, {"end": round(eq, 2), "return_pct": round((eq / balance - 1) * 100, 2), "max_drawdown_pct": round(dd * 100, 2)}


def run(r: Result, f: Filters) -> dict:
    cs, step = r.candles, TF_SECONDS[f.tf]
    rows = []
    for s in keep(r, f):
        entry_ts = cs[s.known + 1].ts if s.known + 1 < len(cs) else cs[-1].ts
        rows.append({
            "entry_ts": entry_ts, "exit_ts": cs[s.exit_i].ts + step if s.exit_i is not None else entry_ts,
            "direction": s.direction, "strategy": s.strategy, "entry_type": s.entry_type, "grade": s.grade,
            "entry": s.entry, "stop": s.stop, "target": s.targets[0].price, "rr": s.targets[0].rr,
            "outcome": s.outcome, "r": s.r, "session": session(entry_ts),
            "bars_held": (s.exit_i - s.known - 1) if s.exit_i is not None else None,
        })
    rows.sort(key=lambda x: x["exit_ts"])
    rs = [x["r"] for x in rows]
    curve, money = _curve(rows, f.balance, f.risk_pct)

    half = len(rows) // 2
    split = None
    if len(rows) >= 2 * MIN_SAMPLE:
        a, b = summarise([x["r"] for x in rows[:half]]), summarise([x["r"] for x in rows[half:]])
        held = a["expectancy"] * b["expectancy"] > 0
        split = {"first": a, "second": b, "held": held,
                 "text": ("The first and second half of the period point the same way, which is the least a result should do."
                          if held else "The two halves of the period point in opposite directions, so this result is probably noise.")}

    months: dict[str, list[float]] = defaultdict(list)
    by_type: dict[str, list[float]] = defaultdict(list)
    for x in rows:
        months[datetime.fromtimestamp(x["exit_ts"], UTC).strftime("%Y-%m")].append(x["r"])
        by_type[f"{x['strategy']} {x['entry_type']}".replace("_", " ")].append(x["r"])

    n = choices(f)
    notes = [
        "Entry at the next open, stop before target when one candle reaches both, and the spread and slippage you set on the Risk page.",
        "These are the app's own setups on stored candles. A broker's prices, requotes and slippage differ.",
    ]
    if n:
        notes.append(f"You narrowed {n} filters. The more combinations you try, the more likely a good-looking one is luck.")
    if 0 < len(rows) < MIN_SAMPLE:
        notes.append(f"{len(rows)} trades is too few to judge anything. {MIN_SAMPLE} is the least worth reading.")
    return {
        "trades": len(rows), "from": rows[0]["entry_ts"] if rows else None, "to": rows[-1]["exit_ts"] if rows else None,
        "candles": len(cs), "summary": summarise(rs), "money": {"start": f.balance, "risk_pct": f.risk_pct, **money},
        "curve": curve, "split": split, "filters_used": n,
        "months": [{"month": m, **summarise(v)} for m, v in sorted(months.items())],
        "by_type": [{"name": k, **summarise(v)} for k, v in sorted(by_type.items())],
        "rows": rows[-500:], "notes": notes,
    }

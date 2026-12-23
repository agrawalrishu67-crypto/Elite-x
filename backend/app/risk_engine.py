"""Account-level risk: what today and this week have already cost, and whether one more trade fits.

It reads the trades you imported, so it knows about closed trades only. Anything still open on
your broker is unknown to it, and the answers say so.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from .engine.liquidity import trading_day
from .risk import RiskIn, size


class Limits(BaseModel):
    """What the account owner decided in advance, when nothing was at stake."""

    balance: float = Field(default=0, ge=0, lt=1e9, description="0 means not set")
    risk_pct: float = Field(default=1, gt=0, le=100, description="Risk on one trade")
    daily_loss_pct: float = Field(default=3, gt=0, le=100)
    weekly_loss_pct: float = Field(default=6, gt=0, le=100)
    max_trades_day: int = Field(default=5, ge=1, le=100)
    cost: float = Field(default=0.30, ge=0, lt=100)
    contract_oz: float = Field(default=100, gt=0, le=10_000)
    lot_step: float = Field(default=0.01, gt=0, le=1)


@dataclass(slots=True)
class Spent:
    day_loss: float
    week_loss: float
    day_trades: int
    last_close: int | None


def week_of(ts: int) -> int:
    """Trading weeks start with the Sunday evening open, so a Sunday trade belongs to the week ahead."""
    return (trading_day(ts) - 1) // 7  # trading_day is an ordinal, and a Monday ordinal leaves 1


def spent(trades: Sequence, now: int) -> Spent:
    day, week = trading_day(now), week_of(now)
    today = [t for t in trades if trading_day(t.close_ts) == day]
    this_week = [t for t in trades if week_of(t.close_ts) == week]
    return Spent(
        day_loss=round(-sum(min(0.0, t.net) for t in today) - sum(max(0.0, t.net) for t in today), 2),
        week_loss=round(-sum(t.net for t in this_week), 2),
        day_trades=len(today),
        last_close=max((t.close_ts for t in trades), default=None),
    )


def _bar(used: float, cap: float) -> dict:
    return {"used": round(max(0.0, used), 2), "cap": round(cap, 2), "share": min(1.0, max(0.0, used) / cap) if cap > 0 else 0.0}


def status(limits: Limits, trades: Sequence, now: int | None = None) -> dict:
    now = now or int(datetime.now(UTC).timestamp())
    s = spent(trades, now)
    bal = limits.balance
    day_cap, week_cap = bal * limits.daily_loss_pct / 100, bal * limits.weekly_loss_pct / 100
    stops = []
    if bal <= 0:
        stops.append("Set your account balance below before the limits can mean anything.")
    else:
        if s.day_loss >= day_cap:
            stops.append(f"Today is already down {s.day_loss:.2f}, which reaches your {limits.daily_loss_pct:g}% daily limit of {day_cap:.2f}. Stop for the day.")
        if s.week_loss >= week_cap:
            stops.append(f"This week is down {s.week_loss:.2f}, which reaches your {limits.weekly_loss_pct:g}% weekly limit of {week_cap:.2f}. Stop until Sunday.")
    if s.day_trades >= limits.max_trades_day:
        stops.append(f"You have taken {s.day_trades} trades today, your limit. Taking more usually means chasing.")
    return {
        "balance": bal, "trading_day_note": "Days and weeks here follow the market, which rolls at 17:00 New York.",
        "day": {"loss": s.day_loss, **_bar(s.day_loss, day_cap), "trades": s.day_trades, "max_trades": limits.max_trades_day},
        "week": {"loss": s.week_loss, **_bar(s.week_loss, week_cap)},
        "risk_per_trade": round(bal * limits.risk_pct / 100, 2),
        "stops": stops,
        "last_import": s.last_close,
        "caveat": "Counted from the trades you imported, so it misses anything you have not imported and any position still open.",
    }


class PlanIn(BaseModel):
    entry: float = Field(gt=0, lt=100_000)
    stop: float = Field(gt=0, lt=100_000)
    targets: list[float] = Field(default=[], max_length=3)
    risk_pct: float | None = Field(default=None, gt=0, le=100)


def check(limits: Limits, plan: PlanIn, trades: Sequence, last_price: float | None, atr: float | None, now: int | None = None) -> dict:
    """Size for this trade, and whether the plan fits inside the limits already set."""
    st = status(limits, trades, now)
    risk_pct = plan.risk_pct or limits.risk_pct
    verdict, reasons = "Within your limits", list(st["stops"])
    if reasons:
        verdict = "Over your limits"
    sizing = None
    if limits.balance > 0:
        sizing = size(RiskIn(balance=limits.balance, risk_pct=risk_pct, entry=plan.entry, stop=plan.stop, targets=plan.targets,
                             cost=limits.cost, contract_oz=limits.contract_oz, lot_step=limits.lot_step), last_price, atr)
        left = st["day"]["cap"] - st["day"]["used"]
        if verdict != "Over your limits" and sizing["loss"] > left > 0:
            verdict = "Reduce the size"
            reasons.append(f"Losing this trade costs {sizing['loss']:.2f}, but only {left:.2f} is left of today's limit. "
                           f"Risk {max(0.0, left / limits.balance * 100):.2f}% or less, or wait for tomorrow.")
        if risk_pct > 2:
            reasons.append(f"Risking {risk_pct:g}% a trade means a run of losses takes a large part of the account.")
    return {**st, "verdict": verdict, "reasons": reasons, "risk_pct": risk_pct, "sizing": sizing,
            "notice": "Guidance only. Place and close every trade yourself."}

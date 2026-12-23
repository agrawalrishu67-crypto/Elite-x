"""Position size and hypothetical profit and loss. One standard lot of XAUUSD is 100 ounces."""
from __future__ import annotations

from math import floor
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

Price = Annotated[float, Field(gt=0, lt=100_000)]


class RiskIn(BaseModel):
    balance: float = Field(gt=0, lt=1e9)
    risk_pct: float = Field(gt=0, le=100)
    entry: Price
    stop: Price
    targets: list[Price] = Field(default=[], max_length=3)
    cost: float = Field(default=0.30, ge=0, lt=100, description="Spread plus slippage in USD per ounce")
    contract_oz: float = Field(default=100, gt=0, le=10_000)
    lot_step: float = Field(default=0.01, gt=0, le=1)

    @model_validator(mode="after")
    def sides(self):
        if self.entry == self.stop:
            raise ValueError("Entry and stop loss must differ.")
        d = 1 if self.entry > self.stop else -1
        if any(d * (t - self.entry) <= 0 for t in self.targets):
            raise ValueError("Every take profit must be on the opposite side of the entry from the stop loss.")
        return self


def size(x: RiskIn, last_price: float | None, atr: float | None) -> dict:
    d = 1 if x.entry > x.stop else -1
    dist = abs(x.entry - x.stop)
    budget = x.balance * x.risk_pct / 100
    per_lot = (dist + x.cost) * x.contract_oz
    lots = floor(budget / per_lot / x.lot_step + 1e-9) * x.lot_step
    warn = []
    if lots <= 0:
        warn.append("The risk budget is too small for the minimum lot size at this stop distance.")
    if x.risk_pct > 2:
        warn.append("Risking more than 2% a trade makes deep drawdowns likely even with a profitable method.")
    if atr and dist < atr:
        warn.append(f"The stop is {dist:.2f} away, inside one average 5-minute candle ({atr:.2f}). Normal noise can reach it.")
    if last_price and abs(x.entry - last_price) / last_price > 0.05:
        warn.append(f"The entry is more than 5% from the last stored price, {last_price:.2f}. Check it.")
    return {
        "direction": "Long" if d > 0 else "Short", "lots": round(lots, 4), "budget": round(budget, 2),
        "stop_distance": round(dist, 2), "stop_pips": round(dist / 0.10), "loss": round(lots * per_lot, 2),
        "targets": [{"price": t, "rr": round((abs(t - x.entry) - x.cost) / (dist + x.cost), 2),
                     "profit": round(lots * (abs(t - x.entry) - x.cost) * x.contract_oz, 2)} for t in x.targets],
        "warnings": warn,
    }

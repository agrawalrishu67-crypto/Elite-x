"""Daily and weekly limits, and whether one more trade fits inside them."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.risk_engine import Limits, PlanIn, check, spent, status, week_of

NY = ZoneInfo("America/New_York")


@dataclass
class T:
    close_ts: int
    net: float


def at(day: str, hour: int, minute: int = 0) -> int:
    """A New York wall-clock time, which is what the market day follows."""
    return int(datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=NY).timestamp())


LIMITS = Limits(balance=10_000, risk_pct=1, daily_loss_pct=3, weekly_loss_pct=6, max_trades_day=3)


def test_the_day_rolls_at_five_in_new_york():
    now = at("2026-06-03", 20)  # Wednesday evening, already Thursday's session
    s = spent([T(at("2026-06-03", 16, 55), -100), T(at("2026-06-03", 17, 5), -40)], now)
    assert s.day_loss == 40 and s.day_trades == 1  # the 16:55 loss belongs to the session before
    assert s.week_loss == 140


def test_a_week_starts_with_the_sunday_open():
    assert week_of(at("2026-06-07", 19)) == week_of(at("2026-06-08", 10))  # Sunday evening and Monday
    assert week_of(at("2026-06-05", 10)) != week_of(at("2026-06-07", 19))  # Friday and the Sunday after


def test_wins_reduce_the_days_loss_but_it_never_goes_below_zero():
    now = at("2026-06-03", 12)
    assert spent([T(at("2026-06-03", 9), -100), T(at("2026-06-03", 10), 60)], now).day_loss == 40
    assert status(LIMITS, [T(at("2026-06-03", 9), 500)], now)["day"]["used"] == 0


@pytest.mark.parametrize(("trades", "words"), [
    ([T(at("2026-06-03", 9), -310)], "daily limit"),
    ([T(at("2026-06-01", 9), -400), T(at("2026-06-02", 9), -250)], "weekly limit"),
    ([T(at("2026-06-03", h), -10) for h in (8, 9, 10)], "your limit"),
])
def test_limits_say_stop(trades, words):
    st = status(LIMITS, trades, at("2026-06-03", 12))
    assert st["stops"] and words in st["stops"][0]


def test_no_balance_means_no_pretend_limits():
    st = status(Limits(), [], at("2026-06-03", 12))
    assert st["day"]["share"] == 0 and "Set your account balance" in st["stops"][0]


def test_a_trade_that_fits_is_sized():
    out = check(LIMITS, PlanIn(entry=3650, stop=3645, targets=[3660]), [], 3650, 2.0, at("2026-06-03", 12))
    assert out["verdict"] == "Within your limits" and out["sizing"]["lots"] == 0.18
    assert out["sizing"]["loss"] <= out["risk_per_trade"]


def test_a_trade_too_big_for_whats_left_is_cut_down():
    out = check(LIMITS, PlanIn(entry=3650, stop=3645), [T(at("2026-06-03", 9), -250)], 3650, 2.0, at("2026-06-03", 12))
    assert out["verdict"] == "Reduce the size" and "only 50.00 is left" in out["reasons"][0]


def test_past_the_limit_no_size_is_allowed():
    out = check(LIMITS, PlanIn(entry=3650, stop=3645), [T(at("2026-06-03", 9), -400)], 3650, 2.0, at("2026-06-03", 12))
    assert out["verdict"] == "Over your limits" and "Stop for the day" in out["reasons"][0]


def test_routes_store_and_use_the_limits(filled):
    assert filled.get("/api/limits").json()["daily_loss_pct"] == 3
    assert filled.put("/api/limits", json={"balance": 5000, "risk_pct": 3, "daily_loss_pct": 2}).json()["balance"] == 5000
    assert filled.put("/api/limits", json={"balance": -1}).status_code == 422
    st = filled.get("/api/risk/status").json()
    assert st["risk_per_trade"] == 150 and st["day"]["cap"] == 100
    out = filled.post("/api/risk/check", json={"entry": 3650, "stop": 3645}).json()
    assert out["sizing"]["lots"] > 0 and any("Risking 3% a trade" in r for r in out["reasons"])

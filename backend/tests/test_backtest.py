"""Filters, the money curve and the honesty notes on the backtest."""
import pytest
from pydantic import ValidationError

from app.backtest import Filters, choices, keep, run
from app.engine.analysis import run as engine
from app.engine.candle import TF_SECONDS

from .synthetic import walk


@pytest.fixture(scope="module")
def r():
    return engine(walk(6000, 5), "5m")


def test_everything_passes_when_nothing_is_filtered(r):
    out = run(r, Filters())
    assert out["trades"] == len([s for s in r.setups if s.r is not None and s.targets and s.outcome not in ("open", "waiting")])
    assert out["filters_used"] == 0 and out["summary"]["n"] == out["trades"]


@pytest.mark.parametrize(("change", "check"), [
    ({"grades": ["A+"]}, lambda x: x["grade"] == "A+"),
    ({"directions": ["long"]}, lambda x: x["direction"] > 0),
    ({"strategies": ["power_of_3"]}, lambda x: x["strategy"] == "power_of_3"),
    ({"entry_types": ["fvg"]}, lambda x: x["entry_type"] == "fvg"),
    ({"sessions": ["London"]}, lambda x: x["session"] == "London"),
    ({"min_rr": 2}, lambda x: x["rr"] >= 2),
])
def test_each_filter_keeps_only_what_it_says(r, change, check):
    out = run(r, Filters(**change))
    assert out["trades"] and all(check(x) for x in out["rows"]) and out["filters_used"] == 1


def test_with_trend_uses_the_structure_at_that_candle(r):
    kept = keep(r, Filters(with_trend=True))
    assert kept and all(r.structure.trend_at[s.known] == s.direction for s in kept)


def test_a_date_range_cuts_both_ends(r):
    cs = r.candles
    a, b = cs[2000].ts, cs[4000].ts
    out = run(r, Filters(start=a, end=b))
    assert out["trades"] and all(a <= x["entry_ts"] and x["entry_ts"] + TF_SECONDS["5m"] <= b for x in out["rows"])
    assert run(r, Filters(start=cs[-1].ts + 86400))["trades"] == 0


def test_the_range_must_run_forwards():
    with pytest.raises(ValidationError, match="must come after"):
        Filters(start=200, end=100)
    with pytest.raises(ValidationError, match="nothing to test"):
        Filters(grades=[])


def test_money_compounds_on_the_running_balance(r):
    out = run(r, Filters(balance=10_000, risk_pct=1))
    eq = 10_000
    for x in sorted(out["rows"], key=lambda x: x["exit_ts"]):
        eq += eq * 0.01 * x["r"]
    assert abs(out["money"]["end"] - round(eq, 2)) < 1  # the curve keeps every trade, rows show the last 500
    assert out["money"]["max_drawdown_pct"] >= 0 and len(out["curve"]) == out["trades"]


def test_the_two_halves_are_compared_only_with_enough_trades(r):
    assert run(r, Filters())["split"]["first"]["n"] + run(r, Filters())["split"]["second"]["n"] == run(r, Filters())["trades"]
    assert run(r, Filters(grades=["A+"], with_trend=True, min_rr=2))["split"] is None


def test_narrowing_is_counted_and_said_out_loud(r):
    out = run(r, Filters(grades=["A+"], sessions=["London"], min_rr=2, with_trend=True))
    assert choices(Filters(grades=["A+"], sessions=["London"], min_rr=2, with_trend=True)) == 4
    assert any("narrowed 4 filters" in n for n in out["notes"])
    assert any("too few to judge" in n for n in out["notes"])


def test_route(filled):
    out = filled.post("/api/backtest", json={"tf": "5m"}).json()
    assert out["candles"] == 900 and out["money"]["start"] == 10_000
    assert filled.post("/api/backtest", json={"tf": "1h"}).status_code == 409
    assert filled.post("/api/backtest", json={"tf": "5m", "risk_pct": 0}).status_code == 422

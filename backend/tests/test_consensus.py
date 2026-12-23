"""The decision rules that turn two model answers into one, plus the route that stores them."""
from types import SimpleNamespace

import pytest

from app.ai import consensus, explain
from app.engine.analysis import report, run

from .synthetic import walk

STANCES = {"structure": "supports buying", "liquidity": "supports buying", "gaps": "neutral or unclear",
           "power_of_3": "neutral or unclear", "risk_reward": "supports buying"}


def judge(action="BUY", headline="A clean setup.", missing=(), **stances):
    return consensus.Judgement(action=action, headline=headline, reasons=["Structure is bullish."], against=[],
                               missing_evidence=list(missing), **{**STANCES, **stances})


def fake(answer):
    """Stands in for one provider's SDK client. Raising answers test a provider that fails."""
    def call(**kw):
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(stop_reason="end_turn", parsed_output=answer, status="completed", output_parsed=answer)
    end = SimpleNamespace(parse=call)
    return SimpleNamespace(beta=SimpleNamespace(messages=end), responses=end)


@pytest.fixture
def rep():
    """A real report, with the fields the decision reads set to a clean long setup."""
    r = report(run(walk(900), "5m"))
    return {**r, "status": "SETUP", "direction": "Long", "grade": "A+", "conflicts": [], "stop_loss": 3650.0}


def both(rep, a, b):
    return consensus.run(rep, {"claude": fake(a), "chatgpt": fake(b)})


def test_agreement_with_the_rules_gives_a_direction(rep):
    out = both(rep, judge(), judge())
    assert out["action"] == "BUY" and out["rules_action"] == "BUY"
    assert "both say BUY" in out["explanation"] and len(out["agreements"]) == 5 and out["disagreements"] == []


def test_disagreement_gives_wait(rep):
    out = both(rep, judge(), judge("SELL", structure="supports selling"))
    assert out["action"] == "WAIT"
    assert "Claude says BUY and ChatGPT says SELL" in out["explanation"]
    assert out["disagreements"] == [{"factor": "market structure", "Claude": "supports buying", "ChatGPT": "supports selling"}]


def test_models_cannot_overrule_the_chart(rep):
    for change, words in (({"status": "NO_SETUP"}, "no setup has completed"), ({"conflicts": ["Against the trend."]}, "conflict")):
        out = both({**rep, **change}, judge(), judge())
        assert out["action"] == "WAIT" and words in out["explanation"]


def test_one_model_is_never_enough(rep):
    out = consensus.run(rep, {"claude": fake(judge())})
    assert out["action"] == "WAIT" and "ChatGPT did not" in out["explanation"]
    assert list(out["models"]) == ["claude"]


def test_a_broken_provider_is_reported(rep):
    out = both(rep, judge(), ValueError("socket closed"))
    assert out["action"] == "WAIT" and out["problems"] and "ChatGPT" in out["problems"][0]


def test_invented_numbers_are_thrown_away(rep):
    out = both(rep, judge(), judge(headline="Gold is heading to 9999.99."))
    assert out["action"] == "WAIT" and "not in the report" in out["problems"][0]


def test_missing_evidence_is_collected(rep):
    out = both(rep, judge(missing=["No news calendar"]), judge(missing=["No news calendar", "No volume"]))
    assert out["missing_evidence"] == ["No news calendar", "No volume"]


def test_wait_from_both_is_still_wait(rep):
    out = both(rep, judge("WAIT"), judge("WAIT"))
    assert out["action"] == "WAIT" and "both say WAIT" in out["explanation"]


def test_route_stores_and_lists(filled, monkeypatch):
    monkeypatch.setattr(explain, "connected", list)
    v = filled.post("/api/verdicts", json={"tf": "5m"}).json()
    assert v["action"] == "WAIT" and v["consensus"]["models"] == {}
    assert [x["id"] for x in filled.get("/api/verdicts").json()] == [v["id"]]
    assert filled.delete(f"/api/verdicts/{v['id']}").status_code == 200
    assert filled.get("/api/verdicts").json() == []

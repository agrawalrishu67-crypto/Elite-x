"""Two models read the same report and must agree before the app shows a direction.

Neither model sees candles or does arithmetic, and neither can reach the market. Their job is
to judge the facts the engine produced. Anything less than full agreement, with the engine's
own rules behind it, comes out as WAIT.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field

from .explain import NAMES, PROVIDERS, Unusable, _facts, connected, unsupported_numbers

log = logging.getLogger("elitex.ai")

Action = Literal["BUY", "SELL", "WAIT"]
Stance = Literal["supports buying", "supports selling", "neutral or unclear"]
FACTORS = ("market structure", "liquidity", "fair value gaps", "power of 3 phase", "risk and reward")

SYSTEM = """You are one of two independent analysts judging an XAUUSD chart report for a retail trader.

The report was calculated by software from closed candles. Judge only what it says.
- Choose BUY or SELL only when the report itself gives the evidence. Otherwise choose WAIT.
- Choose WAIT when status is NO_SETUP, when conflicts are listed, or when anything you would need is absent.
- Every number you write must appear in the report, copied exactly. Never calculate or estimate one.
- Never state or imply a probability, a win rate, or what the next candle will do.
- In missing_evidence, name what the report does not tell you that would change your answer. An empty list means nothing is missing.
- Judge each factor on its own, even when it does not decide your answer.
- Short, plain sentences. No hype, no hedging words that say nothing."""


class Judgement(BaseModel):
    action: Action
    headline: str = Field(max_length=200)
    reasons: list[str] = Field(max_length=6)
    against: list[str] = Field(default=[], max_length=6)
    missing_evidence: list[str] = Field(default=[], max_length=6)
    structure: Stance
    liquidity: Stance
    gaps: Stance
    power_of_3: Stance
    risk_reward: Stance

    def stances(self) -> dict[str, str]:
        return dict(zip(FACTORS, [self.structure, self.liquidity, self.gaps, self.power_of_3, self.risk_reward], strict=True))

    def words(self) -> list[str]:
        return [self.headline, *self.reasons, *self.against, *self.missing_evidence]


def engine_action(rep: dict) -> Action:
    """What the deterministic rules themselves say. This is the third vote and it cannot be talked round."""
    if rep["status"] != "SETUP" or rep["conflicts"]:
        return "WAIT"
    return "BUY" if rep["direction"] == "Long" else "SELL"


def _ask(provider: str, rep: dict, client: Any | None) -> tuple[Judgement | None, str | None]:
    facts = "Judge this report.\n\n" + json.dumps(_facts(rep), indent=1)
    try:
        j = PROVIDERS[provider](SYSTEM, facts, Judgement, client)
        extra = unsupported_numbers(j.words(), rep)
        if extra:
            raise Unusable(f"{NAMES[provider]} used a number that is not in the report, so its answer was discarded.")
    except Unusable as e:
        log.warning("consensus %s: %s", provider, e)
        return None, str(e)
    return j, None


def run(rep: dict, clients: dict[str, Any] | None = None) -> dict:
    """Both models judge the report. The result is a direction only when everything lines up."""
    clients = clients or {}
    ready = connected()
    answers, problems = {}, []
    for p in ("claude", "chatgpt"):
        if p in ready or p in clients:
            j, err = _ask(p, rep, clients.get(p))
            if j:
                answers[p] = j
            else:
                problems.append(err or "")

    rules = engine_action(rep)
    agreements, disagreements = [], []
    final, why = "WAIT", ""

    if len(answers) < 2:
        missing = [NAMES[p] for p in ("claude", "chatgpt") if p not in answers]
        why = "Both models have to answer before this app shows a direction, and " + " and ".join(missing) + " did not."
        if problems:
            why += " " + " ".join(problems)
        elif missing:
            why += " Connect it on the server to use this page."
    else:
        (a, ja), (b, jb) = answers.items()
        for f in FACTORS:
            x, y = ja.stances()[f], jb.stances()[f]
            if x == y:
                agreements.append({"factor": f, "stance": x})
            else:
                disagreements.append({"factor": f, NAMES[a]: x, NAMES[b]: y})
        if ja.action != jb.action:
            why = f"{NAMES[a]} says {ja.action} and {NAMES[b]} says {jb.action}. When they disagree the answer is WAIT."
        elif ja.action == "WAIT":
            why = f"{NAMES[a]} and {NAMES[b]} both say WAIT."
        elif rules != ja.action:
            why = (f"{NAMES[a]} and {NAMES[b]} both say {ja.action}, but the rules themselves do not: "
                   + ("no setup has completed." if rep["status"] != "SETUP" else "the setup has a conflict listed.")
                   + " WAIT until the chart agrees too.")
        else:
            final = ja.action
            why = f"{NAMES[a]} and {NAMES[b]} both say {final}, and it matches the {rep['grade']} setup the rules found."
        if disagreements and final != "WAIT":
            why += f" They still read {len(disagreements)} of {len(FACTORS)} factors differently."

    missing_evidence = sorted({m for j in answers.values() for m in j.missing_evidence})
    return {
        "action": final,
        "explanation": why,
        "rules_action": rules,
        "models": {p: {"name": NAMES[p], **j.model_dump(), "stances": j.stances()} for p, j in answers.items()},
        "problems": [p for p in problems if p],
        "agreements": agreements,
        "disagreements": disagreements,
        "missing_evidence": missing_evidence,
        "notice": "Analysis only. Nothing here is an order, and no trade is placed for you. "
                  "Agreement between two models is not evidence that a trade will win.",
    }

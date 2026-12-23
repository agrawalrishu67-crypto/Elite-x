"""Plain-English explanation of a finished report.

The model never sees raw candles and never calculates. It rewrites facts the engine produced,
and every number it returns must already be in those facts, otherwise the text is discarded.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError

from ..config import settings

log = logging.getLogger("elitex.ai")

SYSTEM = """You explain XAUUSD chart reports to a retail trader in simple, direct English.

The report was calculated by software. Use only its facts.
- Every number you write must appear in the report, copied exactly. Do not calculate, round or estimate new ones.
- If status is NO_SETUP, say plainly that there is no trade and what would have to happen first.
- Never predict the next candle, promise a result, or describe a setup as likely to win. A rule match is not a probability.
- Mention every item in conflicts.
- Explain a term such as change of character or inverse gap in a few words the first time you use it.
- Short sentences. No hype."""


class Explanation(BaseModel):
    headline: str
    what_happened: str
    setup: str
    risks: list[str]
    watch_next: list[str]


def _facts(rep: dict) -> dict:
    return {k: v for k, v in rep.items() if k not in ("data_timestamp", "confidence")}


NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[float]:
    return {float(m.replace(",", "").rstrip(".")) for m in NUM.findall(text)}


def unsupported_numbers(e: Explanation, rep: dict) -> set[float]:
    text = " ".join([e.headline, e.what_happened, e.setup, *e.risks, *e.watch_next])
    # "Power of 3" and small counts such as "two candles" are wording, not market data
    allowed = _numbers(json.dumps(_facts(rep))) | {1, 2, 3}
    return {n for n in _numbers(text) if n not in allowed}


def rule_based(rep: dict, reason: str) -> dict:
    s = rep["status"] == "SETUP"
    e = Explanation(
        headline=(f"{rep['grade']} {rep['direction'].lower()} setup on the {rep['timeframe']} chart" if s else f"No setup on the {rep['timeframe']} chart"),
        what_happened=f"{rep['market_structure']} {rep['liquidity_analysis']}",
        setup=(rep["reasoning"] + (f" Reference entry zone {rep['entry_zone'][0]:.2f} to {rep['entry_zone'][1]:.2f}, stop {rep['stop_loss']:.2f}, "
                                  f"first target {rep['take_profit'][0]['price']:.2f}." if s else "")),
        risks=[*rep["conflicts"], *rep["invalidation_conditions"]],
        watch_next=rep["confirmation_conditions"] if not s else [f"{t['source'].capitalize()} at {t['price']:.2f}" for t in rep["take_profit"]],
    )
    return {**e.model_dump(), "source": "rules", "notice": reason}


def ask(rep: dict, client: Any | None = None) -> dict:
    s = settings()
    if not s.anthropic_api_key and client is None:
        return rule_based(rep, "Written by fixed rules. Add ANTHROPIC_API_KEY for Claude's explanation.")
    client = client or anthropic.Anthropic(api_key=s.anthropic_api_key, timeout=90)
    try:
        r = client.beta.messages.parse(
            model=s.anthropic_model,
            max_tokens=8000,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM,
            messages=[{"role": "user", "content": "Explain this report.\n\n" + json.dumps(_facts(rep), indent=1)}],
            output_format=Explanation,
        )
        if r.stop_reason != "end_turn" or r.parsed_output is None:
            log.warning("explanation stopped: %s", r.stop_reason)
            return rule_based(rep, "Claude did not return a usable explanation, so this one is written by fixed rules.")
        e = r.parsed_output
    except anthropic.AuthenticationError:
        return rule_based(rep, "The Claude API key was rejected. Check ANTHROPIC_API_KEY. This text is written by fixed rules.")
    except anthropic.RateLimitError:
        return rule_based(rep, "Claude is rate limited right now. This text is written by fixed rules.")
    except (anthropic.APIStatusError, anthropic.APIConnectionError, ValidationError, ValueError) as err:
        log.warning("explanation failed: %s", type(err).__name__)
        return rule_based(rep, "Claude could not be reached. This text is written by fixed rules.")
    extra = unsupported_numbers(e, rep)
    if extra:
        log.warning("explanation used numbers outside the report: %s", extra)
        return rule_based(rep, "Claude's text contained a number that is not in the report, so it was discarded. This text is written by fixed rules.")
    return {**e.model_dump(), "source": "claude", "notice": None}

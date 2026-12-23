"""Candlestick patterns. Each is confirmed at the close of its last candle."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .candle import Candle

LABELS = {
    "doji": "Doji",
    "bullish_engulfing": "Bullish engulfing",
    "bearish_engulfing": "Bearish engulfing",
    "hammer": "Hammer",
    "shooting_star": "Shooting star",
    "morning_star": "Morning star",
    "evening_star": "Evening star",
    "bullish_pin": "Bullish pin bar",
    "bearish_pin": "Bearish pin bar",
    "bullish_marubozu": "Bullish marubozu",
    "bearish_marubozu": "Bearish marubozu",
}


@dataclass(frozen=True, slots=True)
class Pattern:
    name: str
    direction: int
    start: int
    known: int


def detect(cs: Sequence[Candle], a: Sequence[float]) -> list[Pattern]:
    out: list[Pattern] = []
    for i, k in enumerate(cs):
        r = k.range
        if i < 5 or r <= 0:
            continue
        add = lambda n, d, s=i, k=i: out.append(Pattern(n, d, s, k))
        p, q = cs[i - 1], cs[i - 2]
        slope = p.c - cs[i - 5].c
        sizeable = r >= 0.6 * a[i]

        if k.body <= 0.1 * r:
            add("doji", 0)
        if sizeable and k.body > 0.05 * r:
            if k.lower >= 0.6 * r and k.lower >= 2 * k.body and k.upper <= 0.15 * r:
                add("hammer" if slope < 0 else "bullish_pin", 1)
            elif k.upper >= 0.6 * r and k.upper >= 2 * k.body and k.lower <= 0.15 * r:
                add("shooting_star" if slope > 0 else "bearish_pin", -1)
        if p.direction == -k.direction != 0 and k.body > p.body > 0 and k.body >= 0.5 * a[i]:
            if k.direction > 0 and k.c >= p.o and k.o <= p.c + 0.05 * a[i]:
                add("bullish_engulfing", 1, i - 1)
            elif k.direction < 0 and k.c <= p.o and k.o >= p.c - 0.05 * a[i]:
                add("bearish_engulfing", -1, i - 1)
        if q.body >= 0.6 * a[i] and p.body <= 0.4 * q.body and k.body >= 0.5 * q.body:
            mid = (q.o + q.c) / 2
            if q.direction < 0 < k.direction and k.c > mid and max(p.o, p.c) < mid:
                add("morning_star", 1, i - 2)
            elif q.direction > 0 > k.direction and k.c < mid and min(p.o, p.c) > mid:
                add("evening_star", -1, i - 2)
        if k.body >= 0.85 * r and r >= 1.3 * a[i]:
            add("bullish_marubozu" if k.direction > 0 else "bearish_marubozu", k.direction)
    return out

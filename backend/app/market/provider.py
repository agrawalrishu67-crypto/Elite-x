"""Market-data provider interface. Add a class here to support another licensed feed."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..engine.candle import Candle


class ProviderError(Exception):
    """A message that is safe to show to the user."""


@dataclass(slots=True)
class Batch:
    closed: list[Candle]
    forming: Candle | None


class Provider(Protocol):
    name: str

    def fetch(self, tf: str, count: int) -> Batch: ...

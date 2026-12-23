"""Twelve Data REST client for XAU/USD.

The feed does not flag unfinished candles, so a candle counts as closed only once its full
interval has passed. timezone=UTC is always sent: without it, times arrive in an exchange zone.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from ..engine.candle import TF_SECONDS, Candle
from .provider import Batch, ProviderError

INTERVAL = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1day"}
URL = "https://api.twelvedata.com/time_series"


def parse(payload: dict, tf: str, now: float) -> Batch:
    if payload.get("status") == "error" or "values" not in payload:
        code, msg = payload.get("code"), str(payload.get("message", "no data"))
        hint = {
            401: "Twelve Data rejected the API key. Check TWELVEDATA_API_KEY.",
            403: "Your Twelve Data plan does not include this XAU/USD request.",
            429: "Twelve Data's credit limit was reached. Prices will resume when it resets.",
        }.get(code, f"Twelve Data returned an error: {msg[:160]}")
        raise ProviderError(hint)
    step = TF_SECONDS[tf]
    out: dict[int, Candle] = {}
    for v in payload["values"]:
        fmt = "%Y-%m-%d %H:%M:%S" if " " in v["datetime"] else "%Y-%m-%d"
        ts = int(datetime.strptime(v["datetime"], fmt).replace(tzinfo=UTC).timestamp())
        k = Candle(ts, float(v["open"]), float(v["high"]), float(v["low"]), float(v["close"]))
        if not (0 < k.l <= min(k.o, k.c) <= max(k.o, k.c) <= k.h):
            raise ProviderError(f"Twelve Data sent an inconsistent candle at {v['datetime']} UTC; the batch was rejected.")
        out[ts] = k
    ks = [out[t] for t in sorted(out)]
    forming = ks.pop() if ks and ks[-1].ts + step > now else None
    if ks and ks[-1].ts + step > now:
        raise ProviderError("Twelve Data sent candles from the future; the batch was rejected.")
    return Batch(ks, forming)


class TwelveData:
    name = "twelvedata"

    def __init__(self, key: str, spend: Callable[[], None], client: httpx.Client | None = None):
        self._key, self._spend = key, spend
        self._http = client or httpx.Client(timeout=20)

    def fetch(self, tf: str, count: int) -> Batch:
        if not self._key:
            raise ProviderError("No Twelve Data API key is set. Add TWELVEDATA_API_KEY, or import candles from a CSV file.")
        self._spend()
        try:
            r = self._http.get(
                URL,
                params={"symbol": "XAU/USD", "interval": INTERVAL[tf], "outputsize": count, "timezone": "UTC", "order": "asc"},
                headers={"Authorization": f"apikey {self._key}"},  # header, so the key never lands in a logged URL
            )
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderError("Twelve Data could not be reached. The last stored candles are shown.") from e
        return parse(body, tf, time.time())

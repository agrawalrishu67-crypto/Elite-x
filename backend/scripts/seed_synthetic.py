"""Fill an empty development database with random candles so the interface can be tried without a data key.

These are NOT gold prices. They are stored with source "synthetic" and the app shows a warning on
every page while any of them are present. Usage: python -m scripts.seed_synthetic [--clear]
"""
import random
import sys
import time

from sqlalchemy import delete, func, select

from app.db import CandleRow, factory
from app.engine.candle import TF_SECONDS, Candle
from app.market.service import market_open, store

KEEP = {"1m": 5000, "5m": 12000, "15m": 6000, "30m": 5000, "1h": 5000, "4h": 1500, "1d": 400}


def minutes(days: int, seed: int = 11):
    rnd, now = random.Random(seed), int(time.time()) // 60 * 60
    price, vol, drift, anchor = 3000.0, 0.55, 0.0, 3000.0
    for i, ts in enumerate(range(now - days * 86400, now, 60)):
        if not market_open(ts):
            continue
        if i % 240 == 0:
            vol, drift, anchor = rnd.choice([0.25, 0.4, 0.6, 0.9]), rnd.gauss(0, 0.012), price
        o = price
        path = [o]
        for _ in range(4):
            path.append(path[-1] + rnd.gauss(drift - 0.0015 * (path[-1] - anchor), vol / 2))
        price = path[-1]
        yield Candle(ts, round(o, 2), round(max(path), 2), round(min(path), 2), round(price, 2))


def main() -> None:
    with factory()() as db:
        if "--clear" in sys.argv:
            n = db.execute(delete(CandleRow).where(CandleRow.source == "synthetic")).rowcount
            db.commit()
            print(f"Removed {n} synthetic candles.")
            return
        if db.scalar(select(func.count()).select_from(CandleRow)):
            sys.exit("The database already holds candles. Synthetic data is only for an empty one.")
        agg: dict[str, list[Candle]] = {tf: [] for tf in TF_SECONDS}
        for k in minutes(150):
            for tf, step in TF_SECONDS.items():
                t, rows = k.ts - k.ts % step, agg[tf]
                if rows and rows[-1].ts == t:
                    p = rows[-1]
                    rows[-1] = Candle(t, p.o, max(p.h, k.h), min(p.l, k.l), k.c)
                else:
                    rows.append(Candle(t, k.o, k.h, k.l, k.c))
        for tf, rows in agg.items():
            store(db, tf, rows[-KEEP[tf] - 1 : -1], "synthetic")  # the last candle is still forming
        db.commit()
        print("Stored synthetic candles. They are random numbers, not gold prices.")


if __name__ == "__main__":
    main()

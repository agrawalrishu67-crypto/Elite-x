"""Random-walk candles for tests. These are NOT market prices."""
import random

from app.engine.candle import Candle


def walk(n: int, seed: int = 7, tf: int = 300, start: float = 3650.0, vol: float = 1.6, t0: int = 1_780_272_000) -> list[Candle]:
    rnd = random.Random(seed)
    p, out, ts, regime = start, [], t0, 1.0
    for i in range(n):
        if i % 40 == 0:
            regime = rnd.choice([0.5, 0.8, 1.0, 1.6])
        o = p
        path = [o]
        for _ in range(12):
            path.append(path[-1] + rnd.gauss(0, vol * regime / 3.4))
        c = path[-1]
        out.append(Candle(ts, round(o, 2), round(max(path), 2), round(min(path), 2), round(c, 2)))
        p = c + rnd.gauss(0, 0.02)
        ts += tf
    return out


def bars(rows, tf: int = 300, t0: int = 1_780_272_000) -> list[Candle]:
    return [Candle(t0 + i * tf, *map(float, r)) for i, r in enumerate(rows)]

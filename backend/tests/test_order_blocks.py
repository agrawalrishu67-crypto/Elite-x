"""Order blocks: the last candle against a move that then leaves a gap behind it."""
from __future__ import annotations

from app.engine.candle import Candle, atr
from app.engine.gaps import find_gaps
from app.engine.order_blocks import find, live

from .synthetic import walk


def bars(rows: list[tuple[float, float, float, float]], t0: int = 1_700_000_000) -> list[Candle]:
    return [Candle(t0 + i * 300, *row) for i, row in enumerate(rows)]


def quiet(n: int, p: float = 2000.0) -> list[tuple[float, float, float, float]]:
    return [(p, p + 1, p - 1, p) for _ in range(n)]


def test_a_down_candle_before_an_up_displacement_is_a_bullish_block():
    rows = quiet(20) + [
        (2000, 2000.5, 1996, 1996.5),  # the down candle: this is the zone
        (1997, 2004, 1996.8, 2003.5),  # displacement
        (2004, 2012, 2003, 2011.5),    # leaves a gap over 2000.5 to 2003
        (2012, 2016, 2011, 2015),
    ]
    cs = bars(rows)
    a = atr(cs)
    obs = find(cs, a, find_gaps(cs, a))
    assert obs, "a clear bullish order block should be found"
    ob = obs[0]
    assert ob.direction == 1
    assert (ob.bottom, ob.top) == (1996, 2000.5)
    assert ob.known > ob.i, "a zone is only known once the move that made it is complete"
    assert ob.status == "fresh"


def test_a_long_candle_with_no_gap_is_not_an_order_block():
    rows = quiet(20) + [(2000, 2000.5, 1996, 1996.5)] + [(1997 + 2 * i, 1999.5 + 2 * i, 1996.5 + 2 * i, 1999 + 2 * i) for i in range(6)]
    cs = bars(rows)
    a = atr(cs)
    assert find(cs, a, find_gaps(cs, a)) == []


def test_a_zone_is_tapped_when_price_comes_back_and_broken_when_it_closes_through():
    rows = quiet(20) + [
        (2000, 2000.5, 1996, 1996.5), (1997, 2004, 1996.8, 2003.5), (2004, 2012, 2003, 2011.5),
        (2012, 2012.5, 1999, 1999.5),  # comes back into the zone
        (1999, 1999.5, 1990, 1991),    # closes below it
    ]
    cs = bars(rows)
    a = atr(cs)
    ob = find(cs, a, find_gaps(cs, a))[0]
    assert ob.tapped is not None and ob.broken is not None
    assert ob.tapped < ob.broken
    assert ob.status == "broken"


def test_zones_never_appear_before_the_candle_that_proved_them():
    cs = walk(1000, seed=5)
    a = atr(cs)
    for ob in find(cs, a, find_gaps(cs, a)):
        assert ob.i < ob.known
        assert ob.tapped is None or ob.tapped > ob.known
        assert ob.broken is None or ob.broken > ob.known


def test_a_prefix_gives_the_same_zones():
    cs = walk(800, seed=9)
    a = atr(cs)
    full = {(o.i, o.known): o.status for o in find(cs, a, find_gaps(cs, a))}
    part = cs[:500]
    pa = atr(part)
    for o in find(part, pa, find_gaps(part, pa)):
        if o.broken is not None and o.broken < 480:
            assert full.get((o.i, o.known)) == o.status


def test_live_shows_the_unbroken_zones_nearest_the_price():
    cs = walk(900, seed=2)
    a = atr(cs)
    obs = find(cs, a, find_gaps(cs, a))
    shown = live(obs, cs[-1].c, keep=4)
    assert len(shown) <= 4
    assert all(o.broken is None for o in shown)
    far = [o for o in obs if o.broken is None and o not in shown]
    if far and shown:
        assert max(abs((o.top + o.bottom) / 2 - cs[-1].c) for o in shown) <= min(abs((o.top + o.bottom) / 2 - cs[-1].c) for o in far)


def test_the_report_names_the_nearest_zones(client, filled):
    r = client.get("/api/chart/5m")
    assert r.status_code == 200
    out = r.json()
    assert "order_blocks" in out["overlays"]
    for o in out["overlays"]["order_blocks"]:
        assert o["status"] in ("fresh", "tapped", "broken")
        assert o["bottom"] <= o["body_bottom"] <= o["body_top"] <= o["top"]

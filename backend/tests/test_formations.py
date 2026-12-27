"""Chart patterns: found late enough to be real, followed honestly afterwards."""
from __future__ import annotations

from collections import Counter

from app.engine import formations as F
from app.engine.candle import Candle, atr

from .synthetic import walk


def line(prices: list[float], t0: int = 1_700_000_000, step: int = 300) -> list[Candle]:
    """One candle per price, with small wicks, so a shape can be drawn by hand."""
    out = []
    for i, p in enumerate(prices):
        o = prices[i - 1] if i else p
        out.append(Candle(t0 + i * step, o, max(o, p) + 0.3, min(o, p) - 0.3, p))
    return out


def ramp(a: float, b: float, n: int) -> list[float]:
    return [a + (b - a) * i / n for i in range(1, n + 1)]


def test_a_double_top_is_found_and_only_confirms_on_a_close_through_the_neck():
    px = [2000.0] + ramp(2000, 2040, 10) + ramp(2040, 2020, 8) + ramp(2020, 2039.5, 8) + ramp(2039.5, 2015, 10) + ramp(2015, 2000, 6)
    cs = line(px)
    fs = [f for f in F.find(cs, atr(cs)) if f.name == "double_top"]
    assert fs, "a clear double top should be found"
    f = fs[0]
    assert f.direction == -1
    assert f.known > f.points[-1][0], "a shape is only readable after its last pivot is confirmed"
    assert f.state == "confirmed" and f.resolved is not None
    assert f.level is not None and abs(f.level - 2020) < 2


def test_a_double_bottom_that_breaks_the_wrong_way_is_marked_failed():
    px = ([2000.0] + ramp(2000, 1960, 10) + ramp(1960, 1980, 8) + ramp(1980, 1960.5, 8)
          + ramp(1960.5, 1972, 6) + ramp(1972, 1935, 12))
    cs = line(px)
    fs = [f for f in F.find(cs, atr(cs)) if f.name == "double_bottom"]
    assert fs and fs[0].state == "failed"
    assert fs[0].resolved is not None


def test_head_and_shoulders_needs_a_higher_middle():
    px = ([2000.0] + ramp(2000, 2030, 8) + ramp(2030, 2010, 6) + ramp(2010, 2055, 10) + ramp(2055, 2012, 8)
          + ramp(2012, 2031, 7) + ramp(2031, 1995, 12))
    cs = line(px)
    names = {f.name for f in F.find(cs, atr(cs))}
    assert "head_and_shoulders" in names


def test_every_formation_is_known_after_its_last_point():
    cs = walk(1200, seed=7)
    for f in F.find(cs, atr(cs)):
        assert f.known >= max(i for i, _ in f.points), f.name
        assert f.resolved is None or f.resolved > f.known


def test_a_prefix_gives_the_same_answer_as_the_whole_history():
    """The live chart must never change its mind about a candle that has already closed."""
    cs = walk(900, seed=11)
    full = {(f.name, f.start, f.known): (f.state, f.resolved) for f in F.find(cs, atr(cs))}
    for cut in (400, 650):
        part = cs[:cut]
        for f in F.find(part, atr(part)):
            if f.resolved is not None and f.resolved < cut - 12:  # settled well before the cut
                assert full.get((f.name, f.start, f.known)) == (f.state, f.resolved), f.name


def test_states_are_only_the_four_we_claim():
    cs = walk(800, seed=3)
    assert set(Counter(f.state for f in F.find(cs, atr(cs)))) <= {"forming", "confirmed", "failed", "expired"}


def test_random_data_does_not_make_one_side_win():
    """On random walks a shape should confirm about as often as it fails. A big gap would mean the detector is cheating."""
    conf = fail = 0
    for seed in range(1, 9):
        cs = walk(1500, seed=seed)
        for f in F.find(cs, atr(cs)):
            conf += f.state == "confirmed"
            fail += f.state == "failed"
    assert conf + fail > 500
    assert 0.3 < conf / (conf + fail) < 0.75


def test_live_keeps_what_is_on_screen_now():
    cs = walk(600, seed=2)
    fs = F.find(cs, atr(cs))
    shown = F.live(fs, len(cs), fresh=20)
    assert all(f.state == "forming" or len(cs) - 1 - (f.resolved or 0) <= 20 for f in shown)
    assert len(shown) < len(fs)


def test_every_name_has_a_label():
    cs = walk(2000, seed=4)
    for f in F.find(cs, atr(cs)):
        assert F.NAMES[f.name]

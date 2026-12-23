"""Each rule on a hand-made example, plus a check that random data yields no edge."""
from statistics import fmean

from app.engine.analysis import report, run
from app.engine.candle import atr
from app.engine.gaps import find_gaps
from app.engine.next_candle import lesson
from app.engine.patterns import detect
from app.engine.setups import Setup, Target, settle
from app.engine.stats import wilson
from app.engine.structure import analyse

from .synthetic import bars, walk

DOWN = [(120 - i, 120.5 - i, 118.5 - i, 119 - i) for i in range(20)]  # falls one dollar a candle, last close 100
UP = [(80 + i, 81.5 + i, 79.5 + i, 81 + i) for i in range(20)]  # rises one dollar a candle, last close 100


def names(rows):
    cs = bars(rows)
    return {p.name for p in detect(cs, atr(cs)) if p.known == len(cs) - 1}


def test_candlestick_patterns():
    assert "bullish_engulfing" in names([*DOWN, (99.9, 102.4, 99.5, 102.2)])
    assert "bearish_engulfing" in names([*UP, (100.1, 100.5, 97.6, 97.8)])
    assert "hammer" in names([*DOWN, (99.9, 100.4, 97.0, 100.3)])
    assert "shooting_star" in names([*UP, (100.1, 103.0, 99.6, 99.7)])
    assert "doji" in names([*DOWN, (100, 101.2, 98.8, 100.02)])
    assert "morning_star" in names([*DOWN, (100, 100.2, 96.8, 97), (96.9, 97.4, 96.4, 97.1), (97.2, 100.2, 97, 99.9)])
    assert "evening_star" in names([*UP, (100, 103.2, 99.8, 103), (103.1, 103.6, 102.6, 102.9), (102.8, 103, 99.8, 100.1)])


def test_gap_needs_untraded_space():
    flat = [(100, 100.6, 99.4, 100.1)] * 20
    cs = bars([*flat, (100, 100.5, 99.5, 100.4), (100.4, 104, 100.3, 103.8), (103.8, 104.6, 102, 104.2)])
    g = find_gaps(cs, atr(cs))
    assert [(x.direction, x.bottom, x.top) for x in g] == [(1, 100.5, 102)]
    cs = bars([*flat, (100, 100.5, 99.5, 100.4), (100.4, 104, 100.3, 103.8), (103.8, 104.6, 100.4, 104.2)])
    assert find_gaps(cs, atr(cs)) == []


def zigzag(points):
    rows, p = [], points[0]
    for q in points[1:]:
        for _ in range(6):
            n = (rows[-1][3] if rows else p) + (q - p) / 6
            o = rows[-1][3] if rows else p
            rows.append((o, max(o, n) + 0.1, min(o, n) - 0.1, n))
        p = q
    return bars(rows)


def test_structure_break_then_change_of_character():
    st = analyse(zigzag([100, 110, 105, 118, 112, 126, 119, 122, 104, 108, 96]))
    kinds = [(e.kind, e.direction) for e in st.events]
    assert ("BOS", 1) in kinds and ("CHoCH", -1) in kinds
    assert kinds.index(("BOS", 1)) < kinds.index(("CHoCH", -1))
    assert st.trend == -1


def test_settle_is_pessimistic():
    cs = bars([(100, 101, 99, 100)] * 5 + [(100, 106, 94, 100)])
    s = Setup("x", "y", "Regular", 1, 0, 4, 100, 95, [Target(105, "t", 1)], [], "")
    settle(cs, s, 0.5)
    assert s.outcome == "stop" and abs(s.r - -1.1) < 1e-9  # both touched in one candle: counted as the stop, plus cost


def test_random_data_shows_no_edge():
    """If a detector looked ahead, random candles would appear profitable."""
    rs = [s.r for seed in range(12) for s in run(walk(3000, seed), "5m", 0).setups if s.r is not None and s.targets]
    assert len(rs) > 150
    sd = (sum((x - fmean(rs)) ** 2 for x in rs) / len(rs)) ** 0.5
    assert abs(fmean(rs)) < 3.3 * sd / len(rs) ** 0.5


def test_report_never_claims_a_probability():
    for n in range(300, 1500, 100):
        r = report(run(walk(n), "5m"))
        assert r["confidence"] is None
        assert (r["status"] == "SETUP") == (r["stop_loss"] is not None)


def test_lesson_has_both_sides_and_limits():
    r = run(walk(800), "5m")
    x = lesson(r, None, 0)
    assert x["bullish"]["invalidated_by"].startswith("A close below") and x["bearish"]["invalidated_by"].startswith("A close above")
    assert x["similar"]["n"] == 40 and x["limits"][0].startswith("Nobody can know")


def test_wilson_matches_published_value():
    lo, hi = wilson(8, 10)
    assert abs(lo - 0.4902) < 1e-3 and abs(hi - 0.9433) < 1e-3

"""The no-repaint guarantee: replaying to any bar T must give exactly what the full history says was known by T."""
import pytest

from app.engine.analysis import run
from tests.synthetic import walk


def snapshot(r, upto):
    f = lambda x: round(x, 6)
    known = lambda i: i is not None and i <= upto
    return {
        "patterns": [(p.name, p.known) for p in r.patterns if p.known <= upto],
        "events": [(e.kind, e.direction, f(e.level), e.break_i, e.known) for e in r.structure.events if e.known <= upto],
        "swings": [(s.label, s.i, f(s.price), s.known) for s in r.structure.swings if s.known <= upto],
        "trend": r.structure.trend_at[: upto + 1],
        "gaps": [(g.direction, f(g.top), f(g.bottom), g.known, g.tapped if known(g.tapped) else None, g.failed if known(g.failed) else None)
                 for g in r.gaps if g.known <= upto],
        "inverse": [(v.direction, f(v.top), f(v.bottom), v.known, v.location, v.tapped if known(v.tapped) else None)
                    for v in r.inverse if v.known <= upto],
        "levels": sorted((x.kind, x.side, f(x.price), x.known, x.status if known(x.resolved) else "intact") for x in r.levels if x.known <= upto),
        "ranges": [(g.start, g.high, g.low, g.known, g.reclaim_i if known(g.reclaim_i) else None) for g in r.ranges if g.known <= upto],
        # the entry of a signal on the very last bar is provisional (next open not printed yet)
        "setups": [(s.strategy, s.entry_type, s.grade, s.direction, s.known, s.entry, s.stop, tuple(t.price for t in s.targets),
                    s.outcome if known(s.exit_i) else None, s.r if known(s.exit_i) else None)
                   for s in r.setups if s.known < upto],
    }


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_prefix_equals_full_history(seed):
    cs = walk(900, seed)
    full = run(cs, "5m")
    assert full.setups and full.inverse and full.ranges, "fixture must exercise every detector"
    for t in range(120, 899, 23):
        part = run(cs[: t + 1], "5m")
        a, b = snapshot(part, t), snapshot(full, t)
        for key in a:
            assert a[key] == b[key], f"{key} repainted at bar {t}"

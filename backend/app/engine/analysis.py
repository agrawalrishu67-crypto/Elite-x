"""Runs every detector on closed candles and assembles one deterministic report."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from . import formations as form
from . import patterns as pat
from .breakout import find_breakouts
from .candle import TF_SECONDS, Candle, atr
from .gaps import Gap, InverseGap, find_gaps, find_inverse
from .liquidity import Level, find_levels
from .order_blocks import OrderBlock
from .order_blocks import find as find_blocks
from .order_blocks import live as live_blocks
from .power_of_3 import Range, find_entries, find_ranges
from .setups import PIP, Setup, settle
from .structure import Structure, analyse

DEFAULT_COST = 0.30  # USD per ounce, round trip: spread plus slippage assumption
FRESH_BARS = 3
BIAS = {1: "Bullish", -1: "Bearish", 0: "Neutral"}


@dataclass(slots=True)
class Result:
    candles: Sequence[Candle]
    tf: str
    atr: list[float]
    structure: Structure
    patterns: list[pat.Pattern]
    gaps: list[Gap]
    inverse: list[InverseGap]
    levels: list[Level]
    blocks: list[OrderBlock]
    ranges: list[Range]
    setups: list[Setup]
    formations: list[form.Formation]


def run(cs: Sequence[Candle], tf: str, cost: float = DEFAULT_COST) -> Result:
    a = atr(cs)
    st = analyse(cs)
    ps = pat.detect(cs, a)
    gaps = find_gaps(cs, a)
    inv = find_inverse(cs, gaps)
    lv = find_levels(cs, a, TF_SECONDS[tf])
    obs = find_blocks(cs, a, gaps)
    rs = find_ranges(cs, a, lv)
    for r in rs:
        find_entries(cs, a, r, ps, gaps, inv, lv)
    setups = [s for r in rs for s in r.setups] + find_breakouts(cs, a, rs, lv)
    for s in setups:
        settle(cs, s, cost)
    setups.sort(key=lambda s: s.known)
    return Result(cs, tf, a, st, ps, gaps, inv, lv, obs, rs, setups, form.find(cs, a))


def _zone_position(cs: Sequence[Candle], st: Structure) -> dict | None:
    """Premium/discount within the leg between the two most recent confirmed swings."""
    hi = next((s for s in reversed(st.swings) if s.label in ("HH", "LH")), None)
    lo = next((s for s in reversed(st.swings) if s.label in ("HL", "LL")), None)
    if not hi or not lo or hi.price <= lo.price:
        return None
    pos = (cs[-1].c - lo.price) / (hi.price - lo.price)
    name = "above the range" if pos > 1 else "below the range" if pos < 0 else (
        "premium" if pos > 0.55 else "discount" if pos < 0.45 else "equilibrium")
    return {"high": hi.price, "low": lo.price, "position": round(pos, 3), "name": name,
            "fib": {str(f): round(hi.price - f * (hi.price - lo.price), 2) for f in (0.236, 0.382, 0.5, 0.618, 0.786)}}


def current_setup(r: Result) -> Setup | None:
    """The newest A+ setup, else newest regular one, that has just formed and is unresolved."""
    n = len(r.candles)
    live = [s for s in r.setups if s.known >= n - FRESH_BARS and s.outcome in ("open", "waiting") and s.targets]
    return max(live, key=lambda s: (s.grade == "A+", s.known), default=None)


def phase(r: Result) -> dict:
    n = len(r.candles)
    g = r.ranges[-1] if r.ranges else None
    if g is None:
        return {"phase": "none", "text": "No quiet range is active. Wait for price to build one, then for one side of it to be taken."}
    d = {"high": g.high, "low": g.low}
    if g.phase == "accumulation":
        return {**d, "phase": g.phase, "text": f"Price is accumulating between {g.low:.2f} and {g.high:.2f}. "
                "Wait for one side to be taken."}
    if g.phase == "manipulation":
        side = "above" if g.swept_side > 0 else "below"
        return {**d, "phase": g.phase, "text": f"Price has traded {side} the range to {g.extreme:.2f}. "
                "It is only a Power of 3 if a candle closes back inside."}
    if g.phase == "distribution" and g.reclaim_i is not None and n - 1 - g.reclaim_i <= 48:
        way = "down" if g.swept_side > 0 else "up"
        return {**d, "phase": g.phase, "text": f"The {'high' if g.swept_side > 0 else 'low'} was swept at {g.extreme:.2f} and "
                f"price closed back inside. The setup points {way}; look for a confirmed entry."}
    return {"phase": "none", "text": "No quiet range is active. Wait for price to build one, then for one side of it to be taken."}


def report(r: Result) -> dict:
    cs, st = r.candles, r.structure
    last, t = cs[-1], len(cs) - 1
    s = current_setup(r)
    ev = next((e for e in reversed(st.events) if e.kind != "failed_break"), None)
    zone, ph = _zone_position(cs, st), phase(r)

    structure = f"The {r.tf} structure is {BIAS[st.trend].lower()}."
    if ev:
        structure += f" The last event was a {'bullish' if ev.direction > 0 else 'bearish'} {ev.kind} through {ev.level:.2f}, {t - ev.known} candles ago."
    if st.protected:
        structure += f" A held close {'below' if st.trend > 0 else 'above'} {st.protected[1]:.2f} would be a change of character."

    above = sorted(x.price for x in r.levels if x.side > 0 and x.status == "intact" and x.price > last.c)[:3]
    below = sorted((x.price for x in r.levels if x.side < 0 and x.status == "intact" and x.price < last.c), reverse=True)[:3]
    fmt = lambda xs: ", ".join(f"{x:.2f}" for x in xs) or "none in this window"
    liq = f"Untouched liquidity above: {fmt(above)}. Below: {fmt(below)}."
    swept = next((x for x in sorted(r.levels, key=lambda x: x.resolved or -1, reverse=True) if x.status == "swept"), None)
    if swept and swept.resolved is not None and t - swept.resolved <= 20:
        liq += f" The {'high' if swept.side > 0 else 'low'} at {swept.price:.2f} was swept {t - swept.resolved} candles ago."

    open_gaps = [g for g in r.gaps if g.failed is None and g.filled is None]
    fresh = [v for v in r.inverse if v.tapped is None and v.invalid is None]
    gap = f"{len(open_gaps)} fair value gaps in this window are still open."
    if open_gaps:
        n = min(open_gaps, key=lambda g: abs((g.top + g.bottom) / 2 - last.c))
        gap += f" The nearest is {'bullish' if n.direction > 0 else 'bearish'}, {n.bottom:.2f} to {n.top:.2f}."
    if fresh:
        v = fresh[-1]
        gap += f" An untouched {'bullish' if v.direction > 0 else 'bearish'} inverse gap sits at {v.bottom:.2f} to {v.top:.2f}, at the {v.location} of the recent range."
        if not v.well_placed:
            gap += " The lectures do not trade inverse gaps in that position."

    near_obs = live_blocks(r.blocks, last.c, 3)
    if near_obs:
        gap += " " + " ".join(
            f"{'Bullish' if o.direction > 0 else 'Bearish'} order block {o.bottom:.2f} to {o.top:.2f} ({o.status})." for o in near_obs)

    confirm, invalid, against = [], [], []
    if s:
        confirm, invalid = list(s.conditions), [s.invalidation]
        if st.trend and st.trend != s.direction:
            against.append(f"The setup is against the {r.tf} structure, which is {BIAS[st.trend].lower()}.")
        if s.targets[0].rr < 1.5:
            against.append(f"The first target is only {s.targets[0].rr:.2f} times the risk.")
    else:
        confirm.append(ph["text"])
        if st.protected:
            invalid.append(f"The {BIAS[st.trend].lower()} view fails on a held close beyond {st.protected[1]:.2f}")

    names = {"candlestick": "candlestick", "fvg": "fair value gap", "ifvg": "inverse gap", "fibonacci": "golden zone",
             "retest": "retest", "fake_breakout": "fake breakout"}
    why = (f"{s.grade} {'Power of 3' if s.strategy == 'power_of_3' else 'breakout'} setup, {names[s.entry_type]} entry, "
           f"{'long' if s.direction > 0 else 'short'}." if s else
           "No lecture setup has completed in the last three candles, so there is nothing to act on. " + ph["text"])
    return {
        "symbol": "XAUUSD",
        "status": "SETUP" if s else "NO_SETUP",
        "timeframe": r.tf,
        "market_bias": BIAS[st.trend],
        "price": round(last.c, 2),
        "atr": round(r.atr[-1], 2),
        "direction": (("Long" if s.direction > 0 else "Short") if s else None),
        "strategy": s.strategy if s else None,
        "entry_type": s.entry_type if s else None,
        "grade": s.grade if s else None,
        # hypothetical zone: a tenth of the risk either side of the reference entry
        "entry_zone": ([round(s.entry - abs(s.entry - s.stop) * 0.1, 2), round(s.entry + abs(s.entry - s.stop) * 0.1, 2)] if s else None),
        "stop_loss": s.stop if s else None,
        "stop_pips": round(abs(s.entry - s.stop) / PIP) if s else None,
        "take_profit": [asdict(x) for x in s.targets] if s else [],
        "risk_reward": s.targets[0].rr if s else None,
        "market_structure": structure,
        "liquidity_analysis": liq,
        "fvg_analysis": gap,
        "power_of_3": ph,
        "premium_discount": zone,
        "confirmation_conditions": confirm,
        "invalidation_conditions": invalid,
        "conflicts": against,
        # deliberately null: a rule match is not a win probability. Measured results live in /stats.
        "confidence": None,
        "reasoning": why,
        "chart_patterns": [
            {"name": f.name, "label": form.NAMES[f.name], "state": f.state, "direction": f.direction,
             "level": f.level if f.level is not None else round(f.line_at(t), 2),
             "candles_ago": t - (f.resolved if f.resolved is not None else f.known)}
            for f in form.live(r.formations, len(cs), fresh=20)
        ],
        "data_timestamp": last.ts + TF_SECONDS[r.tf],
    }


def overlays(r: Result, since: int = 0) -> dict:
    """Chart geometry. Indices become timestamps so the client never handles bar numbers."""
    cs = r.candles
    ts = lambda i: cs[i].ts if i is not None else None
    lab = lambda e: "BOS" if e.kind == "BOS" else "CHoCH" if e.kind == "CHoCH" else "Failed break"
    return {
        "patterns": [{"name": p.name, "label": pat.LABELS[p.name], "direction": p.direction, "start": ts(p.start), "known": ts(p.known)}
                     for p in r.patterns if p.known >= since],
        "structure": [{"kind": lab(e), "direction": e.direction, "level": round(e.level, 2), "from": ts(e.level_i), "to": ts(e.break_i), "known": ts(e.known)}
                      for e in r.structure.events if e.known >= since],
        "swings": [{"label": s.label, "at": ts(s.i), "price": round(s.price, 2), "known": ts(s.known)}
                   for s in r.structure.swings if s.known >= since],
        "gaps": [{"direction": g.direction, "top": round(g.top, 2), "bottom": round(g.bottom, 2), "from": ts(g.i), "known": ts(g.known),
                  "to": ts(g.filled if g.filled is not None else g.failed),
                  "status": "failed" if g.failed is not None else "filled" if g.filled is not None else "tapped" if g.tapped is not None else "open"}
                 for g in r.gaps if g.known >= since],
        "inverse_gaps": [{"direction": v.direction, "top": round(v.top, 2), "bottom": round(v.bottom, 2), "from": ts(v.i), "known": ts(v.known),
                          "to": ts(v.invalid), "location": v.location, "well_placed": v.well_placed,
                          "status": "failed" if v.invalid is not None else "tapped" if v.tapped is not None else "fresh"}
                         for v in r.inverse if v.known >= since],
        "order_blocks": [{"direction": o.direction, "top": round(o.top, 2), "bottom": round(o.bottom, 2), "body_top": round(o.body_top, 2),
                          "body_bottom": round(o.body_bottom, 2), "from": ts(o.i), "known": ts(o.known), "to": ts(o.broken), "status": o.status}
                         for o in r.blocks if o.known >= since],
        "liquidity": [{"kind": x.kind, "side": x.side, "price": round(x.price, 2), "from": ts(x.i), "known": ts(x.known), "to": ts(x.resolved), "status": x.status}
                      for x in r.levels if x.known >= since],
        "ranges": [{"start": ts(g.start), "end": ts(g.end), "high": g.high, "low": g.low, "phase": g.phase, "swept_side": g.swept_side,
                    "manipulation": ts(g.manipulation_i), "extreme_at": ts(g.extreme_i), "extreme": g.extreme, "reclaim": ts(g.reclaim_i), "major_sweep": g.major_sweep}
                   for g in r.ranges if g.end >= since],
        "formations": [{"name": f.name, "label": form.NAMES[f.name], "direction": f.direction, "state": f.state,
                        "points": [{"at": ts(i), "price": round(p, 2)} for i, p in f.points],
                        "start": ts(f.start), "known": ts(f.known), "to": ts(f.resolved),
                        "line": {"from": {"at": ts(f.known), "price": round(f.line_at(f.known), 2)},
                                 "to": {"at": ts(min(len(cs) - 1, f.resolved if f.resolved is not None else len(cs) - 1)),
                                        "price": round(f.line_at(min(len(cs) - 1, f.resolved if f.resolved is not None else len(cs) - 1)), 2)}},
                        "level": f.level, **f.extras}
                       for f in r.formations if f.known >= since],
        "setups": [{**{k: v for k, v in asdict(s).items() if k not in ("anchor", "known", "exit_i", "context")},
                    "anchor": ts(s.anchor), "known": ts(s.known), "exit": ts(s.exit_i)}
                   for s in r.setups if s.known >= since],
    }

"""Import and analysis of the user's own XAUUSD trades."""
from __future__ import annotations

import csv
import io
import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from typing import Any

from openpyxl import load_workbook

from .engine.analysis import Result
from .engine.candle import TF_SECONDS
from .engine.stats import MIN_SAMPLE, summarise, wilson

GOLD = re.compile(r"^(XAUUSD|GOLD)", re.IGNORECASE)


@dataclass(slots=True)
class ParsedTrade:
    ticket: str
    direction: int
    lots: float
    open_ts: int
    close_ts: int
    open_price: float
    close_price: float
    sl: float | None
    tp: float | None
    net: float


class _Rows(HTMLParser):
    """Table rows as text. MetaTrader reports carry hidden cells that would shift the columns."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None
        self._hidden = False

    def _close(self) -> None:
        if self._cell is not None:
            if not self._hidden and self.rows:
                self.rows[-1].append("".join(self._cell).strip())
            self._cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._close()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._close()
            self._cell = []
            self._hidden = "hidden" in (dict(attrs).get("class") or "")

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr"):
            self._close()

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _text(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", errors="replace")


def _rows(name: str, raw: bytes) -> list[list[Any]]:
    if raw[:2] == b"PK":
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        return [[c for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
    text = _text(raw)
    if "<table" in text.lower():
        p = _Rows()
        p.feed(text)
        p._close()
        return p.rows
    first = text.split("\n", 1)[0]
    delim = max("\t;,", key=first.count)
    return list(csv.reader(io.StringIO(text), delimiter=delim))


ALIAS = {
    "ticket": ("position", "ticket", "position id", "order", "deal"),
    "symbol": ("symbol", "item", "instrument"),
    "type": ("type", "direction", "side"),
    "lots": ("volume", "size", "lots"),
    "open_time": ("open time", "opening time", "opening time utc"),
    "close_time": ("close time", "closing time", "closing time utc"),
    "open_price": ("open price", "opening price", "entry price"),
    "close_price": ("close price", "closing price", "exit price"),
    "sl": ("s / l", "s/l", "sl", "stop loss"),
    "tp": ("t / p", "t/p", "tp", "take profit"),
    "commission": ("commission", "commission usd"),
    "swap": ("swap", "swap usd"),
    "taxes": ("taxes",),
    "profit": ("profit", "profit usd"),
}


def _header(row: Sequence[Any]) -> dict[str, int] | None:
    names = [re.sub(r"[_\s]+", " ", str(c or "")).strip().lower() for c in row]
    ix: dict[str, int] = {}
    for key, opts in ALIAS.items():
        for o in opts:
            if o in names:
                ix[key] = names.index(o)
                break
    # MetaTrader repeats "Time" and "Price": the first is the open, the second the close
    for word, a, b in (("time", "open_time", "close_time"), ("price", "open_price", "close_price")):
        at = [i for i, n in enumerate(names) if n == word]
        if len(at) >= 2:
            ix[a], ix[b] = at[0], at[1]
        elif len(at) == 1 and a in ix and b not in ix:
            ix[b] = at[0]
        elif len(at) == 1 and b in ix and a not in ix:
            ix[a] = at[0]
    need = {"symbol", "type", "lots", "open_time", "close_time", "open_price", "close_price", "profit"}
    return ix if need <= ix.keys() else None


def _num(v: Any) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[\s\u00a0]", "", str(v or ""))
    return float(s.split("/")[0]) if s else 0.0


def _time(v: Any, offset: int) -> int:
    if not isinstance(v, datetime):
        s = str(v).strip()
        v = datetime.fromisoformat(s.replace(".", "-", 2) if s[4:5] == "." else s.replace("Z", "+00:00"))
    if v.tzinfo is None:
        v = v.replace(tzinfo=UTC) - timedelta(minutes=offset)
    return int(v.timestamp())


def parse(name: str, raw: bytes, utc_offset_minutes: int) -> tuple[list[ParsedTrade], dict]:
    """Returns gold trades plus counts of everything skipped, so nothing disappears silently."""
    try:
        rows = _rows(name, raw)
    except Exception as e:
        raise ValueError("This file could not be opened. Export the history from MetaTrader as HTML or XLSX, or use a CSV file.") from e
    ix, out, other, bad = None, [], 0, 0
    for r in rows:
        h = _header(r)
        if h:
            if ix is not None:
                break  # a second table (orders, deals) follows the positions table
            ix = h
            continue
        if ix is None:
            continue
        if len(r) <= max(ix.values()):
            if out or other:
                filled = [c for c in r if str(c or "").strip()]
                if len(filled) <= 1:
                    break  # section title: the positions table has ended
            continue
        side = str(r[ix["type"]] or "").strip().lower()
        if side not in ("buy", "sell"):
            continue
        if not GOLD.match(str(r[ix["symbol"]] or "").strip()):
            other += 1
            continue
        try:
            opt = {k: _num(r[ix[k]]) if k in ix else 0.0 for k in ("sl", "tp", "profit", "commission", "swap", "taxes")}
            t = ParsedTrade(
                ticket=str(r[ix["ticket"]]).strip() if "ticket" in ix and r[ix["ticket"]] else "",
                direction=1 if side == "buy" else -1,
                lots=_num(r[ix["lots"]]),
                open_ts=_time(r[ix["open_time"]], utc_offset_minutes), close_ts=_time(r[ix["close_time"]], utc_offset_minutes),
                open_price=_num(r[ix["open_price"]]), close_price=_num(r[ix["close_price"]]),
                sl=opt["sl"] or None, tp=opt["tp"] or None,
                net=round(opt["profit"] + opt["commission"] + opt["swap"] + opt["taxes"], 2),
            )
        except (ValueError, TypeError):
            bad += 1
            continue
        if t.lots <= 0 or t.open_price <= 0 or t.close_price <= 0 or t.close_ts < t.open_ts:
            bad += 1
            continue
        t.ticket = t.ticket or f"{t.open_ts}-{t.close_ts}-{t.direction}-{t.lots}-{t.open_price}"
        out.append(t)
    if ix is None:
        raise ValueError("No trade table was found. The file needs symbol, type, volume, open and close time, open and close price, and profit.")
    return out, {"gold": len(out), "other_symbols": other, "unreadable": bad}


def session(ts: int) -> str:
    h = datetime.fromtimestamp(ts, UTC).hour
    return "Asia" if h >= 22 or h < 7 else "London" if h < 12 else "London and New York" if h < 16 else "New York"


def _r(t: Any) -> float | None:
    """R from price. Only when the recorded stop is on the losing side of the entry."""
    if t.sl is None or t.direction * (t.open_price - t.sl) <= 0:
        return None
    return t.direction * (t.close_price - t.open_price) / abs(t.open_price - t.sl)


def _at(r: Result | None, ts: int) -> int | None:
    """Index of the last candle closed by ts, or None when the trade is outside stored history."""
    if r is None:
        return None
    step = TF_SECONDS[r.tf]
    i = bisect_right([k.ts for k in r.candles], ts - step) - 1
    return i if i >= 60 and ts - (r.candles[i].ts + step) < 4 * step else None


def analyse(trades: Sequence[Any], results: dict[str, Result]) -> dict:
    ts = sorted(trades, key=lambda t: t.close_ts)
    if not ts:
        return {"n": 0}
    rows = []
    five, high = results.get("5m"), results.get("4h") or results.get("1h")
    order = sorted(ts, key=lambda t: t.open_ts)
    for t in order:
        i, j = _at(five, t.open_ts), _at(high, t.open_ts)
        trend = high.structure.trend_at[j] if high and j is not None else None
        match = None
        if five and i is not None:
            near = [s for s in five.setups if i - 6 <= s.known <= i and s.direction == t.direction]
            best = max(near, key=lambda s: (s.grade == "A+", s.known), default=None)
            match = f"{best.grade} {best.strategy.replace('_', ' ')}" if best else "No lecture setup"
        mae = mfe = None
        if five and i is not None:
            held = [k for k in five.candles[i:] if k.ts + 300 > t.open_ts and k.ts < t.close_ts]
            if held:
                mfe = max(0.0, max(t.direction * ((k.h if t.direction > 0 else k.l) - t.open_price) for k in held))
                mae = max(0.0, max(t.direction * (t.open_price - (k.l if t.direction > 0 else k.h)) for k in held))
        closed = [x for x in ts if x.close_ts <= t.open_ts]
        prev = closed[-1] if closed else None
        rows.append({
            "id": getattr(t, "id", None), "ticket": t.ticket, "direction": t.direction, "lots": t.lots, "open_ts": t.open_ts, "close_ts": t.close_ts,
            "open_price": t.open_price, "close_price": t.close_price, "sl": t.sl, "tp": t.tp, "net": t.net, "r": _r(t),
            "minutes": (t.close_ts - t.open_ts) / 60, "session": session(t.open_ts),
            "trend": None if trend is None else "With 4h trend" if trend == t.direction else "Against 4h trend" if trend else "No 4h trend",
            "setup": match, "mae": mae, "mfe": mfe, "note": getattr(t, "note", ""),
            "after": None if prev is None else "After a loss" if prev.net < 0 else "After a win",
            "size_change": None if prev is None or prev.lots <= 0 else t.lots / prev.lots,
        })
    by_close = sorted(rows, key=lambda x: x["close_ts"])
    net = [x["net"] for x in by_close]
    rs = [x["r"] for x in by_close if x["r"] is not None]

    def group(key: str) -> list[dict]:
        g: dict[str, list[float]] = defaultdict(list)
        for x in by_close:
            if x[key] is not None:
                g[x[key]].append(x["net"])
        return [{"name": k, **summarise(v)} for k, v in sorted(g.items(), key=lambda kv: -sum(kv[1]))]

    equity, e = [], 0.0
    for x in by_close:
        e += x["net"]
        equity.append({"ts": x["close_ts"], "value": round(e, 2)})
    return {
        "n": len(rows), "money": summarise(net), "total": round(sum(net), 2),
        "r": summarise(rs) if rs else None, "with_stop": sum(x["sl"] is not None for x in rows),
        "covered": sum(x["setup"] is not None for x in rows), "equity": equity,
        "groups": {"Session": group("session"), "4h trend": group("trend"), "Lecture setup": group("setup"), "Previous trade": group("after")},
        "findings": _findings(rows), "trades": sorted(rows, key=lambda x: -x["open_ts"]),
        "note": "Groups are exploratory. When many slices are compared, some look good or bad by luck alone. "
                f"Anything under {MIN_SAMPLE} trades is marked as too few.",
    }


def _findings(rows: list[dict]) -> list[dict]:
    """Behaviour checks backed by research on retail traders, measured on this account only."""
    out: list[dict] = []
    med = lambda v: sorted(v)[len(v) // 2]
    win, loss = [x for x in rows if x["net"] > 0], [x for x in rows if x["net"] < 0]
    add = lambda level, title, text: out.append({"level": level, "title": title, "text": text})
    if len(win) >= 5 and len(loss) >= 5:
        aw, al = sum(x["net"] for x in win) / len(win), -sum(x["net"] for x in loss) / len(loss)
        need = al / (al + aw)
        lo, hi = wilson(len(win), len(win) + len(loss))
        have = len(win) / (len(win) + len(loss))
        level = "warn" if have < need else "good"
        add(level, "Average win against average loss",
            f"The average win is {aw:.2f} and the average loss is {al:.2f}. That needs a win rate of {need:.0%} to break even; "
            f"yours is {have:.0%} (plausible range {lo:.0%} to {hi:.0%}).")
        hw, hl = med([x["minutes"] for x in win]), med([x["minutes"] for x in loss])
        if hl > 1.5 * hw:
            add("warn", "Losing trades are held longer", f"A typical loser stays open {hl:.0f} minutes and a typical winner {hw:.0f}. Cutting winners and holding losers is one of the best-documented retail mistakes.")
    n = len(rows)
    missing = sum(x["sl"] is None for x in rows)
    if missing:
        add("warn" if missing / n > 0.1 else "info", "Trades without a recorded stop loss", f"{missing} of {n} trades have no stop in the export. Some brokers drop the stop when a trade closes, so check a few by hand.")
    up = [x for x in rows if x["after"] == "After a loss" and x["size_change"] is not None]
    if len(up) >= 10:
        k = sum(x["size_change"] > 1.2 for x in up)
        wins_after = [x for x in rows if x["after"] == "After a win" and x["size_change"] is not None]
        k2 = sum(x["size_change"] > 1.2 for x in wins_after)
        rate, rate2 = k / len(up), k2 / len(wins_after) if wins_after else 0
        if rate > 0.2 and rate > 1.3 * rate2:
            add("warn", "Size goes up after losses", f"{rate:.0%} of trades taken after a loss were more than 20% larger than the one before, against {rate2:.0%} after a win.")
    ag = [x for x in rows if x["trend"] == "Against 4h trend"]
    if len(ag) >= 5:
        add("info", "Trades against the 4-hour structure", f"{len(ag)} trades went against the 4-hour trend, with a net result of {sum(x['net'] for x in ag):.2f}. The lectures trade with it unless liquidity was swept.")
    none = [x for x in rows if x["setup"] == "No lecture setup"]
    known = [x for x in rows if x["setup"]]
    if len(known) >= 5:
        add("info", "Trades matching a lecture setup", f"{len(known) - len(none)} of the {len(known)} trades covered by stored candles were opened within 30 minutes of a setup this app detects in the same direction.")
    days: dict[str, list[dict]] = defaultdict(list)
    for x in rows:
        days[datetime.fromtimestamp(x["open_ts"], UTC).date().isoformat()].append(x)
    counts = [len(v) for v in days.values()]
    typical = med(counts)
    busy = [v for v in days.values() if len(v) >= max(5, 2 * typical)]
    if busy:
        add("info", "Heavy trading days", f"On {len(busy)} days you opened at least twice your usual {typical} trades. Those days net {sum(x['net'] for v in busy for x in v):.2f} in total.")
    total_loss = -sum(x["net"] for x in loss)
    if len(loss) >= 5:
        worst = max(-x["net"] for x in loss)
        if worst > 0.3 * total_loss:
            add("warn", "One loss dominates", f"Your largest loss, {worst:.2f}, is {worst / total_loss:.0%} of everything you lost.")
    return out

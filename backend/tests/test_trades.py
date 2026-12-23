import io

import pytest
from openpyxl import Workbook

from app.risk import RiskIn, size
from app.trades import analyse, parse

HEAD = ["Time", "Position", "Symbol", "Type", "Volume", "Price", "S / L", "T / P", "Time", "Price", "Commission", "Swap", "Profit"]
ROWS = [
    ["2026.06.01 10:00:00", "101", "XAUUSD.m", "buy", "0.10", "3 650.00", "3 645.00", "3 660.00", "2026.06.01 11:00:00", "3 655.00", "-0.70", "0.00", "50.00"],
    ["2026.06.01 12:00:00", "102", "EURUSD", "sell", "0.10", "1.1", "", "", "2026.06.01 13:00:00", "1.2", "0", "0", "-10"],
    ["2026.06.02 10:00:00", "103", "XAUUSD.m", "sell", "0.20", "3 650.00", "", "", "2026.06.02 10:30:00", "3 652.00", "-1.40", "-0.10", "-40.00"],
]


def html(encoding):
    cell = lambda r: "".join(f"<td>{c}</td>" for c in r[:4]) + '<td class="hidden" colspan="8">sl 3645</td>' + "".join(f"<td>{c}</td>" for c in r[4:])
    t = "<table><tr><th>Positions</th></tr><tr>" + "".join(f"<td><b>{h}</b></td>" for h in HEAD) + "</tr>" + "".join(f"<tr>{cell(r)}</tr>" for r in ROWS)
    t += "<tr><th>Orders</th></tr><tr>" + "".join(f"<td>{h}</td>" for h in HEAD) + "</tr>" + f"<tr>{cell(ROWS[0])}</tr></table>"
    return t.encode(encoding)


@pytest.mark.parametrize("enc", ["utf-8", "utf-16"])
def test_metatrader_html(enc):
    ts, info = parse("report.html", html(enc), 180)
    assert info == {"gold": 2, "other_symbols": 1, "unreadable": 0}
    a, b = ts
    assert (a.direction, a.lots, a.open_price, a.sl, a.net) == (1, 0.10, 3650.0, 3645.0, 49.3)
    assert a.open_ts == 1780297200  # 10:00 at UTC+3 is 07:00 UTC
    assert b.sl is None and b.net == -41.5


def test_metatrader_xlsx():
    wb = Workbook()
    for r in [["Trade History Report"], HEAD, *ROWS, ["Orders"], HEAD, ROWS[0]]:
        wb.active.append(r)
    f = io.BytesIO()
    wb.save(f)
    ts, info = parse("report.xlsx", f.getvalue(), 0)
    assert info["gold"] == 2 and ts[0].net == 49.3


def test_generic_csv_and_bad_files():
    ts, info = parse("t.csv", b"symbol,type,volume,open time,close time,open price,close price,profit\nXAUUSD,buy,1,2026-06-01T10:00:00Z,2026-06-01 11:00,3650,3649,-100\nXAUUSD,buy,1,x,y,1,1,1\n", 0)
    assert info == {"gold": 1, "other_symbols": 0, "unreadable": 1} and ts[0].net == -100
    with pytest.raises(ValueError, match="No trade table"):
        parse("x.csv", b"a,b\n1,2\n", 0)
    with pytest.raises(ValueError, match="could not be opened"):
        parse("x.xlsx", b"PK\x03\x04broken", 0)


def test_analysis_numbers():
    ts, _ = parse("report.html", html("utf-8"), 180)
    r = analyse(ts, {})
    assert r["n"] == 2 and r["total"] == 7.8 and r["r"]["n"] == 1 and r["r"]["expectancy"] == 1.0
    assert r["money"]["verdict"] == "Too few examples" and r["covered"] == 0


def test_position_size():
    x = size(RiskIn(balance=10_000, risk_pct=1, entry=3650, stop=3645, targets=[3660], cost=0.3), None, None)
    assert x["lots"] == 0.18 and x["loss"] == 95.4 and x["loss"] <= x["budget"] and x["stop_pips"] == 50
    assert x["targets"][0]["rr"] == 1.83
    with pytest.raises(ValueError, match="opposite side"):
        RiskIn(balance=1, risk_pct=1, entry=3650, stop=3645, targets=[3640])

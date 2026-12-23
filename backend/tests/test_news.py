"""The calendar must never invent an event, and reactions must never read as a forecast."""
from __future__ import annotations

import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.engine.candle import Candle
from app.market.provider import ProviderError
from app.news import reactions as react
from app.news import service as news
from app.news import sources as src

NY = ZoneInfo("America/New_York")

ICS = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nMETHOD:PUBLISH\r\n"
    "BEGIN:VEVENT\r\nSEQUENCE:0\r\nUID:a\r\nDTSTART;TZID=US-Eastern:20270113T083000\r\nDURATION:PT0M\r\n"
    "SUMMARY:Consumer Price Index for December 2026\r\nLOCATION:Washington\\, DC\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:b\r\nDTSTART;TZID=US-Eastern:20270206T083000\r\nSUMMARY:Union Members for 2026\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:c\r\nDTSTART:20270301\r\nSUMMARY:Employment Situation \r\n for February 2027\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:d\r\nSUMMARY:No start, must be dropped\r\nEND:VEVENT\r\n"
    "END:VCALENDAR"
)


def test_ics_is_parsed_with_its_own_times():
    out = src.parse_ics(ICS, "BLS", "u")
    assert [e.title for e in out] == ["Consumer Price Index for December 2026", "Union Members for 2026", "Employment Situation for February 2027"]
    assert datetime.fromtimestamp(out[0].ts, NY) == datetime(2027, 1, 13, 8, 30, tzinfo=NY)
    assert [e.importance for e in out] == ["high", "low", "high"]
    assert out[0].source == "BLS"


def test_a_folded_line_keeps_its_space():
    assert "Situation for" in src.parse_ics(ICS, "s", "u")[2].title


def test_rubbish_is_dropped_not_guessed():
    assert src.parse_ics("BEGIN:VEVENT\nDTSTART:not-a-date\nSUMMARY:x\nEND:VEVENT", "s", "u") == []


def test_family_groups_the_same_release():
    assert src.family("Consumer Price Index for December 2026") == "Consumer Price Index"
    assert src.family("FOMC statement (from a schedule shipped with this app, check the link)") == "FOMC statement"


def test_fomc_reads_the_fed_page(monkeypatch):
    html = '<div>2027 FOMC Meetings</div><table><tr><td>January</td><td>26-27</td></tr><tr><td>March 16-17*</td></tr></table>'
    monkeypatch.setattr(src, "_get", lambda *a: html)
    out = src.fomc()
    assert len(out) == 2
    assert datetime.fromtimestamp(out[0].ts, NY) == datetime(2027, 1, 27, 14, 0, tzinfo=NY)
    assert all(e.importance == "high" and "shipped" not in e.title for e in out)


def test_fomc_falls_back_and_says_so(monkeypatch):
    def boom(*a):
        raise ProviderError("down")

    monkeypatch.setattr(src, "_get", boom)
    out = src.fomc(datetime(2027, 1, 1, tzinfo=NY))
    assert len(out) == len(src.FALLBACK_2027)
    assert all("shipped with this app" in e.title for e in out)


def test_one_broken_source_never_hides_the_others(monkeypatch):
    good = src.Event(int(time.time()), "Consumer Price Index", "BLS", "u", "high")

    def boom():
        raise ProviderError("The Federal Reserve calendar could not be reached")

    monkeypatch.setattr(src, "SOURCES", {"bls": lambda: [good], "fomc": boom})
    events, problems = src.fetch_all()
    assert [e.title for e in events] == ["Consumer Price Index"]
    assert problems and "Federal Reserve" in problems[0]


def test_a_source_that_changed_shape_is_reported_not_crashed(monkeypatch):
    monkeypatch.setattr(src, "SOURCES", {"bls": lambda: 1 / 0})
    events, problems = src.fetch_all()
    assert events == []
    assert "may have changed shape" in problems[0]


# --- reactions ---
def walk(n: int, start: int, step: int = 300) -> list[Candle]:
    cs, p = [], 2000.0
    for i in range(n):
        cs.append(Candle(start + i * step, p, p + 1, p - 1, p + 0.2))
        p += 0.2
    return cs


def test_a_release_outside_the_candles_is_skipped():
    cs = walk(60, 1_700_000_000)
    assert react.measure(cs, "5m", [(1, "old"), (9_000_000_000, "far away")]) == []


def test_a_measured_release_reports_what_happened():
    cs = walk(60, 1_700_000_000)
    i = 20
    for j in range(i, i + 4):  # a jump right after the release
        c = cs[j]
        cs[j] = Candle(c.ts, c.o, c.o + 12, c.l, c.o + 10)
    out = react.measure(cs, "5m", [(cs[i].ts, "Consumer Price Index for May")])
    assert len(out) == 1
    one = out[0]
    assert one.direction == "up"
    assert one.after_range > one.before_range
    assert one.move > 0


def test_too_few_releases_claims_nothing():
    s = react.summarise([], "5m")
    assert s["enough"] is False and "too few" in s["note"]
    assert "typical_range_after" not in s


def test_a_summary_says_it_is_a_record_not_a_forecast():
    cs = walk(400, 1_700_000_000)
    evs = [(cs[i].ts, "Consumer Price Index") for i in range(10, 300, 40)]
    s = react.summarise(react.measure(cs, "5m", evs), "5m")
    assert s["enough"] is True and s["events"] >= react.MIN_EVENTS
    assert s["up"] + s["down"] + s["flat"] == s["events"]
    assert "not what will happen next" in s["note"]


# --- storing ---
def test_refresh_keeps_the_old_calendar_when_a_source_fails(db, monkeypatch):
    e = src.Event(1_800_000_000, "Consumer Price Index for May 2027", "BLS", "u", "high")
    monkeypatch.setattr(news, "fetch_all", lambda: ([e], []))
    assert news.refresh(db, force=True) == []
    monkeypatch.setattr(news, "fetch_all", lambda: ([], ["The BLS release schedule could not be reached"]))
    problems = news.refresh(db, force=True)
    assert problems and news.load(db, 0, 2_000_000_000)[0].title == e.title


def test_refetching_the_same_event_does_not_duplicate_it(db, monkeypatch):
    e = src.Event(1_800_000_000, "Consumer Price Index for May 2027", "BLS", "u", "high")
    monkeypatch.setattr(news, "fetch_all", lambda: ([e], []))
    news.refresh(db, force=True)
    news.refresh(db, force=True)
    assert len(news.load(db, 0, 2_000_000_000)) == 1


def test_a_recent_calendar_is_not_refetched(db, monkeypatch):
    e = src.Event(1_800_000_000, "Producer Price Index for May 2027", "BLS", "u", "medium")
    monkeypatch.setattr(news, "fetch_all", lambda: ([e], []))
    news.refresh(db, force=True)
    calls = []
    monkeypatch.setattr(news, "fetch_all", lambda: (calls.append(1), ([], []))[1])
    assert news.refresh(db) == []
    assert calls == []


@pytest.mark.usefixtures("filled")
def test_the_route_shows_sources_and_never_a_forecast(client, monkeypatch):
    monkeypatch.setattr(news, "fetch_all", lambda: ([src.Event(1_800_000_000, "Consumer Price Index for May 2027", "US Bureau of Labor Statistics", "https://www.bls.gov/schedule/news_release/", "high")], []))
    r = client.get("/api/news/5m")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["sources"] and all(s["url"].startswith("https://") for s in out["sources"])
    for e in out["upcoming"] + out["recent"]:
        assert e["source"] and e["url"]
    for g in out["reactions"]:
        assert "not what will happen next" in g["note"] or "too few" in g["note"]

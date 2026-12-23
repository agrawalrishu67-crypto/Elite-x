"""Where scheduled events come from.

Only official publishers, so every event carries the name and link of the body that set it.
A source either answers or says why it could not; nothing here invents a date.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from ..market.provider import ProviderError

NY = ZoneInfo("America/New_York")
TIMEOUT = 20

# Releases that have moved the gold price in the past. Everything else is kept but marked low.
HIGH = ("consumer price index", "employment situation", "producer price index", "fomc", "federal open market committee")
MEDIUM = ("jolts", "job openings", "real earnings", "import and export", "employment cost", "productivity")


@dataclass(frozen=True, slots=True)
class Event:
    ts: int  # when the release happens, unix seconds UTC
    title: str
    source: str
    url: str
    importance: str  # high | medium | low

    @property
    def key(self) -> str:
        return f"{self.ts}:{self.title[:80]}"


def rank(title: str) -> str:
    low = title.lower()
    if any(w in low for w in HIGH):
        return "high"
    return "medium" if any(w in low for w in MEDIUM) else "low"


def _get(url: str, what: str) -> str:
    try:
        r = httpx.get(url, timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": "elite-x/1.0"})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise ProviderError(f"{what} could not be reached: {type(e).__name__}. The calendar may be out of date.") from e
    return r.text


def unfold(ics: str) -> list[str]:
    """iCalendar wraps long lines with a leading space on the next line."""
    out: list[str] = []
    for line in ics.replace("\r\n", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def parse_ics(ics: str, source: str, url: str) -> list[Event]:
    """Every VEVENT with a start and a summary. Times without a zone are read as New York, as BLS publishes them."""
    out, cur = [], {}
    for line in unfold(ics):
        name, _, value = line.partition(":")
        key = name.split(";")[0].upper()
        if key == "BEGIN" and value.strip().upper() == "VEVENT":
            cur = {}
        elif key == "END" and value.strip().upper() == "VEVENT" and cur.get("DTSTART") and cur.get("SUMMARY"):
            raw = cur["DTSTART"].strip()
            try:
                if raw.endswith("Z"):
                    d = datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
                elif "T" in raw:
                    d = datetime.strptime(raw, "%Y%m%dT%H%M%S").replace(tzinfo=NY)
                else:
                    d = datetime.strptime(raw, "%Y%m%d").replace(hour=8, minute=30, tzinfo=NY)
            except ValueError:
                continue
            title = cur["SUMMARY"].replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
            out.append(Event(int(d.timestamp()), title, source, url, rank(title)))
            cur = {}
        elif key in ("DTSTART", "SUMMARY"):
            cur[key] = value
    return out


BLS_URL = "https://www.bls.gov/schedule/news_release/bls.ics"
BLS_PAGE = "https://www.bls.gov/schedule/news_release/"


def bls() -> list[Event]:
    """US Bureau of Labor Statistics: CPI, PPI, the Employment Situation and the rest."""
    return parse_ics(_get(BLS_URL, "The BLS release schedule"), "US Bureau of Labor Statistics", BLS_PAGE)


FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
# "January 26-27" inside a year panel, which is how the Fed writes its own calendar
MEETING = re.compile(r"(" + "|".join(MONTHS) + r")\s*(\d{1,2})\s*[-–]\s*(\d{1,2})")
YEAR = re.compile(r"panel-heading[^>]*>\s*(\d{4})\s+FOMC Meetings|>\s*(\d{4})\s+FOMC Meetings", re.IGNORECASE)

# Checked against federalreserve.gov on 23 December 2026. Used only when the page cannot be read.
FALLBACK_2027 = [("January", 27), ("March", 17), ("April", 28), ("June", 9), ("July", 28), ("September", 15), ("October", 27), ("November", 17)]


def _fomc_event(year: int, month: str, day: int, shipped: bool) -> Event:
    # the statement comes out at 14:00 New York on the second day
    d = datetime(year, MONTHS.index(month) + 1, day, 14, 0, tzinfo=NY)
    note = " (from a schedule shipped with this app, check the link)" if shipped else ""
    return Event(int(d.timestamp()), f"FOMC statement{note}", "US Federal Reserve", FOMC_URL, "high")


def fomc(now: datetime | None = None) -> list[Event]:
    """Meeting dates from the Fed's own calendar page. Its statement lands at 14:00 New York on the last day."""
    now = now or datetime.now(NY)
    try:
        html = _get(FOMC_URL, "The Federal Reserve calendar")
    except ProviderError:
        return [_fomc_event(now.year + (0 if now.month < 12 else 1), m, d, True) for m, d in FALLBACK_2027]
    text = re.sub(r"<[^>]+>", " ", html)  # the dates sit across table cells
    out, year = [], None
    for part in re.split(r"(\d{4})\s+FOMC Meetings", text)[1:]:
        if part.strip().isdigit():
            year = int(part)
            continue
        if year is None:
            continue
        for month, _first, last in MEETING.findall(part):
            out.append(_fomc_event(year, month, int(last), False))
    return out


SOURCES = {"bls": bls, "fomc": fomc}


def fetch_all() -> tuple[list[Event], list[str]]:
    """Every source. One failing source never hides the others."""
    events, problems = [], []
    for name, fn in SOURCES.items():
        try:
            events.extend(fn())
        except ProviderError as e:
            problems.append(str(e))
        except Exception as e:  # noqa: BLE001 - a changed page shape must not take the app down
            problems.append(f"The {name.upper()} calendar could not be read ({type(e).__name__}). It may have changed shape.")
    cutoff = int((datetime.now(UTC) - timedelta(days=400)).timestamp())
    return [e for e in events if e.ts > cutoff], problems


def family(title: str) -> str:
    """The release, without the month it covers, so the same release groups together."""
    cut = title.split(" for ")[0].split(" (")[0].strip()
    return cut[:60] or title[:60]

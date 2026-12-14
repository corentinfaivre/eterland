"""Read events from iCloud (CalDAV) and from the ENT timetable link (iCal). Read-only."""
from __future__ import annotations

import logging
import time as time_module
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events

log = logging.getLogger(__name__)
ICLOUD_URL = "https://caldav.icloud.com/"


@dataclass(frozen=True)
class Event:
    uid: str
    calendar: str
    title: str
    start: datetime
    end: datetime
    location: str
    all_day: bool
    source: str  # "icloud" | "ent"

    @property
    def day(self) -> date:
        return self.start.date()


def _to_datetime(value, tz: ZoneInfo) -> tuple[datetime, bool]:
    """icalendar DTSTART/DTEND value -> (aware datetime in tz, is_all_day)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz), False
    return datetime.combine(value, time(0, 0), tzinfo=tz), True


def component_to_event(component, calendar: str, source: str, tz: ZoneInfo) -> Event | None:
    if component.name != "VEVENT" or "DTSTART" not in component:
        return None
    start, all_day = _to_datetime(component.decoded("DTSTART"), tz)
    if "DTEND" in component:
        end, _ = _to_datetime(component.decoded("DTEND"), tz)
    elif "DURATION" in component:
        end = start + component.decoded("DURATION")
    else:
        end = start + (timedelta(days=1) if all_day else timedelta(hours=1))
    return Event(
        uid=str(component.get("UID", "")),
        calendar=calendar,
        title=str(component.get("SUMMARY", "")).strip(),
        start=start,
        end=end,
        location=str(component.get("LOCATION", "")).strip(),
        all_day=all_day,
        source=source,
    )


class NotACalendar(ValueError):
    pass


def parse_ics(text: str | bytes, calendar: str, start: date, end: date, tz: ZoneInfo,
              source: str = "ent") -> list[Event]:
    raw = text.decode("utf-8", errors="replace") if isinstance(text, bytes) else text
    if not raw.lstrip("\ufeff \r\n").upper().startswith("BEGIN:VCALENDAR"):
        snippet = " ".join(raw[:80].split())
        raise NotACalendar(f"the link does not return an iCal calendar (starts with: {snippet!r})")
    cal = icalendar.Calendar.from_ical(raw)
    events = []
    for component in recurring_ical_events.of(cal).between(start, end):
        event = component_to_event(component, calendar, source, tz)
        if event:
            events.append(event)
    return events


RETRYABLE = {408, 425, 429, 500, 502, 503, 504}


def fetch_ics(url: str, calendar: str, start: date, end: date, tz: ZoneInfo,
              attempts: int = 6, pause: float = 2.0) -> list[Event]:
    """ADE answers 408 to about half the requests at random (tested 2026-12-04):
    retry with a fresh connection and session each time."""
    headers = {"User-Agent": "Eterland/1.0 (calendar client)", "Accept": "text/calendar, */*;q=0.5"}
    for attempt in range(1, attempts + 1):
        with httpx.Client(timeout=60, follow_redirects=True, headers=headers) as client:
            response = client.get(url)
        if response.status_code in RETRYABLE and attempt < attempts:
            log.info("ENT answered %s, retry %d/%d", response.status_code, attempt, attempts - 1)
            time_module.sleep(pause * attempt)
            continue
        response.raise_for_status()
        return parse_ics(response.content, calendar, start, end, tz)
    raise RuntimeError("unreachable")


def fetch_icloud(username: str, password: str, start: date, end: date, tz: ZoneInfo,
                 exclude: set[str]) -> tuple[list[Event], list[str]]:
    """All iCloud calendars except `exclude`. Returns (events, calendar names seen)."""
    import caldav  # imported here: only needed when iCloud is configured

    events: list[Event] = []
    names: list[str] = []
    with caldav.DAVClient(url=ICLOUD_URL, username=username, password=password) as client:
        for cal in client.principal().calendars():
            name = (cal.get_display_name() or "").strip()
            names.append(name)
            if name in exclude:
                continue
            try:
                results = cal.search(
                    start=datetime.combine(start, time(0, 0), tzinfo=tz),
                    end=datetime.combine(end, time(0, 0), tzinfo=tz),
                    event=True, expand=True,
                )
            except Exception:
                log.warning("could not read calendar %r", name, exc_info=True)
                continue
            for obj in results:
                for component in obj.icalendar_instance.walk("VEVENT"):
                    event = component_to_event(component, name, "icloud", tz)
                    if event:
                        events.append(event)
    return events, names


# ---------------------------------------------------------------------- writes (MCP tools only)
def _find_calendar(principal, name: str):
    for cal in principal.calendars():
        if (cal.get_display_name() or "").strip() == name:
            return cal
    raise ValueError(f"calendar {name!r} not found in iCloud")


def build_vevent(title: str, start: datetime, end: datetime, location: str = "", uid: str | None = None) -> tuple[str, str]:
    import uuid

    uid = uid or f"eterland-{uuid.uuid4()}"
    cal = icalendar.Calendar()
    cal.add("prodid", "-//Eterland//FR")
    cal.add("version", "2.0")
    event = icalendar.Event()
    event.add("uid", uid)
    event.add("summary", title)
    event.add("dtstart", start)
    event.add("dtend", end)
    event.add("dtstamp", datetime.now(start.tzinfo))
    if location:
        event.add("location", location)
    cal.add_component(event)
    cal.add_missing_timezones()  # VTIMEZONE for Europe/Paris, required by strict CalDAV servers
    return uid, cal.to_ical().decode()


def create_icloud_event(username: str, password: str, calendar: str, title: str, start: datetime,
                        end: datetime, location: str = "") -> str:
    import caldav

    uid, ical = build_vevent(title, start, end, location)
    with caldav.DAVClient(url=ICLOUD_URL, username=username, password=password) as client:
        _find_calendar(client.principal(), calendar).add_event(ical)
    return uid


def delete_icloud_event(username: str, password: str, calendar: str, uid: str) -> None:
    import caldav

    with caldav.DAVClient(url=ICLOUD_URL, username=username, password=password) as client:
        _find_calendar(client.principal(), calendar).get_event_by_uid(uid).delete()

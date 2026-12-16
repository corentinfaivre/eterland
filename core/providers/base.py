"""What every calendar provider speaks: calendars, events (masters, not expanded), and the writes.

A provider is an adapter (iCloud, any CalDAV server, Google, an iCal link…). The rest of Eterland only sees
`RemoteCalendar` and `RemoteEvent`, so adding a provider never changes the pages or the sync.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

import icalendar


class ProviderError(RuntimeError):
    """Shown to the user as is: French, short, no secret in it."""


@dataclass(frozen=True)
class RemoteCalendar:
    remote_id: str       # URL (CalDAV) or id (Google)
    name: str
    color: str | None = None
    writable: bool = True


@dataclass
class RemoteEvent:
    uid: str
    title: str
    start: datetime      # aware; all-day: midnight
    end: datetime        # exclusive
    all_day: bool = False
    location: str = ""
    notes: str = ""
    repeat: str = "never"          # Eterland's words (never, daily, weekdays, weekly, biweekly, monthly, yearly)
    skips: list[str] = field(default_factory=list)   # dates of a repeating event removed one by one
    complex_rule: bool = False     # a rule Eterland cannot edit (BYSETPOS, COUNT…): kept read-only
    etag: str = ""                 # fingerprint of the remote version
    href: str = ""                 # where the provider keeps it (CalDAV URL, Google id)
    modified: datetime | None = None


class CalendarProvider(Protocol):
    kind: str
    read_only: bool

    def calendars(self) -> list[RemoteCalendar]: ...
    def events(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[RemoteEvent]: ...
    def create(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent: ...
    def update(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent: ...
    def delete(self, cal: RemoteCalendar, event: RemoteEvent) -> None: ...


# ---------------------------------------------------------------------- repeat <-> RRULE
WEEKDAYS = ["MO", "TU", "WE", "TH", "FR"]
_TO_RULE = {"daily": {"FREQ": "DAILY"}, "weekdays": {"FREQ": "WEEKLY", "BYDAY": WEEKDAYS},
            "weekly": {"FREQ": "WEEKLY"}, "biweekly": {"FREQ": "WEEKLY", "INTERVAL": 2},
            "monthly": {"FREQ": "MONTHLY"}, "yearly": {"FREQ": "YEARLY"}}


def rule_for(repeat: str) -> dict | None:
    return dict(_TO_RULE[repeat]) if repeat in _TO_RULE else None


def repeat_from_rule(rule: dict | None) -> tuple[str, bool]:
    """(repeat, complex). Rules Eterland has no word for are 'complex': shown, not editable here."""
    if not rule:
        return "never", False
    rule = {k.upper(): v for k, v in rule.items()}
    freq = str(_one(rule.pop("FREQ", ""))).upper()
    interval = int(_one(rule.pop("INTERVAL", 1)) or 1)
    byday = sorted(str(d).upper() for d in (rule.pop("BYDAY", None) or []))
    rule.pop("WKST", None)
    if rule:                                       # UNTIL, COUNT, BYMONTHDAY… : not ours
        return "never", True
    if freq == "WEEKLY" and byday == sorted(WEEKDAYS) and interval == 1:
        return "weekdays", False
    if byday and len(byday) > 1:
        return "never", True
    simple = {("DAILY", 1): "daily", ("WEEKLY", 1): "weekly", ("WEEKLY", 2): "biweekly", ("MONTHLY", 1): "monthly",
              ("YEARLY", 1): "yearly"}
    if (freq, interval) in simple:
        return simple[(freq, interval)], False
    return "never", True


def _one(value):
    return value[0] if isinstance(value, list) and value else value


# ---------------------------------------------------------------------- iCalendar <-> RemoteEvent
def _when(value, tz: ZoneInfo) -> tuple[datetime, bool]:
    if isinstance(value, datetime):
        return (value.replace(tzinfo=tz) if value.tzinfo is None else value).astimezone(tz), False
    return datetime.combine(value, time(0, 0), tzinfo=tz), True


def from_vevent(component, tz: ZoneInfo) -> RemoteEvent | None:
    """The master VEVENT of a calendar object (occurrence overrides, RECURRENCE-ID, are skipped)."""
    if component.name != "VEVENT" or "DTSTART" not in component or "RECURRENCE-ID" in component:
        return None
    start, all_day = _when(component.decoded("DTSTART"), tz)
    if "DTEND" in component:
        end, _ = _when(component.decoded("DTEND"), tz)
    elif "DURATION" in component:
        end = start + component.decoded("DURATION")
    else:
        end = start + (timedelta(days=1) if all_day else timedelta(hours=1))
    rrule = component.get("RRULE")
    repeat, complex_rule = repeat_from_rule(dict(rrule) if rrule else None)
    skips: list[str] = []
    for ex in component.get("EXDATE", []) if isinstance(component.get("EXDATE"), list) else \
            ([component.get("EXDATE")] if component.get("EXDATE") else []):
        for d in ex.dts:
            skips.append((d.dt if isinstance(d.dt, date) and not isinstance(d.dt, datetime)
                          else _when(d.dt, tz)[0].date()).isoformat())
    modified = component.get("LAST-MODIFIED") or component.get("DTSTAMP")
    return RemoteEvent(
        uid=str(component.get("UID", "")), title=str(component.get("SUMMARY", "")).strip(), start=start, end=end,
        all_day=all_day, location=str(component.get("LOCATION", "")).strip(),
        notes=str(component.get("DESCRIPTION", "")).strip(), repeat=repeat, skips=sorted(set(skips)),
        complex_rule=complex_rule, modified=_when(modified.dt, tz)[0] if modified else None)


def to_ical(event: RemoteEvent, tz: ZoneInfo) -> str:
    cal = icalendar.Calendar()
    cal.add("prodid", "-//Eterland//FR")
    cal.add("version", "2.0")
    ev = icalendar.Event()
    ev.add("uid", event.uid)
    ev.add("summary", event.title)
    if event.all_day:
        ev.add("dtstart", event.start.date())
        ev.add("dtend", event.end.date())
    else:
        ev.add("dtstart", event.start.astimezone(tz))
        ev.add("dtend", event.end.astimezone(tz))
    now = datetime.now(tz)
    ev.add("dtstamp", now)
    ev.add("last-modified", now)
    if event.location:
        ev.add("location", event.location)
    if event.notes:
        ev.add("description", event.notes)
    rule = rule_for(event.repeat)
    if rule:
        ev.add("rrule", rule)
        for d in event.skips:
            day = date.fromisoformat(d)
            ev.add("exdate", day if event.all_day else datetime.combine(day, event.start.astimezone(tz).timetz()))
    cal.add_component(ev)
    if not event.all_day:
        cal.add_missing_timezones()
    return cal.to_ical().decode()


def fingerprint(text: str | bytes) -> str:
    data = text.encode() if isinstance(text, str) else text
    return hashlib.sha1(data).hexdigest()[:16]


def semantic_tag(event: RemoteEvent) -> str:
    """Fingerprint of what Eterland shows of an event. CalDAV servers rewrite the text they store (order,
    DTSTAMP…), so comparing this instead of the raw data avoids seeing a change that is not one."""
    return fingerprint("|".join(map(str, (event.title, event.start.isoformat(), event.end.isoformat(), event.all_day,
                                          event.location, event.notes, event.repeat, ",".join(event.skips)))))

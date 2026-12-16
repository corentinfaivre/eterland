"""iCal link adapter (ENT timetable, a public holidays calendar, any .ics URL): read-only."""
from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from ..calendar_source import fetch_ics
from .base import ProviderError, RemoteCalendar, RemoteEvent


class IcsProvider:
    kind = "ics"
    read_only = True

    def __init__(self, url: str, name: str):
        if not url.startswith(("https://", "http://", "webcal://")):
            raise ProviderError("le lien doit commencer par https:// ou webcal://")
        self.url = url.replace("webcal://", "https://", 1)
        self.name = name

    def calendars(self) -> list[RemoteCalendar]:
        return [RemoteCalendar(self.url, self.name, writable=False)]

    def occurrences(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo):
        return fetch_ics(self.url, cal.name, first, last, tz)

    def events(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[RemoteEvent]:
        return [RemoteEvent(uid=e.uid, title=e.title, start=e.start, end=e.end, all_day=e.all_day, location=e.location)
                for e in fetch_ics(self.url, cal.name, first, last, tz)]

    def create(self, *args, **kwargs):
        raise ProviderError("un lien iCal est en lecture seule")

    update = delete = create

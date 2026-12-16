"""CalDAV adapter: iCloud (app-specific password) and any CalDAV server (Nextcloud, Fastmail, Baïkal…)."""
from __future__ import annotations

import logging
import uuid
from contextlib import contextmanager
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from ..calendar_source import Event, component_to_event
from .base import ProviderError, RemoteCalendar, RemoteEvent, from_vevent, semantic_tag, to_ical

log = logging.getLogger(__name__)
ICLOUD_URL = "https://caldav.icloud.com/"


class CalDAVProvider:
    kind = "caldav"
    read_only = False

    def __init__(self, username: str, password: str, url: str = ICLOUD_URL):
        if not (username and password):
            raise ProviderError("identifiant ou mot de passe manquant")
        self.username, self.password, self.url = username, password, url or ICLOUD_URL

    @contextmanager
    def _principal(self):
        import caldav  # only needed when a CalDAV account is linked
        from caldav.lib.error import AuthorizationError

        try:
            with caldav.DAVClient(url=self.url, username=self.username, password=self.password) as client:
                yield client.principal()
        except AuthorizationError:
            raise ProviderError("identifiants refusés (pour iCloud : mot de passe pour app, pas celui du compte)") \
                from None

    def _calendar(self, principal, cal: RemoteCalendar):
        for c in principal.calendars():
            if str(c.url) == cal.remote_id or (c.get_display_name() or "").strip() == cal.name:
                return c
        raise ProviderError(f"calendrier « {cal.name} » introuvable")

    def calendars(self) -> list[RemoteCalendar]:
        with self._principal() as principal:
            out = []
            for c in principal.calendars():
                try:
                    if "VEVENT" not in (c.get_supported_components() or ["VEVENT"]):
                        continue           # Reminders lists, not calendars
                except Exception:  # noqa: BLE001 - some servers do not answer this
                    pass
                out.append(RemoteCalendar(str(c.url), (c.get_display_name() or "Sans nom").strip()))
            return out

    def occurrences(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[Event]:
        """Every occurrence in [first, last) (repeats expanded), for the read snapshot."""
        with self._principal() as principal:
            found = self._calendar(principal, cal).search(
                start=datetime.combine(first, time(0, 0), tzinfo=tz), end=datetime.combine(last, time(0, 0), tzinfo=tz),
                event=True, expand=True)
            return [e for obj in found for c in obj.icalendar_instance.walk("VEVENT")
                    if (e := component_to_event(c, cal.name, "icloud", tz))]

    def events(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[RemoteEvent]:
        with self._principal() as principal:
            found = self._calendar(principal, cal).search(
                start=datetime.combine(first, time(0, 0), tzinfo=tz), end=datetime.combine(last, time(0, 0), tzinfo=tz),
                event=True, expand=False)
            out = []
            for obj in found:
                for component in obj.icalendar_instance.walk("VEVENT"):
                    event = from_vevent(component, tz)
                    if event and event.uid:
                        event.etag = semantic_tag(event)
                        event.href = str(obj.url)
                        out.append(event)
                        break
            return out

    def create(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent:
        event.uid = event.uid or f"eterland-{uuid.uuid4()}"
        data = to_ical(event, tz)
        with self._principal() as principal:
            obj = self._calendar(principal, cal).save_event(data)
        event.href, event.etag = str(obj.url), semantic_tag(event)
        return event

    def update(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent:
        data = to_ical(event, tz)
        with self._principal() as principal:
            obj = self._calendar(principal, cal).event_by_uid(event.uid)
            obj.data = data
            obj.save()
        event.etag = semantic_tag(event)
        return event

    def delete(self, cal: RemoteCalendar, event: RemoteEvent) -> None:
        from caldav.lib.error import NotFoundError

        with self._principal() as principal:
            try:
                self._calendar(principal, cal).event_by_uid(event.uid).delete()
            except NotFoundError:
                pass               # already gone: that is what we wanted

"""Google adapter: one OAuth connection (done once in Réglages) for Calendar, Gmail (mail.py) and Drive (files.py).

Each person uses their own OAuth client (Google Cloud console, type "Web application", redirect URI
https://<your domain>/api/settings/google/callback). Put the app in "In production": in "Testing", Google
expires the refresh token after 7 days. An unverified app shows a warning once at sign-in; that is fine for
your own account.
"""
from __future__ import annotations

import time as time_module
from datetime import date, datetime, time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from ..calendar_source import Event
from .base import ProviderError, RemoteCalendar, RemoteEvent, repeat_from_rule, rule_for

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPES = {
    "calendar": "https://www.googleapis.com/auth/calendar",
    # Iris: read, and write drafts. Google has no "drafts only" permission: core/providers/mail.py never sends.
    "mail": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose",
    # read the person's files, and change only the files Eterland made itself
    "drive": "https://www.googleapis.com/auth/drive.readonly https://www.googleapis.com/auth/drive.file",
}


def auth_url(client_id: str, redirect_uri: str, state: str, scopes: list[str]) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "state": state,
        "scope": " ".join(["openid", "email", *(SCOPES[s] for s in scopes)]), "access_type": "offline",
        "prompt": "consent", "include_granted_scopes": "true"})


def exchange(client_id: str, secret: str, redirect_uri: str, code: str, transport=None) -> dict:
    with httpx.Client(timeout=20, transport=transport) as client:
        r = client.post(TOKEN_URL, data={"code": code, "client_id": client_id, "client_secret": secret,
                                         "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    if r.status_code != 200:
        raise ProviderError(f"Google a refusé la connexion ({r.status_code})")
    tokens = r.json()
    if not tokens.get("refresh_token"):
        raise ProviderError("Google n'a pas donné d'accès durable : retire l'accès d'Eterland dans ton compte "
                            "Google (Sécurité > Applications tierces) puis reconnecte")
    return tokens


class GoogleProvider:
    kind = "google"
    read_only = False

    def __init__(self, data: dict, save=None, transport=None):
        """data: client_id, client_secret, refresh_token, access_token, expires_at. `save(data)` stores a
        refreshed access token."""
        if not data.get("refresh_token"):
            raise ProviderError("compte Google pas connecté")
        self.data, self.save, self.transport = data, save, transport

    def _token(self) -> str:
        if self.data.get("access_token") and self.data.get("expires_at", 0) > time_module.time() + 60:
            return self.data["access_token"]
        with httpx.Client(timeout=20, transport=self.transport) as client:
            r = client.post(TOKEN_URL, data={"client_id": self.data["client_id"],
                                             "client_secret": self.data["client_secret"],
                                             "refresh_token": self.data["refresh_token"],
                                             "grant_type": "refresh_token"})
        if r.status_code != 200:
            raise ProviderError("accès Google expiré ou retiré : reconnecte le compte dans Réglages")
        body = r.json()
        self.data["access_token"] = body["access_token"]
        self.data["expires_at"] = int(time_module.time()) + int(body.get("expires_in", 3600))
        if self.save:
            self.save(self.data)
        return self.data["access_token"]

    def _call(self, method: str, path: str, **kwargs) -> dict:
        with httpx.Client(base_url=API, timeout=30, transport=self.transport,
                          headers={"Authorization": f"Bearer {self._token()}"}) as client:
            r = client.request(method, path, **kwargs)
        if r.status_code in (404, 410) and method == "DELETE":
            return {}
        if r.status_code >= 400:
            raise ProviderError(f"Google Agenda a répondu {r.status_code}")
        return r.json() if r.content else {}

    def calendars(self) -> list[RemoteCalendar]:
        items = self._call("GET", "/users/me/calendarList").get("items", [])
        return [RemoteCalendar(i["id"], i.get("summaryOverride") or i.get("summary") or i["id"],
                               i.get("backgroundColor"), i.get("accessRole") in ("owner", "writer"))
                for i in items]

    def occurrences(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[Event]:
        out, token = [], None
        params = {"timeMin": datetime.combine(first, time(0, 0), tzinfo=tz).isoformat(),
                  "timeMax": datetime.combine(last, time(0, 0), tzinfo=tz).isoformat(),
                  "singleEvents": "true", "orderBy": "startTime", "maxResults": 2500}
        while True:
            body = self._call("GET", f"/calendars/{_q(cal.remote_id)}/events",
                              params={**params, **({"pageToken": token} if token else {})})
            for item in body.get("items", []):
                if item.get("status") == "cancelled" or "start" not in item:
                    continue
                start, all_day = _parse(item["start"], tz)
                end, _ = _parse(item.get("end", item["start"]), tz)
                out.append(Event(uid=item.get("recurringEventId") or item["id"], calendar=cal.name,
                                 title=(item.get("summary") or "").strip(), start=start, end=end,
                                 location=item.get("location", ""), all_day=all_day, source="google"))
            token = body.get("nextPageToken")
            if not token:
                return out

    def events(self, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo) -> list[RemoteEvent]:
        out, token = [], None
        params = {"timeMin": datetime.combine(first, time(0, 0), tzinfo=tz).isoformat(),
                  "timeMax": datetime.combine(last, time(0, 0), tzinfo=tz).isoformat(),
                  "singleEvents": "false", "maxResults": 2500}
        while True:
            body = self._call("GET", f"/calendars/{_q(cal.remote_id)}/events",
                              params={**params, **({"pageToken": token} if token else {})})
            for item in body.get("items", []):
                if item.get("status") == "cancelled" or item.get("recurringEventId"):
                    continue          # deleted, or a changed occurrence of a series (the series is enough)
                event = from_google(item, tz)
                if event:
                    out.append(event)
            token = body.get("nextPageToken")
            if not token:
                return out

    def create(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent:
        item = self._call("POST", f"/calendars/{_q(cal.remote_id)}/events", json=to_google(event, tz))
        return from_google(item, tz) or event

    def update(self, cal: RemoteCalendar, event: RemoteEvent, tz: ZoneInfo) -> RemoteEvent:
        item = self._call("PUT", f"/calendars/{_q(cal.remote_id)}/events/{_q(event.href or event.uid)}",
                          json=to_google(event, tz))
        return from_google(item, tz) or event

    def delete(self, cal: RemoteCalendar, event: RemoteEvent) -> None:
        self._call("DELETE", f"/calendars/{_q(cal.remote_id)}/events/{_q(event.href or event.uid)}")


def _q(value: str) -> str:
    from urllib.parse import quote
    return quote(value, safe="")


def _parse(when: dict, tz: ZoneInfo) -> tuple[datetime, bool]:
    if "date" in when:
        return datetime.combine(date.fromisoformat(when["date"]), time(0, 0), tzinfo=tz), True
    return datetime.fromisoformat(when["dateTime"]).astimezone(tz), False


def from_google(item: dict, tz: ZoneInfo) -> RemoteEvent | None:
    if "start" not in item:
        return None
    start, all_day = _parse(item["start"], tz)
    end, _ = _parse(item.get("end", item["start"]), tz)
    rule, skips = None, []
    for line in item.get("recurrence", []):
        name, _, value = line.partition(":")
        if name.startswith("RRULE"):
            rule = {k: (v.split(",") if k == "BYDAY" else v) for k, v in
                    (part.split("=", 1) for part in value.split(";") if "=" in part)}
        elif name.startswith("EXDATE"):
            for raw in value.split(","):
                skips.append(f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}")
    repeat, complex_rule = repeat_from_rule(rule)
    updated = item.get("updated")
    return RemoteEvent(uid=item["id"], href=item["id"], etag=item.get("etag", ""),
                       title=(item.get("summary") or "").strip(), start=start, end=end, all_day=all_day,
                       location=item.get("location", ""), notes=item.get("description", ""), repeat=repeat,
                       skips=sorted(set(skips)), complex_rule=complex_rule,
                       modified=datetime.fromisoformat(updated.replace("Z", "+00:00")) if updated else None)


def to_google(event: RemoteEvent, tz: ZoneInfo) -> dict:
    if event.all_day:
        when = ({"date": event.start.date().isoformat()}, {"date": event.end.date().isoformat()})
    else:
        when = ({"dateTime": event.start.isoformat(), "timeZone": str(tz)},
                {"dateTime": event.end.isoformat(), "timeZone": str(tz)})
    body = {"summary": event.title, "start": when[0], "end": when[1], "location": event.location,
            "description": event.notes}
    rule = rule_for(event.repeat)
    if rule:
        parts = ";".join(f"{k}={','.join(v) if isinstance(v, list) else v}" for k, v in rule.items())
        body["recurrence"] = [f"RRULE:{parts}"]
        for d in event.skips:
            day = date.fromisoformat(d)
            body["recurrence"].append(f"EXDATE;VALUE=DATE:{day:%Y%m%d}" if event.all_day else
                                      f"EXDATE;TZID={tz}:{datetime.combine(day, event.start.time()):%Y%m%dT%H%M%S}")
    return body

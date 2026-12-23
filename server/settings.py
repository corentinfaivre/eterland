"""Réglages page API: /api/settings/... — options, linked accounts, calendar sync, and Thémis.

Google sign-in: the page asks /google/start for Google's consent URL (with a one-time `state`), Google sends
the browser back to /google/callback. That return is a cross-site navigation, so the SameSite=Strict
session cookie is not sent: the single-use `state` (10 minutes, made for a logged-in session) is the proof.
"""
from __future__ import annotations

import asyncio
import secrets
import time
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from core import agenda, life, mail, settings, sync
from core.providers import CATALOG, ProviderError, build
from core.providers import google
from core.review import current_day
from server.agenda import AgendaService
from server.gym import LOCK

STATE_TTL = 600


class StateSessions:
    """Claude Code session of the day for Thémis, kept in the database state table."""

    def __init__(self, db):
        self.db = db

    def get(self, day: str) -> str | None:
        with LOCK:
            return self.db.get_state(f"themis_session:{day}")

    def set(self, day: str, sid: str) -> None:
        with LOCK:
            self.db.set_state(f"themis_session:{day}", sid)


class ValueBody(BaseModel):
    value: bool | int | str | None = None


class AccountBody(BaseModel):
    provider: str = Field(pattern=r"^(icloud|caldav|ics)$")
    url: str = Field(default="", max_length=1000)
    username: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=200)
    name: str = Field(default="", max_length=60)


class GoogleStart(BaseModel):
    scopes: list[Literal["calendar", "mail", "drive"]] = Field(default=["calendar", "mail", "drive"], min_length=1, max_length=3)
    client_id: str = Field(default="", max_length=200)
    client_secret: str = Field(default="", max_length=200)


class ModeBody(BaseModel):
    mode: str = Field(pattern=r"^(read|two_way|off)$")


class ChatBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


def settings_router(service: AgendaService, user, stream_agent, stream_coach, themis) -> APIRouter:
    router = APIRouter(prefix="/api/settings")
    pending_states: dict[str, float] = {}
    db = service.db

    def school() -> str:
        return service.life.config.settings.calendars.school_calendar

    def snapshot() -> dict:
        with LOCK:
            service.prepare()
            accs = settings.accounts(db, school())
            values = settings.all_values(db)
            cals = agenda.calendars(db)
            waiting = sync.pending(db)
            last = sync.last_result(db)
            goals_water = life.water_target(service.life.program, db)
        by_account: dict[str, list] = {}
        for c in cals:
            if c["source"] == "local":
                continue
            key = c["account"] or ("ent" if c["source"] == "ent" else "icloud")
            by_account.setdefault(key, []).append({**c, "pending": waiting.get(c["id"], 0)})
        google_acc = next((a for a in accs if a["provider"] == "google"), None)
        return {
            "options": {k: {**{x: y for x, y in spec.items() if x != "default"}, "value": values[k]}
                        for k, spec in settings.OPTIONS.items()},
            "catalog": CATALOG,
            "accounts": [{**settings.public(a), "calendars": by_account.get(a["id"], [])} for a in accs],
            "local_calendars": [c for c in cals if c["source"] == "local"],
            "writable": [{"id": c["id"], "name": c["name"], "color": c["color"]} for c in cals if c["editable"]],
            "pending": sum(waiting.values()),
            "sync": last,
            "google": {"client_set": bool(google_acc and google_acc["data"].get("client_id")),
                       "connected": bool(google_acc and google_acc["data"].get("refresh_token")),
                       "email": google_acc["data"].get("email", "") if google_acc else "",
                       **{s: bool(google_acc and mail.google_has(google_acc["data"], s)) for s in ("mail", "drive")}},
            "themis": {"engine": "claude" if themis.available else "coach"},
            "goals": {"water": goals_water},
            "today": service.today().isoformat(),
        }

    @router.get("", dependencies=[Depends(user)])
    def get_all():
        return snapshot()

    @router.get("/look", dependencies=[Depends(user)])
    def look():
        """What the shell needs at start (the rest is loaded by the page)."""
        with LOCK:
            return {"glass": bool(settings.get(db, "appearance.glass")),
                    "glass_level": int(settings.get(db, "appearance.glass_level"))}

    @router.put("/options/{key}", dependencies=[Depends(user)])
    def put_option(key: str, body: ValueBody):
        with LOCK:
            try:
                if key == "agenda.default_calendar" and body.value is not None:
                    row = db.conn.execute("SELECT * FROM agenda_calendars WHERE id = ?", (body.value,)).fetchone()
                    if row is None or not agenda._writable(row):
                        raise settings.SettingsError("choisis un calendrier modifiable")
                settings.put(db, key, body.value, service.now())
            except settings.SettingsError as exc:
                raise HTTPException(422, str(exc)) from None
        return snapshot()

    # ------------------------------------------------------------------ accounts
    @router.post("/accounts", dependencies=[Depends(user)])
    async def add_account(body: AccountBody):
        data = {"username": body.username.strip(), "password": body.password.strip()}
        if body.provider == "caldav":
            data["url"] = body.url.strip()
        if body.provider == "ics":
            data = {"url": body.url.strip(), "name": body.name.strip() or "Lien iCal"}
        try:
            provider = build(body.provider, data)
            found = await asyncio.to_thread(provider.calendars)    # proves the login before saving it
        except ProviderError as exc:
            raise HTTPException(422, str(exc)) from None
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"connexion impossible ({exc.__class__.__name__})") from None
        with LOCK:
            aid = settings.new_account_id(db, body.provider)
            label = data.get("name") if body.provider == "ics" else data["username"]
            settings.save_account(db, aid, body.provider, label, data, service.now())
        service.sync_in_background(*_window(service), force=True)
        return {**snapshot(), "found": [c.name for c in found]}

    @router.delete("/accounts/{account_id}", dependencies=[Depends(user)])
    def remove_account(account_id: str):
        with LOCK:
            try:
                settings.remove_account(db, account_id, service.now())
            except settings.SettingsError as exc:
                raise HTTPException(422, str(exc)) from None
        return snapshot()

    # ------------------------------------------------------------------ Google
    @router.post("/google/start", dependencies=[Depends(user)])
    def google_start(body: GoogleStart, request: Request):
        with LOCK:
            acc = settings.account(db, "google")
            data = dict(acc["data"]) if acc else {}
            if body.client_id.strip():
                data["client_id"] = body.client_id.strip()
            if body.client_secret.strip():
                data["client_secret"] = body.client_secret.strip()
            if not (data.get("client_id") and data.get("client_secret")):
                raise HTTPException(422, "colle l'identifiant et le secret du client OAuth Google")
            settings.save_account(db, "google", "google", data.get("email") or "Google", data, service.now())
        now = time.time()
        for key in [k for k, t in pending_states.items() if t < now]:
            pending_states.pop(key, None)
        state = secrets.token_urlsafe(24)
        pending_states[state] = now + STATE_TTL
        return {"url": google.auth_url(data["client_id"], _redirect(request), state, body.scopes),
                "redirect_uri": _redirect(request)}

    @router.get("/google/callback")
    async def google_callback(request: Request, state: str = "", code: str = "", error: str = ""):
        if pending_states.pop(state, 0) < time.time():
            return RedirectResponse("/#reglages?google=expire", status_code=303)
        if error or not code:
            return RedirectResponse("/#reglages?google=refuse", status_code=303)
        with LOCK:
            acc = settings.account(db, "google")
        if acc is None:
            return RedirectResponse("/#reglages?google=erreur", status_code=303)
        data = dict(acc["data"])
        try:
            tokens = await asyncio.to_thread(google.exchange, data["client_id"], data["client_secret"],
                                             _redirect(request), code)
        except ProviderError:
            return RedirectResponse("/#reglages?google=erreur", status_code=303)
        data.update(refresh_token=tokens["refresh_token"], access_token=tokens.get("access_token", ""),
                    expires_at=int(time.time()) + int(tokens.get("expires_in", 3600)),
                    scope=tokens.get("scope", ""), email=_email(tokens.get("id_token", "")))
        with LOCK:
            settings.save_account(db, "google", "google", data["email"] or "Google", data, service.now())
        service.sync_in_background(*_window(service), force=True)
        return RedirectResponse("/#reglages?google=ok", status_code=303)

    # ------------------------------------------------------------------ calendars
    @router.put("/calendars/{calendar_id}/mode", dependencies=[Depends(user)])
    def calendar_mode(calendar_id: int, body: ModeBody):
        with LOCK:
            try:
                sync.set_mode(db, calendar_id, body.mode, service.now())
            except settings.SettingsError as exc:
                raise HTTPException(422, str(exc)) from None
        return snapshot()

    @router.post("/sync", dependencies=[Depends(user)])
    async def sync_now():
        result = await asyncio.to_thread(service.sync, *_window(service))
        return {**snapshot(), "result": result}

    # ------------------------------------------------------------------ Thémis
    @router.post("/themis", dependencies=[Depends(user)])
    async def ask_themis(body: ChatBody):
        if not themis.available:
            return await stream_coach(f"[Page Réglages — tu fais office de Thémis, l'agent des réglages]\n{body.text}",
                                      body.text, [])
        day = current_day(service.now()).isoformat()
        return await stream_agent("themis", lambda: themis.stream(body.text, day), body.text, f"themis-{day}")

    return router


def _window(service: AgendaService) -> tuple[date, date]:
    from datetime import timedelta
    today = service.today()
    return date(today.year, today.month, 1) - timedelta(days=31), today + timedelta(days=190)


def _redirect(request: Request) -> str:
    host = request.headers.get("host", "localhost")
    scheme = "http" if host.startswith(("localhost", "127.0.0.1")) else "https"
    return f"{scheme}://{host}/api/settings/google/callback"


def _email(id_token: str) -> str:
    """The address in Google's id_token (we just received it from Google over TLS: no signature check needed)."""
    import base64
    import json
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("email", "")
    except Exception:  # noqa: BLE001
        return ""

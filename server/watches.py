"""Réglages > Montres: /api/watches/... Connect a Garmin (e-mail and password once, then the code Garmin
sends when the account has two-step verification), sync now, unlink. A loop syncs every hour.
The password only passes through; the tokens stay in the db and never go back to the page."""
from __future__ import annotations

import asyncio
import logging
import secrets
import time as clock
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import sport, sport_import, watches
from core.review import current_day
from server.life import LOCK, LifeService

log = logging.getLogger(__name__)
MFA_TTL = 10 * 60


class LoginBody(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class CodeBody(BaseModel):
    ticket: str = Field(min_length=8, max_length=64)
    code: str = Field(min_length=4, max_length=12)


class WatchService:
    def __init__(self, life: LifeService):
        self.life = life
        self.pending: dict[str, tuple[str, object, float]] = {}   # ticket -> (email, client_state, expiry)
        self.syncing = False

    @property
    def db(self):
        return self.life.db

    def today(self) -> date:
        return current_day(self.life.now())

    def connect(self, email: str, tokens: str) -> None:
        with LOCK:
            watches.save_connection(self.db, "garmin", {"email": email, "tokens": tokens,
                                                        "connected_at": self.life.now().isoformat(timespec="minutes")})

    def sync(self, provider: str = "garmin") -> dict:
        """Fetch the last days (a month the first time) and store them. Errors are kept for Réglages."""
        with LOCK:
            conn = watches.connection(self.db, provider)
            if not conn or not conn.get("tokens"):
                raise watches.WatchError("aucune montre connectée")
            days = watches.days_to_sync(self.db, provider, self.today())
        try:
            rows, tokens = watches.garmin_fetch(conn["tokens"], days)
        except watches.WatchError as exc:
            with LOCK:
                watches.save_connection(self.db, provider, {**conn, "error": str(exc)})
            raise
        with LOCK:
            n = watches.store(self.db, provider, rows, self.life.now())
            watches.save_connection(self.db, provider, {**conn, "tokens": tokens, "error": None,
                                                        "last_sync": self.life.now().isoformat(timespec="minutes")})
        added = self.sync_activities(tokens)
        return {"days": n, "activities": added}

    def sync_activities(self, tokens: str) -> int:
        """The Sport page's activities, after the days. A problem here never loses the days just stored."""
        with LOCK:
            first, last, known = sport_import.garmin_period(self.db, self.today())
        try:
            items, tokens = sport_import.garmin_fetch(tokens, first, last, known)
        except watches.WatchError as exc:
            log.warning("activities sync: %s", exc)
            return 0
        with LOCK:
            added = sport.store(self.db, "garmin", items, self.life.now())
            self.db.set_state("sport:garmin_since", first.isoformat())
            conn = watches.connection(self.db, "garmin")
            if conn:
                watches.save_connection(self.db, "garmin", {**conn, "tokens": tokens})
        return added


async def watch_loop(service: WatchService, first_wait: float = 120.0, every: float = 3600.0) -> None:
    await asyncio.sleep(first_wait)
    while True:
        try:
            with LOCK:
                on = bool((watches.connection(service.db, "garmin") or {}).get("tokens"))
            if on and not service.syncing:
                service.syncing = True
                try:
                    await asyncio.to_thread(service.sync)
                finally:
                    service.syncing = False
        except watches.WatchError as exc:
            log.warning("watch sync: %s", exc)
        except Exception:  # noqa: BLE001 - never stop the loop
            log.exception("watch sync loop failed")
        await asyncio.sleep(every)


def watches_router(service: WatchService, user) -> APIRouter:
    router = APIRouter(prefix="/api/watches", dependencies=[Depends(user)])

    def state():
        with LOCK:
            return watches.status(service.db)

    async def first_sync() -> None:
        try:
            await asyncio.to_thread(service.sync)
        except watches.WatchError:
            pass

    @router.get("")
    def get_status():
        return state()

    @router.post("/garmin/login")
    async def login(body: LoginBody):
        try:
            r = await asyncio.to_thread(watches.garmin_login, body.email.strip(), body.password)
        except watches.WatchError as exc:
            raise HTTPException(422, str(exc)) from None
        if "mfa" in r:
            now = clock.monotonic()
            for t in [t for t, (_, _, exp) in service.pending.items() if exp < now]:
                service.pending.pop(t, None)
            ticket = secrets.token_urlsafe(16)
            service.pending[ticket] = (body.email.strip(), r["mfa"], now + MFA_TTL)
            return {"mfa": True, "ticket": ticket}
        service.connect(body.email.strip(), r["tokens"])
        await first_sync()
        return {"mfa": False, "watches": state()}

    @router.post("/garmin/code")
    async def code(body: CodeBody):
        email, client_state, exp = service.pending.get(body.ticket, (None, None, 0))
        if email is None or exp < clock.monotonic():
            raise HTTPException(422, "La demande a expiré : recommence la connexion.")
        try:
            r = await asyncio.to_thread(watches.garmin_resume, email, client_state, body.code)
        except watches.WatchError as exc:
            raise HTTPException(422, str(exc)) from None
        service.pending.pop(body.ticket, None)
        service.connect(email, r["tokens"])
        await first_sync()
        return {"mfa": False, "watches": state()}

    @router.post("/{provider}/sync")
    async def sync_now(provider: str):
        if provider not in watches.PULLED:
            raise HTTPException(404, "montre inconnue")
        try:
            r = await asyncio.to_thread(service.sync, provider)
        except watches.WatchError as exc:
            raise HTTPException(422, str(exc)) from None
        return {**r, "watches": state()}

    @router.delete("/{provider}")
    def unlink(provider: str):
        if provider not in watches.PROVIDERS:
            raise HTTPException(404, "montre inconnue")
        with LOCK:
            watches.save_connection(service.db, provider, None)
        return state()

    return router

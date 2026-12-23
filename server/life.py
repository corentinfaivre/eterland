"""Life page API: /api/life/... on top of core.life (same database as core and the MCP server).

A meal sent from the page (text and/or photo) goes to Coach, in the day's session, with a short
"[Page Life]" header naming the slot and the day: Coach estimates it and logs it with its MCP tools
(skill eterland-meal-estimate), so the page and the 21:30 review read the same entry.
"""
from __future__ import annotations

import functools
import re
import threading
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from core import life, overrides
from core.config import load_config
from core.db import Database
from core.program import load_program
from core.review import current_day

PHOTO = re.compile(r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")
MAX_PHOTO_CHARS = 6_000_000   # ~4.5 MB once decoded; the page sends ~1600 px JPEGs, well under


# One request at a time on the shared SQLite connection (Life, Salle and Calendrier pages load several
# things at once; two threads reading through one connection can get each other's rows).
LOCK = threading.RLock()


def locked(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with LOCK:
            return func(*args, **kwargs)
    return wrapper


class LifeService:
    """The database plus the config, reloaded when a setting changes from Réglages."""

    def __init__(self, db: Database, config_dir: Path, clock=None):
        self.db = db
        self.config_dir = config_dir
        self.clock = clock
        self._version = None
        self.reload()

    def reload(self) -> None:
        version = overrides.version(self.db)
        if version != self._version:
            self.config = load_config(self.config_dir, db=self.db)
            self.program = load_program(self.config_dir, db=self.db)
            self._version = version

    def now(self) -> datetime:
        return self.clock() if self.clock else datetime.now(self.config.settings.timezone)

    def day(self, value: str | None) -> date:
        if not value:
            return current_day(self.now())
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise HTTPException(422, "date invalide") from None


class CheckBody(BaseModel):
    day: str | None = None
    id: str = Field(min_length=1, max_length=200)
    checked: bool | None = None     # None = back to the default


class CountBody(BaseModel):
    day: str | None = None
    count: int = Field(ge=0, le=100)


class WaterTargetBody(BaseModel):
    glasses: int | None = None
    glass_ml: int | None = None


class NoteBody(BaseModel):
    day: str | None = None
    text: str = ""


class LayoutBody(BaseModel):
    modules: list[dict] | None = None


class LevelBody(BaseModel):
    day: str | None = None
    value: int | None = Field(default=None, ge=1, le=5)


class WeightBody(BaseModel):
    day: str | None = None
    kg: float = Field(gt=0, lt=400)


class PrecheckBody(BaseModel):
    on: bool


class ReminderBody(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class ReminderPatch(BaseModel):
    done: bool


class MealBody(BaseModel):
    day: str | None = None
    slot: str = Field(min_length=1, max_length=20)
    text: str = Field(default="", max_length=2000)
    photo: str | None = Field(default=None, max_length=MAX_PHOTO_CHARS)


def meal_prompt(service: LifeService, day: date, slot: str, text: str, has_photo: bool) -> str:
    labels = {s: m.label for s, m in service.program.meals.items()}
    today = current_day(service.now())
    when = "aujourd'hui" if day == today else day.isoformat()
    head = f"[Page Life] Repas : {labels.get(slot, 'en plus')} (slot {slot}), {when}."
    body = text.strip() or ("Voici la photo." if has_photo else "")
    return f"{head}\n{body}".strip()


def life_router(service: LifeService, user, stream_coach) -> APIRouter:
    """stream_coach(prompt, shown_text, images) -> StreamingResponse (see server.app)."""
    router = APIRouter(prefix="/api/life", dependencies=[Depends(user)])

    def page(day: date) -> dict:
        service.reload()
        return life.day_page(service.db, service.config, service.program, day, service.now())

    @router.get("")
    @locked
    def get_day(day: str | None = None):
        return page(service.day(day))

    @router.get("/history")
    @locked
    def get_history(days: int = Query(30, ge=7, le=365)):
        service.reload()
        return life.history(service.db, service.config, service.program, service.now(), days)

    @router.post("/check")
    @locked
    def check(body: CheckBody):
        day = service.day(body.day)
        service.reload()
        try:
            if body.checked is None:
                life.clear_check(service.db, day, body.id, service.now())
            else:
                life.set_check(service.db, service.config, service.program, day, body.id, body.checked,
                               service.now())
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return page(day)

    @router.put("/water/target")
    @locked
    def water_target(body: WaterTargetBody, day: str | None = None):
        try:
            life.set_water_target(service.db, body.glasses, body.glass_ml)
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return page(service.day(day))

    @router.post("/note")
    @locked
    def note(body: NoteBody):
        day = service.day(body.day)
        try:
            life.set_note(service.db, day, body.text, service.now())
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @router.get("/layout/{name}")
    @locked
    def get_layout(name: str):
        return {"modules": life.layout(service.db, name)}

    @router.put("/layout/{name}")
    @locked
    def put_layout(name: str, body: LayoutBody):
        try:
            life.set_layout(service.db, name, body.modules)
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"modules": life.layout(service.db, name)}

    @router.post("/water")
    @locked
    def water(body: CountBody):
        day = service.day(body.day)
        life.set_water(service.db, service.program, day, body.count, service.now())
        return page(day)

    def level(key: str, body: LevelBody):
        day = service.day(body.day)
        try:
            life.set_level(service.db, day, key, body.value, service.now())
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return page(day)

    @router.post("/mood")
    @locked
    def mood(body: LevelBody):
        return level("mood", body)

    @router.post("/energy")
    @locked
    def energy(body: LevelBody):
        return level("energy", body)

    @router.post("/weight")
    @locked
    def weight(body: WeightBody):
        day = service.day(body.day)
        try:
            life.log_weight(service.db, day, body.kg, service.now())
        except life.LifeError as exc:
            raise HTTPException(422, str(exc)) from None
        return page(day)

    @router.post("/precheck")
    @locked
    def precheck(body: PrecheckBody, day: str | None = None):
        life.set_precheck(service.db, body.on)
        return page(service.day(day))

    @router.post("/reminders")
    @locked
    def add_reminder(body: ReminderBody, day: str | None = None):
        service.db.add_life_reminder(body.text.strip(), service.now())
        return page(service.day(day))

    @router.patch("/reminders/{reminder_id}")
    @locked
    def done_reminder(reminder_id: int, body: ReminderPatch, day: str | None = None):
        if not service.db.set_life_reminder_done(reminder_id, body.done, service.now()):
            raise HTTPException(404, "rappel inconnu")
        return page(service.day(day))

    @router.delete("/reminders/{reminder_id}")
    @locked
    def delete_reminder(reminder_id: int, day: str | None = None):
        if not service.db.delete_life_reminder(reminder_id):
            raise HTTPException(404, "rappel inconnu")
        return page(service.day(day))

    @router.post("/meal")
    async def meal(body: MealBody):
        service.reload()
        if body.slot not in service.program.meals and body.slot != "extra":
            raise HTTPException(422, "repas inconnu")
        if not body.text.strip() and not body.photo:
            raise HTTPException(422, "écris ce que tu as mangé ou ajoute une photo")
        if body.photo and not PHOTO.match(body.photo):
            raise HTTPException(422, "photo illisible (JPEG, PNG ou WebP)")
        day = service.day(body.day)
        prompt = meal_prompt(service, day, body.slot, body.text, bool(body.photo))
        shown = ("📷 " if body.photo else "") + prompt
        return await stream_coach(prompt, shown, [body.photo] if body.photo else [])

    return router

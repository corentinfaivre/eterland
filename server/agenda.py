"""Calendrier page API: /api/agenda/... on top of core.agenda (same database as core, Life and Coach).

iCloud and the ENT timetable are refreshed for the page's wide window in the background when the page is
opened (at most every 20 minutes, or on "Actualiser"); the page gets the snapshot at once. The Coach of the
page talks in the day's Coach session with a "[Page Calendrier]" header naming the tab and the day shown.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import os
import threading
from datetime import date, timedelta

import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import agenda, notify, overrides, settings
from core.review import current_day
from server.gym import LOCK
from server.life import LifeService

log = logging.getLogger("eterland.agenda")


def locked(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with LOCK:
            try:
                return func(*args, **kwargs)
            except agenda.AgendaError as exc:
                raise HTTPException(422, str(exc)) from None
    return wrapper


class AgendaService:
    def __init__(self, life: LifeService, icloud: tuple[str, str] | None = None, ent_url: str | None = None):
        self.life = life
        if icloud is None:
            user = os.environ.get("ICLOUD_USERNAME", "").strip()
            password = os.environ.get("ICLOUD_APP_PASSWORD", "").strip()
            icloud = (user, password) if user and password else None
        self.icloud = icloud or None
        self.ent_url = (ent_url if ent_url is not None else os.environ.get("ENT_ICAL_URL", "")).strip()
        self._syncing = False
        self.last_error = ""

    @property
    def db(self):
        return self.life.db

    def now(self):
        return self.life.now()

    def today(self) -> date:
        return current_day(self.now())

    def yaml_docs(self) -> dict[str, dict]:
        return {name: yaml.safe_load((self.life.config_dir / f"{name}.yaml").read_text(encoding="utf-8"))
                for name in overrides.FILES}

    def prepare(self) -> None:
        self.life.reload()
        agenda.ensure_calendars(self.db, self.life.config, self.now())
        agenda.ensure_lists(self.db, self.now())

    @property
    def configured(self) -> bool:
        with LOCK:
            return bool(settings.accounts(self.db, self.life.config.settings.calendars.school_calendar))

    def sync(self, first: date | None = None, last: date | None = None) -> dict:
        try:
            result = agenda.sync_window(self.db, self.life.config, self.now(), self.icloud, self.ent_url,
                                        first, last, lock=LOCK)
            self.last_error = "" if result.get("ok") else result.get("error", "")
            return result
        except Exception as exc:  # noqa: BLE001 - the page keeps the last snapshot
            log.exception("calendar page sync failed")
            self.last_error = f"lecture de l'agenda en échec ({exc.__class__.__name__})"
            return {"ok": False, "error": self.last_error}

    def sync_in_background(self, first: date, last: date, force: bool = False) -> bool:
        """Start a refresh if the window is stale (or `force`). Returns True if one started."""
        if not self.configured or self._syncing:
            return False
        with LOCK:
            due = force or agenda.sync_due(self.db, self.now(), first, last)
        if not due:
            return False
        self._syncing = True
        today = self.today()
        lo = min(first, date(today.year, today.month, 1) - timedelta(days=31))
        hi = max(last, today + timedelta(days=190))

        def run():
            try:
                self.sync(lo, hi)
            finally:
                self._syncing = False
        threading.Thread(target=run, daemon=True, name="agenda-sync").start()
        return True


class CalendarBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str | None = None


class CalendarPatch(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    color: str | None = None
    hidden: bool | None = None


class EventBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    day: str
    start: str | None = None
    end: str | None = None
    end_day: str | None = None
    all_day: bool = False
    calendar_id: int | None = None
    location: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=4000)
    url: str = Field(default="", max_length=500)
    repeat: str = "never"
    alert_min: int | None = None


class EventPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    day: str | None = None
    start: str | None = None
    end: str | None = None
    end_day: str | None = None
    all_day: bool | None = None
    calendar_id: int | None = None
    location: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    url: str | None = Field(default=None, max_length=500)
    repeat: str | None = None
    alert_min: int | None = -1      # -1 = unchanged (None means "no alert")


class TaskBody(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    notes: str = Field(default="", max_length=4000)
    list_id: int | None = None
    due_date: str | None = None
    due_time: str | None = None
    urgent: bool = False
    repeat: str = "never"
    priority: str | None = None
    notify: bool = True


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=4000)
    list_id: int | None = None
    due_date: str | None = "-"      # "-" = unchanged
    due_time: str | None = "-"
    urgent: bool | None = None
    repeat: str | None = None
    done: bool | None = None
    priority: str | None = None
    notify: bool | None = None


class ListBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str | None = None


class ListPatch(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    color: str | None = None


class HabitBody(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    detail: str = Field(default="", max_length=200)
    weekdays: list[str] | None = None
    per_week: int | None = Field(default=None, ge=1, le=7)
    color: str | None = None
    priority: str | None = None
    notify_at: str | None = None


class HabitPatch(BaseModel):
    label: str | None = Field(default=None, max_length=60)
    detail: str | None = Field(default=None, max_length=200)
    weekdays: list[str] | None = None
    per_week: int | None = Field(default=None, ge=1, le=7)
    color: str | None = None
    priority: str | None = None
    notify_at: str | None = None       # "" = no notification


class HabitLog(BaseModel):
    day: str | None = None
    done: bool | None = None


class JournalBody(BaseModel):
    text: str | None = Field(default=None, max_length=20000)
    gratitude: list[str] | None = None
    highlight: str | None = Field(default=None, max_length=300)
    mood: int | None = Field(default=None, ge=1, le=5)
    energy: int | None = Field(default=None, ge=1, le=5)
    clear: list[str] = []


class PresetBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    modules: list[dict]


class CoachBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    tab: str = Field(default="apercu", max_length=20)
    day: str | None = None


TAB_NAMES = {"apercu": "Aperçu", "calendrier": "Calendrier", "todo": "To-do & Habits", "journal": "Journal"}


def coach_prompt(service: AgendaService, body: CoachBody) -> str:
    tab = TAB_NAMES.get(body.tab, "Aperçu")
    head = f"[Page Calendrier · {tab}]"
    if body.day:
        head += f" Jour affiché : {body.day}."
    head += (" Outils : agenda_add_event / agenda_delete_event (calendriers Eterland), todo_add / todo_done / "
             "todo_delete, habit_add / log_habit, journal_write. Pour un événement iCloud : create_event.")
    return f"{head}\n{body.text.strip()}"


def _day(service: AgendaService, value: str | None) -> date:
    if not value:
        return service.today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, "date invalide") from None


def agenda_router(service: AgendaService, user, stream_coach) -> APIRouter:
    router = APIRouter(prefix="/api/agenda", dependencies=[Depends(user)])

    def state() -> dict:
        return {"syncing": service._syncing, "configured": service.configured, "error": service.last_error,
                "synced_at": service.db.get_state(agenda.SYNC_KEY) or service.db.get_state("calendar_synced_at")}

    @router.get("")
    def range_(first: str, last: str):
        a, b = _day(service, first), _day(service, last)
        if b < a or (b - a).days > 400:
            raise HTTPException(422, "période invalide")
        service.sync_in_background(a, b)

        @locked
        def read():
            service.prepare()
            return {"calendars": agenda.calendars(service.db), "events": agenda.events(service.db, a, b),
                    "tasks": agenda.tasks(service.db, service.now(), first=a, last=b),
                    "today": service.today().isoformat(), "now": f"{service.now():%H:%M}", "sync": state(),
                    "repeats": agenda.REPEAT_LABELS}
        return read()

    @router.get("/overview")
    @locked
    def overview():
        service.prepare()
        return {**agenda.overview(service.db, service.life.config, service.life.program, service.now()),
                "sync": state(), "layout": agenda_layout(service)}

    @router.get("/day")
    @locked
    def day(day: str | None = None):
        service.prepare()
        return agenda.day_detail(service.db, service.life.config, service.life.program, service.now(),
                                 _day(service, day))

    @router.post("/sync")
    async def sync():
        result = await asyncio.to_thread(service.sync)
        return {**result, "sync": state()}

    # ------------------------------------------------------------------ calendars
    @router.post("/calendars")
    @locked
    def add_calendar(body: CalendarBody):
        return agenda.add_calendar(service.db, body.name, body.color, service.now())

    @router.patch("/calendars/{cid}")
    @locked
    def patch_calendar(cid: int, body: CalendarPatch):
        agenda.update_calendar(service.db, cid, service.now(), body.name, body.color, body.hidden)
        return {"calendars": agenda.calendars(service.db)}

    @router.delete("/calendars/{cid}")
    @locked
    def delete_calendar(cid: int):
        agenda.delete_calendar(service.db, cid, service.now())
        return {"calendars": agenda.calendars(service.db)}

    # ------------------------------------------------------------------ events
    @router.post("/events")
    @locked
    def add_event(body: EventBody):
        return agenda.add_event(service.db, service.life.config, service.now(), **body.model_dump())

    @router.patch("/events/{event_id}")
    @locked
    def patch_event(event_id: int, body: EventPatch):
        fields = body.model_dump(exclude_unset=True)
        if fields.get("alert_min", 0) == -1:
            fields.pop("alert_min")
        agenda.update_event(service.db, service.life.config, service.now(), event_id, **fields)
        return {"ok": True}

    @router.delete("/events/{event_id}")
    @locked
    def delete_event(event_id: int, only: str | None = None):
        agenda.delete_event(service.db, service.now(), event_id, only)
        return {"ok": True}

    # ------------------------------------------------------------------ to-dos
    def todo_page() -> dict:
        service.prepare()
        return {"lists": agenda.lists(service.db), "tasks": agenda.tasks(service.db, service.now()),
                "habits": agenda.habits(service.db, service.life.program, service.now()),
                "stats": agenda.task_stats(service.db, service.now()), "today": service.today().isoformat(),
                "repeats": agenda.REPEAT_LABELS}

    @router.get("/todo")
    @locked
    def todo():
        return todo_page()

    @router.post("/tasks")
    @locked
    def add_task(body: TaskBody):
        return {**agenda.add_task(service.db, service.now(), **body.model_dump()), **todo_page()}

    @router.patch("/tasks/{task_id}")
    @locked
    def patch_task(task_id: int, body: TaskPatch):
        fields = body.model_dump(exclude_unset=True)
        done = fields.pop("done", None)
        for key in ("due_date", "due_time"):
            if fields.get(key) == "-":
                fields.pop(key)
        agenda.update_task(service.db, service.now(), task_id, **fields)
        if done is not None:
            agenda.set_task_done(service.db, service.now(), task_id, done)
        return todo_page()

    @router.delete("/tasks/{task_id}")
    @locked
    def delete_task(task_id: int):
        agenda.delete_task(service.db, service.now(), task_id)
        return todo_page()

    @router.post("/lists")
    @locked
    def add_list(body: ListBody):
        agenda.add_list(service.db, body.name, body.color, service.now())
        return todo_page()

    @router.patch("/lists/{lid}")
    @locked
    def patch_list(lid: int, body: ListPatch):
        agenda.update_list(service.db, lid, body.name, body.color)
        return todo_page()

    @router.delete("/lists/{lid}")
    @locked
    def delete_list(lid: int):
        agenda.delete_list(service.db, lid, service.now())
        return todo_page()

    # ------------------------------------------------------------------ habits
    def reload_program():
        service.life._version = None
        service.life.reload()

    @router.post("/habits")
    @locked
    def add_habit(body: HabitBody):
        result = agenda.add_habit(service.db, service.yaml_docs(), service.life.program, service.now(),
                                  **body.model_dump())
        reload_program()
        return {**result, **todo_page()}

    @router.patch("/habits/{key}")
    @locked
    def patch_habit(key: str, body: HabitPatch):
        agenda.update_habit(service.db, service.yaml_docs(), service.life.program, service.now(), key,
                            **body.model_dump(exclude_unset=True))
        reload_program()
        return todo_page()

    @router.delete("/habits/{key}")
    @locked
    def delete_habit(key: str):
        agenda.delete_habit(service.db, service.yaml_docs(), service.life.program, service.now(), key)
        reload_program()
        return todo_page()

    @router.post("/habits/{key}/log")
    @locked
    def log_habit(key: str, body: HabitLog):
        agenda.log_habit(service.db, service.life.program, service.now(), key, _day(service, body.day), body.done)
        return todo_page()

    @router.get("/habits/{key}/stats")
    @locked
    def habit_stats(key: str):
        return agenda.habit_stats(service.db, service.life.program, service.now(), key)

    # ------------------------------------------------------------------ journal
    @router.get("/journal")
    @locked
    def journal(day: str | None = None):
        d = _day(service, day)
        return {**agenda.journal_day(service.db, service.now(), d),
                "month": agenda.journal_month(service.db, d.strftime("%Y-%m")),
                "stats": agenda.journal_stats(service.db, service.now())}

    @router.get("/journal/month/{month}")
    @locked
    def journal_month(month: str):
        return {"days": agenda.journal_month(service.db, month)}

    @router.put("/journal/{day}")
    @locked
    def save_journal(day: str, body: JournalBody):
        d = _day(service, day)
        if d > service.today():
            raise HTTPException(422, "pas encore ce jour-là")
        agenda.save_journal(service.db, service.now(), d, body.text, body.gratitude, body.highlight, body.mood,
                            body.energy, tuple(body.clear))
        return {"ok": True, "stats": agenda.journal_stats(service.db, service.now())}

    # ------------------------------------------------------------------ module layouts saved by name
    @router.get("/presets/{page}")
    @locked
    def get_presets(page: str):
        return {"presets": agenda.presets(service.db, page)}

    @router.post("/presets/{page}")
    @locked
    def save_preset(page: str, body: PresetBody):
        return {"presets": agenda.save_preset(service.db, page, body.name, body.modules)}

    @router.delete("/presets/{page}/{name}")
    @locked
    def delete_preset(page: str, name: str):
        return {"presets": agenda.delete_preset(service.db, page, name)}

    # ------------------------------------------------------------------ Coach
    @router.post("/coach")
    async def coach(body: CoachBody):
        return await stream_coach(coach_prompt(service, body), body.text, [])

    return router


def agenda_layout(service: AgendaService):
    from core import life
    return life.layout(service.db, "agenda")


async def alerts_loop(service: AgendaService, push, every: float = 30.0) -> None:
    """Push a notification when a to-do's time comes or an Eterland event's alert is due."""
    while True:
        try:
            with LOCK:
                due = agenda.due_alerts(service.db, service.now())
                life = service.life
                due += [a for a in notify.day_alerts(service.db, life.config, life.program, service.now())]
            for alert in due:
                await asyncio.to_thread(push.notify, alert["title"], alert["body"], alert.get("url", "/#calendrier"),
                                        alert["tag"], **({"urgent": True} if alert.get("urgent") else {}))
        except Exception:  # noqa: BLE001 - never stop the loop
            log.exception("agenda alerts failed")
        await asyncio.sleep(every)


async def sync_loop(service: AgendaService, first_wait: float = 60.0) -> None:
    """Every few minutes (Réglages: agenda.every_min), read the linked agendas and sync the two-way ones."""
    await asyncio.sleep(first_wait)
    while True:
        try:
            if service.configured and not service._syncing:
                service._syncing = True
                try:
                    await asyncio.to_thread(service.sync)
                finally:
                    service._syncing = False
            with LOCK:
                every = int(settings.get(service.db, "agenda.every_min") or 5)
        except Exception:  # noqa: BLE001 - never stop the loop
            log.exception("agenda sync loop failed")
            every = 5
        await asyncio.sleep(every * 60)

"""Salle page API: /api/gym/... on top of core.gym (same database as core, the Life page and Coach).

The live session is kept in the database (state gym_live), so a reload or another device picks it up.
A finished session is stored like a Hevy workout (source "eterland"): the rotation moves, the "Séance
faite ?" reminder closes and Coach sees it with its usual tools. The Coach of the page talks in the day's
Coach session, with a "[Page Salle]" header and, during a session, what has been done so far.
"""
from __future__ import annotations

import functools
import threading
from datetime import date

import yaml
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core import feats, gym, life, overrides
from core.review import current_day
from core.training import load_training
from server.life import LOCK, LifeService

MAX_CSV_CHARS = 8_000_000


class GymService:
    """The Life service (database, config, clock) plus the catalog and the training program."""

    def __init__(self, life: LifeService):
        self.life = life
        self._version = None
        self.reload()

    @property
    def db(self):
        return self.life.db

    def reload(self) -> None:
        self.life.reload()
        version = (overrides.version(self.db), id(self.life.program))
        if version != self._version:
            self.training = load_training(self.life.program)
            self.catalog = gym.load_catalog(self.db)
            gym.backfill_refs(self.db, self.catalog, self.now())
            self.catalog = gym.load_catalog(self.db)
            self._version = version

    def refresh_catalog(self) -> None:
        self.catalog = gym.load_catalog(self.db)

    def now(self):
        return self.life.now()

    def today(self) -> date:
        return current_day(self.now())

    def yaml_docs(self) -> dict[str, dict]:
        return {name: yaml.safe_load((self.life.config_dir / f"{name}.yaml").read_text(encoding="utf-8"))
                for name in overrides.FILES}


class StartBody(BaseModel):
    session: str | None = Field(default=None, max_length=80)


class FinishBody(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=4000)
    live: dict | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    energy: int | None = Field(default=None, ge=1, le=5)


class WorkoutEdit(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=4000)
    rating: int | None = Field(default=None, ge=1, le=5)
    energy: int | None = Field(default=None, ge=1, le=5)


class FeatBody(BaseModel):
    exercise: str = Field(min_length=1, max_length=40)
    kind: str = Field(max_length=12)
    value: float
    date: str | None = Field(default=None, max_length=10)
    note: str = Field(default="", max_length=200)


class MarkBody(BaseModel):
    date: str = Field(max_length=10)
    kind: str = Field(default="start", max_length=20)
    label: str | None = Field(default=None, max_length=60)


class CustomBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    equipment: str
    primary: list[str] = Field(min_length=1, max_length=4)
    secondary: list[str] = Field(default_factory=list, max_length=6)


class CoachBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def coach_prompt(service: GymService, text: str) -> str:
    live = gym.get_live(service.db)
    head = "[Page Salle]"
    if live:
        done = []
        for e in live.get("exercises") or []:
            sets = [f"{s.get('kg') or 'PDC'}×{s.get('reps') or '?'}" for s in e.get("sets") or [] if s.get("done")]
            done.append(f"{e.get('name')}: {' · '.join(sets) or 'pas encore'}")
        head += f" Séance en cours : {live.get('title')}. " + " | ".join(done)
    return f"{head}\n{text.strip()}"




def locked(func):
    """One request at a time on the shared SQLite connection (the page loads several things at once)."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with LOCK:
            return func(*args, **kwargs)
    return wrapper


def gym_router(service: GymService, user, stream_coach) -> APIRouter:
    router = APIRouter(prefix="/api/gym", dependencies=[Depends(user)])

    def fail(exc: Exception):
        raise HTTPException(422, str(exc)) from None

    @router.get("")
    @locked
    def page(month: str | None = None):
        service.reload()
        try:
            return gym.overview(service.db, service.catalog, service.training, service.life.program.raw,
                                service.today(), service.now(), month)
        except gym.GymError as exc:
            fail(exc)

    @router.get("/catalog")
    @locked
    def catalog():
        service.reload()
        counts = {r[0]: r[1] for r in service.db.conn.execute(
            "SELECT exercise_ref, count(DISTINCT workout_id) FROM workout_sets GROUP BY exercise_ref")}
        last = {r[0]: r[1] for r in service.db.conn.execute(
            "SELECT s.exercise_ref, max(w.date) FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
            "GROUP BY s.exercise_ref")}
        return {"muscles": gym.MUSCLES, "equipment": gym.EQUIPMENT,
                "exercises": [{**e.as_dict(), "count": counts.get(e.id, 0), "last": last.get(e.id)}
                              for e in service.catalog.entries]}

    @router.post("/catalog")
    @locked
    def add_exercise(body: CustomBody):
        try:
            entry = gym.add_custom(service.db, body.name, body.equipment, body.primary, body.secondary, service.now())
        except gym.GymError as exc:
            fail(exc)
        service.refresh_catalog()
        return entry.as_dict()

    @router.get("/exercises/{ref}")
    @locked
    def exercise(ref: str):
        service.reload()
        if ref not in service.catalog.by_id:
            raise HTTPException(404, "exercice inconnu")
        return gym.exercise_history(service.db, service.catalog, service.training, ref)

    @router.get("/info")
    @locked
    def info(refs: str):
        service.reload()
        wanted = [r for r in refs.split(",") if r][:40]
        return {r: gym.exercise_info(service.db, service.catalog, service.training, r) for r in wanted}

    @router.get("/workouts")
    @locked
    def workouts(before: str | None = None, limit: int = 20):
        service.reload()
        return gym.history(service.db, service.catalog, before, min(max(limit, 1), 100))

    @router.get("/workouts/{workout_id}")
    @locked
    def workout(workout_id: str):
        service.reload()
        try:
            return gym.workout_detail(service.db, service.catalog, workout_id)
        except gym.GymError:
            raise HTTPException(404, "séance inconnue") from None

    @router.delete("/workouts/{workout_id}")
    @locked
    def delete_workout(workout_id: str):
        if not service.db.delete_workout(workout_id):
            raise HTTPException(404, "séance inconnue")
        return {"ok": True}

    @router.put("/workouts/{workout_id}")
    @locked
    def edit_workout(workout_id: str, body: WorkoutEdit):
        try:
            return gym.update_workout(service.db, service.catalog, workout_id, body.model_dump(exclude_unset=True))
        except gym.GymError as exc:
            fail(exc)

    # ---------------------------------------------------------------- detailed stats and calendar marks
    @router.get("/stats")
    @locked
    def stats(span: str = "90"):
        service.reload()
        try:
            return gym.stats(service.db, service.catalog, service.training, service.life.program.raw,
                             service.today(), span)
        except gym.GymError as exc:
            fail(exc)

    @router.post("/marks")
    @locked
    def add_mark(body: MarkBody):
        try:
            return gym.add_mark(service.db, body.date, body.kind, body.label, service.now())
        except gym.GymError as exc:
            fail(exc)

    @router.delete("/marks/{mark_id}")
    @locked
    def delete_mark(mark_id: int):
        gym.delete_mark(service.db, mark_id)
        return {"ok": True}

    # ---------------------------------------------------------------- records (poids du corps)
    @router.get("/feats")
    @locked
    def feats_page():
        return feats.overview(service.db)

    @router.post("/feats")
    @locked
    def add_feat(body: FeatBody):
        try:
            return feats.add(service.db, body.exercise, body.kind, body.value, body.date, service.now(), body.note)
        except feats.FeatError as exc:
            fail(exc)

    @router.delete("/feats/{feat_id}")
    @locked
    def delete_feat(feat_id: int):
        feats.delete(service.db, feat_id)
        return {"ok": True}

    # ---------------------------------------------------------------- live session
    @router.get("/live")
    @locked
    def live():
        return {"live": gym.get_live(service.db)}

    @router.post("/live")
    @locked
    def start(body: StartBody):
        service.reload()
        if gym.get_live(service.db):
            raise HTTPException(409, "une séance est déjà en cours")
        try:
            return {"live": gym.start_live(service.db, service.catalog, service.training, body.session, service.now())}
        except gym.GymError as exc:
            fail(exc)

    @router.put("/live")
    async def update(request: Request):
        try:
            live = await request.json()
        except ValueError:
            raise HTTPException(422, "JSON invalide") from None
        if not isinstance(live, dict) or not isinstance(live.get("exercises"), list):
            raise HTTPException(422, "séance invalide")
        try:
            with LOCK:
                gym.save_live(service.db, live)
        except gym.GymError as exc:
            fail(exc)
        return {"ok": True}

    @router.delete("/live")
    @locked
    def discard():
        gym.save_live(service.db, None)
        return {"ok": True}

    @router.post("/live/finish")
    @locked
    def finish(body: FinishBody):
        service.reload()
        try:
            return gym.finish_live(service.db, service.catalog, service.training, service.now(), body.title,
                                   body.note, body.live, body.rating, body.energy)
        except gym.GymError as exc:
            fail(exc)

    # ---------------------------------------------------------------- plans
    @router.get("/plans")
    @locked
    def get_plans():
        service.reload()
        return with_week(gym.plans(service.catalog, service.training, service.life.program.raw))

    def with_week(out: dict) -> dict:
        """The active plan also shows the days chosen this week (calendar) next to its typical week."""
        out["this_week"] = life.gym_week(service.db, service.life.config, service.life.program, service.today())
        return out

    @router.post("/plans/{n}")
    @locked
    def adopt(n: int):
        service.reload()
        try:
            gym.adopt_plan(service.db, service.yaml_docs(), service.life.program.raw, n, service.now())
        except gym.GymError as exc:
            fail(exc)
        service.reload()
        return with_week(gym.plans(service.catalog, service.training, service.life.program.raw))

    # ---------------------------------------------------------------- import, coach
    @router.post("/import")
    async def import_hevy(request: Request):
        text = (await request.body()).decode("utf-8-sig", errors="replace")
        if not text.strip() or len(text) > MAX_CSV_CHARS:
            raise HTTPException(422, "fichier vide ou trop gros")
        try:
            with LOCK:
                service.reload()
                result = gym.import_csv(service.db, service.catalog, service.training, text,
                                        service.life.config.settings.timezone, service.now())
                service.refresh_catalog()
        except ValueError as exc:
            fail(exc)
        return result

    @router.post("/coach")
    async def coach(body: CoachBody):
        with LOCK:
            prompt = coach_prompt(service, body.text)
        return await stream_coach(prompt, body.text, [])

    return router

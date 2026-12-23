"""Page Sport: /api/sport/... on top of core.sport, and the door the iPhone uses for Apple Santé.

POST /api/apple has no session: a Raccourci or the app Health Auto Export sends a key (Authorization: Bearer …)
made in Réglages > Montres. Only its hash is kept, it opens nothing but this door, and like the rest of Eterland
the address answers on the VPN only."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core import life, sport, sport_import, watches
from core.review import current_day
from server.life import LOCK, LifeService, locked

log = logging.getLogger(__name__)
MAX_BYTES = 40_000_000      # a week of workouts with their GPS points


class ActivityBody(BaseModel):
    sport: str = Field(max_length=40)
    start: str = Field(max_length=20)
    minutes: float
    km: float | None = None
    effort: int | None = None
    name: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=1000)


class ActivityEdit(BaseModel):
    sport: str | None = Field(default=None, max_length=40)
    start: str | None = Field(default=None, max_length=20)
    minutes: float | None = None
    km: float | None = None
    effort: int | None = None
    name: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=1000)


class GoalsBody(BaseModel):
    minutes: int | None = None
    steps: int | None = None
    sports: dict[str, int] | None = None


class SportBody(BaseModel):
    label: str = Field(min_length=1, max_length=30)
    distance: bool = False


class CoachBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def coach_prompt(service: LifeService, text: str) -> str:
    data = sport.overview(service.db, current_day(service.now()))
    labels = {s["id"]: s["label"] for s in data["sports"]}
    week = ", ".join(f"{labels.get(k, k)} {v['count']}× ({v['minutes']} min)" for k, v in data["week"]["sports"].items())
    return (f"[Page Sport] Cette semaine : {data['week']['minutes']} min actives sur {data['goals']['minutes']}"
            f"{' : ' + week if week else ''}.\n{text.strip()}")


def sport_router(service: LifeService, user, stream_coach) -> APIRouter:
    router = APIRouter(prefix="/api/sport", dependencies=[Depends(user)])

    def today():
        return current_day(service.now())

    def do(func, *args, **kwargs):
        try:
            return func(service.db, *args, **kwargs)
        except sport.SportError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("")
    @locked
    def page():
        linked = watches.status(service.db)
        service.reload()
        gym = life.gym_week(service.db, service.config, service.program, today())
        return {**sport.overview(service.db, today()), "gym": {k: gym[k] for k in ("done", "goal", "next")},
                "watch": [w["name"] for w in linked.values() if w["connected"]]}

    @router.get("/activities")
    @locked
    def activities(before: str | None = None, sport_id: str | None = None):
        return do(sport.history, today(), before, sport_id)

    @router.get("/activities/{activity_id}")
    @locked
    def activity(activity_id: int):
        return do(sport.detail, activity_id)

    @router.post("/activities")
    @locked
    def add(body: ActivityBody):
        return {"id": do(sport.add, service.now().replace(tzinfo=None), **body.model_dump())}

    @router.patch("/activities/{activity_id}")
    @locked
    def edit(activity_id: int, body: ActivityEdit):
        do(sport.edit, activity_id, service.now().replace(tzinfo=None), body.model_dump(exclude_unset=True))
        return do(sport.detail, activity_id)

    @router.delete("/activities/{activity_id}")
    @locked
    def remove(activity_id: int):
        do(sport.delete, activity_id)
        return {"ok": True}

    @router.get("/progress/{sport_id}")
    @locked
    def progress(sport_id: str, days: int = 180):
        return do(sport.progress, today(), sport_id, max(28, min(days, 1100)))

    @router.put("/goals")
    @locked
    def goals(body: GoalsBody):
        return do(sport.set_goals, body.minutes, body.steps, body.sports)

    @router.post("/sports")
    @locked
    def add_sport(body: SportBody):
        return {"id": do(sport.add_sport, body.label, body.distance), "sports": sport.catalog(service.db)}

    @router.post("/coach")
    async def coach(body: CoachBody):
        with LOCK:
            prompt = coach_prompt(service, body.text)
        return await stream_coach(prompt, body.text, [])

    return router


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def apple_router(service: LifeService, user) -> APIRouter:
    router = APIRouter()

    @router.post("/api/watches/apple/key", dependencies=[Depends(user)])
    @locked
    def new_key():
        """A new key replaces the one before; it is shown this once."""
        key = "etl_" + secrets.token_urlsafe(24)
        old = watches.connection(service.db, "apple") or {}
        watches.save_connection(service.db, "apple", {"key_hash": _hash(key), "last_sync": old.get("last_sync"),
                                                      "connected_at": service.now().isoformat(timespec="minutes")})
        return {"key": key, "watches": watches.status(service.db)}

    def keep(raw: bytes) -> dict:
        try:
            payload = json.loads(raw)
            days, workouts = sport_import.read_apple(payload, current_day(service.now()))
        except (ValueError, TypeError, AttributeError, RecursionError) as exc:
            text = str(exc) if isinstance(exc, sport_import.ImportProblem) else "JSON illisible"
            raise HTTPException(422, text) from None
        if not days and not workouts:
            raise HTTPException(422, "rien à garder : envoie des pas, un pouls, une nuit ou des entraînements")
        with LOCK:
            result = sport_import.store_apple(service.db, days, workouts, service.now())
            conn = watches.connection(service.db, "apple")
            if conn:
                watches.save_connection(service.db, "apple", {**conn, "error": None,
                                                              "last_sync": service.now().isoformat(timespec="minutes")})
        return {"ok": True, **result}

    @router.post("/api/apple")
    async def receive(request: Request):
        key = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        with LOCK:
            conn = watches.connection(service.db, "apple") or {}
        if not key or not hmac.compare_digest(_hash(key), conn.get("key_hash") or ""):
            raise HTTPException(401, "clé refusée : refais-en une dans Réglages > Montres")
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BYTES:
                raise HTTPException(413, "envoi trop gros : coche Batch Requests ou réduis la période")
        return await asyncio.to_thread(keep, bytes(body))

    return router

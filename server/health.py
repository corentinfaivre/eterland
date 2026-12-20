"""Page Santé: /api/health/... Le sommeil (une nuit par jour, demandée à la première ouverture de la journée)
et le corps (score de forme du matin, muscles travaillés de la semaine pour l'hologramme). Les montres viendront
s'y ajouter."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import body, settings, sleep
from core.review import current_day
from server.life import LifeService, locked


class SleepBody(BaseModel):
    date: str | None = Field(default=None, max_length=10)
    bed: str = Field(min_length=3, max_length=5)
    wake: str = Field(min_length=3, max_length=5)
    quality: int | None = Field(default=None, ge=1, le=5)
    note: str = Field(default="", max_length=500)


def health_router(service: LifeService, user, gym=None) -> APIRouter:
    router = APIRouter(prefix="/api/health", dependencies=[Depends(user)])

    def today():
        return current_day(service.now())

    def overview():
        goal = float(settings.get(service.db, "health.sleep_goal"))
        data = sleep.overview(service.db, today(), goal)
        data["ask"] = bool(settings.get(service.db, "health.ask_sleep")) and not data["logged_today"]
        return data

    @router.get("")
    @locked
    def page():
        sleep_data = overview()
        out = {"sleep": sleep_data}
        if gym is not None:
            gym.reload()
            out["body"] = body.overview(service.db, gym.catalog, sleep_data, today())
        return out

    @router.post("/sleep")
    @locked
    def save(body: SleepBody):
        try:
            night = sleep.save(service.db, body.date or today().isoformat(), body.bed, body.wake, service.now(),
                               body.quality, body.note)
        except sleep.SleepError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"night": night, "sleep": overview()}

    @router.delete("/sleep/{day}")
    @locked
    def remove(day: str):
        sleep.delete(service.db, day)
        return {"sleep": overview()}

    return router

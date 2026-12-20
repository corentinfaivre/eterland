"""Page Santé: /api/health/... Le sommeil (une nuit par jour, demandée à la première ouverture de la journée)
et le corps (score de forme du matin, muscles travaillés de la semaine pour l'hologramme). Les montres viendront
s'y ajouter."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from core import body, bodylog, meditation, review, settings, sleep
from core.review import current_day
from server.life import LifeService, locked


class SleepBody(BaseModel):
    date: str | None = Field(default=None, max_length=10)
    bed: str = Field(min_length=3, max_length=5)
    wake: str = Field(min_length=3, max_length=5)
    quality: int | None = Field(default=None, ge=1, le=5)
    note: str = Field(default="", max_length=500)


class MeasuresBody(BaseModel):
    date: str | None = Field(default=None, max_length=10)
    values: dict[str, float | None] = Field(default_factory=dict)
    weight: float | None = Field(default=None, ge=25, le=300)
    height: float | None = Field(default=None, ge=120, le=230)


class PhotoBody(BaseModel):
    date: str | None = Field(default=None, max_length=10)
    pose: str = Field(max_length=10)
    photo: str = Field(max_length=bodylog.MAX_PHOTO_BYTES * 4 // 3 + 100)


class MeditationBody(BaseModel):
    kind: str = Field(max_length=20)
    seconds: int = Field(ge=30, le=4 * 3600)
    mood_before: int | None = Field(default=None, ge=1, le=5)
    mood_after: int | None = Field(default=None, ge=1, le=5)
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

    def corps():
        return bodylog.overview(service.db, today(), bodylog.height(service.db))

    @router.get("/corps")
    @locked
    def corps_page():
        return corps()

    @router.post("/corps")
    @locked
    def corps_save(body: MeasuresBody):
        day = body.date or today().isoformat()
        try:
            bodylog.save_measures(service.db, day, body.values, service.now())
            if body.height is not None:
                bodylog.set_height(service.db, body.height)
        except (bodylog.BodyError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None
        if body.weight is not None:
            service.db.log_weight(day, round(body.weight, 1), service.now())
        return corps()

    @router.post("/photos")
    @locked
    def photo_add(body: PhotoBody):
        try:
            bodylog.save_photo(service.db, body.date or today().isoformat(), body.pose, body.photo, service.now())
        except (bodylog.BodyError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None
        return corps()

    @router.get("/photos/{photo_id}")
    @locked
    def photo_get(photo_id: int):
        found = bodylog.photo(service.db, photo_id)
        if not found:
            raise HTTPException(404, "photo introuvable")
        return Response(found[1], media_type=found[0], headers={"Cache-Control": "private, max-age=86400"})

    @router.delete("/photos/{photo_id}")
    @locked
    def photo_delete(photo_id: int):
        bodylog.delete_photo(service.db, photo_id)
        return corps()

    @router.get("/meditation")
    @locked
    def meditation_page():
        return meditation.overview(service.db, today())

    @router.post("/meditation")
    @locked
    def meditation_save(body: MeditationBody):
        try:
            service.reload()
            meditation.save(service.db, today().isoformat(), body.kind, body.seconds, service.now(), body.mood_before,
                            body.mood_after, body.note, habits=review.habits_config(service.program))
        except meditation.MeditationError as exc:
            raise HTTPException(422, str(exc)) from None
        return meditation.overview(service.db, today())

    @router.delete("/meditation/{session_id}")
    @locked
    def meditation_delete(session_id: int):
        meditation.delete(service.db, session_id)
        return meditation.overview(service.db, today())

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

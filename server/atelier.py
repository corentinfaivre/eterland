"""Studio page API: /api/atelier/... for the person, /api/atelier/worker/... for the workshop's worker (its own
token, only what a worker needs). Publishing is not here on purpose: no route sends a video anywhere.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
import re
import time as clock
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core import agents as agents_mod
from core import atelier, pauses
from core.atelier import AtelierError, AtelierStore

log = logging.getLogger("eterland.atelier")
PARIS = ZoneInfo("Europe/Paris")
KINDS = {".mp4": "video/mp4", ".mp3": "audio/mpeg", ".jpg": "image/jpeg", ".png": "image/png",
         ".md": "text/plain; charset=utf-8"}
DOCS = {"script": "script.md", "factcheck": "factcheck.md", "wording": "wording-review.md", "quality": "quality.md",
        "quality_draft": "quality-draft.md"}


def workshop() -> Path:
    return Path(os.environ.get("ATELIER_HOME", "/srv/atelier"))


def block(markdown: str, heading: str) -> str:
    """The copy-ready text under '## Légende…': the first ``` block after that heading."""
    for part in re.split(r"^## ", markdown, flags=re.M)[1:]:
        if part.lower().startswith(heading.lower()):
            m = re.search(r"^```[^\n]*\n(.*?)\n```", part, re.M | re.S)
            return m.group(1).strip() if m else ""
    return ""


class TopicBody(BaseModel):
    title: str = Field(min_length=2, max_length=140)
    angle: str = Field(default="", max_length=2000)
    day: date | None = None
    slot: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    asap: bool = False


class PreviewBody(BaseModel):
    ok: bool
    text: str = Field(default="", max_length=2000)


class FeedbackBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    redo: bool = False


class MoveBody(BaseModel):
    day: date | None = None


class PublishedBody(BaseModel):
    url: str = Field(default="", max_length=300)


class PauseBody(BaseModel):
    scope: str = Field(pattern="^(pole|agent|step)$")
    target: str = Field(min_length=1, max_length=60)
    hours: int | None = Field(default=None, ge=1, le=24 * 366)      # None = until resumed
    reason: str = Field(default="", max_length=200)


class BeatBody(BaseModel):
    health: dict = {}
    settings: dict | None = None


class SongBody(BaseModel):
    id: int
    usable: bool
    text: str = Field(default="", max_length=600)


class IdsBody(BaseModel):
    ids: list[int] = Field(max_length=200)


class NoteBody(BaseModel):
    agent: str = Field(max_length=40)
    level: str = Field(pattern="^(info|important|urgent)$")
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=400)


class CallBody(BaseModel):
    job: int
    agent: str = Field(max_length=40)
    task: str = Field(max_length=40)
    ok: bool
    text: str = Field(default="", max_length=400)
    duration_s: int = Field(default=0, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    model: str = Field(default="", max_length=60)


class ResultBody(BaseModel):
    job: int
    step: str = Field(max_length=40)
    result: str = Field(pattern="^(ok|fix|hold|fail|block|limit|wait)$")
    text: str = Field(default="", max_length=20000)
    score: int | None = None
    retry_at: datetime | None = None


class AtelierService:
    def __init__(self, store: AtelierStore, push=None, runs=None, registry=agents_mod.registry, now=None):
        self.store, self.push, self.runs, self.registry = store, push, runs, registry   # runs: core.system.SystemStore
        self.now = now or (lambda: datetime.now(PARIS))

    def runs_today(self, agent: str) -> int:
        if self.runs is None:
            return 0
        midnight = self.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return self.runs.run_stats(int(midnight.timestamp())).get(agent, {}).get("n", 0)

    def _agent(self, chat: str):
        return agents_mod.by_chat(self.registry(), chat)

    def paused(self, chat: str) -> bool:
        a = self._agent(chat)
        with self.store.lock:
            return pauses.find(self.store.conn, self.now(), pole=a.pole if a else "", agent=a.id if a else chat) is not None

    def refuse(self, chat: str) -> str | None:
        """Why this agent must not answer now: paused, or its max_par_jour is reached. Valid for every agent."""
        a = self._agent(chat)
        name = a.nom if a else chat
        if self.paused(chat):
            return f"{name} est en pause. Tu peux le reprendre dans Système."
        if a and a.max_par_jour and self.runs_today(a.id) >= a.max_par_jour:
            return f"{name} a atteint sa limite de {a.max_par_jour} réponses aujourd'hui."
        return None

    async def tick(self) -> None:
        now = self.now()
        self.store.tick(now)
        notes = self.store.to_send(now)
        if self.push is not None:
            for n in notes:
                await asyncio.to_thread(self.push.notify, n["title"], n["body"], n["url"] or "/#studio", n["key"])

    async def loop(self, every: float = 30.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - never stop the loop
                log.exception("atelier tick failed")
            await asyncio.sleep(every)

    # ------------------------------------------------------------------ what the page shows
    def folder(self, slug: str) -> Path:
        return workshop() / "videos" / slug

    def _readable(self, path: Path) -> bool:
        try:
            return path.is_file() and os.access(path, os.R_OK)
        except OSError:
            return False

    def _text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")[:200_000] if self._readable(path) else ""

    def view(self, job: dict) -> dict:
        now, step = self.now(), job["running_step"]
        return {k: job[k] for k in ("id", "slug", "title", "angle", "planned_date", "state", "blocker", "note", "score",
                                    "running_step", "running_since", "preview_until", "preview_ok", "url",
                                    "published_at")} | {
            "asap": bool(job["asap"]), "slot": job["slot"] or self.store.settings()["slot"],
            "agent": atelier.STEPS[step][1] if step else None, "waiting": self.store.waiting(job, now),
            "cover": next((n for n in ("couverture.jpg", "character-sheet.jpg")
                           if self._readable(self.folder(job["slug"]) / n)), None)}

    def detail(self, job: dict) -> dict:
        folder = self.folder(job["slug"])
        pub = self._text(folder / "publication.md")
        media = {"video": f"{job['slug']}.mp4", "plain": f"{job['slug']}-sans-musique.mp4", "draft": "draft.mp4",
                 "voice": "hook-10s.mp3", "characters": "character-sheet.jpg", "sheet": "contact-sheet.jpg",
                 "cover": "couverture.jpg"}
        return {**self.view(job), "events": self.store.events(job["id"]),
                "files": {k: n for k, n in media.items() if self._readable(folder / n)},
                "docs": {k: t for k, n in DOCS.items() if (t := self._text(folder / n))},
                "caption": block(pub, "Légende"), "comment": block(pub, "Commentaire")}


def router(service: AtelierService, user) -> APIRouter:
    r = APIRouter(prefix="/api/atelier")
    store, me = service.store, [Depends(user)]

    def do(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (AtelierError, pauses.PauseError) as exc:
            raise HTTPException(422, str(exc)) from None

    # ------------------------------------------------------------------ the person
    @r.get("", dependencies=me)
    def page():
        now = service.now()
        week = now - timedelta(days=7)
        health = store.get("health", {}) or {}
        seen = health.get("at")
        limit = store.get("limit_until")
        crew = {a.id: a for a in service.registry()}
        roles = {agent: [s for s, (_, who) in atelier.STEPS.items() if who == agent] for _, agent in atelier.STEPS.values()}
        return {"jobs": [service.view(j) for j in store.jobs()], "notes": store.open_notes(),
                "pauses": pauses.active(store.conn, now), "pole": atelier.POLE,
                "settings": store.settings(), "health": health, "songs": store.songs(),
                "worker_ok": bool(seen) and now - datetime.fromisoformat(seen) < timedelta(minutes=15),
                "limit_until": limit if limit and datetime.fromisoformat(limit) > now else None,
                "cost_week": store.cost(week), "today": now.date().isoformat(), "steps": atelier.STEP_LABEL,
                "agents": [{"id": a, "name": crew[a].nom if a in crew else a.capitalize(),
                            "color": crew[a].couleur if a in crew else "#7f8a9c", "steps": roles[a]} for a in roles]}

    @r.get("/jobs/{job_id}", dependencies=me)
    def job(job_id: int):
        return service.detail(do(store.job, job_id))

    @r.get("/jobs/{job_id}/files/{name}", dependencies=me)
    def file(job_id: int, name: str, download: bool = False):
        folder = service.folder(do(store.job, job_id)["slug"]).resolve()
        path = (folder / name).resolve()
        if path.parent != folder or path.suffix not in KINDS or not service._readable(path):
            raise HTTPException(404)
        return FileResponse(path, media_type=KINDS[path.suffix], filename=path.name,
                            content_disposition_type="attachment" if download else "inline")

    @r.post("/jobs", dependencies=me)
    def add(body: TopicBody):
        return service.view(do(store.add, body.title, service.now(), body.angle, body.day, body.slot, body.asap))

    @r.post("/jobs/{job_id}/preview", dependencies=me)
    def preview(job_id: int, body: PreviewBody):
        return service.detail(do(store.preview_answer, job_id, service.now(), body.ok, body.text))

    @r.post("/jobs/{job_id}/feedback", dependencies=me)
    def feedback(job_id: int, body: FeedbackBody):
        return service.detail(do(store.feedback, job_id, service.now(), body.text, body.redo))

    @r.post("/jobs/{job_id}/move", dependencies=me)
    def move(job_id: int, body: MoveBody):
        return service.detail(do(store.move, job_id, service.now(), body.day))

    @r.post("/jobs/{job_id}/published", dependencies=me)
    def published(job_id: int, body: PublishedBody):
        return service.detail(do(store.published, job_id, service.now(), body.url.strip()))

    @r.post("/jobs/{job_id}/{action}", dependencies=me)
    def act(job_id: int, action: str):
        fn = {"accept": store.accept, "retry": store.retry, "cancel": store.cancel}.get(action)
        if fn is None:
            raise HTTPException(404)
        return service.detail(do(fn, job_id, service.now()))

    @r.post("/music", dependencies=me)
    async def song(request: Request, name: str, title: str = "", note: str = ""):
        """The file itself is the body: no form, so nothing is read beyond the size limit."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > atelier.SONG_MAX:
                raise HTTPException(413, "fichier de plus de 40 Mo")
        return await asyncio.to_thread(do, store.add_song, service.now(), name[:200], bytes(data), title[:200], note[:400])

    @r.post("/notes/{note_id}/seen", dependencies=me)
    def seen(note_id: int):
        store.seen(note_id)
        return {"ok": True}

    # ------------------------------------------------------------------ the worker
    def worker(request: Request) -> None:
        token = os.environ.get("ATELIER_WORKER_TOKEN", "")
        sent = request.headers.get("authorization", "").removeprefix("Bearer ")
        if len(token) < 24:
            raise HTTPException(503, "worker non configuré")
        # behind Caddy every outside request carries X-Forwarded-For: the worker is always local
        if request.headers.get("x-forwarded-for") or not hmac.compare_digest(sent.encode(), token.encode()):
            raise HTTPException(401)

    w = [Depends(worker)]

    @r.post("/worker/next", dependencies=w)
    def next_step():
        caps = {a.id: a.max_par_jour for a in service.registry() if a.max_par_jour}
        return {"job": store.claim(service.now(), service.runs_today, caps)}

    @r.post("/worker/pulse", dependencies=w)
    def pulse():
        return {"stop": store.must_stop(service.now())}

    @r.post("/worker/call", dependencies=w)
    def call(body: CallBody):
        job = do(store.job, body.job)
        do(store.call, body.job, body.agent, body.task, service.now(), body.ok, body.text,
           duration_s=body.duration_s, cost_usd=body.cost_usd, model=body.model)
        if service.runs is not None:
            end = int(clock.time())
            run = service.runs.start_run(body.agent, "claude", "planifié", f"{job['title']} · {body.task}", job["slug"],
                                         end - body.duration_s)
            service.runs.end_run(run, body.ok, end, atelier.clean(body.text, 300), 0, body.cost_usd)
        return {"ok": True}

    @r.post("/worker/result", dependencies=w)
    def result(body: ResultBody):
        retry = body.retry_at.astimezone(PARIS) if body.retry_at and body.retry_at.tzinfo else None
        job = do(store.finish, body.job, body.step, body.result, service.now(), body.text, body.score, retry)
        return {"state": job["state"]}

    @r.post("/worker/note", dependencies=w)
    def note(body: NoteBody):
        known = {who for _, who in atelier.STEPS.values()}
        sent = body.agent in known and store.agent_note(body.agent, body.level, body.title, body.body, "", service.now(),
                                                        "/#studio")
        return {"queued": bool(sent)}

    @r.post("/worker/heartbeat", dependencies=w)
    def heartbeat(body: BeatBody):
        now = service.now()
        return {"feedback": store.heartbeat(now, body.health, body.settings), "old": store.old_slugs(now)}

    @r.post("/worker/music", dependencies=w)
    def music():
        return {"songs": store.songs(waiting=True)}

    @r.get("/worker/music/{song_id}", dependencies=w)
    def music_file(song_id: int):
        path = store.song_path(do(store.song, song_id))
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="application/octet-stream")

    @r.post("/worker/music-filed", dependencies=w)
    def music_filed(body: SongBody):
        do(store.song_filed, body.id, service.now(), body.usable, body.text)
        return {"ok": True}

    @r.post("/worker/feedback", dependencies=w)
    def written(body: IdsBody):
        store.feedback_written(body.ids)
        return {"ok": True}

    return r


def pauses_router(service: AtelierService, user) -> APIRouter:
    """Pauses for every agent of Eterland, not only the workshop's."""
    r = APIRouter(prefix="/api/pauses", dependencies=[Depends(user)])
    conn, lock = service.store.conn, service.store.lock

    @r.get("")
    def show():
        with lock:
            return {"pauses": pauses.active(conn, service.now())}

    @r.post("")
    def pause(body: PauseBody):
        now = service.now()
        until = now + timedelta(hours=body.hours) if body.hours else None
        with lock:
            pauses.pause(conn, body.scope, body.target, now, until, body.reason)
            return {"pauses": pauses.active(conn, now)}

    @r.delete("/{scope}/{target}")
    def resume(scope: str, target: str):
        with lock:
            pauses.resume(conn, scope, target)
            return {"pauses": pauses.active(conn, service.now())}

    return r

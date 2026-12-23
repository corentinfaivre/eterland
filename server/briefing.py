"""Argos, the morning briefing. Written around 05:30 with `claude -p` (official Claude Code, the person's own
plan: web search included), with only WebSearch and WebFetch allowed: no shell, no files, no MCP tools, so a web
page cannot make it do anything but read. If Claude Code is missing or fails (plan limit reached), Hermes writes it
instead. A push notification follows at the chosen hour (Réglages > Notifications) if it is not read yet.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import briefing, claude_runner, home, review, settings

from .coach import CoachClient, CoachError
from .gym import LOCK
from .life import LifeService

log = logging.getLogger("eterland.briefing")
WRITE_AT = time.fromisoformat(os.environ.get("BRIEFING_AT", "05:30"))
LATE = timedelta(hours=6)
TIMEOUT = 20 * 60


class ArgosClient:
    def __init__(self, binary: str | None = None, coach: CoachClient | None = None):
        self.binary = binary if binary is not None else (os.environ.get("CLAUDE_BIN") or shutil.which("claude"))
        self.coach = coach

    def command(self) -> list[str]:
        return claude_runner.command(self.binary, model=os.environ.get("ARGOS_MODEL", "sonnet"),
                                     tools=("WebSearch", "WebFetch"),
                                     deny=("Bash", "Edit", "Write", "Read", "Glob", "Grep", "NotebookEdit", "Task"))

    async def _claude(self, text: str) -> str:
        workdir = home.data_dir() / "argos"
        workdir.mkdir(parents=True, exist_ok=True)
        proc = await asyncio.create_subprocess_exec(*self.command(), cwd=workdir, env=claude_runner.environment(),
                                                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(text.encode()), TIMEOUT)
        except asyncio.TimeoutError:
            proc.kill()
            raise CoachError("claude -p : trop long")
        try:
            answer = claude_runner.parse(out, err, datetime.now())
        except claude_runner.ClaudeError as exc:
            raise CoachError(f"claude -p : {exc}") from exc
        if not answer.text:
            raise CoachError("claude -p : réponse vide")
        return answer.text

    async def _hermes(self, text: str, day: date) -> str:
        if self.coach is None:
            raise CoachError("pas de Hermes")
        parts = []
        async for event in self.coach.stream(text, f"argos-{day.isoformat()}"):
            if event["type"] == "delta":
                parts.append(event["text"])
        return "".join(parts)

    async def write(self, day: date) -> tuple[str, str]:
        """(markdown, engine). Claude Code first, Hermes if it is missing or fails."""
        text = briefing.prompt(day, os.environ.get("ARGOS_PROFILE", ""))
        if self.binary and os.environ.get("ARGOS_ENGINE", "claude") != "hermes":
            try:
                return await self._claude(text), "claude"
            except CoachError as exc:
                log.warning("argos claude -p: %s, falling back to Hermes", exc)
        return await self._hermes(text, day), "hermes"


class BriefingService:
    def __init__(self, life: LifeService, argos: ArgosClient, push=None, journal=None, refuse=None):
        self.refuse = refuse or (lambda agent: None)        # why Argos must not run now: paused, or his daily limit
        self.life, self.argos, self.push, self.journal = life, argos, push, journal
        self.running = False
        self.mail_line = lambda: ""            # what Iris found this morning, added to the notification

    @property
    def db(self):
        return self.life.db

    async def run(self, day: date) -> dict | None:
        if self.running:
            return None
        self.running = True
        run_id = self.journal.start("argos", "planifié", f"Briefing du {day.isoformat()}", f"argos-{day}") \
            if self.journal else None
        try:
            markdown, engine = await self.argos.write(day)
            if "# Briefing" not in markdown:
                raise CoachError("briefing vide ou mal formé")
            with LOCK:
                saved = briefing.save(self.db, day, markdown, engine, self.life.now())
            if self.journal:
                self.journal.end(run_id, True, "", 0)
            log.info("briefing %s written by %s (%s items)", day, engine, saved["items"])
            return saved
        except Exception as exc:  # noqa: BLE001
            log.warning("briefing %s failed: %s", day, exc)
            if self.journal:
                self.journal.end(run_id, False, str(exc)[:300], 0)
            return None
        finally:
            self.running = False

    async def tick(self) -> None:
        now = self.life.now()
        day = now.date()
        with LOCK:
            today = briefing.get(self.db, day)
            tried = self.db.get_state(f"argos_tried:{day}")
        start = datetime.combine(day, WRITE_AT, tzinfo=now.tzinfo)
        if today is None and start <= now <= start + LATE and tried is None and self.refuse("argos") is None:
            with LOCK:
                self.db.set_state(f"argos_tried:{day}", now.isoformat(timespec="minutes"))
            today = await self.run(day)
        if today is None or today["read"] or self.push is None:
            return
        with LOCK:
            on = settings.get(self.db, "notify.briefing")
            at = settings.get(self.db, "notify.briefing_at") or "07:00"
            sent = self.db.get_state(f"notified:briefing:{day}")
        when = datetime.combine(day, time.fromisoformat(at), tzinfo=now.tzinfo)
        if on and sent is None and when <= now <= when + LATE:
            with LOCK:
                self.db.set_state(f"notified:briefing:{day}", now.isoformat(timespec="minutes"))
            text = " · ".join(filter(None, (self.mail_line(), today["takeaway"] or "Ton briefing du jour est prêt.")))
            await asyncio.to_thread(self.push.notify, "📰 Briefing d'Argos", text,
                                    "/#home?briefing=1", f"briefing-{day}")

    async def loop(self, every: float = 60.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - never stop the loop
                log.exception("briefing tick failed")
            await asyncio.sleep(every)


class ReadBody(BaseModel):
    day: str | None = None


def router(service: BriefingService, user) -> APIRouter:
    r = APIRouter(prefix="/api/briefing", dependencies=[Depends(user)])

    def _day(value: str | None) -> date:
        if not value:
            return review.current_day(service.life.now())
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise HTTPException(422, "date invalide")

    @r.get("")
    def show(day: str | None = None):
        with LOCK:
            d = _day(day)
            item = briefing.get(service.db, d) if day else (briefing.get(service.db, d) or briefing.latest(service.db))
            return {"briefing": item, "today": d.isoformat(), "recent": briefing.recent(service.db),
                    "running": service.running}

    @r.post("/read")
    def read(body: ReadBody):
        with LOCK:
            d = _day(body.day)
            service.life.reload()
            now = service.life.now()
            today = d == review.current_day(now)      # only today's opening ticks "Lire le briefing"
            briefing.mark_read(service.db, d, now, review.habits_config(service.life.program) if today else None)
            return {"ok": True}

    @r.post("/run")
    async def run_now():
        if service.running:
            return {"started": False, "running": True}
        refused = service.refuse("argos")
        if refused:
            raise HTTPException(423, refused)
        asyncio.get_running_loop().create_task(service.run(review.current_day(service.life.now())))
        return {"started": True}

    return r

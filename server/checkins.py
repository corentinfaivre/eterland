"""The two Coach rendez-vous, started by the web app (they used to be Hermes cron jobs delivered to
Telegram): 21:30 evening review every day, 19:00 weekly review on Sunday.

Coach runs in the day's web session, so the user's answer in the app continues the same conversation.
The card itself is put in the chat by the MCP tool send_day_card / send_week_card; Coach's short text
is stored after it, then one push notification is sent. Each job runs at most once per day (state
table); after a restart it still runs if less than CATCH_UP late.
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .coach import CoachClient, CoachError, session_id
from .push import Push
from .store import WebStore

log = logging.getLogger("eterland.checkins")
PARIS = ZoneInfo("Europe/Paris")
CATCH_UP = timedelta(hours=2)


@dataclass(frozen=True)
class Checkin:
    id: str
    at: time
    weekday: int | None      # 6 = Sunday, None = every day
    prompt: str
    title: str
    strong: bool = True      # the reviews run on the stronger model (REVIEW_MODEL), the rest stays on Haiku


def review_model() -> tuple[str, str] | None:
    """(provider, model) of the reviews. REVIEW_MODEL=off keeps Hermes' default model."""
    model = os.environ.get("REVIEW_MODEL", "claude-sonnet-5-5").strip()
    if not model or model == "off":
        return None
    return os.environ.get("REVIEW_PROVIDER", "anthropic").strip() or "anthropic", model


CHECKINS = (
    Checkin("evening", time(21, 30), None,
            "Fais le bilan du soir Eterland : charge le skill eterland-evening-review et suis-le.",
            "📋 Bilan du soir"),
    Checkin("weekly", time(19, 0), 6,
            "Fais la revue du dimanche Eterland : charge le skill eterland-weekly-review et suis-le.",
            "📈 Revue de la semaine"),
)


# the Sunday before the first tracked week: no past week to review, but the coming one is prepared
FIRST_WEEK = ("Le suivi commence le {start}. Ne fais aucun bilan, n'envoie pas de carte et ne pose aucune question sur les jours "
              "passés : rien n'était suivi. Prépare avec lui sa première semaine, celle du lundi {monday}. "
              "Appelle propose_gym_slots avec week_start={monday}, et todo_list. Puis écris un seul message court : "
              "1) ce qui l'attend dans la semaine (cours, rendez-vous, to-do à échéance) ; "
              "2) ses jours et heures de salle proposés, samedi compris, en liste numérotée ; "
              "3) deux questions : ces créneaux lui vont-ils, et y a-t-il un jour spécial (examen, sortie) ? "
              "Si l'agenda n'est pas connu pour un jour, dis-le. N'enregistre rien avant sa réponse. Après son accord, suis les "
              "points 5 et 6 du skill eterland-weekly-review, puis demande-lui à quelle heure il veut un rappel pour ses habitudes.")


def due(checkin: Checkin, now: datetime, last_run: str | None) -> bool:
    if checkin.weekday is not None and now.weekday() != checkin.weekday:
        return False
    start = datetime.combine(now.date(), checkin.at, tzinfo=now.tzinfo)
    return start <= now < start + CATCH_UP and last_run != now.date().isoformat()


class Checkins:
    def __init__(self, store: WebStore, coach: CoachClient, push: Push | None, checkins=CHECKINS, journal=None,
                 paused=None, memory=None):
        self.memory = memory        # core.qg.Memory: what the person asked every agent to know
        self.paused = paused or (lambda agent: False)
        self.journal = journal      # server.system.RunJournal: each check-in is a "planifié" run of Milon
        self.store = store
        self.coach = coach
        self.push = push
        self.checkins = checkins
        store.conn.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT)")

    def _last(self, checkin: Checkin) -> str | None:
        row = self.store.conn.execute("SELECT value FROM state WHERE key = ?",
                                      (f"web_checkin:{checkin.id}",)).fetchone()
        return row[0] if row else None

    def _mark(self, checkin: Checkin, day: str) -> None:
        self.store.conn.execute("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE "
                                "SET value = excluded.value", (f"web_checkin:{checkin.id}", day))

    def _before_start(self, now: datetime) -> date | None:
        """The first tracked day while it is still to come (core.tracking): nothing to review yet."""
        row = self.store.conn.execute("SELECT value FROM state WHERE key = 'tracking_start'").fetchone()
        return date.fromisoformat(row[0]) if row and row[0] and now.date().isoformat() < row[0] else None

    def _for_now(self, checkin: Checkin, now: datetime) -> Checkin | None:
        """The check-in as it runs today, None when there is nothing to say."""
        start = self._before_start(now)
        if not start:
            return checkin
        monday = now.date() + timedelta(days=7 - now.weekday())
        if checkin.id != "weekly" or start >= monday + timedelta(days=7):
            return None
        return replace(checkin, title="📅 Ta première semaine", prompt=FIRST_WEEK.format(start=start, monday=monday))

    async def tick(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now(PARIS)
        ran = []
        for checkin in self.checkins:
            if due(checkin, now, self._last(checkin)) and not self.paused("coach") and (todo := self._for_now(checkin, now)):
                self._mark(checkin, now.date().isoformat())   # before running: never twice, even on a crash
                await self.run(todo, now)
                ran.append(checkin.id)
        return ran

    async def run(self, checkin: Checkin, now: datetime) -> None:
        sid = session_id(now)
        parts: list[str] = []
        run_id = self.journal.start("coach", "planifié", checkin.title, sid) if self.journal else None
        tools = 0
        try:
            prompt = self.memory.wrap("coach", checkin.prompt, sid) if self.memory else checkin.prompt
            async for event in self.coach.stream(prompt, sid,
                                                 model=review_model() if checkin.strong else None):
                if event["type"] == "delta":
                    parts.append(event["text"])
                elif event["type"] == "tool":
                    tools += 1
        except CoachError as exc:
            log.warning("checkin %s: %s", checkin.id, exc)
            if self.journal:
                self.journal.end(run_id, False, str(exc), tools)
            if self.push:
                await asyncio.to_thread(self.push.notify, checkin.title,
                                        "Milon n'a pas pu préparer le bilan. Ouvre l'app pour le faire.", "/#coach")
            return
        text = "".join(parts).strip()
        if self.journal:
            self.journal.end(run_id, True, "", tools)
        if text:
            self.store.add_message("coach", "assistant", text, sid)
        log.info("checkin %s done", checkin.id)
        if self.push:
            body = text.splitlines()[0] if text else "Ta carte est prête."
            await asyncio.to_thread(self.push.notify, checkin.title, body, "/#coach", checkin.id)

    async def loop(self, every: float = 30.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - the loop must survive anything
                log.exception("checkins tick failed")
            await asyncio.sleep(every)

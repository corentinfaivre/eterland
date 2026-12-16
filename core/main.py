"""Entry point: python -m core.main  (run from the repository root)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, time, timedelta
from pathlib import Path

import httpx
from telegram import Bot, BotCommand
from telegram.ext import Application, ContextTypes

from .calendar_source import fetch_icloud, fetch_ics
from .config import load_config
from . import home
from . import overrides
from .db import Database
from .dispatcher import Dispatcher
from .hevy import HevyClient, HevyError
from .hevy import sync as hevy_sync
from .planner import plan_day
from .program import load_program
from .pushover import Pushover
from .reminders_bot import RemindersBot
from .review import start_review_mode
from .rich import RichSender, View, para, text_to_html

RETRY_PREFIX = "🔁 Rappel\n"

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("eterland")


def load_env(path: Path) -> None:
    """Tiny .env loader (KEY=value lines). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing {name} in .env")
    return value


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx logs every request URL at INFO; calendar feed URLs carry a private key.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)  # one log line per tick is noise
    load_env(ROOT / ".env")

    db = Database(home.db_path())
    config = load_config(home.config_dir(), db=db)           # YAML + changes made from the Réglages bot
    config_version = overrides.version(db)
    tz = config.settings.timezone
    chat_id = int(require("TELEGRAM_CHAT_ID"))
    pushover_token = os.environ.get("PUSHOVER_APP_TOKEN", "").strip()
    pushover_user = os.environ.get("PUSHOVER_USER_KEY", "").strip()
    pushover = Pushover(pushover_token, pushover_user) if pushover_token and pushover_user else None
    if pushover is None:
        log.warning("Pushover not configured: Pushover reminders will be marked failed")

    app = Application.builder().token(require("RAPPELS_BOT_TOKEN")).build()
    program = load_program(home.config_dir(), db=db)
    bot = RemindersBot(app, db, config, chat_id, program)

    coach_token = os.environ.get("COACH_BOT_TOKEN", "").strip()
    coach_bot = Bot(coach_token) if coach_token else None

    coach_rich = RichSender(coach_bot, config.settings.rich_reminders) if coach_bot else None

    class CoachSender:
        """Sends through the Coach bot (Hermes reads the answers). Never reads updates itself."""
        async def send_text(self, text: str) -> int | None:
            retry = text.startswith(RETRY_PREFIX)
            body = text[len(RETRY_PREFIX):] if retry else text
            rich_html = (para("<b>🔁 Rappel</b>") if retry else "") + text_to_html(body)
            message = await coach_rich.send(chat_id, View(rich_html, text))
            return message.message_id if message else None

    if coach_bot is None:
        log.warning("COACH_BOT_TOKEN missing: meal prompts go through the Rappels bot")
    dispatcher = Dispatcher(db, config, bot, pushover, CoachSender() if coach_bot else None)
    alert_state = {"last": None}

    async def alert(text: str) -> None:
        now = datetime.now(tz)
        if alert_state["last"] and now - alert_state["last"] < timedelta(hours=1):
            return
        alert_state["last"] = now
        try:
            if pushover:
                await pushover.send(f"⚠️ Eterland : {text}", priority=1)
            else:
                await app.bot.send_message(chat_id=chat_id, text=f"⚠️ Eterland : {text}")
        except Exception:
            log.exception("could not send alert")

    async def plan_job(context: ContextTypes.DEFAULT_TYPE) -> None:
        now = datetime.now(tz)
        try:
            plan_day(db, config, now.date(), now)
            db.set_state("last_plan", now.isoformat())
        except Exception as exc:
            log.exception("planning failed")
            await alert(f"planification en échec ({exc.__class__.__name__})")

    icloud_user = os.environ.get("ICLOUD_USERNAME", "").strip()
    icloud_password = os.environ.get("ICLOUD_APP_PASSWORD", "").strip()
    bot.icloud = (icloud_user, icloud_password) if icloud_user and icloud_password else None
    ent_url = os.environ.get("ENT_ICAL_URL", "").strip()
    cal_settings = config.settings.calendars

    def sync_calendars() -> tuple[int, list[str], str]:
        """iCloud gives every calendar, the timetable included. The ENT link, when it works,
        replaces the iCloud copy of the timetable (fresher). If it fails, the iCloud copy is kept."""
        today = datetime.now(tz).date()
        last = today + timedelta(days=cal_settings.days_ahead)
        events, names, school_source = [], [], "icloud"
        if icloud_user and icloud_password:
            events, names = fetch_icloud(icloud_user, icloud_password, today,
                                         last + timedelta(days=1), tz, exclude=set())
        if ent_url:
            try:
                ent_events = fetch_ics(ent_url, cal_settings.school_calendar, today,
                                       last + timedelta(days=1), tz)
            except Exception as exc:
                school = cal_settings.school_calendar
                if any(e.calendar == school for e in events):
                    log.warning("ENT link unusable, using the iCloud copy of the timetable: %s", exc)
                    school_source = f"icloud (ENT en échec : {exc.__class__.__name__})"
                else:
                    # The iCloud copy is not readable (subscribed calendar): keep the last ENT snapshot
                    log.warning("ENT link unusable, keeping the previous timetable snapshot: %s", exc)
                    events += db.events_between(today, last, calendar=school)
                    school_source = f"dernière synchro ENT (échec : {exc.__class__.__name__})"
            else:
                events = [e for e in events if e.calendar != cal_settings.school_calendar] + ent_events
                school_source = "ent"
        db.replace_events(today, last, events)
        db.set_state("calendar_synced_through", last.isoformat())
        db.set_state("calendar_synced_at", datetime.now(tz).isoformat())
        db.set_state("school_source", school_source)
        return len(events), names, school_source

    async def calendar_job(context: ContextTypes.DEFAULT_TYPE | None) -> None:
        if not ((icloud_user and icloud_password) or ent_url):
            return
        try:
            count, names, school_source = await asyncio.to_thread(sync_calendars)
            log.info("calendar sync: %d event(s), timetable from %s, iCloud calendars: %s",
                     count, school_source, ", ".join(names) or "-")
        except Exception as exc:
            log.exception("calendar sync failed")
            await alert(f"lecture de l'agenda en échec ({exc.__class__.__name__}), horaires de la dernière synchro")
            return
        await plan_job(context)

    async def tick_job(context: ContextTypes.DEFAULT_TYPE) -> None:
        if overrides.version(db) != config_version:
            # A setting changed from the Réglages bot: stop, systemd (Restart=always) starts us again
            # with the new configuration ~10 s later. Simpler and safer than patching live objects.
            log.info("configuration changed (version %s): restarting", overrides.version(db))
            context.application.stop_running()
            return
        try:
            await dispatcher.tick(datetime.now(tz))
        except Exception as exc:
            log.exception("tick failed")
            await alert(f"envoi des rappels en échec ({exc.__class__.__name__})")

    async def backup_job(context: ContextTypes.DEFAULT_TYPE | None) -> None:
        """Nightly local copy (data/backups, 14 days). Protects against a bad update or a corrupted file,
        not against losing the server: see README for the off-site copy."""
        try:
            path = await asyncio.to_thread(db.backup, home.data_dir() / "backups")
            log.info("backup written: %s", path.name)
        except Exception as exc:
            log.exception("backup failed")
            await alert(f"sauvegarde en échec ({exc.__class__.__name__})")

    heartbeat_url = os.environ.get("HEARTBEAT_URL", "").strip()

    async def heartbeat_job(context: ContextTypes.DEFAULT_TYPE | None) -> None:
        """Ping an outside monitor (e.g. healthchecks.io): if the pings stop (server down, service
        crashed), it alerts by email. Nothing on this server can report its own death."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.get(heartbeat_url)
        except httpx.HTTPError as exc:
            log.warning("heartbeat failed: %s", exc)

    hevy_key = os.environ.get("HEVY_API_KEY", "").strip()
    hevy = HevyClient(hevy_key) if hevy_key and bot.training is not None else None

    async def hevy_job(context: ContextTypes.DEFAULT_TYPE | None) -> None:
        if hevy is None:
            return
        now = datetime.now(tz)
        try:
            added = await asyncio.to_thread(hevy_sync, hevy, db, bot.training, tz, now)
        except (HevyError, httpx.HTTPError) as exc:
            log.warning("Hevy sync failed: %s", exc)
            failures = int(db.get_state("hevy_failures") or 0) + 1
            db.set_state("hevy_failures", str(failures))
            if failures == 6:  # ~1 h of failures in a row
                await alert(f"import Hevy en échec depuis 1 h ({exc})")
            return
        except Exception as exc:
            log.exception("Hevy sync crashed")
            await alert(f"import Hevy en échec ({exc.__class__.__name__})")
            return
        db.set_state("hevy_failures", "0")
        if added:
            log.info("Hevy: %d new workout(s)", len(added))
            # Review mode: no message, the session shows in the 21:30 card and /salle
            plan_day(db, config, now.date(), now)

    async def startup(application: Application) -> None:
        if coach_bot is not None:
            await coach_bot.initialize()
            bot.coach_url = f"https://t.me/{coach_bot.username}"
        if bot.training is not None:
            db.set_state("gym_rotation", json.dumps(bot.training.rotation))
        start_review_mode(db, datetime.now(tz).date())
        # Plan right away (a run_once job can be dropped as "missed" while the bot is starting)
        await plan_job(None)
        await calendar_job(None)
        await application.bot.set_my_commands([
            BotCommand("today", "La journée : repas, total, séance, poids, demain"),
            BotCommand("salle", "Prochaine séance et objectifs série par série"),
            BotCommand("semaine", "Les 7 derniers jours"),
            BotCommand("demain", "Cours, transport, midi et salle de demain"),
            BotCommand("suivi", "Régularité : séries, records, % sur 4 semaines, poids"),
            BotCommand("courses", "Liste de courses des 7 prochains jours"),
            BotCommand("reveil", "Décaler le réveil : /reveil 8h · /reveil off"),
            BotCommand("agenda", "Les événements du jour"),
            BotCommand("modules", "Ce qui est actif"),
            BotCommand("help", "Aide"),
        ])

    app.post_init = startup
    grace = {"misfire_grace_time": 300, "coalesce": True}
    jobs = app.job_queue
    jobs.run_daily(plan_job, time=time(0, 5, tzinfo=tz), job_kwargs=grace)
    jobs.run_repeating(plan_job, interval=6 * 3600, first=6 * 3600, job_kwargs=grace)  # safety net
    jobs.run_repeating(tick_job, interval=30, first=10, job_kwargs=grace)
    jobs.run_repeating(calendar_job, interval=cal_settings.refresh_minutes * 60,
                       first=cal_settings.refresh_minutes * 60, job_kwargs=grace)

    if hevy is not None:
        jobs.run_repeating(hevy_job, interval=10 * 60, first=60, job_kwargs=grace)
    jobs.run_daily(backup_job, time=time(3, 30, tzinfo=tz), job_kwargs=grace)
    if heartbeat_url:
        jobs.run_repeating(heartbeat_job, interval=5 * 60, first=30, job_kwargs=grace)

    log.info("Eterland core started with %d module(s)", len(config.modules))
    app.run_polling(allowed_updates=["message", "callback_query"], drop_pending_updates=True)


if __name__ == "__main__":
    main()

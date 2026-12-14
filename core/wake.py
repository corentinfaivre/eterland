"""Change the wake-up time of one day: the whole morning follows, and an "⏰ Réveil HH:MM" event is
written to the Eterland calendar so an iPhone Shortcut can set the real alarm (see README)."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta

from .calendar_source import Event, create_icloud_event, delete_icloud_event
from .config import Config
from .day_context import WAKE_EVENT_PREFIX, _minutes
from .db import Database
from .planner import build_day_plan, plan_day, plan_reminders

log = logging.getLogger(__name__)
EARLIEST, LATEST = time(5, 0), time(11, 0)


def parse_wake(text: str) -> time | None:
    """'8', '8h', '8h30', '08:30', '8.30' -> time. None if unreadable."""
    raw = text.strip().lower().replace("h", ":").replace(".", ":").rstrip(":")
    if not raw:
        return None
    if ":" not in raw:
        raw += ":00"
    try:
        hours, minutes = (int(part) for part in raw.split(":", 1))
        return time(hours, minutes)
    except ValueError:
        return None


def default_wake(config: Config, db: Database, day: date) -> time:
    plan = build_day_plan(db, config, day)
    base = config.settings.day_types[plan.day_type].get("wake")
    return base if isinstance(base, time) else time.fromisoformat(str(base))


def morning(db: Database, config: Config, day: date) -> list[dict]:
    """Reminders planned before noon, to show what moved."""
    plan = build_day_plan(db, config, day)
    return [{"time": f"{due:%H:%M}", "text": text.split("\n", 1)[0], "channel": reminder.channel}
            for reminder, due, text in plan_reminders(plan, config, db.module_overrides()) if due.hour < 12]


def set_wake(db: Database, config: Config, day: date, wake: time | None, now: datetime, actor: str) -> dict:
    """wake=None goes back to the usual time. Replans today's pending items right away;
    another day is planned at 00:05 with the change."""
    if wake is not None and not EARLIEST <= wake <= LATEST:
        return {"error": f"heure de réveil entre {EARLIEST:%H:%M} et {LATEST:%H:%M}"}
    if day < now.date():
        return {"error": "ce jour est passé"}
    usual = default_wake(config, db, day)
    base_plan = build_day_plan(db, config, day)
    departure = base_plan.anchors.get("departure")
    if wake is not None and departure and _minutes(wake, departure) < 15:
        return {"error": f"réveil à {wake:%H:%M} : trop tard pour partir à {departure:%H:%M} "
                         f"(cours à {base_plan.anchors.get('first_class', departure):%H:%M}). "
                         "Si tu pars plus tard (bus, cours annulé), change d'abord le transport ou l'agenda."}
    if wake is None or wake == usual:
        db.delete_day_override(day, "wake")
    else:
        if day == now.date() and datetime.combine(day, min(wake, usual), tzinfo=now.tzinfo) <= now:
            return {"error": "le réveil de ce matin est déjà passé : change plutôt l'heure de demain"}
        db.set_day_override(day, "wake", f"{wake:%H:%M}")
    if day == now.date():
        plan_day(db, config, day, now)
    db.audit(now, actor, "set_wake", f"{day.isoformat()} {wake:%H:%M}" if wake else f"{day.isoformat()} usual")
    plan = build_day_plan(db, config, day)
    effective = plan.anchors.get("wake", usual)
    result = {"day": day.isoformat(), "wake": f"{effective:%H:%M}", "usual_wake": f"{usual:%H:%M}",
              "bedtime_unchanged": f"{plan.anchors['bedtime']:%H:%M}" if "bedtime" in plan.anchors else None,
              "morning": morning(db, config, day), "warnings": plan.warnings}
    if abs(_minutes(usual, effective)) > 60:
        result["program_note"] = ("Le programme recommande un lever à la même heure ±1 h, même le week-end "
                                  "(une grasse matinée décale l'horloge et rend le lundi dur).")
    return result


def sync_alarm_event(db: Database, config: Config, day: date, credentials: tuple[str, str] | None) -> str:
    """Keep exactly one '⏰ Réveil' event in the Eterland calendar for a day with a changed wake time
    (none on a usual day). Returns a short status for the user."""
    if not credentials:
        return "iCloud non configuré : règle le réveil de l'iPhone toi-même"
    calendar = config.settings.calendars.agent_calendar
    tz = config.settings.timezone
    key = f"wake_event:{day.isoformat()}"
    old_uid = db.get_state(key)
    wake_value = db.day_overrides(day).get("wake")
    try:
        if old_uid:
            try:
                delete_icloud_event(*credentials, calendar, old_uid)
            except Exception:  # already deleted by hand: fine
                log.info("old wake event %s not found", old_uid)
            db.remove_event(old_uid)
            db.set_state(key, None)
        if not wake_value:
            return "réveil habituel : l'alarme de l'iPhone repasse à l'heure normale (raccourci du soir)"
        start = datetime.combine(day, time.fromisoformat(wake_value), tzinfo=tz)
        title = f"{WAKE_EVENT_PREFIX} {wake_value}"
        uid = create_icloud_event(*credentials, calendar, title, start, start + timedelta(minutes=5))
        db.set_state(key, uid)
        db.add_event(Event(uid=uid, calendar=calendar, title=title, start=start,
                           end=start + timedelta(minutes=5), location="", all_day=False, source="eterland"))
        return f"événement « {title} » écrit dans {calendar} : le raccourci iPhone règlera l'alarme"
    except Exception as exc:
        log.warning("wake event sync failed: %s", exc)
        return f"impossible d'écrire l'événement de réveil ({exc.__class__.__name__}) : règle l'alarme toi-même"

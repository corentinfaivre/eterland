"""Day notifications that come from the plan rather than from a to-do: habits at their own time, the gym
session, the subscriptions to cancel, the 21:00 journal. Each one is sent at most once per day (state key) and only within an hour of
its time, so a restart never sends a pile of late ones (a cancellation to confirm waits until midnight). Turned on or off in Réglages > Notifications."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from . import finance, meditation, review, settings, sleep, tracking
from .config import Config
from .db import Database
from .planner import build_day_plan
from .program import Program

LATE = timedelta(hours=1)


def _due(db: Database, key: str, at: datetime, now: datetime) -> bool:
    if not at <= now <= at + LATE:
        return False
    if db.get_state(key):
        return False
    db.set_state(key, now.isoformat(timespec="minutes"))
    return True


def _at(day: date, hhmm: str | time, now: datetime) -> datetime:
    t = hhmm if isinstance(hhmm, time) else time.fromisoformat(hhmm)
    return datetime.combine(day, t, tzinfo=now.tzinfo)


def _habit_done(db: Database, key: str, day: date) -> bool:
    row = db.conn.execute("SELECT done FROM habits WHERE habit = ? AND date = ?", (key, day.isoformat())).fetchone()
    return bool(row and row["done"])


def _journal_written(db: Database, day: date) -> bool:
    marks = db.life_marks(day.isoformat())
    return any(v for (d, k), v in marks.items() if k in ("note", "highlight", "gratitude", "mood"))


def day_alerts(db: Database, config: Config, program: Program, now: datetime) -> list[dict]:
    day = now.date()
    if tracking.waiting(db, now):   # the plan starts later: only the money does not wait
        return finance.alerts(db, now)
    out: list[dict] = []
    wd = review.DAY_ABBR[day.weekday()]
    if settings.get(db, "notify.habits"):
        for key, h in review.habits_config(program).items():
            at = h.get("notify_at")
            if not at or wd not in h.get("weekdays", review.DAY_ABBR):
                continue
            if _habit_done(db, key, day):
                continue
            if _due(db, f"notified:habit:{key}:{day}", _at(day, at, now), now):
                out.append({"title": h["label"], "body": h.get("detail") or "C'est le moment.", "url": "/#calendrier?v=todo",
                            "tag": f"habit-{key}"})
    if settings.get(db, "notify.gym"):
        plan = build_day_plan(db, config, day)
        start = plan.anchors.get("gym_start")
        if start:
            before = int(settings.get(db, "notify.gym_before") or 60)
            at = _at(day, start, now) - timedelta(minutes=before)
            if _due(db, f"notified:gym:{day}", at, now):
                name = plan.context.get("gym_session", "").strip(" ()")
                out.append({"title": "Salle" + (f" · {name}" if name else ""),
                            "body": f"Séance à {start:%H:%M}. Sac, gourde, collation d'avant-séance.",
                            "url": "/#salle", "tag": f"gym-{day}"})
    if settings.get(db, "notify.meditation"):
        goal = float(settings.get(db, "health.sleep_goal") or 8)
        tip = meditation.suggestion(db, day, sleep.overview(db, day, goal, 30))
        if not tip["done"] and _due(db, f"notified:meditation:{day}", _at(day, tip["at"], now), now):
            out.append({"title": f"🧘 {tip['label']} · {tip['minutes']} min", "body": tip["reason"],
                        "url": "/#sante?t=meditation", "tag": f"meditation-{day}"})
    out += finance.alerts(db, now)
    if settings.get(db, "notify.journal"):
        at = _at(day, settings.get(db, "notify.journal_at") or "21:00", now)
        if not _journal_written(db, day) and _due(db, f"notified:journal:{day}", at, now):
            out.append({"title": "✍️ Journal", "body": "Deux minutes pour ta journée : humeur, énergie, ce qui a compté. "
                        "Milon le lira au bilan de 21:30.", "url": "/#calendrier?v=journal", "tag": f"journal-{day}"})
    return out

"""Turn the module configuration + the day's plan into concrete reminders, and keep them in sync."""
from __future__ import annotations

import json

from datetime import date, datetime, time, timedelta

from .config import AT_PATTERN, Config, Reminder, parse_clock
from .day_context import DayPlan, compute_day, tomorrow_question_needed
from .db import Database

LATE_GRACE = timedelta(minutes=30)  # an item planned this late in the past is not sent anymore


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return ""


def resolve_at(at: str, anchors: dict[str, time]) -> time | None:
    """'10:00' -> 10:00 ; 'lunch+15m' -> anchor + 15 min ; missing anchor -> None."""
    match = AT_PATTERN.match(at)
    if not match:
        return None
    if match["clock"]:
        return parse_clock(match["clock"])
    base = anchors.get(match["anchor"])
    if base is None:
        return None
    offset = int(match["offset"][:-1]) if match["offset"] else 0
    shifted = datetime.combine(date(2000, 1, 1), base) + timedelta(minutes=offset)
    return shifted.time()


def enabled_modules(config: Config, overrides: dict[str, bool]) -> list[str]:
    return [m.id for m in config.modules.values() if overrides.get(m.id, m.enabled)]


def calendar_known(db: Database, day: date) -> bool:
    through = db.get_state("calendar_synced_through")
    return bool(through) and day.isoformat() <= through


def build_day_plan(db: Database, config: Config, day: date) -> DayPlan:
    events = db.events_for_date(day) if calendar_known(db, day) else None
    plan = compute_day(day, events, config, db.day_overrides(day))
    nxt_day = day + timedelta(days=1)
    nxt = compute_day(nxt_day, db.events_for_date(nxt_day) if calendar_known(db, nxt_day) else None,
                      config, db.day_overrides(nxt_day))
    plan.context["prep_tomorrow"] = prep_for(nxt)
    if "gym_start" in plan.anchors and not plan.context.get("gym_session"):
        name = default_session(db)  # no name in the calendar (or Saturday template): next in the rotation
        plan.context["gym_session"] = f" ({name})" if name else ""
    return plan


def prep_for(nxt: DayPlan) -> str:
    """What to get ready the evening before (program: "Tout prêt la veille"). Empty = nothing to do."""
    parts = []
    if nxt.day_type == "school" and "departure" in nxt.anchors:
        parts.append("sac de cours")
        if nxt.context.get("snack_where") == " (sac)":
            parts.append("collation du sac")
        parts.append("gourde pleine")
    if "gym_start" in nxt.anchors:
        parts.append("sac de salle + 2e gourde")
    return " · ".join(parts)


def default_session(db: Database) -> str:
    """Next session of the rotation. The rotation is copied to the state by core.main at startup."""
    rotation = json.loads(db.get_state("gym_rotation") or "[]")
    if not rotation:
        return ""
    return rotation[int(db.get_state("gym_next_index") or 0) % len(rotation)]


def conditions_hold(conditions: tuple[str, ...], plan: DayPlan, at: time) -> bool:
    a = plan.anchors
    school = plan.day_type == "school" and "departure" in a and "home_arrival" in a
    for condition in conditions:
        if condition == "at_school":
            ok = school and a["departure"] <= at < a["home_arrival"]
        elif condition == "lunch_at_iut":
            ok = school and plan.lunch == "iut"
        elif condition == "lunch_at_home":
            ok = school and plan.lunch == "home"
        elif condition == "prep_needed":  # something to get ready for tomorrow
            ok = bool(plan.context.get("prep_tomorrow"))
        elif condition == "long_day":  # static template (calendar unknown) = a full day
            ok = school and a.get("last_class", a["home_arrival"]) >= time(15, 0)
        else:
            ok = False
        if not ok:
            return False
    return True


def plan_reminders(plan: DayPlan, config: Config, module_overrides: dict[str, bool],
                   ) -> list[tuple[Reminder, datetime, str]]:
    """Pure: list of (reminder, due datetime, rendered text) for the day, sorted by time."""
    tz = config.settings.timezone
    context = _SafeDict(plan.context)
    planned = []
    for module_id in enabled_modules(config, module_overrides):
        for reminder in config.modules[module_id].reminders:
            if reminder.days and plan.day_type not in reminder.days:
                continue
            if reminder.weekdays and plan.day.weekday() not in reminder.weekdays:
                continue
            at = resolve_at(reminder.at, plan.anchors)
            if at is None or not conditions_hold(reminder.only_if, plan, at):
                continue
            text = reminder.text.format_map(context)
            planned.append((reminder, datetime.combine(plan.day, at, tzinfo=tz), text))
    planned.sort(key=lambda entry: (entry[1], entry[0].id))
    return planned


def plan_day(db: Database, config: Config, day: date, now: datetime) -> int:
    """Insert or update the day's items (idempotent). Pending items follow schedule changes;
    items already sent, answered or skipped are never touched. Returns the number of changes."""
    plan = build_day_plan(db, config, day)
    tomorrow = build_day_plan(db, config, day + timedelta(days=1))
    if tomorrow_question_needed(tomorrow):
        plan.anchors["tomorrow_question"] = config.settings.school_day.tomorrow_question

    existing = {row["reminder_id"]: row for row in db.items_for_date(day.isoformat())}
    planned_ids = set()
    changes = 0
    for reminder, due, text in plan_reminders(plan, config, db.module_overrides()):
        planned_ids.add(reminder.id)
        row = existing.get(reminder.id)
        late = due < now - LATE_GRACE
        if row is None:
            changes += db.insert_item({
                "date": day.isoformat(), "reminder_id": reminder.id, "module": reminder.module,
                "label": reminder.label, "text": text, "channel": reminder.channel,
                "expects": reminder.expects, "retry": reminder.retry,
                "due_at": due.isoformat(), "next_at": due.isoformat(),
                "status": "expired" if late else "pending",
            })
        elif row["status"] == "pending" and (row["due_at"] != due.isoformat() or row["text"] != text):
            db.update_item(row["id"], due_at=due.isoformat(), next_at=due.isoformat(), text=text)
            changes += 1
        elif row["status"] == "cancelled" and not late:
            db.update_item(row["id"], status="pending", resolved_at=None, due_at=due.isoformat(),
                           next_at=due.isoformat(), text=text)
            changes += 1
    for reminder_id, row in existing.items():
        if reminder_id not in planned_ids and row["status"] == "pending":
            db.resolve(row["id"], "cancelled", now)
            changes += 1
    if changes:
        db.audit(now, "planner", "plan_day", f"{day.isoformat()} ({plan.day_type}): {changes} change(s)")
    return changes

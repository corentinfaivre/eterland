"""/suivi: how consistent he is, per habit — current streak, best streak, rate over the last 4 weeks,
plus the weight trend against the plan. Pure reads.

Each day of each metric is True (held), False (missed) or None (not judged: not planned that day,
not measured, or today still in progress). A None never breaks a streak and never counts in a rate:
one unknown day says nothing (and research on habit formation shows one missed day does not undo a
habit, which is why the rate is shown next to the streak). Days before tracking_since are ignored."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import mean

from .config import Config
from .db import Database
from .program import Program
from .review import (DAY_ABBR, SINCE_KEY, current_day, habits_config, is_confirmed, meals_summary)

WINDOW_DAYS = 28


def _streaks(values: list[bool | None]) -> tuple[int, int]:
    """(current, best) runs of True, oldest first; None is skipped."""
    best = run = 0
    for value in values:
        if value is None:
            continue
        run = run + 1 if value else 0
        best = max(best, run)
    return run, best


def _summary(days: list[date], values: list[bool | None], window_start: date) -> dict:
    current, best = _streaks(values)
    recent = [v for d, v in zip(days, values) if d >= window_start and v is not None]
    return {"current": current, "best": best, "done": sum(recent), "judged": len(recent),
            "rate": round(100 * sum(recent) / len(recent)) if recent else None,
            "days": {d.isoformat(): v for d, v in zip(days, values) if d >= window_start}}


def _kcal_held(db: Database, config: Config, program: Program, day: date, today: date, now: datetime) -> bool | None:
    meals = meals_summary(db, config, program, day, now)
    low, high = meals["kcal_total"]
    ratio = (low + high) / 2 / meals["target_kcal"][0]       # the % shown on the 21:30 card
    if ratio >= program.raw["daily"].get("kcal_success_ratio", 0.9):
        return True                         # his rule (9/12): a day at 90 % of the target or more is held
    if day == today:
        return None                         # the day is not over
    measured = is_confirmed(db, day) or not any(s in meals["missing_slots"] for s in ("lunch", "dinner"))
    return False if measured else None      # lunch or dinner never sent: unknown, not a miss


def consistency(db: Database, config: Config, program: Program, now: datetime) -> dict:
    today = current_day(now)
    since_raw = db.get_state(SINCE_KEY)
    since = date.fromisoformat(since_raw) if since_raw else today
    window_start = max(since, today - timedelta(days=WINDOW_DAYS - 1))
    days = [since + timedelta(days=i) for i in range((today - since).days + 1)]
    first, last = since.isoformat(), today.isoformat()

    habits = {(r["date"], r["habit"]): bool(r["done"]) for r in db.habits_between(first, last)}
    weights = {r["date"]: r["kg"] for r in db.weights_between(first, last)}
    workout_days = {r["date"] for r in db.workouts_between(first, last)}

    training = program.raw["training"]
    gym = {"id": "gym", "label": "Salle", **weekly(days, workout_days, int(training.get(
        "weekly_success", training["sessions_per_week"])), today, window_start)}

    metrics = []
    for key, h in habits_config(program).items():
        planned_days = h.get("weekdays", list(DAY_ABBR))
        if len(planned_days) < 7:
            # Some evenings a week (neck): judged per week against per_week, any evening counts
            done = {d for (d, habit), ok in habits.items() if habit == key and ok}
            target = int(h.get("per_week", len(planned_days)))
            metrics.append({"id": key, "label": h["label"], "weekly": True,
                            **weekly(days, done, target, today, window_start)})
            continue
        values = []
        for d in days:
            said = habits.get((d.isoformat(), key))
            if said is not None:
                values.append(said)
            elif d == today:
                values.append(None)                    # tonight's review has not happened yet
            else:
                values.append(False if is_confirmed(db, d) else None)   # reviewed without it = not done
        metrics.append({"id": key, "label": h["label"], "unit": "jours", **_summary(days, values, window_start)})

    kcal = [_kcal_held(db, config, program, d, today, now) for d in days]
    metrics.append({"id": "kcal", "label": "Calories", "unit": "jours", **_summary(days, kcal, window_start)})

    weigh = [True if d.isoformat() in weights else (None if d == today else False) for d in days]
    metrics.append({"id": "weigh_in", "label": "Pesée", "unit": "jours", **_summary(days, weigh, window_start)})

    return {"date": today.isoformat(), "since": since.isoformat(), "window_start": window_start.isoformat(),
            "gym": gym,
            "metrics": metrics, "weight": weight_trend(db, program, today)}


def weekly(days: list[date], done_days: set[str], target: int, today: date, window_start: date) -> dict:
    """Weeks (Monday → Sunday) with at least `target` days done. The current week only counts once the
    target is reached; a week cut by the start of tracking is not a failed week."""
    weeks: dict[date, int] = {}
    for d in days:
        monday = d - timedelta(days=d.weekday())
        weeks[monday] = weeks.get(monday, 0) + (d.isoformat() in done_days)
    mondays = sorted(weeks)
    this_monday = today - timedelta(days=today.weekday())
    values: list[bool | None] = []
    for monday in mondays:
        full = sum(1 for d in days if monday <= d <= monday + timedelta(days=6)) == 7
        if weeks[monday] >= target:
            values.append(True)
        elif monday == this_monday or not full:
            values.append(None)
        else:
            values.append(False)
    current, best = _streaks(values)
    window_monday = window_start - timedelta(days=window_start.weekday())
    recent = [(m, weeks[m], v) for m, v in zip(mondays, values) if m >= window_monday]
    judged = [v for _, _, v in recent if v is not None]
    return {"target": target, "current": current, "best": best, "unit": "semaines",
            "this_week": weeks.get(this_monday, 0),
            "rate": round(100 * sum(judged) / len(judged)) if judged else None,
            "done": sum(judged), "judged": len(judged),
            "weeks": [{"monday": m.isoformat(), "count": n, "held": v} for m, n, v in recent]}


def weight_trend(db: Database, program: Program, today: date) -> dict:
    """7-day average now and a week ago, weekly change against the plan, projected date for the goal."""
    raw = program.raw
    target = raw.get("weekly_gain_target_kg", [0.2, 0.4])
    goal = raw["goal_weight_kg"]
    now_rows = db.weights_between((today - timedelta(days=6)).isoformat(), today.isoformat())
    prev_rows = db.weights_between((today - timedelta(days=13)).isoformat(), (today - timedelta(days=7)).isoformat())
    avg = round(mean(r["kg"] for r in now_rows), 2) if now_rows else None
    prev = round(mean(r["kg"] for r in prev_rows), 2) if prev_rows else None
    out = {"avg_7d": avg, "previous_avg_7d": prev, "weigh_ins_7d": len(now_rows), "goal_kg": goal,
           "target_weekly_gain_kg": target, "weekly_change_kg": None, "verdict": None, "goal_date": None}
    if avg is None or prev is None:
        return out
    change = round(avg - prev, 2)
    out["weekly_change_kg"] = change
    out["verdict"] = "dans la cible" if target[0] <= change <= target[1] else (
        "trop lent" if change < target[0] else "trop rapide")
    if avg >= goal:
        out["goal_date"] = "atteint"
    elif change > 0:
        out["goal_date"] = (today + timedelta(weeks=(goal - avg) / change)).isoformat()
    return out

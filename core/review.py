"""Review mode (Dec 2026): no daytime reminders. The data of a day is what matters — food, session,
weight — and it is confirmed once, at the 21:30 review. Fixed meals (breakfast, snack, goûter) count as
eaten by default; only the exceptions are said. Pure reads/writes on the database, no network."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from statistics import mean

from . import sport, stats
from . import settings
from .config import Config
from .day_context import LUNCH_LABEL, TRANSPORT_LABEL, DayPlan, departure_text
from .db import Database
from .planner import build_day_plan, prep_for
from .program import Program
from .training import Training, first_target, fmt_sets, suggestion

SINCE_KEY = "review_mode_since"   # fixed meals are only assumed from this day on
FIXED_SLOTS = ("breakfast", "snack", "home_snack")


def start_review_mode(db: Database, today: date) -> None:
    if not db.get_state(SINCE_KEY):
        db.set_state(SINCE_KEY, today.isoformat())


def fixed_slots(plan: DayPlan) -> list[tuple[str, time]]:
    """Fixed meals of that day, from its plan (a school day ending early has no bag snack, etc.)."""
    return [(slot, plan.anchors[slot]) for slot in FIXED_SLOTS if slot in plan.anchors]


def assume_fixed(db: Database) -> bool:
    """Off by default (Dec 2026): a fixed meal counts only once he ticks it ("eaten" override)."""
    return bool(settings.get(db, "nutrition.assume_fixed"))


def assumed_meals(db: Database, config: Config, program: Program, day: date, now: datetime) -> list[dict]:
    """Fixed meals counted at their usual value: the ones he ticked, plus (option on) the ones not said."""
    since = db.get_state(SINCE_KEY)
    if not since or day.isoformat() < since or day > now.date():
        return []
    plan = build_day_plan(db, config, day)
    overrides = db.day_overrides(day)
    logged = {m["slot"] for m in db.meals_for_date(day.isoformat())}
    assume = assume_fixed(db)
    out = []
    for slot, at in fixed_slots(plan):
        said = overrides.get(f"meal:{slot}")
        if slot in logged or said == "skipped" or slot not in program.meals:
            continue
        if said != "eaten" and (not assume or (day == now.date() and at > now.time())):
            continue  # not ticked (or not eaten yet)
        meal = program.meals[slot]
        content = plan.context.get("snack_food") if slot == "snack" else meal.content
        out.append({"id": None, "slot": slot, "description": content or meal.label, "kcal_low": meal.kcal,
                    "kcal_high": meal.kcal, "protein_g": meal.protein_g, "source": "prévu", "topup": 0})
    return out


WEEKDAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
             "octobre", "novembre", "décembre"]


def date_fr(day: date) -> str:
    return f"{WEEKDAYS_FR[day.weekday()]} {day.day} {MONTHS_FR[day.month - 1]} {day.year}"


DAY_ROLLOVER = time(4, 0)


def current_day(now: datetime) -> date:
    """The day he is living: until 04:00 it is still the evening before (a late dinner, the answer
    to the 21:30 card sent after midnight, the posture done at 00:30 all belong to that day)."""
    return now.date() - timedelta(days=1) if now.time() < DAY_ROLLOVER else now.date()


def relative_day(day: date, now: datetime) -> str:
    """How `day` sits against the current day. The Coach chat spans several days and its own idea of
    "today" can be stale, so every answer about a day says which day it is."""
    delta = (day - current_day(now)).days
    named = {0: "aujourd'hui", -1: "hier", -2: "avant-hier", 1: "demain"}
    if delta in named:
        return named[delta]
    return f"il y a {-delta} jours" if delta < 0 else f"dans {delta} jours"


def clock(now: datetime) -> dict:
    """The real date and time, from the server clock (never from the conversation). `today` is the
    current day: before 04:00 it is still the day before (`after_midnight`)."""
    today = current_day(now)
    return {"today": today.isoformat(), "today_fr": date_fr(today), "now": now.strftime("%H:%M"),
            "calendar_date": now.date().isoformat(), "after_midnight": today != now.date(),
            "yesterday": (today - timedelta(days=1)).isoformat()}


def slot_for_time(plan: DayPlan, at: time) -> str | None:
    """The meal a photo sent at `at` most likely is, from the day's plan: breakfast in the morning,
    lunch until ~2 h 30 after the planned lunch, dinner from ~1 h 30 before the planned dinner.
    None = afternoon or night, where a goûter, a snack or an extra are all possible (ask)."""
    if at < DAY_ROLLOVER:
        return None
    if at < time(10, 30):
        return "breakfast"
    lunch = plan.anchors.get("lunch", time(12, 30))
    dinner = plan.anchors.get("dinner", time(20, 0))
    if at <= (datetime.combine(plan.day, lunch) + timedelta(minutes=150)).time():
        return "lunch"
    if at >= (datetime.combine(plan.day, dinner) - timedelta(minutes=90)).time():
        return "dinner"
    return None


def meals_summary(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    summary = stats.meals_summary(db, program, day.isoformat(), assumed_meals(db, config, program, day, now))
    # Only the free meals can be "missing": fixed ones are assumed, skipped, or not part of that day
    if assume_fixed(db):
        summary["missing_slots"] = [s for s in summary["missing_slots"] if s not in FIXED_SLOTS]
    else:   # fixed meals not ticked yet are asked at the review, like the free ones
        status = fixed_meals_status(db, config, program, day, now)
        summary["missing_slots"] = [s for s in summary["missing_slots"]
                                    if s not in FIXED_SLOTS or status.get(s) == "open"]
    summary["day_is"] = relative_day(day, now)
    summary["clock"] = clock(now)
    return summary


def set_fixed_meal(db: Database, day: date, slot: str, eaten: bool) -> None:
    """eaten=False: not eaten that day (removed from the totals). A meal logged in that slot also
    replaces the standard version."""
    db.set_day_override(day, f"meal:{slot}", "eaten" if eaten else "skipped")


def fixed_meals_status(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    """Each fixed meal of that day: "logged" (said what he ate), "skipped" (said he didn't eat it),
    "eaten" (ticked: usual version), "assumed" (counted by default, option on), "open" (not
    said yet, option off) or "later" (not eaten yet today)."""
    plan = build_day_plan(db, config, day)
    overrides = db.day_overrides(day)
    logged = {m["slot"] for m in db.meals_for_date(day.isoformat())}
    assume = assume_fixed(db)
    out = {}
    for slot, at in fixed_slots(plan):
        if slot not in program.meals:
            continue
        said = overrides.get(f"meal:{slot}")
        if said == "skipped":
            out[slot] = "skipped"
        elif slot in logged:
            out[slot] = "logged"
        elif said == "eaten":
            out[slot] = "eaten"
        elif day == now.date() and at > now.time():
            out[slot] = "later"
        else:
            out[slot] = "assumed" if assume else "open"
    return out


REVIEW_CARD_KEY = "review_card:{}"


def mark_card_sent(db: Database, day: date, now: datetime) -> None:
    db.set_state(REVIEW_CARD_KEY.format(day.isoformat()), now.isoformat(timespec="minutes"))


def review_status(db: Database, day: date, now: datetime) -> dict:
    """Where the evening review of that day stands, so a later message is read in context."""
    sent = db.get_state(REVIEW_CARD_KEY.format(day.isoformat()))
    confirmed = db.day_overrides(day).get("confirmed")
    if confirmed:
        state = "confirmed"
    elif sent:
        state = "waiting_answer"   # card sent, his next short message ("ok", "tout ok sauf…") answers it
    elif day < current_day(now):
        state = "not_done"
    else:
        state = "not_sent_yet"
    return {"state": state, "card_sent_at": sent, "confirmed_at": confirmed}


def open_questions(meals: dict, fixed: dict, planned_gym: str | None, habits: list[dict],
                   labels: dict) -> list[str]:
    """What the review still has to ask: only what he has not already said during the day."""
    out = [f"{labels.get(s, s)} : qu'as-tu mangé ?" for s in meals["missing_slots"] if s in ("lunch", "dinner")]
    assumed = [labels.get(s, s) for s, st in fixed.items() if st == "assumed"]
    if assumed:
        out.append("Pris comme d'habitude (sinon dis l'exception) : " + ", ".join(assumed))
    unsaid = [labels.get(s, s) for s, st in fixed.items() if st == "open"]
    if unsaid:
        out.append(", ".join(unsaid) + " : pris (comme d'habitude ou autre chose) ou pas ?")
    if planned_gym:
        out.append(f"Séance {planned_gym} faite ?")
    todo = [h for h in habits if h["planned"] and h["done"] is None]
    if todo:
        out.append(" et ".join(h["label"] for h in todo) + " faite(s) ?")
    return out


def confirm_day(db: Database, day: date, now: datetime) -> None:
    db.set_day_override(day, "confirmed", now.isoformat(timespec="minutes"))


def is_confirmed(db: Database, day: date) -> bool:
    return "confirmed" in db.day_overrides(day)


# ---------------------------------------------------------------------- habits (posture, neck)
DAY_ABBR = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def habits_config(program: Program) -> dict[str, dict]:
    return program.raw.get("habits", {})


def habits_for_day(db: Database, program: Program, day: date) -> list[dict]:
    """Each habit with planned (that weekday) and done (True / False / None = not said yet)."""
    logged = {r["habit"]: bool(r["done"]) for r in db.habits_between(day.isoformat(), day.isoformat())}
    return [{"id": key, "label": h["label"], "detail": h.get("detail", ""),
             "planned": DAY_ABBR[day.weekday()] in h.get("weekdays", DAY_ABBR), "done": logged.get(key)}
            for key, h in habits_config(program).items()]


def habits_week(db: Database, program: Program, first: date, last: date) -> list[dict]:
    """Times done in the period against the weekly target (a neck session on another evening counts too)."""
    rows = db.habits_between(first.isoformat(), last.isoformat())
    before = db.habits_between((first - timedelta(days=7)).isoformat(), (first - timedelta(days=1)).isoformat())
    return [{"id": key, "label": h["label"], "done": sum(1 for r in rows if r["habit"] == key and r["done"]),
             "target": h.get("per_week", len(h.get("weekdays", DAY_ABBR))),
             "priority": h.get("priority", "normal"),
             "done_week_before": sum(1 for r in before if r["habit"] == key and r["done"]),
             "since": h.get("since")}
            for key, h in habits_config(program).items()]


REVIEW_NOTE = "review_note:"


def save_review_note(db: Database, monday: date, text: str, now: datetime) -> None:
    """The written trace of a Sunday review (kept here until the Notes page takes them in)."""
    db.set_state(REVIEW_NOTE + monday.isoformat(), text.strip()[:8000])
    db.audit(now, "coach", "review_note", monday.isoformat())


def review_notes(db: Database, limit: int = 8) -> list[dict]:
    rows = db.conn.execute("SELECT key, value FROM state WHERE key LIKE ? ORDER BY key DESC LIMIT ?",
                           (REVIEW_NOTE + "%", limit)).fetchall()
    return [{"week_of": r["key"][len(REVIEW_NOTE):], "text": r["value"]} for r in rows]


def log_habit(db: Database, program: Program, day: date, habit: str, done: bool, now: datetime) -> dict:
    if habit not in habits_config(program):
        return {"error": f"habitude inconnue : {habit}", "habits": sorted(habits_config(program))}
    db.set_habit(day.isoformat(), habit, done, now)
    monday = day - timedelta(days=day.weekday())
    return {"ok": True, "day": habits_for_day(db, program, day), "week": habits_week(db, program, monday, day)}


# ---------------------------------------------------------------------- one day
def weight_info(db: Database, day: date) -> dict:
    today = db.weights_between(day.isoformat(), day.isoformat())
    last7 = db.weights_between((day - timedelta(days=6)).isoformat(), day.isoformat())
    prev7 = db.weights_between((day - timedelta(days=13)).isoformat(), (day - timedelta(days=7)).isoformat())
    avg = round(mean(w["kg"] for w in last7), 2) if last7 else None
    prev = round(mean(w["kg"] for w in prev7), 2) if prev7 else None
    return {"kg": today[0]["kg"] if today else None, "avg_7d": avg,
            "weekly_change": round(avg - prev, 2) if avg is not None and prev is not None else None}


def workouts_info(db: Database, training: Training | None, day: date) -> list[dict]:
    out = []
    for w in db.workouts_between(day.isoformat(), day.isoformat()):
        highlights = []
        if training is not None:
            groups: dict[int, list] = {}
            for st in db.workout_sets(w["id"]):
                groups.setdefault(st["exercise_idx"], []).append(st)
            for group in groups.values():
                exercise = training.by_id.get(group[0]["exercise_key"] or "")
                if exercise and exercise.key:
                    highlights.append({"name": exercise.name, "done": fmt_sets(group),
                                       "next": suggestion(exercise, group, training.increment_kg)})
        out.append({"id": w["id"], "session": w["session"], "title": w["title"], "source": w["source"],
                    "key_lifts": highlights})
    return out


def describe_plan(plan: DayPlan) -> dict:
    a = plan.anchors
    out: dict = {"date": plan.day.isoformat(), "day_type": plan.day_type, "wake": f"{a['wake']:%H:%M}" if "wake" in a else None}
    if plan.day_type == "school" and "first_class" in a:
        out["classes"] = f"{a['first_class']:%H:%M}–{a['last_class']:%H:%M}"
    if plan.transport_in and "departure" in a:
        out["departure"] = departure_text(plan)
    if plan.transport_out:
        out["back"] = TRANSPORT_LABEL[plan.transport_out]
    if plan.lunch:
        out["lunch"] = LUNCH_LABEL[plan.lunch]
    if "gym_start" in a:
        out["gym"] = f"{plan.context.get('gym_session', '').strip(' ()') or 'séance'} {a['gym_start']:%H:%M}"
    if plan.warnings:
        out["warnings"] = plan.warnings
    if not plan.calendar_known:
        out["note"] = "agenda pas encore synchronisé : horaires par défaut"
    return out


def tomorrow_details(db: Database, config: Config, program: Program, training: Training | None,
                     day: date) -> dict:
    """The 21:30 card's "Demain" block: the plan of `day` plus what to have in mind the evening before
    (weigh-in, bag snack, evening habit planned, key targets of the session, what to get ready)."""
    plan = build_day_plan(db, config, day)
    a = plan.anchors
    out = describe_plan(plan)
    if "weigh_in" in a:
        out["weigh_in"] = f"{a['weigh_in']:%H:%M}"
    if plan.transport_out and "home_arrival" in a:
        out["home_arrival"] = f"{a['home_arrival']:%H:%M}"
    if plan.lunch and "lunch" in a:
        out["lunch_time"] = f"{a['lunch']:%H:%M}"
    if "snack" in a and plan.context.get("snack_where") == " (sac)":
        out["bag_snack"] = plan.context.get("snack_food") or ""
    out["habits"] = [h["label"] for h in habits_for_day(db, program, day)
                     if h["planned"] and len(habits_config(program)[h["id"]].get("weekdays", DAY_ABBR)) < 7]
    prep = prep_for(plan)
    if prep:
        out["prep"] = prep
    if "gym_start" in a and training is not None:
        name = training.canonical_session(plan.context.get("gym_session", "").strip(" ()"))
        targets = []
        for ex in training.sessions.get(name, []) if name else []:
            if not ex.key:
                continue
            _, last = db.last_sets(ex.id, day.isoformat())
            targets.append({"name": ex.name,
                            "target": suggestion(ex, last, training.increment_kg) if last else first_target(ex)})
        if targets:
            out["gym_targets"] = targets
        if name and training.durations.get(name):
            out["gym_minutes"] = training.durations[name]
    return out


def day_review(db: Database, config: Config, program: Program, training: Training | None,
               day: date, now: datetime) -> dict:
    """Everything the 21:30 card shows, as data (the card is built from it, Coach reads it)."""
    plan = build_day_plan(db, config, day)
    workouts = workouts_info(db, training, day)
    planned_gym = plan.context.get("gym_session", "").strip(" ()") if "gym_start" in plan.anchors else None
    tomorrow = day + timedelta(days=1)
    meals = meals_summary(db, config, program, day, now)
    labels = {slot: m.label for slot, m in program.meals.items()}
    fixed = fixed_meals_status(db, config, program, day, now)
    habits = habits_for_day(db, program, day)
    planned_gym = planned_gym if planned_gym and not workouts else None
    return {
        "date": day.isoformat(),
        "day_is": relative_day(day, now),
        "now": now.strftime("%Y-%m-%d %H:%M"),
        "clock": clock(now),
        "confirmed": is_confirmed(db, day),
        "review": review_status(db, day, now),
        "meals": meals,
        "meal_labels": labels,
        "fixed_meals": fixed,
        "workouts": workouts,
        "planned_gym": planned_gym,
        "activities": sport.day_lines(db, day.isoformat(), day.isoformat()),
        "weight": weight_info(db, day),
        "habits": habits,
        "open_questions": open_questions(meals, fixed, planned_gym, habits, labels),
        "tomorrow": tomorrow_details(db, config, program, training, tomorrow),
        "tomorrow_wake_changed": db.day_overrides(tomorrow).get("wake"),
        "previous_day_review": previous_day_review(db, day, now),
        "life": _life_block(db, config, program, day, now),
        "journal": _journal(db, day),
    }


def _journal(db: Database, day: date) -> dict:
    """What he wrote in the journal that day (21:00 notification), for the review to talk about it."""
    marks = db.life_marks(day.isoformat())
    get = lambda k: marks.get((day.isoformat(), k))  # noqa: E731
    return {"written": any(get(k) for k in ("note", "highlight", "gratitude")),
            "text": (get("note") or "")[:3000], "highlight": get("highlight"), "gratitude": get("gratitude"),
            "mood": get("mood"), "energy": get("energy")}


def _life_block(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    from .life import review_block   # core.life builds on this module
    return review_block(db, config, program, day, now)


def previous_day_review(db: Database, day: date, now: datetime) -> dict | None:
    """Yesterday's card sent but never answered: his first message of the morning ("ok", "tout ok
    sauf…") may answer it. Only shown on the current day, and only while it is still open."""
    if day != current_day(now):
        return None
    before = day - timedelta(days=1)
    status = review_status(db, before, now)
    if not status["card_sent_at"] or status["confirmed_at"]:
        return None
    return {"date": before.isoformat(), "day_is": relative_day(before, now), **status}


# ---------------------------------------------------------------------- one week
def day_is_past(d: dict, now: datetime) -> bool:
    return d["date"] < now.date().isoformat()


def week_review(db: Database, config: Config, program: Program, training: Training | None,
                end: date, now: datetime) -> dict:
    start = end - timedelta(days=6)
    since = db.get_state(SINCE_KEY)
    days = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        tracked = bool(since) and day.isoformat() >= since
        meals = meals_summary(db, config, program, day, now)
        weight = db.weights_between(day.isoformat(), day.isoformat())
        workouts = db.workouts_between(day.isoformat(), day.isoformat())
        logged_any = bool(meals["logged"])
        days.append({"date": day.isoformat(), "weight": weight[0]["kg"] if weight else None,
                     "kcal": [round(k) for k in meals["kcal_total"]] if logged_any else None,
                     "protein_g": round(meals["protein_total_g"]) if logged_any else None,
                     "session": ", ".join(w["session"] or "hors programme" for w in workouts) or None,
                     "confirmed": is_confirmed(db, day), "tracked": tracked})
    week = stats.week_stats(db, program, end)
    kcal_days = [d["kcal"] for d in days if d["kcal"] and d["confirmed"] and d["tracked"]]
    return {
        "period": [start.isoformat(), end.isoformat()],
        "tracking_since": since,   # days before it are not judged (setup / test period)
        "days_tracked": sum(d["tracked"] for d in days),
        "unconfirmed_tracked_days": sum(d["tracked"] and not d["confirmed"] and day_is_past(d, now) for d in days),
        "days": days,
        "weight_avg": week["weight_avg"], "previous_week_avg": week["previous_week_avg"],
        "weekly_gain_kg": week["weekly_gain_kg"],
        "target_gain_kg": [0.2, 0.4],
        "kcal_avg_confirmed_days": round(mean((k[0] + k[1]) / 2 for k in kcal_days)) if kcal_days else None,
        "target_kcal": program.raw["daily"]["kcal"],
        "sessions": week["gym_sessions_done"],
        "activities": sport.day_lines(db, start.isoformat(), end.isoformat()),
        "habits": habits_week(db, program, max(start, date.fromisoformat(since)) if since else start, end),
        "sessions_target": program.raw["training"]["sessions_per_week"],
        "adjustment_rules": program.raw["adjustments"],
    }

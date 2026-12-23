"""The Life page: one day as a planner (week, schedule, trackers, habits, reminders, coming up, food).

Everything the page shows is computed here from the same data as the rest of Eterland: the day's plan
(timetable + config), meals, weights, workouts, habits. What the page adds of its own lives in two
tables (core/db.py): life_marks (water, mood, energy, a schedule line ticked or unticked) and
life_reminders. The 21:30 review reads it all back through `review_block`.

Pre-ticked schedule: once its time has passed, a routine line (wake-up, departure, bedtime…) counts as
done unless it was unticked; fixed meals are already counted as eaten by default (core.review).
Free meals, the weigh-in, the gym session and the habits are never assumed: they need a real answer.
Pure reads/writes on the database, no network.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from . import review, tracking
from .calendar_source import Event
from .config import Config
import json

from .day_context import LUNCH_LABEL, TRANSPORT_LABEL, WAKE_EVENT_PREFIX, DayPlan, is_gym, session_name
from .db import Database
from .planner import build_day_plan, calendar_known, default_session
from .program import Program
from .review import FIXED_SLOTS, current_day

PRECHECK_KEY = "life_precheck"
EXAM = re.compile(r"\b(partiel|examen|exam|DS|contr[ôo]le|soutenance|oral)\b", re.IGNORECASE)  # classes worth seeing ahead
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]\\s?")
MOODS = ("Lourd", "Bas", "Correct", "Bien", "Au top")
ENERGY_LEVELS = 5
WEEKDAYS_SHORT = ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")
WEEKDAY_KEYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NOTE_MAX = 4000

# Routine lines of the schedule: anchor -> label. Meals, weigh-in, gym and habits are added apart.
ROUTINE = {
    "wake": "Réveil",
    "departure": "Départ",
    "pre_gym": "Collation d'avant-séance",
    "home_arrival": "Retour à la maison",
    "screens_off": "Écrans coupés",
    "bedtime": "Coucher",
}


# ---------------------------------------------------------------------- settings
def precheck_on(db: Database) -> bool:
    return db.get_state(PRECHECK_KEY) != "off"


def set_precheck(db: Database, on: bool) -> None:
    db.set_state(PRECHECK_KEY, "on" if on else "off")


WATER_KEY = "life_water"          # {"glasses": n, "glass_ml": n} set from the page, wins over program.yaml
WATER_MAX = 30                     # glasses a day, whatever the target


def water_target(program: Program, db: Database | None = None) -> dict:
    life = program.raw.get("life", {}) or {}
    glass = int(life.get("glass_ml", 250))
    litres = float(program.raw.get("daily", {}).get("water_l", 2.0))
    glasses = max(1, round(litres * 1000 / glass))
    own = json.loads(db.get_state(WATER_KEY) or "{}") if db else {}
    if own:
        glass = int(own.get("glass_ml") or glass)
        glasses = int(own.get("glasses") or glasses)
        litres = round(glasses * glass / 1000, 2)
    return {"glass_ml": glass, "glasses": glasses, "litres": litres, "custom": bool(own)}


def set_water_target(db: Database, glasses: int | None, glass_ml: int | None) -> None:
    """None for both = back to program.yaml."""
    if glasses is None and glass_ml is None:
        db.set_state(WATER_KEY, None)
        return
    if glasses is not None and not 1 <= glasses <= WATER_MAX:
        raise LifeError(f"objectif : de 1 à {WATER_MAX} verres")
    if glass_ml is not None and not 50 <= glass_ml <= 1500:
        raise LifeError("verre : de 50 à 1500 ml")
    db.set_state(WATER_KEY, json.dumps({"glasses": glasses, "glass_ml": glass_ml}))


# ---------------------------------------------------------------------- module layout (Accueil, Life)
LAYOUT_PAGES = ("home", "life", "agenda")


def layout(db: Database, page: str) -> list[dict] | None:
    """The modules of a page in the order chosen, each {"id", "hidden"}. None = the page's default."""
    raw = db.get_state(f"layout:{page}")
    return json.loads(raw) if raw else None


def set_layout(db: Database, page: str, modules: list[dict] | None) -> None:
    if page not in LAYOUT_PAGES:
        raise LifeError(f"page inconnue : {page}")
    if modules is None:
        db.set_state(f"layout:{page}", None)
        return
    clean = [{"id": str(m["id"])[:40], "hidden": bool(m.get("hidden"))} for m in modules[:40]]
    db.set_state(f"layout:{page}", json.dumps(clean))


# ---------------------------------------------------------------------- gym days of the week
def gym_week(db: Database, config: Config, program: Program, day: date) -> dict:
    """The gym days of the week around `day`: the sessions put in the calendar (chosen each Sunday with
    Coach), the day types that always have one (Saturday), and the workouts done. `chosen` is False while
    no session of that week is in the calendar yet."""
    monday = day - timedelta(days=day.weekday())
    settings = config.settings
    done: dict[str, list[str]] = {}
    for w in db.workouts_between(monday.isoformat(), (monday + timedelta(days=6)).isoformat()):
        done.setdefault(w["date"], []).append(w["title"])
    days, chosen, known = [], False, False
    for offset in range(7):
        d = monday + timedelta(days=offset)
        planned = None
        if calendar_known(db, d):
            known = True
            gym = sorted((e for e in db.events_for_date(d) if is_gym(e, config)), key=lambda e: e.start)
            if gym:
                chosen = True
                planned = {"session": session_name(gym[0].title, config) or None, "time": f"{gym[0].start:%H:%M}",
                           "source": "calendar"}
        if planned is None:
            template = settings.day_types.get(settings.week[WEEKDAY_KEYS[d.weekday()]], {})
            if "gym_start" in template:
                planned = {"session": None, "time": f"{template['gym_start']:%H:%M}", "source": "fixed"}
        days.append({"date": d.isoformat(), "weekday": WEEKDAYS_SHORT[d.weekday()], "day": d.day,
                     "planned": planned, "done": done.get(d.isoformat(), [])})
    training = program.raw.get("training") or {}
    return {"days": days, "chosen": chosen, "calendar_known": known,
            "goal": int(training.get("sessions_per_week") or 4),
            "done": sum(len(v) for v in done.values()), "next": default_session(db) or None}


# ---------------------------------------------------------------------- schedule
def _when(day: date, at: time, now: datetime) -> str:
    """past | later, from the current day (until 04:00 the evening before is still "today")."""
    today = current_day(now)
    if day < today:
        return "past"
    if day > today:
        return "later"
    if today != now.date():   # after midnight: the whole of that day is behind
        return "past"
    return "past" if at <= now.time() else "later"


def _entry(entry_id: str, at: time, label: str, kind: str, **extra) -> dict:
    return {"id": entry_id, "time": f"{at:%H:%M}", "label": label, "kind": kind, "sub": "", **extra}


def _routine_sub(anchor: str, plan: DayPlan) -> str:
    if anchor == "departure":
        parts = [TRANSPORT_LABEL.get(plan.transport_in or "", "").split(" ", 1)[-1]]
        if plan.departure_from_gym:
            parts.append("vers la salle")
        return " · ".join(p for p in parts if p)
    if anchor == "pre_gym":
        return plan.context.get("pre_gym_food", "")
    if anchor == "home_arrival" and plan.transport_out:
        return TRANSPORT_LABEL[plan.transport_out].split(" ", 1)[-1]
    return ""


def schedule(db: Database, config: Config, program: Program, day: date, now: datetime,
             plan: DayPlan | None = None) -> list[dict]:
    """The day's lines, sorted by time. Each has a `state`:
    done (said or logged) · assumed (counted as done by default) · off (said not done) ·
    open (its time has passed, nothing said) · later (not yet) · info (a class: nothing to tick)."""
    plan = plan or build_day_plan(db, config, day)
    a = plan.anchors
    iso = day.isoformat()
    marks = {k: v for (_, k), v in db.life_marks(iso).items()}
    precheck = precheck_on(db)
    entries: list[dict] = []

    # Routine
    for anchor, label in ROUTINE.items():
        if anchor not in a or (anchor == "home_arrival" and plan.day_type != "school"):
            continue
        e = _entry(anchor, a[anchor], label, "routine", sub=_routine_sub(anchor, plan))
        mark = marks.get(f"check:{anchor}")
        when = _when(day, a[anchor], now)
        e["state"] = ("done" if mark == "1" else "off" if mark == "0"
                      else "assumed" if when == "past" and precheck else "open" if when == "past" else "later")
        entries.append(e)

    # Weigh-in
    if "weigh_in" in a:
        weight = db.weights_between(iso, iso)
        e = _entry("weigh_in", a["weigh_in"], "Pesée", "weight",
                   sub=f"{weight[0]['kg']:.1f} kg".replace(".", ",") if weight else "")
        e["state"] = "done" if weight else "open" if _when(day, a["weigh_in"], now) == "past" else "later"
        entries.append(e)

    # Meals
    fixed = review.fixed_meals_status(db, config, program, day, now)
    logged = [dict(m) for m in db.meals_for_date(iso)]
    for slot, meal in program.meals.items():
        if slot not in a:
            continue
        rows = [m for m in logged if m["slot"] == slot]
        where = ""
        if slot == "lunch" and plan.lunch:
            where = LUNCH_LABEL[plan.lunch]
        elif slot == "snack" and plan.context.get("snack_where"):
            where = "dans le sac"
        if rows:
            sub = " + ".join(m["description"] for m in rows)
        elif slot in FIXED_SLOTS:
            sub = (plan.context.get("snack_food") if slot == "snack" else meal.content) or ""
        else:
            sub = where
        e = _entry(f"meal:{slot}", a[slot], meal.label, "meal", slot=slot, sub=sub,
                   fixed=slot in FIXED_SLOTS, where=where)
        if slot in fixed:
            e["state"] = {"logged": "done", "eaten": "done", "assumed": "assumed", "skipped": "off", "later": "later",
                          "open": "open"}[fixed[slot]]
        else:
            e["state"] = "done" if rows else "open" if _when(day, a[slot], now) == "past" else "later"
        entries.append(e)

    # Gym session
    if "gym_start" in a:
        workouts = db.workouts_between(iso, iso)
        name = plan.context.get("gym_session", "").strip(" ()")
        e = _entry("gym", a["gym_start"], "Salle", "gym", session=name,
                   sub=" · ".join(p for p in (name, f"jusqu'à {a['gym_end']:%H:%M}" if "gym_end" in a else "") if p))
        mark = marks.get("check:gym")
        when = _when(day, a.get("gym_end", a["gym_start"]), now)
        e["state"] = ("done" if workouts or mark == "1" else "off" if mark == "0"
                      else "open" if when == "past" else "later")
        e["logged"] = bool(workouts)
        entries.append(e)

    # Habits, in the evening
    evening = a.get("evening", time(21, 0))
    for h in review.habits_for_day(db, program, day):
        if not h["planned"]:
            continue
        e = _entry(f"habit:{h['id']}", evening, h["label"], "habit", habit=h["id"], sub=h["detail"])
        e["state"] = ("done" if h["done"] else "off" if h["done"] is False
                      else "open" if _when(day, evening, now) == "past" else "later")
        entries.append(e)

    # Classes (ENT timetable): shown in the flow of the day, nothing to tick
    for c in plan.classes:
        start, end = c.start.time(), c.end.time()
        entries.append(_entry(f"class:{c.uid}", start, c.title, "class", end=f"{end:%H:%M}",
                              sub=c.location, state="past" if _when(day, end, now) == "past" else "info"))

    order = {"class": 0, "routine": 1, "weight": 2, "meal": 3, "gym": 4, "habit": 5}
    entries.sort(key=lambda e: (e["time"], order[e["kind"]]))
    return entries


def progress(entries: list[dict]) -> dict:
    counted = [e for e in entries if e["kind"] != "class"]
    done = sum(e["state"] in ("done", "assumed") for e in counted)
    return {"done": done, "total": len(counted)}


# ---------------------------------------------------------------------- the page
def week(db: Database, config: Config, program: Program, day: date, now: datetime) -> list[dict]:
    """Monday to Sunday around `day`, with each day's ticked share (future days and days before the tracking: none)."""
    monday = day - timedelta(days=day.weekday())
    today = current_day(now)
    begun = tracking.start(db)      # the days before the tracking have no ring
    out = []
    for offset in range(7):
        d = monday + timedelta(days=offset)
        p = progress(schedule(db, config, program, d, now)) if (begun or d) <= d <= today else None
        out.append({"date": d.isoformat(), "weekday": WEEKDAYS_SHORT[d.weekday()], "day": d.day,
                    "today": d == today, "progress": p})
    return out


def _event(e: Event, now: datetime) -> dict:
    return {"date": e.start.date().isoformat(), "time": None if e.all_day else f"{e.start:%H:%M}",
            "title": e.title, "location": e.location}


def coming_up(db: Database, config: Config, day: date, now: datetime, days: int = 7, limit: int = 6) -> list[dict]:
    """Appointments of the coming days, gym sessions and exams included (not the ordinary classes, not the
    alarm events)."""
    school = config.settings.calendars.school_calendar
    start = max(day, current_day(now))
    out = []
    for e in db.events_from(start, start + timedelta(days=days)):
        if (e.calendar == school and not EXAM.search(e.title)) or e.title.startswith(WAKE_EVENT_PREFIX):
            continue
        if e.start.date() == current_day(now) and not e.all_day and e.end.replace(tzinfo=None) <= now.replace(tzinfo=None):
            continue
        item = _event(e, now)
        item["kind"] = "gym" if is_gym(e, config) else "exam" if e.calendar == school else "event"
        out.append(item)
    return out[:limit]


def tomorrow_line(db: Database, config: Config, day: date) -> dict:
    plan = build_day_plan(db, config, day + timedelta(days=1))
    d = review.describe_plan(plan)
    parts = []
    if d.get("classes"):
        parts.append(f"cours {d['classes']}")
    if d.get("departure"):
        parts.append(f"départ {d['departure']}")
    if d.get("gym"):
        parts.append(f"salle {d['gym']}")
    if d.get("wake"):
        parts.insert(0, f"réveil {d['wake']}")
    text = EMOJI.sub("", " · ".join(parts))   # the Telegram texts carry emoji; the page draws its own marks
    return {"date": d["date"], "text": text, "known": plan.calendar_known}


def nutrition(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    s = review.meals_summary(db, config, program, day, now)
    daily = program.raw["daily"]
    raw_meals = program.raw.get("meals", {})
    fat = carbs = 0.0
    unknown = 0
    for m in s["logged"]:
        row = db.meal(m["id"]) if m["id"] else None
        f = row["fat_g"] if row is not None else raw_meals.get(m["slot"], {}).get("fat_g")
        c = row["carbs_g"] if row is not None else raw_meals.get(m["slot"], {}).get("carbs_g")
        if f is None or c is None:
            unknown += 1
        fat += f or 0
        carbs += c or 0
    kcal_mid = sum(daily["kcal"]) / 2
    protein_mid = sum(daily["protein_g"]) / 2
    fat_target = daily.get("fat_g", [round(kcal_mid * 0.25 / 9)] * 2)
    carbs_target = daily.get("carbs_g") or [round((kcal_mid - protein_mid * 4 - sum(fat_target) / 2 * 9) / 4)] * 2
    return {
        "kcal": [round(k) for k in s["kcal_total"]], "kcal_target": daily["kcal"],
        "protein_g": round(s["protein_total_g"]), "protein_target": daily["protein_g"],
        "fat_g": round(fat), "fat_target": fat_target,
        "carbs_g": round(carbs), "carbs_target": carbs_target,
        "macros_partial": unknown > 0, "meals_counted": len(s["logged"]),
        **_nutrition_run(db, config, program, day, now),
    }


def _nutrition_run(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    """The week of calorie rings (Monday first) and the current streak, for the Life and Accueil modules."""
    from . import nutrition as food
    monday = day - timedelta(days=day.weekday())
    days = food.history(db, config, program, min(monday, day - timedelta(days=59)), monday + timedelta(days=6), now)
    run = food.streaks([d for d in days if d["date"] <= day.isoformat()])
    week = [{"date": d["date"], "share": d["share"], "held": d["held"]} for d in days[-7:]]
    return {"week": week, "streak": run["current"], "best_streak": run["best"]}


def meals_tracker(db: Database, config: Config, program: Program, day: date, now: datetime,
                  entries: list[dict]) -> list[dict]:
    by_slot = {e["slot"]: e for e in entries if e["kind"] == "meal"}
    logged = [dict(m) for m in db.meals_for_date(day.isoformat())]
    out = []
    for slot, meal in program.meals.items():
        e = by_slot.get(slot)
        rows = [m for m in logged if m["slot"] == slot]
        out.append({"slot": slot, "label": meal.label, "time": e["time"] if e else None,
                    "planned": e is not None, "fixed": slot in FIXED_SLOTS,
                    "state": e["state"] if e else ("done" if rows else "none"),
                    "kcal": [sum(m["kcal_low"] for m in rows), sum(m["kcal_high"] for m in rows)] if rows else None,
                    "target_kcal": meal.kcal, "standard": meal.content,
                    "items": [{"id": m["id"], "description": m["description"], "kcal": [m["kcal_low"], m["kcal_high"]],
                               "protein_g": m["protein_g"], "source": m["source"]} for m in rows]})
    extras = [m for m in logged if m["slot"] not in program.meals]
    if extras:
        out.append({"slot": "extra", "label": "En plus", "time": None, "planned": False, "fixed": False,
                    "state": "done", "kcal": [sum(m["kcal_low"] for m in extras), sum(m["kcal_high"] for m in extras)],
                    "target_kcal": 0, "standard": "",
                    "items": [{"id": m["id"], "description": m["description"], "kcal": [m["kcal_low"], m["kcal_high"]],
                               "protein_g": m["protein_g"], "source": m["source"]} for m in extras]})
    return out


def habits_card(db: Database, program: Program, day: date) -> list[dict]:
    monday = day - timedelta(days=day.weekday())
    week_counts = {h["id"]: h for h in review.habits_week(db, program, monday, monday + timedelta(days=6))}
    return [{**h, "week_done": week_counts[h["id"]]["done"], "week_target": week_counts[h["id"]]["target"]}
            for h in review.habits_for_day(db, program, day)]


def reminders(db: Database, now: datetime) -> list[dict]:
    since = datetime.combine(current_day(now), review.DAY_ROLLOVER, tzinfo=now.tzinfo).isoformat()
    return [{"id": r["id"], "text": r["text"], "since": r["created_at"][:10], "done": r["done_at"] is not None}
            for r in db.life_reminders(done_since=since)]


def starts_on(db: Database, now: datetime) -> str | None:
    """« demain, jeudi 24 décembre 2026 » while the tracking has not started yet."""
    first = tracking.waiting(db, now)
    if not first:
        return None
    near = "demain, " if (first - current_day(now)).days == 1 else "le "
    return near + review.date_fr(first)


def day_page(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    plan = build_day_plan(db, config, day)
    entries = schedule(db, config, program, day, now, plan)
    marks = {k: v for (_, k), v in db.life_marks(day.isoformat()).items()}
    water = water_target(program, db)
    mood = marks.get("mood")
    energy = marks.get("energy")
    return {
        "date": day.isoformat(),
        "today": current_day(now).isoformat(),
        "now": f"{now:%H:%M}",
        "day_label": review.date_fr(day),
        "starts_on": starts_on(db, now),
        "day_is": review.relative_day(day, now),
        "day_type": plan.day_type,
        "calendar_known": plan.calendar_known,
        "warnings": plan.warnings,
        "precheck": precheck_on(db),
        "week": week(db, config, program, day, now),
        "schedule": entries,
        "progress": progress(entries),
        "meals": meals_tracker(db, config, program, day, now, entries),
        "nutrition": nutrition(db, config, program, day, now),
        "water": {**water, "count": int(marks.get("water", 0))},
        "mood": {"value": int(mood) if mood else None, "labels": list(MOODS)},
        "energy": {"value": int(energy) if energy else None, "max": ENERGY_LEVELS},
        "habits": habits_card(db, program, day),
        "reminders": reminders(db, now),
        "coming_up": coming_up(db, config, day, now),
        "tomorrow": tomorrow_line(db, config, day),
        "review": review.review_status(db, day, now),
        "note": marks.get("note", ""),
        "gym": gym_week(db, config, program, day),
        "layout": layout(db, "life"),
    }


# ---------------------------------------------------------------------- the last days (detailed views of the page)
def _compare(days: list[dict], key: str, test, more: str, less: str, text: str) -> dict | None:
    """Two groups of days and the average of `key` in each. Kept only when both hold at least four days and the
    gap is worth a sentence; it says what goes together, never why."""
    known = [(d[key], test(d)) for d in days if d[key] is not None and test(d) is not None]
    yes, no = [v for v, t in known if t], [v for v, t in known if not t]
    if len(yes) < 4 or len(no) < 4:
        return None
    a, b = sum(yes) / len(yes), sum(no) / len(no)
    if abs(a - b) < 0.4:
        return None
    return {"text": text, "key": key, "groups": [{"label": more, "avg": round(a, 1), "days": len(yes)},
                                                 {"label": less, "avg": round(b, 1), "days": len(no)}]}


def history(db: Database, config: Config, program: Program, now: datetime, days: int = 30) -> dict:
    """The last `days` days, oldest first: water, mood, energy, sleep, gym. A day with nothing noted keeps None:
    it is left out of every average."""
    from core import sleep
    sleep.ensure(db)
    today = current_day(now)
    first = today - timedelta(days=days - 1)
    marks = db.life_marks(first.isoformat(), today.isoformat())
    nights = {r["date"]: sleep.minutes(r["bed"], r["wake"]) for r in db.conn.execute(
        "SELECT date, bed, wake FROM sleep WHERE date BETWEEN ? AND ?", (first.isoformat(), today.isoformat()))}
    gym = {w["date"] for w in db.workouts_between(first.isoformat(), today.isoformat())}
    number = lambda iso, key: int(marks[(iso, key)]) if marks.get((iso, key)) else None  # noqa: E731
    out = []
    for i in range(days):
        d = first + timedelta(days=i)
        iso = d.isoformat()
        out.append({"date": iso, "weekday": WEEKDAYS_SHORT[d.weekday()], "day": d.day, "water": number(iso, "water"),
                    "mood": number(iso, "mood"), "energy": number(iso, "energy"), "sleep": nights.get(iso), "gym": iso in gym})
    water = water_target(program, db)
    past = out[:-1]                                    # today is not over: it breaks no streak and lowers no average
    held = [d["water"] is not None and d["water"] >= water["glasses"] for d in past]
    streak = next((i for i, ok in enumerate(reversed(held)) if not ok), len(held))
    if (out[-1]["water"] or 0) >= water["glasses"]:
        streak += 1
    noted = [d["water"] for d in past if d["water"] is not None]
    average = lambda key: (round(sum(v) / len(v), 1) if (v := [d[key] for d in out if d[key] is not None]) else None)  # noqa: E731
    slept = lambda d: None if d["sleep"] is None else d["sleep"] >= 450  # noqa: E731
    drunk = lambda d: None if d["water"] is None else d["water"] >= water["glasses"]  # noqa: E731
    links = [_compare(past, "mood", slept, "7 h 30 ou plus", "moins de 7 h 30", "Ton humeur selon ta nuit"),
             _compare(past, "energy", slept, "7 h 30 ou plus", "moins de 7 h 30", "Ton énergie selon ta nuit"),
             _compare(past, "mood", lambda d: d["gym"], "jours de salle", "autres jours", "Ton humeur et la salle"),
             _compare(past, "energy", drunk, "objectif d'eau atteint", "pas atteint", "Ton énergie et l'eau")]
    return {"today": today.isoformat(), "days": out, "labels": list(MOODS),
            "water": {**water, "avg": round(sum(noted) / len(noted), 1) if noted else None, "noted": len(noted),
                      "held": sum(held) + int((out[-1]["water"] or 0) >= water["glasses"]), "streak": streak},
            "mood": {"avg": average("mood"), "noted": sum(d["mood"] is not None for d in out)},
            "energy": {"avg": average("energy"), "noted": sum(d["energy"] is not None for d in out)},
            "links": [x for x in links if x]}


# ---------------------------------------------------------------------- changes from the page
class LifeError(ValueError):
    pass


def set_check(db: Database, config: Config, program: Program, day: date, entry_id: str, checked: bool,
              now: datetime) -> None:
    """Tick or untick one schedule line. Each kind writes where the rest of Eterland reads it."""
    iso = day.isoformat()
    kind, _, key = entry_id.partition(":")
    if entry_id in ROUTINE or entry_id == "gym":
        db.set_life_mark(iso, f"check:{entry_id}", "1" if checked else "0", now)
    elif kind == "meal" and key in FIXED_SLOTS and key in program.meals:
        review.set_fixed_meal(db, day, key, checked)
    elif kind == "meal":
        raise LifeError("un repas libre se coche en disant ce que tu as mangé")
    elif kind == "habit":
        result = review.log_habit(db, program, day, key, checked, now)
        if "error" in result:
            raise LifeError(result["error"])
    elif entry_id == "weigh_in":
        raise LifeError("la pesée se coche en donnant ton poids")
    else:
        raise LifeError(f"ligne inconnue : {entry_id}")
    db.audit(now, "life", "check", f"{iso} {entry_id}={int(checked)}")


def clear_check(db: Database, day: date, entry_id: str, now: datetime) -> None:
    """Back to the default (pre-ticked or not) for a routine line or the gym."""
    db.set_life_mark(day.isoformat(), f"check:{entry_id}", None, now)


def set_water(db: Database, program: Program, day: date, count: int, now: datetime) -> int:
    count = max(0, min(int(count), WATER_MAX))
    db.set_life_mark(day.isoformat(), "water", str(count), now)
    return count


def set_note(db: Database, day: date, text: str, now: datetime) -> None:
    text = (text or "").strip()
    if len(text) > NOTE_MAX:
        raise LifeError(f"note trop longue ({NOTE_MAX} caractères au plus)")
    db.set_life_mark(day.isoformat(), "note", text or None, now)


def set_level(db: Database, day: date, key: str, value: int | None, now: datetime) -> None:
    if key not in ("mood", "energy"):
        raise LifeError(f"inconnu : {key}")
    top = len(MOODS) if key == "mood" else ENERGY_LEVELS
    if value is not None and not 1 <= int(value) <= top:
        raise LifeError(f"{key} : de 1 à {top}")
    db.set_life_mark(day.isoformat(), key, None if value is None else str(int(value)), now)


def log_weight(db: Database, day: date, kg: float, now: datetime) -> None:
    if not 25 <= kg <= 350:
        raise LifeError("poids invalide")
    db.log_weight(day.isoformat(), round(kg, 2), now)
    db.audit(now, "life", "log_weight", f"{day.isoformat()} {kg}")


# ---------------------------------------------------------------------- what the 21:30 review reads
def review_block(db: Database, config: Config, program: Program, day: date, now: datetime) -> dict:
    """The Life page of that day, for the evening review: what was unticked (not done), what was only
    assumed, water, mood, energy and open reminders. Lines left ticked by default are done."""
    entries = schedule(db, config, program, day, now)
    marks = {k: v for (_, k), v in db.life_marks(day.isoformat()).items()}
    water = water_target(program, db)
    mood = marks.get("mood")
    energy = marks.get("energy")
    return {
        "note": marks.get("note") or None,
        "precheck": precheck_on(db),
        "done": [e["label"] for e in entries if e["state"] == "done" and e["kind"] != "class"],
        "assumed_done": [e["label"] for e in entries if e["state"] == "assumed"],
        "not_done": [e["label"] for e in entries if e["state"] == "off"],
        "not_said": [e["label"] for e in entries if e["state"] == "open"],
        "progress": progress(entries),
        "water": {"glasses": int(marks.get("water", 0)), "target": water["glasses"], "glass_ml": water["glass_ml"]},
        "mood": MOODS[int(mood) - 1] if mood else None,
        "energy": f"{energy}/{ENERGY_LEVELS}" if energy else None,
        "reminders_open": [r["text"] for r in reminders(db, now) if not r["done"]],
    }

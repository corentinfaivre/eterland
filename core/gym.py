"""Salle (gym) page: exercise catalog, the live session, stats, records and training plans. No network here.

The catalog (core/gym_exercises.json) gives every exercise a French name, its equipment and the muscles it
works (primary counts 1 set, secondary half a set). Logged sets keep the title they were logged with (Hevy
titles are English) and get `exercise_ref`, the catalog id, so history, "previous" and records follow one
exercise whatever app it was logged from. Titles the catalog does not know become custom exercises with
muscles guessed from their name.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from . import overrides
from .db import Database
from .training import (Exercise, Training, e1rm, fmt_kg, fmt_rest, ingest, next_target, norm, suggestion,
                       working_sets)

CATALOG_FILE = Path(__file__).with_name("gym_exercises.json")
LIVE_KEY = "gym_live"
MAX_LIVE_CHARS = 200_000

MUSCLES = {
    "chest": "Pectoraux", "front_delts": "Épaules avant", "side_delts": "Épaules côté",
    "rear_delts": "Épaules arrière", "biceps": "Biceps", "triceps": "Triceps", "forearms": "Avant-bras",
    "traps": "Trapèzes", "upper_back": "Haut du dos", "lats": "Dorsaux", "lower_back": "Lombaires",
    "abs": "Abdos", "obliques": "Obliques", "glutes": "Fessiers", "abductors": "Abducteurs",
    "adductors": "Adducteurs", "quads": "Quadriceps", "hamstrings": "Ischios", "calves": "Mollets",
    "neck": "Cou", "cardio": "Cardio", "other": "Autre",
}
EQUIPMENT = {
    "barbell": "Barre", "dumbbell": "Haltères", "machine": "Machine", "cable": "Poulie",
    "bodyweight": "Poids du corps", "smith": "Smith", "ez": "Barre EZ", "kettlebell": "Kettlebell",
    "plate": "Disque", "band": "Élastique", "cardio": "Cardio", "other": "Autre",
}
# Weekly hard sets per muscle: under 4 barely trained, 10–20 the useful range for growth.
LEVELS = [(0, "rien"), (4, "léger"), (10, "moyen"), (20.01, "optimal"), (float("inf"), "élevé")]

# Unknown titles: first keyword found decides the muscles (English Hevy titles and French names).
GUESSES = [
    (("lateral raise", "elevation laterale"), ["side_delts"], []),
    (("rear delt", "reverse fly", "oiseau", "face pull"), ["rear_delts"], ["upper_back"]),
    (("shoulder press", "overhead press", "developpe militaire", "developpe epaules"), ["front_delts"], ["side_delts", "triceps"]),
    (("leg curl", "hamstring", "nordic"), ["hamstrings"], ["calves"]),
    (("curl",), ["biceps"], ["forearms"]),
    (("triceps", "pushdown", "skullcrusher", "dip", "barre au front"), ["triceps"], []),
    (("bench", "chest", "fly", "pec", "push up", "pompe", "developpe"), ["chest"], ["front_delts", "triceps"]),
    (("pull up", "chin up", "pulldown", "traction", "tirage"), ["lats"], ["biceps"]),
    (("row", "rowing"), ["upper_back"], ["lats", "biceps"]),
    (("shrug",), ["traps"], []),
    (("deadlift", "souleve", "back extension", "lombaire"), ["lower_back"], ["glutes", "hamstrings"]),
    (("squat", "leg press", "presse", "lunge", "fente", "leg extension"), ["quads"], ["glutes"]),
    (("hip thrust", "glute"), ["glutes"], ["hamstrings"]),
    (("abduct",), ["abductors"], []),
    (("adduct",), ["adductors"], []),
    (("calf", "mollet"), ["calves"], []),
    (("crunch", "plank", "leg raise", "knee raise", "abdo", "gainage", "sit up"), ["abs"], []),
    (("twist", "oblique"), ["obliques"], ["abs"]),
    (("neck", "cou"), ["neck"], []),
    (("run", "bike", "cycling", "rowing machine", "treadmill", "velo", "rameur", "elliptical"), ["cardio"], []),
]
EQUIPMENT_GUESSES = [("smith", "smith"), ("barbell", "barbell"), ("dumbbell", "dumbbell"), ("haltere", "dumbbell"),
                     ("cable", "cable"), ("poulie", "cable"), ("machine", "machine"), ("ez", "ez"),
                     ("kettlebell", "kettlebell"), ("band", "band"), ("barre", "barbell")]


class GymError(ValueError):
    pass


# ---------------------------------------------------------------------- catalog
@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    equipment: str
    primary: tuple[str, ...]
    secondary: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    custom: bool = False

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "equipment": self.equipment, "primary": list(self.primary),
                "secondary": list(self.secondary), "aliases": list(self.aliases), "custom": self.custom}


@dataclass
class Catalog:
    entries: list[Entry]
    used: set[str] = field(default_factory=set)      # ids that have logged sets
    by_id: dict[str, Entry] = field(default_factory=dict)
    index: dict[str, Entry] = field(default_factory=dict)

    def __post_init__(self):
        for entry in self.entries:
            self.by_id[entry.id] = entry
            for name in (entry.name, *entry.aliases):
                self.index.setdefault(norm(name), entry)

    def find(self, title: str) -> Entry | None:
        return self.index.get(norm(title))

    def resolve(self, title: str) -> Entry:
        """The catalog entry of a logged title, or a guessed custom one (not stored)."""
        return self.find(title) or guess(title)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", norm(text)).strip("_")[:50] or "exercice"


def guess(title: str) -> Entry:
    text = norm(title)
    primary, secondary = ["other"], []
    for words, prim, sec in GUESSES:
        if any(w in text for w in words):
            primary, secondary = prim, sec
            break
    equipment = next((eq for word, eq in EQUIPMENT_GUESSES if re.search(rf"\b{word}", text)), "other")
    if "weighted" in text or "leste" in text or ("other" == equipment and primary[0] in ("abs", "lats")):
        equipment = "bodyweight" if equipment == "other" else equipment
    return Entry(id=f"x_{_slug(title)}", name=title.strip(), equipment=equipment, primary=tuple(primary),
                 secondary=tuple(secondary), aliases=(title.strip(),), custom=True)


SCHEMA = """
CREATE TABLE IF NOT EXISTS gym_exercises (
    id         TEXT PRIMARY KEY,   -- x_<slug>
    name       TEXT NOT NULL,
    equipment  TEXT NOT NULL,
    primary_m  TEXT NOT NULL,      -- JSON list of MUSCLES keys
    secondary  TEXT NOT NULL,
    aliases    TEXT NOT NULL,      -- JSON list: titles that map to it
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gym_feel (        -- how a session felt, kept apart so a Hevy re-sync keeps it
    workout_id TEXT PRIMARY KEY,
    rating     INTEGER,                      -- 1 to 5
    energy     INTEGER                       -- 1 (vidé) to 5 (à fond)
);
CREATE TABLE IF NOT EXISTS gym_marks (       -- calendar marks: a start, a new program, any note
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    date       TEXT NOT NULL,
    kind       TEXT NOT NULL,                -- start | program | note
    label      TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gym_marks_date ON gym_marks (date);
"""


def ensure_schema(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def base_entries() -> list[Entry]:
    raw = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    return [Entry(id=e["id"], name=e["name"], equipment=e["equipment"], primary=tuple(e["primary"]),
                  secondary=tuple(e.get("secondary") or ()), aliases=tuple(e.get("aliases") or ())) for e in raw]


def load_catalog(db: Database | None = None) -> Catalog:
    entries = base_entries()
    if db is not None:
        ensure_schema(db)
        for r in db.conn.execute("SELECT * FROM gym_exercises ORDER BY name"):
            entries.append(Entry(id=r["id"], name=r["name"], equipment=r["equipment"],
                                 primary=tuple(json.loads(r["primary_m"])), secondary=tuple(json.loads(r["secondary"])),
                                 aliases=tuple(json.loads(r["aliases"])), custom=True))
        used = {r[0] for r in db.conn.execute("SELECT DISTINCT exercise_ref FROM workout_sets") if r[0]}
        return Catalog(entries, used)
    return Catalog(entries)


def add_custom(db: Database, name: str, equipment: str, primary: list[str], secondary: list[str],
               now: datetime, aliases: list[str] | None = None) -> Entry:
    name = name.strip()
    if not name or len(name) > 80:
        raise GymError("nom d'exercice vide ou trop long")
    if equipment not in EQUIPMENT or not primary or not set(primary + secondary) <= set(MUSCLES):
        raise GymError("matériel ou muscle inconnu")
    ensure_schema(db)
    entry = Entry(id=f"x_{_slug(name)}", name=name, equipment=equipment, primary=tuple(primary),
                  secondary=tuple(secondary), aliases=tuple(aliases or [name]), custom=True)
    db.conn.execute(
        "INSERT INTO gym_exercises (id, name, equipment, primary_m, secondary, aliases, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name, "
        "equipment = excluded.equipment, primary_m = excluded.primary_m, secondary = excluded.secondary",
        (entry.id, name, equipment, json.dumps(primary), json.dumps(secondary),
         json.dumps(list(entry.aliases), ensure_ascii=False), now.isoformat()))
    return entry


def backfill_refs(db: Database, catalog: Catalog, now: datetime) -> int:
    """Give a catalog id to every logged set that has none (Hevy sync, older imports). Unknown titles are
    stored as custom exercises so they show up in the list. Returns the number of titles linked."""
    ensure_schema(db)
    rows = db.conn.execute("SELECT DISTINCT exercise FROM workout_sets WHERE exercise_ref IS NULL").fetchall()
    for row in rows:
        entry = catalog.find(row["exercise"])
        if entry is None:
            entry = guess(row["exercise"])
            if entry.id not in catalog.by_id:
                add_custom(db, entry.name, entry.equipment, list(entry.primary), list(entry.secondary), now)
        db.conn.execute("UPDATE workout_sets SET exercise_ref = ? WHERE exercise = ? AND exercise_ref IS NULL",
                        (entry.id, row["exercise"]))
    return len(rows)


def program_ref(catalog: Catalog, exercise: Exercise) -> str:
    """Catalog id of a program exercise: among its Hevy titles, the first one with history wins (the program
    may list "Single Arm Lateral Raise (Cable)" first while the log says "Lateral Raise (Cable)")."""
    found = [e for t in (*exercise.hevy, exercise.name) if (e := catalog.find(t))]
    for entry in found:
        if entry.id in catalog.used:
            return entry.id
    return found[0].id if found else guess(exercise.name).id


def program_by_ref(catalog: Catalog, training: Training) -> dict[str, Exercise]:
    out: dict[str, Exercise] = {}
    for exercises in training.sessions.values():
        for exercise in exercises:
            out.setdefault(program_ref(catalog, exercise), exercise)
    return out


def default_rest(entry: Entry) -> int:
    big = {"chest", "lats", "quads", "hamstrings", "lower_back", "upper_back"}
    return 150 if set(entry.primary) & big and entry.equipment in ("barbell", "dumbbell", "smith", "bodyweight") else 120


# ---------------------------------------------------------------------- sets, history, targets
def set_dict(row) -> dict:
    return {"type": row["set_type"] or "normal", "kg": row["weight_kg"], "reps": row["reps"],
            "distance_m": row["distance_m"], "duration_s": row["duration_s"]}


def last_session_sets(db: Database, ref: str, before: str | None = None) -> tuple[str | None, list]:
    row = db.conn.execute(
        "SELECT w.id, w.date FROM workouts w JOIN workout_sets s ON s.workout_id = w.id "
        "WHERE s.exercise_ref = ? AND (? IS NULL OR w.start < ?) ORDER BY w.start DESC LIMIT 1",
        (ref, before, before)).fetchone()
    if row is None:
        return None, []
    sets = db.conn.execute("SELECT * FROM workout_sets WHERE workout_id = ? AND exercise_ref = ? "
                           "ORDER BY exercise_idx, set_idx", (row["id"], ref)).fetchall()
    return row["date"], sets


def previous_sets(db: Database, catalog: Catalog, ref: str, planned: Exercise | None,
                  before: str | None = None) -> tuple[str | None, list]:
    """The last session of an exercise; none since the tracking started over: its start loads."""
    day, sets = last_session_sets(db, ref, before)
    if sets:
        return day, sets
    if planned is not None:
        return db.start_sets(planned.id, before)
    key = next((k for k, e in db.start_loads().items() if catalog.resolve(e["name"]).id == ref), None)
    return db.start_sets(key, before) if key else (None, [])


def target_for(entry: Entry, planned: Exercise | None, sets, increment: float) -> dict:
    """What to aim for next time: per set kg × reps, and one line of text. Program exercises follow the
    program's double progression; others aim one more rep on each set at the same load."""
    work = working_sets(sets)
    if planned is not None and planned.reps:
        target = next_target(planned, sets, increment)
        if target:
            return {"sets": [{"kg": target["weight_kg"], "reps": r} for r in target["reps"]],
                    "text": suggestion(planned, sets, increment), "up": target["up"],
                    "range": list(planned.reps)}
        if planned.start_kg is not None:
            return {"sets": [{"kg": planned.start_kg, "reps": planned.reps[0]}] * planned.sets,
                    "text": f"départ {fmt_kg(planned.start_kg)} kg", "up": False, "range": list(planned.reps)}
        return {"sets": [], "text": "trouve ta charge : " + f"{planned.reps[0]}–{planned.reps[1]} reps", "up": False,
                "range": list(planned.reps)}
    if not work:
        return {"sets": [], "text": "", "up": False, "range": None}
    aim = [{"kg": s["weight_kg"], "reps": (s["reps"] or 0) + 1 if s["reps"] else None} for s in work]
    best = max(work, key=lambda s: (s["weight_kg"] or 0, s["reps"] or 0))
    text = f"{fmt_kg(best['weight_kg'])} kg × {(best['reps'] or 0) + 1}" if best["reps"] else "comme la dernière fois"
    return {"sets": aim, "text": text, "up": False, "range": None}


def exercise_info(db: Database, catalog: Catalog, training: Training, ref: str, before: str | None = None) -> dict:
    entry = catalog.by_id.get(ref) or guess(ref)
    planned = program_by_ref(catalog, training).get(ref)
    day, sets = previous_sets(db, catalog, ref, planned, before)
    return {
        "ref": ref, "name": entry.name, "equipment": entry.equipment, "primary": list(entry.primary),
        "secondary": list(entry.secondary),
        "previous": [set_dict(s) for s in sets], "previous_date": day,
        "target": target_for(entry, planned, sets, training.increment_kg),
        "rest": planned.rest if planned else default_rest(entry),
        "rest_label": fmt_rest(planned.rest, planned.rest_note) if planned else fmt_rest(default_rest(entry)),
        "scheme": planned.scheme if planned else None, "alt": planned.alt if planned else None,
    }


def best_e1rm(sets) -> float | None:
    values = [v for s in working_sets(sets) if (v := e1rm(s["weight_kg"], s["reps"]))]
    return max(values) if values else None


def exercise_history(db: Database, catalog: Catalog, training: Training, ref: str, limit: int = 40) -> dict:
    rows = db.conn.execute(
        "SELECT w.id, w.date, w.title, s.* FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "WHERE s.exercise_ref = ? ORDER BY w.start DESC, s.exercise_idx, s.set_idx", (ref,)).fetchall()
    sessions: dict[str, dict] = {}
    for r in rows:
        item = sessions.setdefault(r["workout_id"], {"workout_id": r["workout_id"], "date": r["date"],
                                                     "title": r["title"], "sets": [], "rows": []})
        item["rows"].append(r)
        item["sets"].append(set_dict(r))
    out = []
    best_ever = None
    for item in reversed(list(sessions.values())):
        work = working_sets(item["rows"])
        best = best_e1rm(item["rows"])
        heaviest = max((s["weight_kg"] or 0 for s in work), default=0)
        volume = sum((s["weight_kg"] or 0) * (s["reps"] or 0) for s in work)
        record = best is not None and (best_ever is None or best > best_ever)
        if record:
            best_ever = best
        out.append({"workout_id": item["workout_id"], "date": item["date"], "title": item["title"],
                    "sets": item["sets"], "kgs": [s["weight_kg"] for s in work if s["weight_kg"]],
                    "reps": sum(s["reps"] or 0 for s in work), "e1rm": best, "heaviest": heaviest or None, "volume": round(volume),
                    "record": record and len(out) > 0})
    info = exercise_info(db, catalog, training, ref)
    records = {
        "e1rm": max((s["e1rm"] for s in out if s["e1rm"]), default=None),
        "heaviest": max((s["heaviest"] for s in out if s["heaviest"]), default=None),
        "volume": max((s["volume"] for s in out), default=None),
        "reps": max((s["reps"] or 0 for r in sessions.values() for s in working_sets(r["rows"])), default=None),
    }
    return {**info, "sessions": list(reversed(out))[:limit], "series": out, "records": records,
            "count": len(out)}


# ---------------------------------------------------------------------- workouts
def workout_summary(db: Database, row, catalog: Catalog) -> dict:
    sets = db.workout_sets(row["id"])
    work = working_sets(sets)
    minutes = None
    if row["end"]:
        minutes = round((datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["start"])).total_seconds() / 60)
    names, seen = [], set()
    for s in sets:
        if s["exercise_idx"] not in seen:
            seen.add(s["exercise_idx"])
            entry = catalog.by_id.get(s["exercise_ref"] or "") or catalog.resolve(s["exercise"])
            names.append(entry.name)
    return {"id": row["id"], "date": row["date"], "title": row["title"], "session": row["session"],
            "start": row["start"], "minutes": minutes, "source": row["source"],
            "volume": round(sum((s["weight_kg"] or 0) * (s["reps"] or 0) for s in work)),
            "sets": len(work), "exercises": names, "note": row["note"] if "note" in row.keys() else None,
            **feel(db, row["id"])}


def feel(db: Database, workout_id: str) -> dict:
    row = db.conn.execute("SELECT rating, energy FROM gym_feel WHERE workout_id = ?", (workout_id,)).fetchone()
    return {"rating": row["rating"] if row else None, "energy": row["energy"] if row else None}


def _scale(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise GymError("note entre 1 et 5") from None
    if not 1 <= value <= 5:
        raise GymError("note entre 1 et 5")
    return value


def set_feel(db: Database, workout_id: str, rating=None, energy=None) -> None:
    rating, energy = _scale(rating), _scale(energy)
    with db.conn:
        if rating is None and energy is None:
            db.conn.execute("DELETE FROM gym_feel WHERE workout_id = ?", (workout_id,))
        else:
            db.conn.execute("INSERT INTO gym_feel (workout_id, rating, energy) VALUES (?, ?, ?) ON CONFLICT(workout_id) "
                            "DO UPDATE SET rating = excluded.rating, energy = excluded.energy",
                            (workout_id, rating, energy))


def update_workout(db: Database, catalog: Catalog, workout_id: str, changes: dict) -> dict:
    """Edit a past session from the page: title, note, rating, energy."""
    row = db.workout(workout_id)
    if row is None:
        raise GymError("séance inconnue")
    current = feel(db, workout_id)
    with db.conn:
        if "title" in changes and str(changes["title"] or "").strip():
            db.conn.execute("UPDATE workouts SET title = ? WHERE id = ?", (str(changes["title"]).strip()[:120], workout_id))
        if "note" in changes:
            db.conn.execute("UPDATE workouts SET note = ? WHERE id = ?",
                            ((str(changes["note"] or "").strip()[:2000] or None), workout_id))
    set_feel(db, workout_id, changes.get("rating", current["rating"]), changes.get("energy", current["energy"]))
    return workout_detail(db, catalog, workout_id)


def workout_detail(db: Database, catalog: Catalog, workout_id: str) -> dict:
    row = db.workout(workout_id)
    if row is None:
        raise GymError("séance inconnue")
    sets = db.workout_sets(workout_id)
    groups: dict[int, dict] = {}
    for s in sets:
        entry = catalog.by_id.get(s["exercise_ref"] or "") or catalog.resolve(s["exercise"])
        group = groups.setdefault(s["exercise_idx"], {"ref": entry.id, "name": entry.name, "title": s["exercise"],
                                                      "primary": list(entry.primary), "superset": s["superset"],
                                                      "note": s["exercise_note"], "sets": [], "rows": []})
        group["sets"].append(set_dict(s))
        group["rows"].append(s)
    exercises = []
    for group in groups.values():
        best = best_e1rm(group.pop("rows"))
        before = db.conn.execute(
            "SELECT s.weight_kg, s.reps, s.set_type FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
            "WHERE s.exercise_ref = ? AND w.start < ?", (group["ref"], row["start"])).fetchall()
        previous_best = best_e1rm(before)
        group["e1rm"] = best
        group["record"] = bool(best and before and (previous_best is None or best > previous_best))
        exercises.append(group)
    return {**workout_summary(db, row, catalog), "exercises": exercises,
            "muscles": muscle_sets(db, catalog, row["date"], row["date"], workout_id=workout_id)}


def history(db: Database, catalog: Catalog, before: str | None = None, limit: int = 20) -> list[dict]:
    rows = db.conn.execute("SELECT * FROM workouts WHERE (? IS NULL OR start < ?) ORDER BY start DESC LIMIT ?",
                           (before, before, limit)).fetchall()
    return [workout_summary(db, r, catalog) for r in rows]


def muscle_sets(db: Database, catalog: Catalog, first: str, last: str, workout_id: str | None = None) -> dict[str, float]:
    """Working sets per muscle between two dates: 1 per set for a primary muscle, 0.5 for a secondary one."""
    sql = ("SELECT s.exercise, s.exercise_ref, s.set_type FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
           "WHERE w.date BETWEEN ? AND ?")
    args: list = [first, last]
    if workout_id:
        sql += " AND w.id = ?"
        args.append(workout_id)
    out: dict[str, float] = {}
    for s in db.conn.execute(sql, args):
        if (s["set_type"] or "normal") not in ("normal", "failure", "dropset"):
            continue
        entry = catalog.by_id.get(s["exercise_ref"] or "") or catalog.resolve(s["exercise"])
        for m in entry.primary:
            out[m] = out.get(m, 0) + 1
        for m in entry.secondary:
            out[m] = out.get(m, 0) + 0.5
    return out


def level(weekly_sets: float) -> int:
    for i, (limit, _) in enumerate(LEVELS):
        if weekly_sets < limit or (i == 0 and weekly_sets == 0):
            return i
    return len(LEVELS) - 1


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def overview(db: Database, catalog: Catalog, training: Training, program_raw: dict, today: date, now: datetime,
             month: str | None = None) -> dict:
    raw = program_raw.get("training") or {}
    goal = int(raw.get("sessions_per_week") or 4)
    success = int(raw.get("weekly_success") or goal)
    week0 = monday(today)

    # weeks: last 16, oldest first
    weeks = []
    for i in range(15, -1, -1):
        start = week0 - timedelta(weeks=i)
        end = start + timedelta(days=6)
        rows = db.workouts_between(start.isoformat(), end.isoformat())
        volume = sets = minutes = 0
        for r in rows:
            summary = workout_summary(db, r, catalog)
            volume += summary["volume"]
            sets += summary["sets"]
            minutes += summary["minutes"] or 0
        weeks.append({"start": start.isoformat(), "sessions": len(rows), "volume": volume, "sets": sets,
                      "minutes": minutes})
    streak = 0
    for w in reversed(weeks):
        if w["sessions"] >= success:
            streak += 1
        elif w["start"] != week0.isoformat():
            break

    # calendar month
    if month:
        try:
            first = date.fromisoformat(f"{month}-01")
        except ValueError:
            raise GymError("mois invalide (AAAA-MM)") from None
    else:
        first = today.replace(day=1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    cal = [{"date": r["date"], "title": r["title"], "session": r["session"], "id": r["id"]}
           for r in db.workouts_between(first.isoformat(), last.isoformat())]
    cal_marks = marks(db, None, last.isoformat())

    seven = muscle_sets(db, catalog, (today - timedelta(days=6)).isoformat(), today.isoformat())
    thirty = {m: round(v / 30 * 7, 1) for m, v in muscle_sets(db, catalog, (today - timedelta(days=29)).isoformat(),
                                                                today.isoformat()).items()}
    weights = [{"date": r["date"], "kg": r["kg"]} for r in
               db.weights_between((today - timedelta(days=120)).isoformat(), today.isoformat())]

    key_lifts = []
    for key in training.key_lifts:
        exercise = training.by_id.get(key)
        if not exercise:
            continue
        ref = program_ref(catalog, exercise)
        hist = exercise_history(db, catalog, training, ref, limit=0)
        key_lifts.append({"ref": ref, "name": exercise.name,
                          "points": [{"date": s["date"], "e1rm": s["e1rm"]} for s in hist["series"] if s["e1rm"]][-16:],
                          "best": hist["records"]["e1rm"], "target": hist["target"]["text"]})

    total = db.conn.execute("SELECT count(*) FROM workouts").fetchone()[0]
    month_count = len(db.workouts_between(today.replace(day=1).isoformat(), today.isoformat()))
    live = get_live(db)
    return {
        "today": today.isoformat(), "goal": goal, "success": success, "streak": streak, "total": total,
        "month_count": month_count, "this_week": weeks[-1], "last_week": weeks[-2], "weeks": weeks,
        "month": first.strftime("%Y-%m"), "calendar": cal, "marks": cal_marks,
        "streaks": streaks(db, success, today), "week": this_week(db, catalog, training, today, goal),
        "muscles": {"7": seven, "30": thirty}, "muscle_labels": MUSCLES,
        "levels": [name for _, name in LEVELS],
        "weights": weights, "weight_start": program_raw.get("start_weight_kg"),
        "weight_goal": program_raw.get("goal_weight_kg"),
        "next": next_up(db, catalog, training, now), "key_lifts": key_lifts,
        "recent": history(db, catalog, limit=6), "live": live,
        "rules": training.rules,
    }


def next_up(db: Database, catalog: Catalog, training: Training, now: datetime) -> dict | None:
    from .training import next_session
    if not training.rotation:
        return None
    name = next_session(db, training)
    return session_card(db, catalog, training, name)


def session_card(db: Database, catalog: Catalog, training: Training, name: str) -> dict:
    exercises = []
    muscles: dict[str, float] = {}
    for e in training.sessions.get(name, []):
        ref = program_ref(catalog, e)
        entry = catalog.by_id.get(ref) or guess(e.name)
        _, sets = previous_sets(db, catalog, ref, e)
        target = target_for(entry, e, sets, training.increment_kg)
        for m in entry.primary:
            muscles[m] = muscles.get(m, 0) + e.sets
        for m in entry.secondary:
            muscles[m] = muscles.get(m, 0) + e.sets / 2
        exercises.append({"id": e.id, "ref": ref, "name": e.name, "scheme": e.scheme, "sets": e.sets,
                          "rest": e.rest, "rest_label": fmt_rest(e.rest, e.rest_note), "alt": e.alt,
                          "optional": e.optional, "key": e.key, "target": target["text"], "primary": list(entry.primary)})
    rotation = training.rotation
    return {"name": name, "minutes": training.durations.get(name), "exercises": exercises, "muscles": muscles,
            "position": rotation.index(name) if name in rotation else None, "rotation": rotation}


# ---------------------------------------------------------------------- live session
def get_live(db: Database) -> dict | None:
    raw = db.get_state(LIVE_KEY)
    return json.loads(raw) if raw else None


def save_live(db: Database, live: dict | None) -> None:
    if live is None:
        db.set_state(LIVE_KEY, None)
        return
    text = json.dumps(live, ensure_ascii=False)
    if len(text) > MAX_LIVE_CHARS:
        raise GymError("séance trop longue pour être enregistrée")
    db.set_state(LIVE_KEY, text)


def start_live(db: Database, catalog: Catalog, training: Training, session: str | None, now: datetime) -> dict:
    """A new live session: empty, or filled with a program session (the page shows targets as hints)."""
    exercises = []
    name = training.canonical_session(session) if session else None
    if session and not name:
        raise GymError("séance inconnue")
    for i, e in enumerate(training.sessions.get(name, []) if name else []):
        ref = program_ref(catalog, e)
        exercises.append({
            "uid": f"e{i}", "ref": ref, "name": e.name, "rest": e.rest, "note": "", "superset": None,
            "optional": e.optional,
            "sets": [{"uid": f"e{i}s{j}", "type": "normal",
                      "kg": None, "reps": None, "done": False}
                     for j in range(e.sets)],
        })
    live = {"id": f"eterland:{now.strftime('%Y-%m-%dT%H:%M:%S')}", "started_at": now.isoformat(timespec="seconds"),
            "title": name or "Séance libre", "session": name, "note": "", "exercises": exercises}
    save_live(db, live)
    return live


def live_to_workout(live: dict, catalog: Catalog, end: datetime, title: str | None, note: str | None,
                    tz) -> dict:
    start = datetime.fromisoformat(live["started_at"])
    if start.tzinfo is None:
        start = start.replace(tzinfo=tz)
    exercises = []
    for e in live.get("exercises") or []:
        done = [s for s in e.get("sets") or [] if s.get("done")]
        if not done:
            continue
        entry = catalog.by_id.get(e.get("ref") or "") or catalog.resolve(e.get("name") or "?")
        exercises.append({
            "title": entry.name, "ref": entry.id, "template_id": None, "superset": e.get("superset"),
            "note": (e.get("note") or "").strip() or None,
            "sets": [{"type": s.get("type") or "normal", "weight_kg": _float(s.get("kg")), "reps": _int(s.get("reps")),
                      "distance_m": None, "duration_s": None, "rpe": None} for s in done],
        })
    if not exercises:
        raise GymError("aucune série validée : coche au moins une série")
    return {"id": live.get("id") or f"eterland:{start:%Y-%m-%dT%H:%M:%S}", "source": "eterland",
            "title": (title or live.get("title") or "Séance").strip()[:120], "start": start, "end": end,
            "routine_id": None, "updated_at": end.isoformat(), "session": live.get("session"),
            "note": (note or "").strip() or None, "exercises": exercises}


def _float(value) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _int(value) -> int | None:
    try:
        return int(float(value)) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def finish_live(db: Database, catalog: Catalog, training: Training, now: datetime, title: str | None,
                note: str | None, live: dict | None = None, rating=None, energy=None) -> dict:
    live = live or get_live(db)
    if not live:
        raise GymError("pas de séance en cours")
    workout = live_to_workout(live, catalog, now, title, note, now.tzinfo)
    records = []
    for e in workout["exercises"]:
        before = db.conn.execute(
            "SELECT s.weight_kg, s.reps, s.set_type FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
            "WHERE s.exercise_ref = ? AND w.id != ?", (e["ref"], workout["id"])).fetchall()
        rows = [{"weight_kg": s["weight_kg"], "reps": s["reps"], "set_type": s["type"]} for s in e["sets"]]
        best, previous = best_e1rm(rows), best_e1rm(before)
        if best and before and (previous is None or best > previous):
            records.append({"name": e["title"], "e1rm": best, "previous": previous})
    rating, energy = _scale(rating), _scale(energy)
    ingest(db, training, [workout], now)
    set_feel(db, workout["id"], rating, energy)
    save_live(db, None)
    summary = workout_detail(db, catalog, workout["id"])
    return {**summary, "records": records}


# ---------------------------------------------------------------------- plans (3, 4, 5 sessions a week)
WEEK_LAYOUT = {2: [0, 3], 3: [0, 2, 5], 4: [0, 1, 3, 5], 5: [0, 1, 2, 4, 5], 6: [0, 1, 2, 3, 4, 5]}
DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


def plans(catalog: Catalog, training: Training, program_raw: dict) -> dict:
    raw = program_raw.get("training") or {}
    current = int(raw.get("sessions_per_week") or len(training.rotation))
    defined = {int(k): v for k, v in (raw.get("plans") or {}).items()}
    if current not in defined:
        defined[current] = {"label": f"{current} séances", "rotation": list(training.rotation)}
    out = []
    for n in sorted(defined):
        plan = defined[n]
        sessions = {}
        for name in plan.get("rotation") or []:
            if name in sessions:
                continue
            if name in (plan.get("sessions") or {}):
                spec = plan["sessions"][name]
                items = spec["exercises"] if isinstance(spec, dict) else spec
                minutes = spec.get("duration_min") if isinstance(spec, dict) else None
                exs = [{"name": e["name"], "scheme": _scheme(e), "rest_label": fmt_rest(int(e.get("rest", 60)), e.get("rest_note")),
                        "ref": _ref_of(catalog, e), "primary": list((catalog.by_id.get(_ref_of(catalog, e)) or guess(e["name"])).primary),
                        "optional": bool(e.get("optional"))} for e in items]
            else:
                minutes = training.durations.get(name)
                exs = [{"name": e.name, "scheme": e.scheme, "rest_label": fmt_rest(e.rest, e.rest_note),
                        "ref": program_ref(catalog, e),
                        "primary": list((catalog.by_id.get(program_ref(catalog, e)) or guess(e.name)).primary),
                        "optional": e.optional} for e in training.sessions.get(name, [])]
            sessions[name] = {"minutes": minutes, "exercises": exs}
        rotation = list(plan.get("rotation") or [])
        layout = WEEK_LAYOUT.get(n, list(range(n)))
        week = [{"day": DAYS[d], "session": None} for d in range(7)]
        for i, d in enumerate(layout):
            week[d]["session"] = rotation[i % len(rotation)] if rotation else None
        sets: dict[str, float] = {}
        for name in rotation:
            for e in sessions.get(name, {}).get("exercises", []):
                count = int(re.match(r"\d+", e["scheme"]).group()) if re.match(r"\d+", e["scheme"]) else 0
                entry = catalog.by_id.get(e["ref"]) or guess(e["name"])
                for m in entry.primary:
                    sets[m] = sets.get(m, 0) + count * n / max(len(rotation), 1)
                for m in entry.secondary:
                    sets[m] = sets.get(m, 0) + count / 2 * n / max(len(rotation), 1)
        out.append({"n": n, "label": plan.get("label") or f"{n} séances", "note": plan.get("note") or "",
                    "rotation": rotation, "sessions": sessions, "week": week, "active": n == current,
                    "muscles": {m: round(v, 1) for m, v in sets.items()}})
    return {"current": current, "plans": out}


def _scheme(e: dict) -> str:
    if e.get("reps"):
        reps = f"{e['reps'][0]}–{e['reps'][1]}"
    else:
        reps = e.get("target") or "?"
    return f"{e['sets']} × {reps}" + (" /côté" if e.get("per_side") else "")


def _ref_of(catalog: Catalog, e: dict) -> str:
    found = [x for t in (*(e.get("hevy") or []), e["name"]) if (x := catalog.find(t))]
    for entry in found:
        if entry.id in catalog.used:
            return entry.id
    return found[0].id if found else guess(e["name"]).id


def adopt_plan(db: Database, yaml_docs: dict[str, dict], program_raw: dict, n: int, now: datetime) -> dict:
    """Switch to the plan of `n` sessions a week (a Réglages change: logged, revertable, Coach reloads)."""
    raw = program_raw.get("training") or {}
    plan = (raw.get("plans") or {}).get(n) or (raw.get("plans") or {}).get(str(n))
    if not plan:
        raise GymError(f"pas de planning à {n} séances dans program.yaml")
    ops = []
    for name, spec in (plan.get("sessions") or {}).items():
        if name not in (raw.get("sessions") or {}):
            items = spec["exercises"] if isinstance(spec, dict) else spec
            ops.append({"file": "program", "path": ["training", "sessions", name, "exercises"], "value": items})
            if isinstance(spec, dict) and spec.get("duration_min"):
                ops.append({"file": "program", "path": ["training", "sessions", name, "duration_min"],
                            "value": spec["duration_min"]})
    ops += [
        {"file": "program", "path": ["training", "rotation"], "value": list(plan["rotation"])},
        {"file": "program", "path": ["training", "sessions_per_week"], "value": n},
        {"file": "program", "path": ["training", "weekly_success"], "value": max(1, n - 1) if n >= 4 else n},
    ]
    proposal = overrides.propose(db, yaml_docs, f"Salle : planning à {n} séances par semaine", ops, now)
    if not proposal.get("ok"):
        raise GymError("; ".join(proposal.get("errors") or ["planning refusé"]))
    result = overrides.apply(db, yaml_docs, proposal["change_id"], now)
    if not result.get("ok"):
        raise GymError(result.get("error") or "; ".join(result.get("errors") or []))
    db.set_state("gym_next_index", "0")
    add_mark(db, now.date().isoformat(), "program", f"Programme {n} jours", now)
    return result


# ---------------------------------------------------------------------- import
def import_csv(db: Database, catalog: Catalog, training: Training, text: str, tz, now: datetime) -> dict:
    from .hevy import parse_csv
    workouts = parse_csv(text, tz)
    for w in workouts:
        for e in w["exercises"]:
            entry = catalog.find(e["title"])
            e["ref"] = entry.id if entry else None
    added = ingest(db, training, workouts, now)
    backfill_refs(db, catalog, now)
    return {"read": len(workouts), "added": len(added)}


# ---------------------------------------------------------------------- calendar marks
MARK_KINDS = {"start": "Début", "program": "Programme", "note": "Note"}


def marks(db: Database, first: str | None = None, last: str | None = None) -> list[dict]:
    rows = db.conn.execute("SELECT id, date, kind, label FROM gym_marks WHERE date BETWEEN ? AND ? ORDER BY date, id",
                           (first or "0000", last or "9999")).fetchall()
    return [dict(r) for r in rows]


def add_mark(db: Database, day: str, kind: str, label: str, now: datetime) -> dict:
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError):
        raise GymError("date invalide (AAAA-MM-JJ)") from None
    if kind not in MARK_KINDS:
        raise GymError("type de repère inconnu")
    label = str(label or MARK_KINDS[kind]).strip()[:60]
    with db.conn:
        cur = db.conn.execute("INSERT INTO gym_marks (date, kind, label, created_at) VALUES (?, ?, ?, ?)",
                              (day, kind, label, now.isoformat()))
    return {"id": cur.lastrowid, "date": day, "kind": kind, "label": label}


def delete_mark(db: Database, mark_id: int) -> None:
    with db.conn:
        db.conn.execute("DELETE FROM gym_marks WHERE id = ?", (mark_id,))


# ---------------------------------------------------------------------- detailed stats
GROUPS = {   # radar axes
    "Dos": ("lats", "upper_back", "traps", "lower_back"),
    "Pectoraux": ("chest",),
    "Épaules": ("front_delts", "side_delts", "rear_delts"),
    "Bras": ("biceps", "triceps", "forearms"),
    "Jambes": ("quads", "hamstrings", "glutes", "calves", "adductors", "abductors"),
    "Abdos": ("abs", "obliques"),
}
RANGES = {"30": 30, "90": 90, "180": 180, "365": 365}


def _weeks(db: Database, catalog: Catalog, first: date, last: date) -> list[dict]:
    """Per week (Monday first) between two dates: sessions, volume, working sets, minutes, mean energy."""
    rows = db.workouts_between(monday(first).isoformat(), last.isoformat())
    weeks: dict[str, dict] = {}
    cursor = monday(first)
    while cursor <= last:
        weeks[cursor.isoformat()] = {"start": cursor.isoformat(), "sessions": 0, "volume": 0, "sets": 0, "minutes": 0}
        cursor += timedelta(weeks=1)
    for r in rows:
        w = weeks.get(monday(date.fromisoformat(r["date"])).isoformat())
        if w is None:
            continue
        summary = workout_summary(db, r, catalog)
        w["sessions"] += 1
        w["volume"] += summary["volume"]
        w["sets"] += summary["sets"]
        w["minutes"] += summary["minutes"] or 0
    return list(weeks.values())


def streaks(db: Database, success: int, today: date) -> dict:
    """Weeks in a row with at least `success` sessions (the current week counts once it is reached) and the best run."""
    rows = db.conn.execute("SELECT date FROM workouts ORDER BY date").fetchall()
    if not rows:
        return {"current": 0, "best": 0, "since": None, "last": None}
    per_week: dict[date, int] = {}
    for r in rows:
        key = monday(date.fromisoformat(r["date"]))
        per_week[key] = per_week.get(key, 0) + 1
    week0 = monday(today)
    best = run = 0
    cursor = min(per_week)
    while cursor <= week0:
        if per_week.get(cursor, 0) >= success:
            run += 1
            best = max(best, run)
        elif cursor != week0:
            run = 0
        cursor += timedelta(weeks=1)
    last = rows[-1]["date"]
    return {"current": run, "best": best, "since": (today - date.fromisoformat(last)).days, "last": last}


def this_week(db: Database, catalog: Catalog, training: Training, today: date, goal: int) -> dict:
    """Minutes trained each day of this week against the planned minutes (ring per day, ring for the week)."""
    durations = [m for m in training.durations.values() if m] or [60]
    per_session = round(sum(durations) / len(durations))
    start = monday(today)
    days = []
    for i in range(7):
        d = start + timedelta(days=i)
        minutes = 0
        items = db.workouts_between(d.isoformat(), d.isoformat())
        for r in items:
            minutes += workout_summary(db, r, catalog)["minutes"] or 0
        days.append({"date": d.isoformat(), "minutes": minutes, "sessions": len(items)})
    return {"days": days, "minutes": sum(d["minutes"] for d in days), "target": per_session * goal,
            "per_session": per_session}


def groups(values: dict[str, float]) -> dict[str, float]:
    return {g: round(sum(values.get(m, 0) for m in ms), 1) for g, ms in GROUPS.items()}


def stats(db: Database, catalog: Catalog, training: Training, program_raw: dict, today: date,
          span: str = "90") -> dict:
    """Everything the detailed views need for one period: weekly bars, consistency, muscle split against the
    period before, the days trained with their program colour and marks, how sessions felt, body weight."""
    raw = program_raw.get("training") or {}
    goal = int(raw.get("sessions_per_week") or 4)
    success = int(raw.get("weekly_success") or goal)
    if span == "all":
        oldest = db.conn.execute("SELECT min(date) FROM workouts").fetchone()[0]
        first = date.fromisoformat(oldest) if oldest else today - timedelta(days=89)
    elif span in RANGES or (span.isdigit() and 1 <= int(span) <= 3660):
        first = today - timedelta(days=RANGES.get(span, int(span)) - 1)
    else:
        raise GymError("période inconnue")
    days_n = (today - first).days + 1
    prev_last = first - timedelta(days=1)
    prev_first = prev_last - timedelta(days=days_n - 1)

    weeks = _weeks(db, catalog, first, today)
    full = [w for w in weeks if w["start"] != monday(today).isoformat()] or weeks
    met = sum(1 for w in full if w["sessions"] >= success)

    rows = db.workouts_between(first.isoformat(), today.isoformat())
    sessions = [workout_summary(db, r, catalog) for r in rows]
    felt = [s for s in sessions if s["rating"] or s["energy"]]
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731

    now_sets = muscle_sets(db, catalog, first.isoformat(), today.isoformat())
    before_sets = muscle_sets(db, catalog, prev_first.isoformat(), prev_last.isoformat())
    per_week = lambda v: round(v / days_n * 7, 1)  # noqa: E731

    program_marks = marks(db, None, today.isoformat())
    return {
        "span": span, "first": first.isoformat(), "last": today.isoformat(), "days": days_n,
        "goal": goal, "success": success, "weeks": weeks,
        "consistency": {"weeks": len(full), "met": met, "rate": round(met / len(full) * 100) if full else 0,
                        "per_week": round(len(sessions) / days_n * 7, 1)},
        "totals": {"sessions": len(sessions), "volume": sum(s["volume"] for s in sessions),
                   "sets": sum(s["sets"] for s in sessions),
                   "minutes": sum(s["minutes"] or 0 for s in sessions),
                   "avg_minutes": mean([s["minutes"] for s in sessions if s["minutes"]]),
                   "rating": mean([s["rating"] for s in felt if s["rating"]]),
                   "energy": mean([s["energy"] for s in felt if s["energy"]])},
        "streak": streaks(db, success, today),
        "muscles": {"now": {m: per_week(v) for m, v in now_sets.items()},
                    "before": {m: per_week(v) for m, v in before_sets.items()}},
        "groups": {"now": groups(now_sets), "before": groups(before_sets)},
        "sessions": [{"id": s["id"], "date": s["date"], "title": s["title"], "session": s["session"],
                      "minutes": s["minutes"], "volume": s["volume"], "rating": s["rating"], "energy": s["energy"]}
                     for s in sessions],
        "marks": program_marks,
        "weights": [{"date": r["date"], "kg": r["kg"]} for r in db.weights_between(first.isoformat(), today.isoformat())],
    }

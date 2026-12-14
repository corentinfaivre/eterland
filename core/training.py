"""Training program (sessions, rotation), workout ingestion and progression. No network here."""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

from .db import Database
from .program import Program

WORKING_SET_TYPES = ("normal", "failure", "dropset")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower().strip())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


@dataclass(frozen=True)
class Exercise:
    id: str
    name: str
    hevy: tuple[str, ...]
    sets: int
    reps: tuple[int, int] | None = None
    target: str | None = None
    rest: int = 60
    rest_note: str | None = None
    alt: str | None = None
    superset: int | None = None
    per_side: bool = False
    key: bool = False
    optional: bool = False
    type: str = "weight_reps"
    equipment: str = "other"
    muscle: str = "other"
    start_kg: float | None = None   # first load to try while there is no history

    @property
    def scheme(self) -> str:
        if self.reps:
            reps = f"{self.reps[0]}–{self.reps[1]}"
        else:
            reps = self.target or "?"
        return f"{self.sets} × {reps}" + (" /côté" if self.per_side else "")

    def titles(self) -> set[str]:
        return {norm(t) for t in self.hevy} | {norm(self.name)}


@dataclass
class Training:
    sessions: dict[str, list[Exercise]]
    rotation: list[str]
    key_lifts: list[str]
    increment_kg: float
    rules: dict[str, str]
    by_id: dict[str, Exercise] = field(default_factory=dict)
    durations: dict[str, int] = field(default_factory=dict)   # minutes, warm-up included

    def exercise_for_title(self, title: str) -> Exercise | None:
        wanted = norm(title)
        for exercise in self.by_id.values():
            if wanted in exercise.titles():
                return exercise
        return None

    def session(self, name: str) -> list[Exercise] | None:
        wanted = norm(name)
        return next((ex for n, ex in self.sessions.items() if norm(n) == wanted), None)

    def canonical_session(self, name: str | None) -> str | None:
        if not name:
            return None
        wanted = norm(name)
        return next((n for n in self.sessions if norm(n) == wanted), None)


def load_training(program: Program) -> Training:
    raw = program.raw["training"]
    sessions: dict[str, list[Exercise]] = {}
    by_id: dict[str, Exercise] = {}
    durations: dict[str, int] = {}
    for name, entries in (raw.get("sessions") or {}).items():
        if isinstance(entries, dict):  # {duration_min, exercises}
            if entries.get("duration_min"):
                durations[name] = int(entries["duration_min"])
            entries = entries["exercises"]
        exercises = []
        for e in entries:
            exercise = Exercise(
                id=e["id"], name=e["name"], hevy=tuple(e.get("hevy") or ()), sets=int(e["sets"]),
                reps=tuple(e["reps"]) if e.get("reps") else None, target=e.get("target"),
                rest=int(e.get("rest", 60)), rest_note=e.get("rest_note"), alt=e.get("alt"), superset=e.get("superset"),
                per_side=bool(e.get("per_side")), key=bool(e.get("key")), optional=bool(e.get("optional")),
                type=e.get("type", "weight_reps"), equipment=e.get("equipment", "other"),
                muscle=e.get("muscle", "other"),
                start_kg=float(e["start_kg"]) if e.get("start_kg") is not None else None)
            exercises.append(exercise)
            by_id.setdefault(exercise.id, exercise)
        sessions[name] = exercises
    return Training(sessions=sessions, rotation=list(raw["rotation"]), key_lifts=list(raw.get("key_lifts", [])),
                    increment_kg=float(raw.get("increment_kg", 2)), rules=dict(raw.get("rules") or {}),
                    by_id=by_id, durations=durations)


# ---------------------------------------------------------------------- rotation
def next_session(db: Database, training: Training) -> str:
    index = int(db.get_state("gym_next_index") or 0) % len(training.rotation)
    return training.rotation[index]


def advance_rotation(db: Database, training: Training, day: str, done_session: str | None) -> bool:
    """Once per day. With a known session, the next one follows it; without, move one step.
    Returns True if the rotation moved."""
    done_session = training.canonical_session(done_session)
    if done_session and done_session in training.rotation:
        index = training.rotation.index(done_session)
    elif db.get_state("gym_rotation_day") == day:
        return False
    else:
        index = int(db.get_state("gym_next_index") or 0)
    db.set_state("gym_next_index", str((index + 1) % len(training.rotation)))
    db.set_state("gym_rotation_day", day)
    return True


def routine_map(db: Database) -> dict[str, str]:
    """Hevy routine id -> session name (written by scripts/hevy_routines.py)."""
    return json.loads(db.get_state("hevy_routines") or "{}")


def detect_session(training: Training, workout: dict, routines: dict[str, str]) -> str | None:
    if workout.get("routine_id") and workout["routine_id"] in routines:
        return routines[workout["routine_id"]]
    by_title = training.canonical_session(workout.get("title"))
    if by_title:
        return by_title
    done = {ex["key"] for ex in workout["exercises"] if ex.get("key")}
    best, best_score = None, 0.0
    for name, exercises in training.sessions.items():
        planned = {e.id for e in exercises if not e.optional}
        score = len(done & planned) / len(planned) if planned else 0
        if score > best_score:
            best, best_score = name, score
    return best if best_score >= 0.5 else None


# ---------------------------------------------------------------------- ingestion
def attach_keys(training: Training, workout: dict) -> dict:
    for exercise in workout["exercises"]:
        if not exercise.get("key"):
            match = training.exercise_for_title(exercise["title"])
            exercise["key"] = match.id if match else None
    return workout


def rekey_sets(db: Database, training: Training) -> int:
    """Attach program exercise ids to logged sets that had none (an exercise added to a session after
    it was already done in Hevy keeps its history). Returns the number of sets updated."""
    rows = db.conn.execute("SELECT DISTINCT exercise FROM workout_sets WHERE exercise_key IS NULL").fetchall()
    updated = 0
    with db.conn:
        for row in rows:
            match = training.exercise_for_title(row["exercise"])
            if match:
                updated += db.conn.execute(
                    "UPDATE workout_sets SET exercise_key = ? WHERE exercise = ? AND exercise_key IS NULL",
                    (match.id, row["exercise"])).rowcount
    return updated


def ingest(db: Database, training: Training, workouts: list[dict], now: datetime) -> list[dict]:
    """Store workouts (API, CSV or photo). Returns the ones that were new, with their session.
    A new workout closes that day's "Séance faite ?" reminder and moves the rotation."""
    routines = routine_map(db)
    added = []
    for workout in sorted(workouts, key=lambda w: w["start"]):
        attach_keys(training, workout)
        workout["session"] = workout.get("session") or detect_session(training, workout, routines)
        if not db.upsert_workout(workout, now):
            continue
        added.append(workout)
        day = workout["start"].date().isoformat()
        if (now.date() - workout["start"].date()).days > 2:
            continue  # history import: no side effects
        for item in db.items_for_date(day):
            if item["reminder_id"] == "gym_done" and item["status"] in ("pending", "sent"):
                db.resolve(item["id"], "done", now)
        if workout["session"]:  # outside the program: the rotation does not move
            workout["rotation_moved"] = advance_rotation(db, training, day, workout["session"])
        db.audit(now, "system", "workout", f"{day} {workout['session'] or workout['title']} ({workout['source']})")
    return added


# ---------------------------------------------------------------------- progression
def working_sets(sets) -> list:
    return [s for s in sets if (s["set_type"] or "normal") in WORKING_SET_TYPES]


def fmt_kg(value: float | None) -> str:
    if value is None:
        return "PDC"
    return (f"{value:.2f}".rstrip("0").rstrip(".")).replace(".", ",")


def fmt_rest(seconds: int, note: str | None = None) -> str:
    """180 -> '3 min', 150 -> '2 min 30', 45 -> '45 s' (never '2:30', read as hours)."""
    if note and note[0].isdigit():  # "3–4 min" replaces the value, "après les 2 bras" is appended
        return note
    if not seconds:
        text = "—"
    elif seconds < 60:
        text = f"{seconds} s"
    else:
        text = f"{seconds // 60} min" + (f" {seconds % 60:02d}" if seconds % 60 else "")
    return f"{text} ({note})" if note else text


def fmt_sets(sets) -> str:
    work = working_sets(sets)
    weights = {s["weight_kg"] for s in work}
    if work and len(weights) == 1 and all(s["reps"] is not None for s in work):
        reps = "·".join(str(s["reps"]) for s in work)  # same load: '24 × 10·10·8'
        weight = next(iter(weights))
        return f"{fmt_kg(weight)} × {reps}" if weight else f"PDC × {reps}"
    out = []
    for s in working_sets(sets):
        if s["reps"] is not None:
            out.append(f"{fmt_kg(s['weight_kg'])}×{s['reps']}" if s["weight_kg"] else f"PDC×{s['reps']}")
        elif s["distance_m"]:
            out.append(f"{fmt_kg(s['weight_kg'])}×{s['distance_m']:.0f} m" if s["weight_kg"] else f"{s['distance_m']:.0f} m")
        elif s["duration_s"]:
            out.append(f"{s['duration_s'] // 60}:{s['duration_s'] % 60:02d}")
    return " · ".join(out) or "—"


def next_target(exercise: Exercise, sets, increment: float) -> dict | None:
    """Double progression (program rule): reps go up at the same load until every set reaches the top of
    the range, then +increment kg and back to the bottom of the range. Warm-ups ignored.
    reps = aim (+1 rep per set, lagging sets up to the best one), minimum = +1 on the weakest only."""
    work = working_sets(sets)
    if not exercise.reps or not work:
        return None
    low, high = exercise.reps
    weights = [s["weight_kg"] for s in work if s["weight_kg"]]
    top = max(weights) if weights else None
    base = [s["reps"] or 0 for s in work if (s["weight_kg"] == top if top else True)][:exercise.sets]
    while len(base) < exercise.sets:
        base.append(min(base))
    if all(r >= high for r in base):
        return {"weight_kg": top + increment if top else None, "reps": [low] * exercise.sets, "up": True}
    minimum = list(base)
    weakest = max(i for i, r in enumerate(minimum) if r == min(minimum))  # last of the weakest sets
    minimum[weakest] = min(high, minimum[weakest] + 1)
    # Aim: +1 rep on every set, and the sets behind catch up with the best one (10·10·8 -> 10·10·10)
    aim = [min(high, max(r + 1, max(base))) for r in base]
    return {"weight_kg": top, "reps": aim, "minimum": minimum, "up": False}


def first_target(exercise: Exercise) -> str:
    """Target shown before the exercise has any history."""
    if exercise.start_kg is not None:
        reps = f" × {exercise.reps[0]}+ reps" if exercise.reps else ""
        return f"départ {fmt_kg(exercise.start_kg)} kg{reps}"
    return "trouve ta charge" if exercise.reps else "—"


def suggestion(exercise: Exercise, sets, increment: float) -> str:
    """Next session's target as text: '24 × 10·10·10 (min 10·10·9)', '24 × 10·10·10' or '↑ 26 kg · 6+ reps'."""
    target = next_target(exercise, sets, increment)
    if target is None:
        return "—" if not working_sets(sets) else "comme la dernière fois ou mieux"
    if target["up"]:
        if target["weight_kg"] is None:
            return "palier validé : ajoute du lest ou de la difficulté"
        return f"↑ {fmt_kg(target['weight_kg'])} kg · {exercise.reps[0]}+ reps"
    reps = "·".join(str(r) for r in target["reps"])
    if target["minimum"] != target["reps"]:
        reps += f" (min {'·'.join(str(r) for r in target['minimum'])})"
    return f"{fmt_kg(target['weight_kg'])} × {reps}" if target["weight_kg"] else f"PDC × {reps}"


def e1rm(weight: float | None, reps: int | None) -> float | None:
    """Epley estimate, only meaningful up to ~12 reps."""
    if not weight or not reps or reps > 12:
        return None
    return round(weight * (1 + reps / 30), 1)


def best_set(sets) -> dict | None:
    best = None
    for s in working_sets(sets):
        value = e1rm(s["weight_kg"], s["reps"])
        if value and (best is None or value > best["e1rm"]):
            best = {"weight_kg": s["weight_kg"], "reps": s["reps"], "e1rm": value}
    return best


def key_lift_history(db: Database, training: Training, first: date, last: date) -> dict[str, list[dict]]:
    history: dict[str, list[dict]] = {}
    for key in training.key_lifts:
        rows = []
        for workout_id, day in db.workouts_with_exercise(key, first.isoformat(), last.isoformat()):
            best = best_set(db.sets_for(workout_id, key))
            if best:
                rows.append({"date": day, **best})
        history[key] = rows
    return history

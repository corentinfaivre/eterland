"""Start the tracking over on a given day (Dec 2026: "pour un test clean").

Backs the database up first, then empties what is tracked day by day before that day: meals (and their
foods), weights, workouts and sets, how sessions felt, habit ticks, Life marks and the journal, sleep,
meditations, day overrides, the review state. Until that day the app asks for nothing (core.tracking).
Kept: records, body measures, watch data, program and config overrides, foods and custom foods, agendas and to-dos, settings,
accounts, chats, system history. Before emptying, the last load of each exercise is kept in the state
(`start_loads`) so Milon does not start blind; `get_start_loads` gives it back.

    .venv/bin/python scripts/reset_tracking.py --start 2026-12-21            # dry run: counts only
    .venv/bin/python scripts/reset_tracking.py --start 2026-12-21 --yes      # do it
    .venv/bin/python scripts/reset_tracking.py --start 2026-12-21 --yes --keep   # move the first day, empty nothing
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import home  # noqa: E402

# Only the days before the start are emptied: what is already planned from that day on stays.
WIPE = {
    "meal_items": "meal_id IN (SELECT id FROM meals WHERE date < :start)", "meals": "date < :start",
    "weights": "date < :start",
    "workout_sets": "workout_id IN (SELECT id FROM workouts WHERE date < :start)",
    "gym_feel": "workout_id IN (SELECT id FROM workouts WHERE date < :start)", "workouts": "date < :start",
    "gym_marks": "date < :start", "habits": "date < :start", "life_marks": "date < :start",
    "day_overrides": "date < :start", "day_items": "date < :start",
    "sleep": "date < :start", "meditations": "date < :start",
}
STATE_PREFIXES = ("review_card:", "review_note:", "notified:", "web_checkin:")
STATE_KEYS = ("gym_next_index", "gym_rotation_day")


def start_loads(conn: sqlite3.Connection) -> dict:
    """Last session of each exercise: date, sets (kg × reps)."""
    out = {}
    rows = conn.execute(
        "SELECT s.exercise_key AS k, s.exercise AS name, w.date, w.start, s.set_idx, s.set_type, s.weight_kg, s.reps, "
        "s.duration_s FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "ORDER BY w.start DESC, s.set_idx").fetchall()
    for r in rows:
        key = r["k"] or r["name"]
        entry = out.setdefault(key, {"name": r["name"], "date": r["date"], "start": r["start"], "sets": []})
        if entry["start"] != r["start"] or r["set_type"] == "warmup":
            continue
        entry["sets"].append({"kg": r["weight_kg"], "reps": r["reps"], "s": r["duration_s"]})
    for e in out.values():
        e.pop("start")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="first tracked day, YYYY-MM-DD")
    parser.add_argument("--db", help="database path (default: the Eterland data dir)")
    parser.add_argument("--yes", action="store_true", help="really empty the tables")
    parser.add_argument("--keep", action="store_true", help="only move the first day: what was written before it stays")
    args = parser.parse_args()
    start = date.fromisoformat(args.start)
    path = Path(args.db) if args.db else home.db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    day = {"start": start.isoformat()}
    for t, where in WIPE.items():
        if t in tables and not args.keep:
            print(f"{t:16} {conn.execute(f'SELECT COUNT(*) FROM {t} WHERE {where}', day).fetchone()[0]:6} lignes")
    kept = conn.execute("SELECT value FROM state WHERE key = 'start_loads'").fetchone()
    # the loads of an earlier reset stay, unless the exercise was done again since
    loads = {**(json.loads(kept[0]) if kept and kept[0] else {}), **start_loads(conn)}
    live = conn.execute("SELECT value FROM state WHERE key = 'gym_live'").fetchone()
    print(f"charges de départ gardées : {len(loads)} exercices")
    if not args.yes:
        print("(simulation : rien n'est vidé ; ajoute --yes)")
        return
    if live and live[0]:
        sys.exit("une séance est en cours dans la page Salle : termine-la d'abord (rien n'est vidé)")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.parent / "backups" / f"eterland-avant-reset-{stamp}.db"
    n = 1
    while backup.exists():
        n += 1
        backup = backup.with_name(f"eterland-avant-reset-{stamp}-{n}.db")
    backup.parent.mkdir(parents=True, exist_ok=True)
    conn.execute("VACUUM INTO ?", (str(backup),))
    print(f"sauvegarde : {backup}")
    with conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for t, where in WIPE.items():
            if t in tables and not args.keep:
                conn.execute(f"DELETE FROM {t} WHERE {where}", day)
        for p in STATE_PREFIXES if not args.keep else ():
            conn.execute("DELETE FROM state WHERE key LIKE ?", (p + "%",))
        for k in STATE_KEYS if not args.keep else ():
            conn.execute("DELETE FROM state WHERE key = ?", (k,))
        put = lambda k, v: conn.execute(  # noqa: E731
            "INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, v))
        put("review_mode_since", start.isoformat())
        put("tracking_start", start.isoformat())
        put("hevy_synced_at", datetime.combine(start, datetime.min.time()).isoformat())
        put("start_loads", json.dumps(loads, ensure_ascii=False))
        if "gym_marks" in tables:
            conn.execute("DELETE FROM gym_marks WHERE label = 'Début du suivi'")
            conn.execute("INSERT INTO gym_marks (date, kind, label, created_at) VALUES (?, 'start', ?, ?)",
                         (start.isoformat(), "Début du suivi", datetime.now().isoformat(timespec="minutes")))
    print(f"fait : le suivi commence le {start.isoformat()}")


if __name__ == "__main__":
    main()

"""scripts/reset_tracking.py: backup, empty the tracked tables, keep the last loads."""
import json
import sqlite3
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from core import gym
from core.db import Database

ROOT = Path(__file__).resolve().parents[1]


def test_reset_keeps_loads_and_backup(tmp_path):
    db = Database(tmp_path / "e.db")
    now = datetime(2026, 12, 20, 12, 0)
    db.conn.execute("INSERT INTO workouts (id, date, title, start, source, logged_at) VALUES "
                    "('w1', '2026-12-19', 'Upper A', '2026-12-19T10:00', 'manual', ?)", (now.isoformat(),))
    db.conn.execute("INSERT INTO workout_sets (workout_id, exercise_idx, exercise, exercise_key, set_idx, weight_kg, reps) "
                    "VALUES ('w1', 0, 'Développé couché', 'db_bench', 0, 36, 9)")
    db.log_weight("2026-12-19", 59.1, now) if hasattr(db, "log_weight") else None
    db.conn.commit()
    db.conn.close()
    def run(*a):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/reset_tracking.py"), "--start", "2026-12-21",
                           "--db", str(tmp_path / "e.db"), *a], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    run()
    conn = sqlite3.connect(tmp_path / "e.db")
    assert conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0] == 1      # dry run
    run("--yes")
    run("--yes")                                                                 # twice: loads kept
    assert conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0] == 0
    loads = json.loads(conn.execute("SELECT value FROM state WHERE key = 'start_loads'").fetchone()[0])
    assert loads["db_bench"]["sets"] == [{"kg": 36.0, "reps": 9, "s": None}]
    assert conn.execute("SELECT value FROM state WHERE key = 'review_mode_since'").fetchone()[0] == "2026-12-21"
    assert list((tmp_path / "backups").glob("eterland-avant-reset-*.db"))


def test_keep_moves_the_first_day_and_empties_nothing(tmp_path):
    db = Database(tmp_path / "e.db")
    db.set_habit("2026-12-23", "briefing", True, datetime(2026, 12, 24, 1, 45))
    db.set_state("notified:x", "1")
    gym.load_catalog(db)
    for start in ("2026-12-24", "2026-12-28"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/reset_tracking.py"), "--start", start, "--db",
                            str(tmp_path / "e.db"), "--yes", "--keep"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    assert db.conn.execute("SELECT COUNT(*) FROM habits").fetchone()[0] == 1 and db.get_state("notified:x") == "1"
    assert db.get_state("tracking_start") == "2026-12-28"
    assert [r[0] for r in db.conn.execute("SELECT date FROM gym_marks WHERE label = 'Début du suivi'")] == ["2026-12-28"]


def test_reset_again_later_merges_loads_and_keeps_the_plan(tmp_path):
    db = Database(tmp_path / "e.db")
    old = {"db_bench": {"name": "Développé couché", "date": "2026-12-19", "sets": []},
           "squat": {"name": "Squat", "date": "2026-12-18", "sets": [{"kg": 60, "reps": 8, "s": None}]}}
    db.set_state("start_loads", json.dumps(old))
    db.conn.execute("INSERT INTO workouts (id, date, title, start, source, logged_at) VALUES "
                    "('w1', '2026-12-22', 'Upper A', '2026-12-22T10:00', 'manual', 'x')")
    db.conn.execute("INSERT INTO workout_sets (workout_id, exercise_idx, exercise, exercise_key, set_idx, weight_kg, reps) "
                    "VALUES ('w1', 0, 'Développé couché', 'db_bench', 0, 38, 8)")
    db.set_day_override(date(2026, 12, 23), "confirmed", "x")
    db.set_day_override(date(2026, 12, 24), "wake", "08:00")
    db.conn.commit()

    def run():
        return subprocess.run([sys.executable, str(ROOT / "scripts/reset_tracking.py"), "--start", "2026-12-24",
                               "--db", str(tmp_path / "e.db"), "--yes"], capture_output=True, text=True)
    db.set_state("gym_live", "{}")
    assert run().returncode != 0                      # never in the middle of a session
    assert db.conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0] == 1
    db.set_state("gym_live", None)
    assert run().returncode == 0
    loads = json.loads(db.get_state("start_loads"))
    assert loads["db_bench"]["sets"][0]["kg"] == 38 and loads["squat"]["sets"][0]["kg"] == 60
    assert db.day_overrides(date(2026, 12, 23)) == {} and db.day_overrides(date(2026, 12, 24)) == {"wake": "08:00"}

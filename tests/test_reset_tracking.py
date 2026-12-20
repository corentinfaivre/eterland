"""scripts/reset_tracking.py: backup, empty the tracked tables, keep the last loads."""
import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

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

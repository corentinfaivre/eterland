"""Méditation: the sessions done (kind, minutes, mood before and after, a note), the streak of days and the
minutes per week. A finished session ticks the habit "meditation" when the program has one."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .db import Database

KINDS = {
    "coherence": "Cohérence cardiaque", "box": "Respiration carrée", "478": "Respiration 4-7-8",
    "scan": "Body scan", "free": "Minuteur libre",
}
HABIT = "meditation"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meditations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    seconds     INTEGER NOT NULL,
    mood_before INTEGER,
    mood_after  INTEGER,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
"""


class MeditationError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def save(db: Database, day: str, kind: str, seconds: int, now: datetime, mood_before: int | None = None,
         mood_after: int | None = None, note: str = "", habits: dict | None = None) -> dict:
    ensure(db)
    date.fromisoformat(day)
    if kind not in KINDS:
        raise MeditationError("séance inconnue")
    if not 30 <= int(seconds) <= 4 * 3600:
        raise MeditationError("au moins 30 secondes")
    for m in (mood_before, mood_after):
        if m is not None and not 1 <= int(m) <= 5:
            raise MeditationError("humeur de 1 à 5")
    cur = db.conn.execute(
        "INSERT INTO meditations (date, kind, seconds, mood_before, mood_after, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (day, kind, int(seconds), mood_before, mood_after, (note or "").strip()[:500], now.isoformat(timespec="minutes")))
    db.conn.commit()
    if habits is not None and HABIT in habits:
        db.set_habit(day, HABIT, True, now)
    return {"id": int(cur.lastrowid)}


def delete(db: Database, session_id: int) -> None:
    ensure(db)
    db.conn.execute("DELETE FROM meditations WHERE id = ?", (session_id,))
    db.conn.commit()


def streak(days: set[str], today: date) -> int:
    """Days in a row with a session, up to today (yesterday counts while today is still open)."""
    d = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while d.isoformat() in days:
        n += 1
        d -= timedelta(days=1)
    return n


def overview(db: Database, today: date) -> dict:
    ensure(db)
    rows = db.conn.execute("SELECT * FROM meditations ORDER BY date DESC, id DESC").fetchall()
    days = {r["date"] for r in rows}
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for i in range(7, -1, -1):
        first = monday - timedelta(weeks=i)
        last = first + timedelta(days=6)
        secs = sum(r["seconds"] for r in rows if first.isoformat() <= r["date"] <= last.isoformat())
        weeks.append({"monday": first.isoformat(), "minutes": round(secs / 60)})
    lift = [r["mood_after"] - r["mood_before"] for r in rows if r["mood_after"] and r["mood_before"]]
    return {
        "today": today.isoformat(), "kinds": KINDS,
        "streak": streak(days, today), "done_today": today.isoformat() in days,
        "week_minutes": weeks[-1]["minutes"], "weeks": weeks,
        "total_minutes": round(sum(r["seconds"] for r in rows) / 60), "count": len(rows),
        "mood_lift": round(sum(lift) / len(lift), 1) if lift else None,
        "recent": [{"id": r["id"], "date": r["date"], "kind": r["kind"], "label": KINDS.get(r["kind"], r["kind"]),
                    "minutes": round(r["seconds"] / 60, 1), "mood_before": r["mood_before"],
                    "mood_after": r["mood_after"], "note": r["note"]} for r in rows[:12]],
    }

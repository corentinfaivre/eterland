"""Sommeil : une nuit par jour, rangée à la date du réveil (heure de coucher, de lever, qualité 1-5, note).

Saisie à la première ouverture de l'app dans la journée (page Santé), ou par Milon (log_sleep).
Une heure de coucher l'après-midi ou le soir (>= 12:00) est celle de la veille ; « 00:40 » est du jour même.
"""
from __future__ import annotations

import statistics
from datetime import date, datetime, timedelta

from .db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS sleep (
    date       TEXT PRIMARY KEY,           -- day of the wake-up
    bed        TEXT NOT NULL,              -- HH:MM
    wake       TEXT NOT NULL,              -- HH:MM
    quality    INTEGER,                    -- 1..5
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""
QUALITY = {1: "très mauvaise", 2: "mauvaise", 3: "moyenne", 4: "bonne", 5: "excellente"}


class SleepError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def _hm(value: str, what: str) -> int:
    try:
        h, m = str(value).strip().replace("h", ":").split(":")
        h, m = int(h), int(m or 0)
    except ValueError:
        raise SleepError(f"{what} au format HH:MM") from None
    if not (0 <= h < 24 and 0 <= m < 60):
        raise SleepError(f"{what} au format HH:MM")
    return h * 60 + m


def minutes(bed: str, wake: str) -> int:
    """Time asleep (in bed), in minutes; the bedtime is the evening before when it is >= 12:00."""
    b, w = _hm(bed, "coucher"), _hm(wake, "lever")
    if b >= 12 * 60:
        b -= 24 * 60
    total = w - b
    if not 60 <= total <= 16 * 60:
        raise SleepError("nuit de moins d'1 h ou de plus de 16 h : vérifie les heures")
    return total


def save(db: Database, day: str, bed: str, wake: str, now: datetime, quality: int | None = None,
         note: str = "") -> dict:
    ensure(db)
    try:
        day = date.fromisoformat(day).isoformat()
    except (TypeError, ValueError):
        raise SleepError("date invalide (AAAA-MM-JJ)") from None
    total = minutes(bed, wake)
    if quality is not None and quality not in QUALITY:
        raise SleepError("qualité de 1 à 5")
    fmt = lambda v: "{:02d}:{:02d}".format(*divmod(_hm(v, ""), 60))  # noqa: E731
    with db.conn:
        db.conn.execute(
            "INSERT INTO sleep (date, bed, wake, quality, note, created_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(date) DO UPDATE SET bed = excluded.bed, wake = excluded.wake, quality = excluded.quality, "
            "note = excluded.note",
            (day, fmt(bed), fmt(wake), quality, str(note or "").strip()[:500], now.isoformat(timespec="seconds")))
    return {"date": day, "bed": fmt(bed), "wake": fmt(wake), "minutes": total, "quality": quality,
            "note": str(note or "").strip()[:500]}


def delete(db: Database, day: str) -> None:
    ensure(db)
    with db.conn:
        db.conn.execute("DELETE FROM sleep WHERE date = ?", (day,))


def _night(row) -> dict:
    return {"date": row["date"], "bed": row["bed"], "wake": row["wake"], "minutes": minutes(row["bed"], row["wake"]),
            "quality": row["quality"], "note": row["note"]}


def get(db: Database, day: str) -> dict | None:
    ensure(db)
    row = db.conn.execute("SELECT * FROM sleep WHERE date = ?", (day,)).fetchone()
    return _night(row) if row else None


def _clock(m: float) -> str:
    m = round(m) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def overview(db: Database, today: date, goal_h: float = 8.0, days: int = 30) -> dict:
    """The last `days` nights (oldest first, missing nights left out) and their averages."""
    ensure(db)
    first = (today - timedelta(days=days - 1)).isoformat()
    rows = db.conn.execute("SELECT * FROM sleep WHERE date BETWEEN ? AND ? ORDER BY date",
                           (first, today.isoformat())).fetchall()
    nights = [_night(r) for r in rows]
    week = [n for n in nights if n["date"] > (today - timedelta(days=7)).isoformat()]
    beds = [(_hm(n["bed"], "") - (24 * 60 if _hm(n["bed"], "") >= 12 * 60 else 0)) for n in nights]
    wakes = [_hm(n["wake"], "") for n in nights]
    avg = lambda xs: round(sum(xs) / len(xs)) if xs else None  # noqa: E731
    goal = round(goal_h * 60)
    return {
        "today": today.isoformat(), "goal_minutes": goal, "nights": nights,
        "last": nights[-1] if nights else None, "logged_today": bool(nights and nights[-1]["date"] == today.isoformat()),
        "week": {"count": len(week), "avg_minutes": avg([n["minutes"] for n in week]),
                 "at_goal": sum(n["minutes"] >= goal - 15 for n in week)},
        "month": {"count": len(nights), "avg_minutes": avg([n["minutes"] for n in nights]),
                  "avg_bed": _clock(avg(beds)) if beds else None, "avg_wake": _clock(avg(wakes)) if wakes else None,
                  # how much the bedtime moves from night to night (minutes): lower = more regular
                  "bed_spread": round(statistics.pstdev(beds)) if len(beds) > 1 else None,
                  "avg_quality": round(statistics.mean(q), 1) if (q := [n["quality"] for n in nights if n["quality"]]) else None},
    }

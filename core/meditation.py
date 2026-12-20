"""Méditation: the sessions done (kind, minutes, mood before and after, a note), the streak of days and the
minutes per week. A finished session ticks the habit "meditation" when the program has one.

The program: one planned session per weekday (time, practice, minutes, or a free day), kept in the db state
`meditation_plan` and edited in the Méditation tab. Each day the plan gives a suggestion, adjusted to the
night (short or bad: 4-7-8 at bedtime), the morning form (low: body scan), the training of the day before
and the days missed (back gently, 3 minutes)."""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta

from .db import Database

KINDS = {
    "coherence": "Cohérence cardiaque", "box": "Respiration carrée", "478": "Respiration 4-7-8",
    "scan": "Body scan", "free": "Minuteur libre",
}
HABIT = "meditation"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
PLAN_KEY = "meditation_plan"
# A first week: short and in the morning on weekdays (before the day starts), one evening 4-7-8 for the sleep,
# a longer body scan after Saturday's gym session and a calm free session on Sunday.
DEFAULT_PLAN = {
    "mon": {"at": "07:15", "kind": "coherence", "minutes": 5},
    "tue": {"at": "07:15", "kind": "box", "minutes": 5},
    "wed": {"at": "07:15", "kind": "coherence", "minutes": 6},
    "thu": {"at": "22:15", "kind": "478", "minutes": 6},
    "fri": {"at": "07:15", "kind": "coherence", "minutes": 5},
    "sat": {"at": "18:30", "kind": "scan", "minutes": 12},
    "sun": {"at": "10:00", "kind": "free", "minutes": 10},
}
WHY = {
    "coherence": "5 min de cohérence cardiaque calment le stress pour plusieurs heures.",
    "box": "La respiration carrée remet de la concentration avant les cours ou la salle.",
    "478": "La 4-7-8 ralentit le cœur avant de dormir.",
    "scan": "Un body scan relâche le corps après l'effort.",
    "free": "Un moment calme, sans guide, à ton rythme.",
}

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


def _clean_day(value) -> dict | None:
    if not value:
        return None
    kind = value.get("kind")
    if kind not in KINDS:
        raise MeditationError("séance inconnue")
    try:
        at = time.fromisoformat(str(value.get("at") or "")).strftime("%H:%M")
    except ValueError:
        raise MeditationError("heure HH:MM") from None
    minutes = int(value.get("minutes") or 0)
    if not 1 <= minutes <= 60:
        raise MeditationError("de 1 à 60 minutes")
    return {"at": at, "kind": kind, "minutes": minutes}


def plan(db: Database) -> dict:
    """The weekly program: {weekday: {at, kind, minutes} or None (free day)}."""
    raw = db.get_state(PLAN_KEY)
    if not raw:
        return {d: dict(v) for d, v in DEFAULT_PLAN.items()}
    data = json.loads(raw)
    return {d: data.get(d) for d in WEEKDAYS}


def set_plan(db: Database, days: dict | None) -> dict:
    """Save the weekly program (None puts back the default one)."""
    if days is None:
        db.set_state(PLAN_KEY, "")
        return plan(db)
    clean = {d: _clean_day(days.get(d)) for d in WEEKDAYS}
    db.set_state(PLAN_KEY, json.dumps(clean))
    return clean


def _hm(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _clock(m: int) -> str:
    m %= 24 * 60
    return f"{m // 60:02d}:{m % 60:02d}"


def _dur(m: int) -> str:
    return f"{m // 60} h {m % 60:02d}"


def suggestion(db: Database, today: date, sleep: dict | None = None, form: dict | None = None,
               gym_at: str | None = None) -> dict:
    """The one session suggested today: the plan of the weekday, adjusted to the context. `sleep` is
    core.sleep.overview, `form` core.body.form_score, `gym_at` the planned gym time (HH:MM) or None."""
    ensure(db)
    day = plan(db).get(WEEKDAYS[today.weekday()])
    planned = dict(day) if day else None
    s = dict(day) if day else {"at": "12:30", "kind": "coherence", "minutes": 5}
    reason = WHY[s["kind"]]
    tag = "plan" if day else "libre"
    last = (sleep or {}).get("last")
    fresh = bool(last and last["date"] == today.isoformat())
    goal = (sleep or {}).get("goal_minutes") or 480
    score = (form or {}).get("score")
    if fresh and (last["minutes"] < goal - 75 or (last.get("quality") or 3) <= 2):
        bed = (sleep or {}).get("month", {}).get("avg_bed")
        s.update(kind="478", minutes=max(5, min(s["minutes"], 8)), at=_clock(_hm(bed) - 15) if bed else "22:15")
        why = f"Nuit courte ({_dur(last['minutes'])})" if last["minutes"] < goal - 75 else "Nuit difficile"
        reason = f"{why} : une 4-7-8 avant de dormir pour mieux rattraper ce soir."
        tag = "sommeil"
    elif score is not None and score < 55:
        s.update(kind="scan", minutes=max(s["minutes"], 8))
        reason = f"Forme du matin basse ({score}) : un body scan pour relâcher sans forcer."
        tag = "forme"
    elif (form or {}).get("recent_sets", 0) >= 30 and s["kind"] in ("coherence", "box"):
        s.update(kind="scan", minutes=max(s["minutes"], 8))
        reason = f"Grosse séance récente ({round(form['recent_sets'])} séries) : un body scan aide la récupération."
        tag = "recup"
    elif gym_at and s["kind"] in ("coherence", "box") and _hm(s["at"]) < _hm(gym_at):
        reason = f"Jour de salle à {gym_at} : {WHY[s['kind']][0].lower()}{WHY[s['kind']][1:]}"
    rows = db.conn.execute("SELECT date FROM meditations WHERE date <= ? ORDER BY date DESC LIMIT 1",
                           (today.isoformat(),)).fetchone()
    done = bool(rows and rows["date"] == today.isoformat())
    if rows and not done and (today - date.fromisoformat(rows["date"])).days >= 3 and tag in ("plan", "libre"):
        s["minutes"] = 3
        reason = "Quelques jours sans séance : on reprend en douceur, 3 minutes suffisent."
        tag = "reprise"
    return {**s, "label": KINDS[s["kind"]], "reason": reason, "why": tag, "done": done, "planned": planned}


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


def overview(db: Database, today: date, sleep: dict | None = None, form: dict | None = None,
             gym_at: str | None = None) -> dict:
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
        "week_done": sorted(d for d in days if monday.isoformat() <= d <= today.isoformat()),
        "plan": plan(db), "suggestion": suggestion(db, today, sleep, form, gym_at),
        "recent": [{"id": r["id"], "date": r["date"], "kind": r["kind"], "label": KINDS.get(r["kind"], r["kind"]),
                    "minutes": round(r["seconds"] / 60, 1), "mood_before": r["mood_before"],
                    "mood_after": r["mood_after"], "note": r["note"]} for r in rows[:12]],
    }

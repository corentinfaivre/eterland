"""The body on the Santé page: how fit you are this morning (a score out of 100) and how much each muscle worked
this week (for the hologram). Built only from what Eterland already knows (sleep, gym sets); the watches will make
it sharper (resting heart rate, heart rate variability) once connected."""
from __future__ import annotations

from datetime import date, timedelta

from .db import Database
from .gym import LEVELS, MUSCLES, Catalog, level, muscle_sets

# What the score is made of, out of 100 in all.
WEIGHTS = {"duration": 50, "regularity": 20, "quality": 15, "recovery": 15}


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def form_score(sleep: dict, sets_by_day: dict[str, float], today: date, watch: dict | None = None) -> dict:
    """Score of the morning from the sleep overview (core.sleep.overview) and the hard sets of the last days.

    - duration: last night against the goal (full at the goal, 0 at 3 h under it);
    - regularity: how much the bedtime moves from night to night (full under 30 min, 0 past 2 h);
    - quality: the 1–5 grade of last night (neutral when not given);
    - recovery: hard sets of yesterday and the day before (full under 10, 0 past 45); with a watch, averaged with
      today's Body Battery peak and last night's HRV against its 2-week average (±20 % = 0 or full).
    Without a night noted today there is no score (None), only the parts that can be known."""
    last = sleep.get("last")
    fresh = bool(last and last["date"] == today.isoformat())
    goal = sleep.get("goal_minutes") or 480
    parts: dict[str, float | None] = {}
    parts["duration"] = _clamp(1 - (goal - last["minutes"]) / 180) if fresh else None
    spread = (sleep.get("month") or {}).get("bed_spread")
    parts["regularity"] = _clamp(1 - (spread - 30) / 90) if spread is not None else 0.6
    parts["quality"] = ((last["quality"] - 1) / 4) if fresh and last.get("quality") else 0.6
    recent = sum(sets_by_day.get((today - timedelta(days=d)).isoformat(), 0) for d in (1, 2))
    parts["recovery"] = _clamp(1 - (recent - 10) / 35)
    w = (watch or {}).get("today") or {}
    signals = [parts["recovery"]]
    if w.get("bb_high") is not None:
        signals.append(_clamp(w["bb_high"] / 100))
    if w.get("hrv") and (watch or {}).get("hrv_avg"):
        signals.append(_clamp(0.5 + (w["hrv"] / watch["hrv_avg"] - 1) * 2.5))
    parts["recovery"] = sum(signals) / len(signals)
    if parts["duration"] is None:
        return {"score": None, "label": "Note ta nuit", "parts": parts, "recent_sets": recent}
    score = round(sum(WEIGHTS[k] * v for k, v in parts.items()))
    label = "En forme" if score >= 80 else "Correct" if score >= 60 else "Fatigué" if score >= 40 else "À plat"
    return {"score": score, "label": label, "parts": parts, "recent_sets": recent}


def sets_by_day(db: Database, catalog: Catalog, first: date, last: date) -> dict[str, float]:
    """Hard sets per day (all muscles, primary only) between two dates."""
    out: dict[str, float] = {}
    day = first
    while day <= last:
        iso = day.isoformat()
        total = sum(v for m, v in muscle_sets(db, catalog, iso, iso).items() if m != "cardio")
        if total:
            out[iso] = total
        day += timedelta(days=1)
    return out


def muscles(db: Database, catalog: Catalog, today: date) -> list[dict]:
    """Every muscle with its hard sets over the last 7 days and its level (0 nothing … 4 high)."""
    week = muscle_sets(db, catalog, (today - timedelta(days=6)).isoformat(), today.isoformat())
    return [{"key": k, "name": name, "sets": round(week.get(k, 0), 1), "level": level(week.get(k, 0)),
             "level_name": LEVELS[level(week.get(k, 0))][1]}
            for k, name in MUSCLES.items() if k not in ("cardio", "other")]


def overview(db: Database, catalog: Catalog, sleep: dict, today: date, watch: dict | None = None) -> dict:
    recent = sets_by_day(db, catalog, today - timedelta(days=2), today)
    return {"form": form_score(sleep, recent, today, watch), "muscles": muscles(db, catalog, today)}

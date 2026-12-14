"""Day and week figures, shared by the Rappels views and the MCP server (Coach). Pure reads."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean

from .db import Database
from .program import Program

# Items that say nothing about regularity: info-only channels and items that never really happened
NOT_COUNTED_CHANNELS = ("telegram_silent", "pushover_high")
NOT_COUNTED_STATUSES = ("cancelled", "paused", "pending")


def meals_summary(db: Database, program: Program, day: str, assumed: list[dict] | None = None) -> dict:
    """Meals of a day. `assumed`: fixed meals counted as eaten without a message (review mode, see
    core.review), same keys as a meals row with id None and source "prévu"."""
    meals = [dict(m) for m in db.meals_for_date(day)] + list(assumed or [])
    low = sum(m["kcal_low"] for m in meals)
    high = sum(m["kcal_high"] for m in meals)
    target = program.raw["daily"]
    protein = round(sum(m["protein_g"] for m in meals), 1)
    per_slot = {}
    for slot, target_meal in program.meals.items():
        rows = [m for m in meals if m["slot"] == slot]
        if not rows:
            continue
        s_low, s_high = sum(m["kcal_low"] for m in rows), sum(m["kcal_high"] for m in rows)
        per_slot[slot] = {"entries": len(rows), "kcal": [s_low, s_high],
                          "protein_g": round(sum(m["protein_g"] for m in rows), 1),
                          "target_kcal": target_meal.kcal,
                          "missing_kcal": max(0, round(target_meal.kcal - (s_low + s_high) / 2))}
    return {
        "date": day,
        "per_slot": per_slot,
        "logged": [{"id": m["id"], "slot": m["slot"], "description": m["description"],
                    "kcal": [m["kcal_low"], m["kcal_high"]], "protein_g": m["protein_g"],
                    "source": m["source"], "topup": m["topup"]} for m in meals],
        "kcal_total": [low, high],
        "protein_total_g": protein,
        "target_kcal": target["kcal"],
        "target_protein_g": target["protein_g"],
        "kcal_remaining": [max(0, target["kcal"][0] - high), max(0, target["kcal"][1] - low)],
        "protein_remaining_g": [max(0, round(target["protein_g"][0] - protein)),
                                max(0, round(target["protein_g"][1] - protein))],
        "missing_slots": [slot for slot in program.meals if slot not in {m["slot"] for m in meals}],
    }


def adherence(items) -> dict[str, dict[str, int]]:
    stats: dict[str, dict[str, int]] = {}
    for item in items:
        if item["channel"] in NOT_COUNTED_CHANNELS or item["status"] in NOT_COUNTED_STATUSES:
            continue
        entry = stats.setdefault(item["module"], {"done": 0, "total": 0})
        entry["total"] += 1
        entry["done"] += item["status"] == "done"
    return dict(sorted(stats.items()))


def week_stats(db: Database, program: Program, end: date) -> dict:
    start, prev_start = end - timedelta(days=6), end - timedelta(days=13)
    weights = db.weights_between(start.isoformat(), end.isoformat())
    previous = db.weights_between(prev_start.isoformat(), (start - timedelta(days=1)).isoformat())
    avg = round(mean(w["kg"] for w in weights), 2) if weights else None
    prev_avg = round(mean(w["kg"] for w in previous), 2) if previous else None
    items = db.items_between(start.isoformat(), end.isoformat())
    per_day: dict[str, float] = {}
    for meal in db.meals_between(start.isoformat(), end.isoformat()):
        per_day[meal["date"]] = per_day.get(meal["date"], 0) + (meal["kcal_low"] + meal["kcal_high"]) / 2
    workouts = db.workouts_between(start.isoformat(), end.isoformat())
    gym_days = {i["date"] for i in items if i["reminder_id"] == "gym_done" and i["status"] == "done"}
    gym_days |= {w["date"] for w in workouts}
    return {
        "period": [start.isoformat(), end.isoformat()],
        "weights": [{"date": w["date"], "kg": w["kg"]} for w in weights],
        "weight_avg": avg, "previous_week_avg": prev_avg,
        "weekly_gain_kg": round(avg - prev_avg, 2) if avg is not None and prev_avg is not None else None,
        "adherence": {m: f"{s['done']}/{s['total']}" for m, s in adherence(items).items()},
        "kcal_per_day_estimated": {d: round(k) for d, k in sorted(per_day.items())},
        "gym_sessions_done": len(gym_days),
        "gym_days": sorted(gym_days),
        "workouts": [{"date": w["date"], "session": w["session"] or f"{w['title']} (hors programme)",
                      "source": w["source"]} for w in workouts],
        "adjustment_rules": program.raw["adjustments"],
    }

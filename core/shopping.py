"""/courses: what the fixed meals of the coming days need, rounded up to packs. Pure reads.

Quantities come from config/program.yaml -> shopping (per meal eaten), the meals of each day from its
plan (a school day ending early has no bag snack, a morning session adds a banana...). No stock is kept:
the list is what a week needs, whoever does the shopping strikes out what is already at home."""
from __future__ import annotations

import math
from datetime import date, time, timedelta

from .config import Config
from .db import Database
from .planner import build_day_plan
from .program import Program
from .review import fixed_slots


def shopping_list(db: Database, config: Config, program: Program, start: date, days: int = 7) -> dict:
    raw = program.raw.get("shopping") or {}
    items: dict = raw.get("items", {})
    per_meal: dict = raw.get("per_meal", {})
    morning_gym: dict = raw.get("morning_gym", {})
    need = {key: 0.0 for key in items}
    meal_count: dict[str, int] = {}
    default_days = 0
    for offset in range(days):
        plan = build_day_plan(db, config, start + timedelta(days=offset))
        default_days += not plan.calendar_known
        for slot, _ in fixed_slots(plan):
            meal_count[slot] = meal_count.get(slot, 0) + 1
            for key, qty in per_meal.get(slot, {}).items():
                need[key] = need.get(key, 0) + qty
        if "gym_start" in plan.anchors and plan.anchors["gym_start"] < time(12, 0):
            for key, qty in morning_gym.items():
                need[key] = need.get(key, 0) + qty
    lines = []
    for key, item in items.items():
        qty = need.get(key, 0)
        if qty <= 0:
            continue
        unit = item.get("unit", "")
        line = {"id": key, "label": item["label"], "quantity": round(qty), "unit": unit}
        if item.get("pack"):
            line["packs"] = math.ceil(qty / item["pack"])
            line["pack_label"] = item.get("pack_label", f"{item['pack']} {unit}")
            line["left_over"] = round(line["packs"] * item["pack"] - qty)
        lines.append(line)
    return {"start": start.isoformat(), "end": (start + timedelta(days=days - 1)).isoformat(), "days": days,
            "meals": meal_count, "default_days": default_days, "items": lines}


def quantity_text(line: dict) -> str:
    """'21', '1,4 kg', '1,5 L', '90 g'."""
    qty, unit = line["quantity"], line["unit"]
    if unit == "g":
        return f"{qty / 1000:.1f} kg".replace(".", ",") if qty >= 1000 else f"{qty} g"
    if unit == "ml":
        return f"{qty / 1000:.1f} L".replace(".", ",").replace(",0 L", " L") if qty >= 1000 else f"{qty} ml"
    return str(qty)


def to_buy_text(line: dict) -> str:
    """'2 pots de 850 g' (pack items) or '21' (pieces)."""
    if "packs" not in line:
        return str(line["quantity"])
    label = line["pack_label"]
    if line["packs"] > 1:
        first, _, rest = label.partition(" ")
        label = (first + "s " + rest).strip() if not first.endswith("s") else label
    return f"{line['packs']} {label}"

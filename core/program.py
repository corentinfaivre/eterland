"""Program (targets, meals, training) and pantry (top-up foods) loaded from config/."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class MealTarget:
    slot: str
    label: str
    kcal: int
    protein_g: int
    standard: bool
    reminder: str
    content: str = ""        # what the standard version is made of


@dataclass(frozen=True)
class Food:
    name: str
    aliases: tuple[str, ...]
    kcal_per_100g: float
    protein_per_100g: float
    max_portion_g: int


@dataclass
class Program:
    raw: dict
    meals: dict[str, MealTarget]
    pantry: list[Food]

    @property
    def rotation(self) -> list[str]:
        return list(self.raw["training"]["rotation"])

    def meal_for_reminder(self, reminder_id: str) -> MealTarget | None:
        return next((m for m in self.meals.values() if m.reminder == reminder_id), None)

    def find_food(self, query: str) -> Food | None:
        wanted = _norm(query)
        for food in self.pantry:
            names = [_norm(food.name), *(_norm(a) for a in food.aliases)]
            if wanted in names or any(wanted in n or n in wanted for n in names if len(n) > 3):
                return food
        return None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower().strip())
    return "".join(c for c in text if not unicodedata.combining(c))


def load_program(config_dir: Path, db=None) -> Program:
    """program.yaml + pantry.yaml, with the changes made from the Réglages bot when `db` is given."""
    raw = yaml.safe_load((config_dir / "program.yaml").read_text(encoding="utf-8"))
    if db is not None:
        from .overrides import apply_to
        raw = apply_to(raw, db, "program")
    pantry_raw = yaml.safe_load((config_dir / "pantry.yaml").read_text(encoding="utf-8")) or []
    return program_from_raw(raw, pantry_raw)


def program_from_raw(raw: dict, pantry_raw: list) -> Program:
    meals = {slot: MealTarget(slot=slot, label=m["label"], kcal=int(m["kcal"]), protein_g=int(m["protein_g"]),
                              standard=bool(m["standard"]), reminder=m["reminder"],
                              content=m.get("content", ""))
             for slot, m in raw["meals"].items()}
    pantry = [Food(name=f["name"], aliases=tuple(f.get("aliases", [])), kcal_per_100g=float(f["kcal_per_100g"]),
                   protein_per_100g=float(f["protein_per_100g"]), max_portion_g=int(f["max_portion_g"]))
              for f in pantry_raw]
    return Program(raw=raw, meals=meals, pantry=pantry)


def topup(food: Food, kcal_gap: float, step: int = 5) -> dict:
    """Grams of `food` that cover `kcal_gap`, rounded up to `step` g, capped at the max portion."""
    if kcal_gap <= 0:
        return {"food": food.name, "grams": 0, "kcal": 0, "protein_g": 0, "capped": False}
    grams = kcal_gap / food.kcal_per_100g * 100
    grams = int(-(-grams // step) * step)
    capped = grams > food.max_portion_g
    grams = min(grams, food.max_portion_g)
    return {
        "food": food.name,
        "grams": grams,
        "kcal": round(grams * food.kcal_per_100g / 100),
        "protein_g": round(grams * food.protein_per_100g / 100, 1),
        "capped": capped,
    }

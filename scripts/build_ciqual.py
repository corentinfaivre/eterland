"""Builds core/ciqual.json.gz, the food table of the Nutrition page, from the Anses Ciqual table.

    python scripts/build_ciqual.py ciqual_2025.json

Input: the Ciqual table as JSON (one object per food: alim_code, alim_nom_fr, alim_grp_code, composition
{"<nutrient> (g/100 g)": {"valeur": "12,3"}}). Output: one compact row per food, per 100 g:
[code, name, group, kcal, protein, carbs, fat, fiber, sugars, salt]. A value given as "-" (unknown) is null,
"traces" is 0 and "< 0,5" is half the bound.

Source: Anses, Table de composition nutritionnelle des aliments Ciqual, Licence Ouverte / Etalab 2.0.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "core" / "ciqual.json.gz"
FIELDS = [
    ("Energie, Règlement UE N° 1169/2011 (kcal/100 g)", "Energie, N x facteur Jones, avec fibres (kcal/100 g)"),
    ("Protéines, N x facteur de Jones (g/100 g)", "Protéines, N x 6.25 (g/100 g)"),
    ("Glucides (g/100 g)",),
    ("Lipides (g/100 g)",),
    ("Fibres alimentaires (g/100 g)",),
    ("Sucres (g/100 g)",),
    ("Sel chlorure de sodium (g/100 g)",),
]


def number(raw: str | None) -> float | None:
    if raw is None:
        return None
    text = raw.strip().replace(",", ".")
    if not text or text == "-":
        return None
    if text.lower() == "traces":
        return 0.0
    if text.startswith("<"):
        try:
            return round(float(text[1:].strip()) / 2, 3)
        except ValueError:
            return None
    try:
        return float(text)
    except ValueError:
        return None


def value(composition: dict, keys: tuple[str, ...]) -> float | None:
    for key in keys:
        v = number((composition.get(key) or {}).get("valeur"))
        if v is not None:
            return round(v, 2)
    return None


def main(path: str) -> None:
    rows = []
    for food in json.loads(Path(path).read_text(encoding="utf-8")):
        comp = food.get("composition") or {}
        values = [value(comp, keys) for keys in FIELDS]
        if values[0] is None:
            continue   # no energy: useless for counting
        rows.append([int(food["alim_code"]), food["alim_nom_fr"].strip(), food.get("alim_grp_code") or "", *values])
    rows.sort(key=lambda r: r[1].lower())
    OUT.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), 9))
    print(f"{len(rows)} aliments -> {OUT} ({OUT.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main(sys.argv[1])

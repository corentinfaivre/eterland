"""Nutrition page: the food table, meals made of foods and grams, the AI scan and the follow-up.

Foods come from three places, all per 100 g:
- the Anses Ciqual table (core/ciqual.json.gz, ~3 300 generic French foods, read-only), key "ciqual:<code>";
- products read from Open Food Facts by their barcode, cached in the `foods` table, key "food:<id>";
- foods he adds himself (a recipe, a CROUS dish), same table, key "food:<id>".

A meal is still one row of `meals` (what the 21:30 review, Coach and the Life page read), and when it was
built from foods its lines are in `meal_items`: the meal's kcal and macros are then the sum of its lines,
so changing a weight on the page or through Coach keeps everything in step. A meal estimated by Coach in
free text has no lines and keeps its kcal range.

The AI scan sends the photo (and what he wrote) to Coach with a fixed prompt (SCAN_PROMPT) asking for the
foods, their weight and their values per 100 g as JSON. Nothing is logged until he confirms on the page.
"""
from __future__ import annotations

import functools
import gzip
import json
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

from .config import Config
from .db import Database
from .program import Program

CIQUAL_PATH = Path(__file__).with_name("ciqual.json.gz")
NUTRIENTS = ("kcal", "protein", "carbs", "fat", "fiber", "sugars", "salt")
MAX_ITEMS = 40
MAX_GRAMS = 3000

GROUPS = {"01": "Plats composés", "02": "Fruits, légumes, légumineuses", "03": "Céréales, pain, pâtes",
          "04": "Viandes, œufs, poissons", "05": "Produits laitiers", "06": "Boissons", "07": "Produits sucrés",
          "08": "Glaces et sorbets", "09": "Matières grasses", "10": "Sauces, épices, divers", "11": "Aliments bébé",
          "00": "Divers"}



class NutritionError(ValueError):
    pass


# ---------------------------------------------------------------------- the food table
def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower().replace("œ", "oe"))
                   if not unicodedata.combining(c))


@functools.cache
def ciqual() -> dict[int, dict]:
    rows = json.loads(gzip.decompress(CIQUAL_PATH.read_bytes()))
    out = {}
    for code, name, group, *values in rows:
        out[code] = {"key": f"ciqual:{code}", "source": "ciqual", "name": name, "brand": "", "group": GROUPS.get(group, ""),
                     "per100": dict(zip(NUTRIENTS, values)), "serving_g": None, "unit": "g", "image": None,
                     "nutriscore": None, "_fold": fold(name)}
    return out


def _food_row(row: sqlite3.Row) -> dict:
    return {"key": f"food:{row['id']}", "source": row["source"], "name": row["name"], "brand": row["brand"],
            "group": "Mes aliments" if row["source"] == "custom" else "Code-barres", "barcode": row["barcode"],
            "per100": {n: row[n] for n in NUTRIENTS}, "serving_g": row["serving_g"], "unit": row["unit"],
            "image": row["image"], "nutriscore": row["nutriscore"], "_fold": fold(f"{row['name']} {row['brand']}")}


def food(db: Database, key: str) -> dict | None:
    kind, _, ref = key.partition(":")
    if kind == "ciqual" and ref.isdigit():
        f = ciqual().get(int(ref))
    elif kind == "food" and ref.isdigit():
        row = db.conn.execute("SELECT * FROM foods WHERE id = ?", (int(ref),)).fetchone()
        f = _food_row(row) if row else None
    else:
        return None
    if f is None:
        return None
    stats = db.conn.execute("SELECT * FROM food_stats WHERE key = ?", (key,)).fetchone()
    return _public(f, stats)


def _public(f: dict, stats: sqlite3.Row | None) -> dict:
    out = {k: v for k, v in f.items() if not k.startswith("_")}
    out["favorite"] = bool(stats and stats["favorite"])
    out["uses"] = stats["uses"] if stats else 0
    out["last_grams"] = stats["last_grams"] if stats else None
    return out


WORD = re.compile(r"[a-z0-9]+")
# Words that make a generic food less likely to be the one meant when the query does not ask for them
RARE = {"sec", "seche", "deshydrate", "deshydratee", "poudre", "bebe", "infantile",
        "lyophilise", "appertise", "surgele", "prelevee", "reunion", "antilles", "guadeloupe", "martinique"}


def _score(query_words: list[str], name: str) -> float:
    words = WORD.findall(name)
    if not words:
        return 0
    score = 0.0
    head = WORD.findall(name.split(",")[0])   # "Banane, chair sans peau, crue": the food is "banane"
    if head == query_words[:len(head)] or head == query_words:
        score += 4
    elif all(any(h.startswith(q) for h in head) for q in query_words) and len(head) <= len(query_words) + 1:
        score += 2
    for q in query_words:
        hit = next((i for i, w in enumerate(words) if w.startswith(q)), None)
        if hit is None:
            return 0
        score += 3 if words[hit] == q else 2
        score -= hit * 0.15         # earlier in the name = the food itself, not an ingredient of a dish
    score -= len(words) * 0.08      # "Riz blanc, cuit" before "Riz blanc cuit, au lait de coco, …"
    score -= sum(0.6 for w in words if w in RARE and w not in query_words)
    if "aliment moyen" in name or "par ex" in name or "sans precision" in name:
        score += 1.5                # Ciqual's generic entry for that food
    return score


def search(db: Database, q: str, limit: int = 30, scope: str = "all") -> list[dict]:
    """Foods matching `q`, best first: his own and recent foods weigh more. Empty query: favourites and recent.
    scope: all | favorites | recent | custom | ciqual."""
    stats = {r["key"]: r for r in db.conn.execute("SELECT * FROM food_stats")}
    own = [_food_row(r) for r in db.conn.execute("SELECT * FROM foods")]
    pool = own + ([] if scope == "custom" else list(ciqual().values()))
    if scope == "custom":
        pool = [f for f in own if f["source"] == "custom"]
    if scope == "ciqual":
        pool = list(ciqual().values())
    words = WORD.findall(fold(q))
    if not words:
        known = [f for f in pool if f["key"] in stats and (stats[f["key"]]["favorite"] or stats[f["key"]]["uses"])]
        if scope == "custom":
            known = pool
        if scope == "favorites":
            known = [f for f in known if stats[f["key"]]["favorite"]]
        known.sort(key=lambda f: (stats[f["key"]]["last_at"] or "") if f["key"] in stats else "", reverse=True)
        return [_public(f, stats.get(f["key"])) for f in known[:limit]]
    scored = []
    for f in pool:
        s = _score(words, f["_fold"])
        if s <= 0:
            continue
        st = stats.get(f["key"])
        if st:
            s += min(st["uses"], 10) * 0.5 + (3 if st["favorite"] else 0)
        if scope == "favorites" and not (st and st["favorite"]):
            continue
        if f["source"] != "ciqual":
            s += 1
        scored.append((s, f))
    scored.sort(key=lambda x: (-x[0], len(x[1]["name"])))
    return [_public(f, stats.get(f["key"])) for _, f in scored[:limit]]


def set_favorite(db: Database, key: str, on: bool) -> None:
    if food(db, key) is None:
        raise NutritionError("aliment inconnu")
    db.conn.execute("INSERT INTO food_stats (key, favorite) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET favorite = excluded.favorite", (key, int(on)))


def _clean_per100(values: dict) -> dict:
    out = {}
    for n in NUTRIENTS:
        v = values.get(n)
        if v is None or v == "":
            out[n] = None
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise NutritionError(f"{n} : nombre attendu") from None
        if not 0 <= v <= (900 if n == "kcal" else 100):
            raise NutritionError(f"{n} hors limites pour 100 g")
        out[n] = round(v, 2)
    if out["kcal"] is None:
        raise NutritionError("il faut au moins les kcal pour 100 g")
    return out


def add_food(db: Database, name: str, per100: dict, now: datetime, brand: str = "", serving_g: float | None = None,
             unit: str = "g", source: str = "custom", barcode: str | None = None, image: str | None = None,
             nutriscore: str | None = None) -> dict:
    name = name.strip()
    if not name:
        raise NutritionError("donne un nom à l'aliment")
    values = _clean_per100(per100)
    if barcode:
        row = db.conn.execute("SELECT id FROM foods WHERE barcode = ?", (barcode,)).fetchone()
        if row:
            db.conn.execute(f"UPDATE foods SET name = ?, brand = ?, serving_g = ?, unit = ?, image = ?, nutriscore = ?, "
                            f"{', '.join(f'{n} = ?' for n in NUTRIENTS)} WHERE id = ?",
                            (name, brand, serving_g, unit, image, nutriscore, *values.values(), row["id"]))
            return food(db, f"food:{row['id']}")
    cur = db.conn.execute(
        f"INSERT INTO foods (source, barcode, name, brand, serving_g, unit, image, nutriscore, created_at, {', '.join(NUTRIENTS)}) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, {', '.join('?' * len(NUTRIENTS))})",
        (source, barcode, name, brand.strip(), serving_g, unit, image, nutriscore, now.isoformat(timespec="seconds"),
         *values.values()))
    return food(db, f"food:{cur.lastrowid}")


def update_food(db: Database, key: str, name: str, per100: dict, brand: str = "", serving_g: float | None = None) -> dict:
    f = food(db, key)
    if f is None or f["source"] == "ciqual":
        raise NutritionError("seuls tes aliments et ceux des codes-barres se modifient")
    values = _clean_per100(per100)
    db.conn.execute(f"UPDATE foods SET name = ?, brand = ?, serving_g = ?, {', '.join(f'{n} = ?' for n in NUTRIENTS)} "
                    "WHERE id = ?", (name.strip() or f["name"], brand.strip(), serving_g, *values.values(),
                                     int(key.split(":")[1])))
    return food(db, key)


def delete_food(db: Database, key: str) -> None:
    f = food(db, key)
    if f is None or f["source"] == "ciqual":
        raise NutritionError("seuls tes aliments se suppriment")
    db.conn.execute("DELETE FROM foods WHERE id = ?", (int(key.split(":")[1]),))
    db.conn.execute("DELETE FROM food_stats WHERE key = ?", (key,))


def by_barcode(db: Database, code: str) -> dict | None:
    row = db.conn.execute("SELECT id FROM foods WHERE barcode = ?", (code,)).fetchone()
    return food(db, f"food:{row['id']}") if row else None


def from_off(product: dict) -> dict | None:
    """Open Food Facts product (API v2) -> fields for add_food, or None without energy per 100 g."""
    n = product.get("nutriments") or {}

    def num(*keys):
        for k in keys:
            v = n.get(k)
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, str):
                try:
                    return float(v.replace(",", "."))
                except ValueError:
                    pass
        return None

    kcal = num("energy-kcal_100g")
    if kcal is None and num("energy_100g") is not None:
        kcal = round(num("energy_100g") / 4.184, 1)
    if kcal is None:
        return None
    name = (product.get("product_name_fr") or product.get("product_name") or product.get("generic_name_fr")
            or product.get("generic_name") or "").strip()
    serving = product.get("serving_quantity")
    try:
        serving = float(serving) if serving not in (None, "") else None
    except (TypeError, ValueError):
        serving = None
    unit = "ml" if str(product.get("serving_quantity_unit") or product.get("product_quantity_unit") or "").lower() == "ml" else "g"
    grade = str(product.get("nutriscore_grade") or "").lower()
    return {"name": name or "Produit sans nom", "brand": (product.get("brands") or "").split(",")[0].strip(),
            "per100": {"kcal": kcal, "protein": num("proteins_100g"), "carbs": num("carbohydrates_100g"),
                       "fat": num("fat_100g"), "fiber": num("fiber_100g"), "sugars": num("sugars_100g"),
                       "salt": num("salt_100g")},
            "serving_g": serving if serving and 0 < serving <= MAX_GRAMS else None, "unit": unit,
            "image": product.get("image_front_small_url") or product.get("image_small_url"),
            "nutriscore": grade if grade in ("a", "b", "c", "d", "e") else None}


# ---------------------------------------------------------------------- meals made of foods
def _line(item: dict) -> dict:
    """One line of a meal from the page or from Coach: a name, grams and values per 100 g (from a food
    key, or given directly by the AI scan)."""
    try:
        grams = float(item.get("grams"))
    except (TypeError, ValueError):
        raise NutritionError("poids manquant") from None
    if not 0 < grams <= MAX_GRAMS:
        raise NutritionError(f"poids hors limites : {grams:g} g")
    per100 = item.get("per100") or {}
    if not isinstance(per100, dict):
        raise NutritionError("valeurs pour 100 g invalides")
    values = {}
    for n in ("kcal", "protein", "carbs", "fat"):
        v = per100.get(n)
        try:
            v = float(v) if v is not None else 0.0
        except (TypeError, ValueError):
            raise NutritionError(f"{n} pour 100 g invalide") from None
        if not 0 <= v <= (900 if n == "kcal" else 100):
            raise NutritionError(f"{n} pour 100 g hors limites")
        values[n] = round(v, 2)
    name = str(item.get("name") or "").strip()[:120]
    if not name:
        raise NutritionError("aliment sans nom")
    key = item.get("food_key") or None
    return {"food_key": key, "name": name, "grams": round(grams, 1), "per100": values,
            **{n: round(values[n] * grams / 100, 1) for n in ("kcal", "protein", "carbs", "fat")}}


def resolve_items(db: Database, items: list[dict]) -> list[dict]:
    """Lines as sent: {food_key, grams} (values read from the table) or {name, grams, per100}."""
    if not isinstance(items, list) or not items:
        raise NutritionError("ajoute au moins un aliment")
    if len(items) > MAX_ITEMS:
        raise NutritionError(f"{MAX_ITEMS} aliments au plus par repas")
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise NutritionError("aliment invalide")
        key = item.get("food_key")
        if key:
            f = food(db, key)
            if f is None:
                raise NutritionError(f"aliment inconnu : {key}")
            item = {**item, "name": item.get("name") or (f"{f['name']} · {f['brand']}" if f["brand"] else f["name"]),
                    "per100": {n: f["per100"].get(n) or 0 for n in ("kcal", "protein", "carbs", "fat")}}
        out.append(_line(item))
    return out


def _totals(lines: list[dict]) -> dict:
    return {n: round(sum(line[n] for line in lines), 1) for n in ("kcal", "protein", "carbs", "fat")}


def _write_items(db: Database, meal_id: int, lines: list[dict], now: datetime) -> None:
    db.conn.execute("DELETE FROM meal_items WHERE meal_id = ?", (meal_id,))
    for i, line in enumerate(lines):
        db.conn.execute("INSERT INTO meal_items (meal_id, position, food_key, name, grams, kcal, protein, carbs, fat, per100) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (meal_id, i, line["food_key"], line["name"], line["grams"], line["kcal"], line["protein"],
                         line["carbs"], line["fat"], json.dumps(line["per100"])))
        if line["food_key"]:
            db.conn.execute("INSERT INTO food_stats (key, uses, last_at, last_grams) VALUES (?, 1, ?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET uses = uses + 1, last_at = excluded.last_at, "
                            "last_grams = excluded.last_grams", (line["food_key"], now.isoformat(timespec="seconds"),
                                                                 line["grams"]))


def describe(lines: list[dict]) -> str:
    return ", ".join(f"{line['grams']:g} g {line['name'].split(' · ')[0]}" for line in lines)[:500]


def save_meal(db: Database, day: date, slot: str, items: list[dict], now: datetime, source: str = "manual",
              description: str = "", photo: str | None = None, kcal_range: tuple[int, int] | None = None) -> int:
    lines = resolve_items(db, items)
    t = _totals(lines)
    low = high = round(t["kcal"])
    if kcal_range and kcal_range[0] <= t["kcal"] <= kcal_range[1]:
        low, high = int(kcal_range[0]), int(kcal_range[1])   # the scan's honest range, centred on the lines
    with db.conn:
        meal_id = db.log_meal(day.isoformat(), slot, description.strip()[:500] or describe(lines), low, high,
                              t["protein"], source, now, fat_g=t["fat"], carbs_g=t["carbs"])
        if photo:
            db.conn.execute("UPDATE meals SET photo = ? WHERE id = ?", (photo, meal_id))
        _write_items(db, meal_id, lines, now)
    return meal_id


def update_meal(db: Database, meal_id: int, now: datetime, items: list[dict] | None = None, slot: str | None = None,
                day: date | None = None, description: str | None = None) -> None:
    row = db.meal(meal_id)
    if row is None:
        raise NutritionError("repas inconnu")
    fields: dict = {}
    if slot:
        fields["slot"] = slot
    if day:
        fields["date"] = day.isoformat()
    if description is not None and description.strip():
        fields["description"] = description.strip()[:500]
    with db.conn:
        if items is not None:
            lines = resolve_items(db, items)
            t = _totals(lines)
            fields.update(kcal_low=round(t["kcal"]), kcal_high=round(t["kcal"]), protein_g=t["protein"],
                          fat_g=t["fat"], carbs_g=t["carbs"])
            if description is None and row["source"] in ("manual", "barcode"):
                fields["description"] = describe(lines)
            _write_items(db, meal_id, lines, now)
        if fields:
            db.update_meal(meal_id, **fields)


def meal_items(db: Database, meal_id: int) -> list[dict]:
    return [{"id": r["id"], "food_key": r["food_key"], "name": r["name"], "grams": r["grams"], "kcal": r["kcal"],
             "protein": r["protein"], "carbs": r["carbs"], "fat": r["fat"], "per100": json.loads(r["per100"])}
            for r in db.conn.execute("SELECT * FROM meal_items WHERE meal_id = ? ORDER BY position", (meal_id,))]


def meal_view(db: Database, row) -> dict:
    return {"id": row["id"], "date": row["date"], "slot": row["slot"], "description": row["description"],
            "kcal": [row["kcal_low"], row["kcal_high"]], "protein": row["protein_g"], "fat": row["fat_g"],
            "carbs": row["carbs_g"], "source": row["source"], "logged_at": row["logged_at"],
            "photo": bool(row["photo"]) if "photo" in row.keys() else False, "items": meal_items(db, row["id"])}


# ---------------------------------------------------------------------- the AI scan
SCAN_PROMPT = """[Page Nutrition · scan photo] Analyse ce repas pour le compter au plus juste. N'enregistre RIEN
(pas de log_meal) : la page montre ton estimation, il la corrige puis l'enregistre lui-même.

Méthode :
1. Liste chaque aliment visible, y compris ce qui se cache (huile ou beurre de cuisson, sauce, fromage râpé,
   sucre, boisson). Son texte, s'il en a écrit un, prime sur la photo (quantités, ingrédients, marque).
2. Échelle : une assiette plate fait ~26 cm (creuse ~22 cm), une fourchette ~19 cm, une cuillère à soupe
   ~15 ml, un verre ~20–25 cl, un plateau de self ~45 × 32 cm. Sers-toi de ce qui est dans le cadre.
3. Estime le volume de chaque aliment puis son poids TEL QUE SERVI (cuit si cuit) ; repères : poing ≈ 150 g
   de féculents cuits, paume ≈ 100–120 g de viande, pouce ≈ 15 g de beurre ou d'huile.
4. Valeurs pour 100 g de la table Ciqual (search_foods si l'outil existe), sinon d'une table connue ; pour un
   produit de marque lisible, ses valeurs publiées.
5. Restaurant ou plat préparé : ajoute la matière grasse probable. En cas de doute, reste au milieu, pas bas.

Réponds UNIQUEMENT par un bloc ```json``` de cette forme, sans texte autour :
{"title": "nom court du repas", "items": [{"name": "Riz blanc cuit", "grams": 180, "per100": {"kcal": 155,
"protein": 3.2, "carbs": 33.2, "fat": 0.7}, "confidence": 0.8, "x": 0.35, "y": 0.6}], "kcal_range": [620, 760],
"tip": "une phrase utile, ou vide"}
x et y : où se trouve l'aliment sur la photo (0 à 1, depuis le coin haut gauche). confidence : 0 à 1."""


def scan_prompt(slot_label: str, day_is: str, text: str) -> str:
    said = text.strip()
    return (f"{SCAN_PROMPT}\n\nRepas : {slot_label}, {day_is}."
            + (f"\nCe qu'il précise : « {said} »" if said else "\nIl n'a rien précisé : fie-toi à la photo."))


JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def parse_scan(text: str) -> dict:
    """Coach's answer -> {title, items: [{name, grams, per100, kcal…, confidence, x, y}], kcal_range, tip}.
    Raises NutritionError when no usable JSON is found."""
    match = JSON_BLOCK.search(text or "")
    raw = match.group(1) if match else None
    if raw is None:
        start, end = (text or "").find("{"), (text or "").rfind("}")
        raw = text[start:end + 1] if 0 <= start < end else None
    try:
        data = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise NutritionError("Milon n'a pas rendu d'estimation lisible, réessaie ou décris le repas")
    items = []
    for item in data["items"][:MAX_ITEMS]:
        if not isinstance(item, dict):
            continue
        try:
            line = _line({"name": item.get("name"), "grams": item.get("grams"), "per100": item.get("per100")})
        except NutritionError:
            continue
        conf = item.get("confidence")
        line["confidence"] = round(float(conf), 2) if isinstance(conf, (int, float)) and 0 <= conf <= 1 else None
        for axis in ("x", "y"):
            v = item.get(axis)
            line[axis] = round(float(v), 3) if isinstance(v, (int, float)) and 0 <= v <= 1 else None
        items.append(line)
    if not items:
        raise NutritionError("aucun aliment reconnu sur la photo, décris le repas ou ajoute-les à la main")
    total = _totals(items)
    rng = data.get("kcal_range")
    if not (isinstance(rng, list) and len(rng) == 2 and all(isinstance(v, (int, float)) for v in rng)
            and 0 <= rng[0] <= total["kcal"] <= rng[1] <= 6000):
        rng = [round(total["kcal"] * 0.88), round(total["kcal"] * 1.12)]
    return {"title": str(data.get("title") or "Repas").strip()[:80], "items": items, "total": total,
            "kcal_range": [round(rng[0]), round(rng[1])], "tip": str(data.get("tip") or "").strip()[:240]}


# ---------------------------------------------------------------------- follow-up
def day_kcal(db: Database, config: Config, program: Program, day: date, now: datetime) -> float:
    from .review import meals_summary
    low, high = meals_summary(db, config, program, day, now)["kcal_total"]
    return (low + high) / 2


def history(db: Database, config: Config, program: Program, first: date, last: date, now: datetime) -> list[dict]:
    """One entry per day: kcal eaten (fixed meals assumed as on the Life page), share of the target, held or not.
    Held = at least kcal_success_ratio (90 %) of the target. A past day under it is missed, even when lunch or
    dinner was never logged (a day not noted is not a day held). Not judged: today while under the target, and
    the days before the first meal ever logged or before the start of the tracking."""
    from . import tracking
    from .review import current_day, meals_summary
    today = current_day(now)
    first_day = tracking.start(db)
    target = program.raw["daily"]["kcal"][0]
    ratio = program.raw["daily"].get("kcal_success_ratio", 0.9)
    started = db.conn.execute("SELECT MIN(date) FROM meals").fetchone()[0]
    out = []
    d = first
    while d <= last:
        if d > today:
            out.append({"date": d.isoformat(), "kcal": None, "share": None, "held": None, "protein": None})
        else:
            s = meals_summary(db, config, program, d, now)
            kcal = sum(s["kcal_total"]) / 2
            good = bool(target) and kcal >= target * ratio
            judged = good or (d < today and started is not None and d.isoformat() >= started)
            judged = judged and (first_day is None or d >= first_day)
            out.append({"date": d.isoformat(), "kcal": round(kcal), "share": round(kcal / target, 3) if target else None,
                        "held": good if judged else None, "protein": round(s["protein_total_g"]), "good": good})
        d += timedelta(days=1)
    return out


def streaks(days: list[dict]) -> dict:
    """Current and best run of held days (a day not judged never breaks a run, today in progress neither)."""
    from .consistency import _streaks
    values = [d["held"] for d in days if d["kcal"] is not None]
    current, best = _streaks(values)
    recent = [d for d in days[-30:] if d["held"] is not None]
    return {"current": current, "best": best, "held_30": sum(1 for d in recent if d["held"]),
            "judged_30": len(recent),
            "rate_30": round(100 * sum(1 for d in recent if d["held"]) / len(recent)) if recent else None}


def top_foods(db: Database, first: date, last: date, limit: int = 6) -> list[dict]:
    rows = db.conn.execute(
        "SELECT i.name, i.food_key, COUNT(*) AS n, SUM(i.kcal) AS kcal, SUM(i.protein) AS protein "
        "FROM meal_items i JOIN meals m ON m.id = i.meal_id WHERE m.date BETWEEN ? AND ? "
        "GROUP BY lower(i.name) ORDER BY n DESC, kcal DESC LIMIT ?", (first.isoformat(), last.isoformat(), limit)).fetchall()
    return [{"name": r["name"], "food_key": r["food_key"], "count": r["n"], "kcal": round(r["kcal"]),
             "protein": round(r["protein"])} for r in rows]


def weights(db: Database, program: Program, today: date, days: int = 120) -> dict:
    from .consistency import weight_trend
    rows = db.weights_between((today - timedelta(days=days)).isoformat(), today.isoformat())
    points = [{"date": r["date"], "kg": r["kg"]} for r in rows]
    trend = weight_trend(db, program, today)
    return {"points": points, "last": points[-1] if points else None, "trend": trend,
            "start_kg": program.raw.get("start_weight_kg"), "goal_kg": program.raw.get("goal_weight_kg"),
            "avg_7d": trend["avg_7d"],
            "today": next((p["kg"] for p in points if p["date"] == today.isoformat()), None)}


def macro_average(days: list[dict], db: Database, first: date, last: date) -> dict:
    """Average share of energy from protein, carbs and fat over the meals that give them."""
    rows = db.conn.execute("SELECT SUM(protein_g) p, SUM(carbs_g) c, SUM(fat_g) f FROM meals "
                           "WHERE date BETWEEN ? AND ? AND carbs_g IS NOT NULL AND fat_g IS NOT NULL",
                           (first.isoformat(), last.isoformat())).fetchone()
    p, c, f = (rows["p"] or 0) * 4, (rows["c"] or 0) * 4, (rows["f"] or 0) * 9
    total = p + c + f
    eaten = [d["kcal"] for d in days if d["kcal"]]
    return {"protein": round(100 * p / total) if total else None, "carbs": round(100 * c / total) if total else None,
            "fat": round(100 * f / total) if total else None, "kcal_avg": round(mean(eaten)) if eaten else None}

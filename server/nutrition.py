"""Nutrition page API: /api/nutrition/... on top of core.nutrition (same database as the Life page and Coach).

- the day: calories left, macros, meals by slot with their foods and photo;
- the follow-up: days held (90 % of the target), streaks, month of rings, 30-day curve, macros, weight;
- foods: search (Ciqual + his foods + scanned products), barcode (Open Food Facts, cached), his own foods;
- meals: save one made of foods and grams, change it, move it, delete it;
- the AI scan: photo + what he wrote + SCAN_PROMPT sent to Coach (the nutrition mode of the one Coach), the
  answer comes back as an editable list. Nothing is logged before he confirms.
"""
from __future__ import annotations

import base64
import logging
import re
import secrets
from datetime import date, timedelta
from pathlib import Path

import httpx
import yaml
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core import home, life, nutrition, overrides, review
from core.review import FIXED_SLOTS, current_day, relative_day
from server.life import LOCK, PHOTO, MAX_PHOTO_CHARS, LifeService, locked

log = logging.getLogger(__name__)
BARCODE = re.compile(r"^\d{6,14}$")
OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
OFF_SEARCH = "https://world.openfoodfacts.org/cgi/search.pl"
OFF_FIELDS = ("product_name,product_name_fr,generic_name,generic_name_fr,brands,nutriments,serving_quantity,"
              "serving_quantity_unit,product_quantity_unit,image_front_small_url,image_small_url,nutriscore_grade,code")
USER_AGENT = "Eterland/0.7 (self-hosted life dashboard; https://github.com/corentinfaivre/eterland)"


def photos_dir() -> Path:
    return home.data_dir() / "photos" / "meals"


def save_photo(data_url: str) -> str:
    """data: URL (already checked) -> file name in photos_dir()."""
    kind, _, payload = data_url.partition(";base64,")
    ext = {"data:image/jpeg": "jpg", "data:image/png": "png", "data:image/webp": "webp"}[kind]
    name = f"{secrets.token_hex(8)}.{ext}"
    folder = photos_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(base64.b64decode(payload))
    return name


class Item(BaseModel):
    food_key: str | None = Field(default=None, max_length=40)
    name: str | None = Field(default=None, max_length=160)
    grams: float = Field(gt=0, le=nutrition.MAX_GRAMS)
    per100: dict | None = None


class MealBody(BaseModel):
    day: str | None = None
    slot: str = Field(max_length=20)
    items: list[Item] = Field(min_length=1, max_length=nutrition.MAX_ITEMS)
    description: str = Field(default="", max_length=500)
    source: str = Field(default="manual", pattern="^(manual|barcode|scan)$")
    photo: str | None = Field(default=None, max_length=MAX_PHOTO_CHARS)
    kcal_range: list[int] | None = None


class MealEdit(BaseModel):
    items: list[Item] | None = Field(default=None, max_length=nutrition.MAX_ITEMS)
    slot: str | None = Field(default=None, max_length=20)
    day: str | None = None
    description: str | None = Field(default=None, max_length=500)


class FoodBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    brand: str = Field(default="", max_length=80)
    per100: dict
    serving_g: float | None = Field(default=None, gt=0, le=nutrition.MAX_GRAMS)
    unit: str = Field(default="g", pattern="^(g|ml)$")


class FavBody(BaseModel):
    on: bool


class ScanBody(BaseModel):
    day: str | None = None
    slot: str = Field(default="auto", max_length=20)
    text: str = Field(default="", max_length=1000)
    photo: str | None = Field(default=None, max_length=MAX_PHOTO_CHARS)


class CoachBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    day: str | None = None


class TargetsBody(BaseModel):
    kcal: list[int] = Field(min_length=2, max_length=2)
    protein_g: list[int] = Field(min_length=2, max_length=2)
    fat_g: list[int] = Field(min_length=2, max_length=2)
    carbs_g: list[int] | None = Field(default=None, min_length=2, max_length=2)
    kcal_success_ratio: float = Field(default=0.9, ge=0.5, le=1.0)
    goal_weight_kg: float | None = Field(default=None, ge=30, le=200)


def slot_for_now(service: LifeService, day: date) -> str:
    """The meal of the hour (page default): the plan's slot when the time says it, else the next free meal."""
    from core.planner import build_day_plan
    now = service.now()
    if day == current_day(now):
        guess = review.slot_for_time(build_day_plan(service.db, service.config, day), now.time())
        if guess:
            return guess
        hour = now.hour
        return "breakfast" if hour < 10 else "lunch" if hour < 15 else "home_snack" if hour < 18 else "dinner"
    return "lunch"


def day_view(service: LifeService, day: date) -> dict:
    db, config, program, now = service.db, service.config, service.program, service.now()
    totals = life.nutrition(db, config, program, day, now)
    fixed = review.fixed_meals_status(db, config, program, day, now)
    rows = db.meals_for_date(day.isoformat())
    slots = []
    for slot, meal in program.meals.items():
        mine = [nutrition.meal_view(db, r) for r in rows if r["slot"] == slot]
        state = fixed.get(slot)
        slots.append({"slot": slot, "label": meal.label, "target_kcal": meal.kcal, "fixed": slot in FIXED_SLOTS,
                      "standard": meal.content if slot in FIXED_SLOTS else None, "fixed_state": state,
                      "assumed": {"kcal": meal.kcal, "protein": meal.protein_g} if state in ("assumed", "eaten") else None,
                      "meals": mine})
    extra = [nutrition.meal_view(db, r) for r in rows if r["slot"] not in program.meals]
    slots.append({"slot": "extra", "label": "En-cas et en plus", "target_kcal": 0, "fixed": False, "standard": None,
                  "fixed_state": None, "assumed": None, "meals": extra})
    eaten = sum(totals["kcal"]) / 2
    target = totals["kcal_target"]
    return {"date": day.isoformat(), "day_is": relative_day(day, now), "totals": totals,
            "eaten": round(eaten), "left": round(target[0] - eaten), "share": round(eaten / target[0], 3),
            "good_from": round(target[0] * program.raw["daily"].get("kcal_success_ratio", 0.9)),
            "slots": slots, "default_slot": slot_for_now(service, day),
            "photos": [m["id"] for s in slots for m in s["meals"] if m["photo"]]}


def page(service: LifeService, day: date, month: str | None) -> dict:
    db, config, program, now = service.db, service.config, service.program, service.now()
    today = current_day(now)
    since = db.get_state(review.SINCE_KEY)
    oldest = db.conn.execute("SELECT MIN(date) AS d FROM meals").fetchone()["d"]
    starts = [date.fromisoformat(x) for x in (since, oldest) if x]
    first = max(today - timedelta(days=119), min(starts) if starts else today)
    hist = nutrition.history(db, config, program, first, today, now)
    by_date = {h["date"]: h for h in hist}
    monday = day - timedelta(days=day.weekday())
    week = []
    for i in range(7):
        d = monday + timedelta(days=i)
        h = by_date.get(d.isoformat())
        if h is None:
            h = nutrition.history(db, config, program, d, d, now)[0] if d <= today else \
                {"date": d.isoformat(), "kcal": None, "share": None, "held": None}
        week.append(h)
    m = month or day.isoformat()[:7]
    y, mo = map(int, m.split("-"))
    m_first = date(y, mo, 1)
    m_last = (date(y + mo // 12, mo % 12 + 1, 1) - timedelta(days=1))
    month_days = [h for h in hist if h["date"][:7] == m]
    if m_first < first:
        month_days = nutrition.history(db, config, program, m_first, min(m_last, today), now)
    last30 = hist[-30:]
    return {
        "today": today.isoformat(), "day": day_view(service, day), "week": week,
        "targets": {"kcal": program.raw["daily"]["kcal"], "ratio": program.raw["daily"].get("kcal_success_ratio", 0.9),
                    "protein_g": program.raw["daily"]["protein_g"], "fat_g": life.nutrition(db, config, program, day, now)["fat_target"],
                    "carbs_g": life.nutrition(db, config, program, day, now)["carbs_target"],
                    "goal_weight_kg": program.raw.get("goal_weight_kg")},
        "streaks": nutrition.streaks(hist),
        "month": m, "month_days": month_days,
        "history": [{"date": h["date"], "kcal": h["kcal"], "share": h["share"], "held": h["held"],
                     "protein": h.get("protein")} for h in hist],
        "macros_30": nutrition.macro_average(last30, db, today - timedelta(days=29), today),
        "weight": nutrition.weights(db, program, today),
        "top_foods": nutrition.top_foods(db, today - timedelta(days=29), today),
        "since": first.isoformat(),
    }


def nutrition_router(service: LifeService, user, stream_coach) -> APIRouter:
    router = APIRouter(prefix="/api/nutrition", dependencies=[Depends(user)])

    def fail(exc: Exception):
        raise HTTPException(422, str(exc)) from None

    def check_slot(slot: str) -> str:
        if slot not in service.program.meals and slot != "extra":
            raise HTTPException(422, "repas inconnu")
        return slot

    @router.get("")
    @locked
    def get_page(day: str | None = None, month: str | None = None):
        service.reload()
        if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            raise HTTPException(422, "mois invalide")
        return page(service, service.day(day), month)

    @router.get("/day")
    @locked
    def get_day(day: str | None = None):
        service.reload()
        return day_view(service, service.day(day))

    # ---------------------------------------------------------------- foods
    @router.get("/foods")
    @locked
    def foods(q: str = "", scope: str = "all", limit: int = 30):
        if scope not in ("all", "favorites", "recent", "custom", "ciqual"):
            raise HTTPException(422, "filtre inconnu")
        return {"foods": nutrition.search(service.db, q[:80], min(max(limit, 1), 60), scope)}

    @router.get("/foods/off")
    async def off_search(q: str):
        """Products of Open Food Facts matching a text (slow, 10 a minute: only when he asks for it)."""
        if len(q.strip()) < 2:
            return {"foods": []}
        try:
            async with httpx.AsyncClient(timeout=12, headers={"User-Agent": USER_AGENT}) as client:
                r = await client.get(OFF_SEARCH, params={"search_terms": q[:80], "search_simple": 1, "json": 1,
                                                         "page_size": 20, "fields": OFF_FIELDS, "lc": "fr", "cc": "fr"})
                r.raise_for_status()
                products = r.json().get("products") or []
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "Open Food Facts ne répond pas, réessaie plus tard") from None
        out = []
        for p in products:
            parsed = nutrition.from_off(p)
            if parsed and p.get("code"):
                out.append({"key": f"off:{p['code']}", "source": "off", "barcode": p["code"], "group": "Open Food Facts",
                            "favorite": False, "uses": 0, "last_grams": None, **parsed})
        return {"foods": out}

    @router.get("/foods/{key}")
    @locked
    def get_food(key: str):
        f = nutrition.food(service.db, key)
        if f is None:
            raise HTTPException(404, "aliment inconnu")
        return f

    @router.post("/foods")
    @locked
    def add_food(body: FoodBody):
        try:
            return nutrition.add_food(service.db, body.name, body.per100, service.now(), brand=body.brand,
                                      serving_g=body.serving_g, unit=body.unit)
        except nutrition.NutritionError as exc:
            fail(exc)

    @router.put("/foods/{key}")
    @locked
    def edit_food(key: str, body: FoodBody):
        try:
            return nutrition.update_food(service.db, key, body.name, body.per100, body.brand, body.serving_g)
        except nutrition.NutritionError as exc:
            fail(exc)

    @router.delete("/foods/{key}")
    @locked
    def remove_food(key: str):
        try:
            nutrition.delete_food(service.db, key)
        except nutrition.NutritionError as exc:
            fail(exc)
        return {"ok": True}

    @router.put("/foods/{key}/favorite")
    @locked
    def favorite(key: str, body: FavBody):
        try:
            nutrition.set_favorite(service.db, key, body.on)
        except nutrition.NutritionError as exc:
            fail(exc)
        return nutrition.food(service.db, key)

    @router.get("/barcode/{code}")
    async def barcode(code: str):
        """A product by its barcode: from the cache, else from Open Food Facts (then cached)."""
        if not BARCODE.match(code):
            raise HTTPException(422, "code-barres invalide")
        with LOCK:
            known = nutrition.by_barcode(service.db, code)
        if known:
            return known
        try:
            async with httpx.AsyncClient(timeout=10, headers={"User-Agent": USER_AGENT}) as client:
                r = await client.get(OFF_URL.format(code=code), params={"fields": OFF_FIELDS, "lc": "fr"})
                if r.status_code == 404:
                    raise HTTPException(404, "produit inconnu d'Open Food Facts : ajoute-le à la main")
                r.raise_for_status()
                data = r.json()
        except httpx.HTTPError:
            raise HTTPException(502, "Open Food Facts ne répond pas, réessaie ou cherche l'aliment") from None
        product = data.get("product") if data.get("status") in (1, "success_with_warnings", "success") else None
        parsed = nutrition.from_off(product) if product else None
        if parsed is None:
            raise HTTPException(404, "produit sans valeurs nutritionnelles : ajoute-le à la main")
        with LOCK:
            return nutrition.add_food(service.db, parsed["name"], parsed["per100"], service.now(), brand=parsed["brand"],
                                      serving_g=parsed["serving_g"], unit=parsed["unit"], source="off", barcode=code,
                                      image=parsed["image"], nutriscore=parsed["nutriscore"])

    @router.post("/foods/off/{code}")
    async def keep_off(code: str):
        """Keeps a product found by the Open Food Facts text search (same as scanning its barcode)."""
        return await barcode(code)

    # ---------------------------------------------------------------- meals
    @router.post("/meals")
    @locked
    def add_meal(body: MealBody):
        service.reload()
        day = service.day(body.day)
        slot = check_slot(body.slot)
        if body.photo and not PHOTO.match(body.photo):
            raise HTTPException(422, "photo illisible (JPEG, PNG ou WebP)")
        rng = tuple(body.kcal_range) if body.kcal_range and len(body.kcal_range) == 2 else None
        try:
            items = [i.model_dump() for i in body.items]
            nutrition.resolve_items(service.db, items)   # check before writing a photo
            photo = save_photo(body.photo) if body.photo else None
            meal_id = nutrition.save_meal(service.db, day, slot, items, service.now(), source=body.source,
                                          description=body.description, photo=photo, kcal_range=rng)
        except nutrition.NutritionError as exc:
            fail(exc)
        service.db.audit(service.now(), "web", "log_meal", f"{slot} {meal_id}")
        return {"id": meal_id, "day": day_view(service, day)}

    @router.get("/meals/{meal_id}")
    @locked
    def get_meal(meal_id: int):
        row = service.db.meal(meal_id)
        if row is None:
            raise HTTPException(404, "repas inconnu")
        return nutrition.meal_view(service.db, row)

    @router.put("/meals/{meal_id}")
    @locked
    def edit_meal(meal_id: int, body: MealEdit):
        service.reload()
        if body.slot:
            check_slot(body.slot)
        try:
            nutrition.update_meal(service.db, meal_id, service.now(),
                                  items=[i.model_dump() for i in body.items] if body.items is not None else None,
                                  slot=body.slot, day=service.day(body.day) if body.day else None,
                                  description=body.description)
        except nutrition.NutritionError as exc:
            fail(exc)
        row = service.db.meal(meal_id)
        return {"meal": nutrition.meal_view(service.db, row),
                "day": day_view(service, date.fromisoformat(row["date"]))}

    @router.delete("/meals/{meal_id}")
    @locked
    def delete_meal(meal_id: int):
        row = service.db.meal(meal_id)
        if row is None:
            raise HTTPException(404, "repas inconnu")
        service.db.delete_meal(meal_id)
        if row["photo"]:
            (photos_dir() / row["photo"]).unlink(missing_ok=True)
        service.db.audit(service.now(), "web", "delete_meal", str(meal_id))
        return {"day": day_view(service, date.fromisoformat(row["date"]))}

    @router.post("/fixed")
    @locked
    def fixed(body: dict):
        """A fixed meal (breakfast, snack…): eaten as usual (true) or not eaten (false)."""
        service.reload()
        day = service.day(body.get("day"))
        slot = body.get("slot")
        if slot not in FIXED_SLOTS or slot not in service.program.meals:
            raise HTTPException(422, "repas fixe inconnu")
        review.set_fixed_meal(service.db, day, slot, bool(body.get("eaten")))
        return day_view(service, day)

    @router.get("/photos/{meal_id}")
    @locked
    def photo(meal_id: int):
        row = service.db.meal(meal_id)
        if row is None or not row["photo"]:
            raise HTTPException(404)
        path = photos_dir() / row["photo"]
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, headers={"Cache-Control": "private, max-age=604800"})

    # ---------------------------------------------------------------- targets
    @router.put("/targets")
    @locked
    def targets(body: TargetsBody):
        docs = {name: yaml.safe_load((service.config_dir / f"{name}.yaml").read_text(encoding="utf-8"))
                for name in overrides.FILES}
        for pair in (body.kcal, body.protein_g, body.fat_g, *([body.carbs_g] if body.carbs_g else [])):
            if pair[0] > pair[1] or pair[0] < 0:
                raise HTTPException(422, "fourchette invalide (min puis max)")
        ops = [{"file": "program", "path": ["daily", "kcal"], "value": body.kcal},
               {"file": "program", "path": ["daily", "protein_g"], "value": body.protein_g},
               {"file": "program", "path": ["daily", "fat_g"], "value": body.fat_g},
               {"file": "program", "path": ["daily", "kcal_success_ratio"], "value": body.kcal_success_ratio}]
        if body.carbs_g:
            ops.append({"file": "program", "path": ["daily", "carbs_g"], "value": body.carbs_g})
        if body.goal_weight_kg:
            ops.append({"file": "program", "path": ["goal_weight_kg"], "value": body.goal_weight_kg})
        now = service.now()
        proposal = overrides.propose(service.db, docs, "Nutrition : objectifs du jour", ops, now)
        if not proposal.get("ok"):
            raise HTTPException(422, "; ".join(proposal.get("errors") or ["objectifs refusés"]))
        result = overrides.apply(service.db, docs, proposal["change_id"], now)
        if not result.get("ok"):
            raise HTTPException(422, result.get("error") or "; ".join(result.get("errors") or []))
        service.reload()
        return {"ok": True}

    # ---------------------------------------------------------------- Coach
    @router.post("/scan")
    async def scan(body: ScanBody):
        """Photo and/or text -> Coach with the scan prompt; the `done` event carries `result` (the editable
        list) or `result_error`."""
        if not body.text.strip() and not body.photo:
            raise HTTPException(422, "prends une photo ou décris le repas")
        if body.photo and not PHOTO.match(body.photo):
            raise HTTPException(422, "photo illisible (JPEG, PNG ou WebP)")
        with LOCK:
            service.reload()
            day = service.day(body.day)
            slot = body.slot if body.slot in service.program.meals or body.slot == "extra" else slot_for_now(service, day)
            label = service.program.meals[slot].label if slot in service.program.meals else "En plus"
            prompt = nutrition.scan_prompt(label, relative_day(day, service.now()), body.text)
        shown = ("📷 " if body.photo else "") + f"Scan · {label}" + (f" : {body.text.strip()}" if body.text.strip() else "")
        return await stream_coach(prompt, shown, [body.photo] if body.photo else [], finish=nutrition.parse_scan,
                                 temporary=True)

    @router.post("/coach")
    async def coach(body: CoachBody):
        with LOCK:
            service.reload()
            day = service.day(body.day)
            v = day_view(service, day)
        head = (f"[Page Nutrition] {v['day_is']} : {v['eaten']} kcal mangées sur {v['totals']['kcal_target'][0]}"
                f"–{v['totals']['kcal_target'][1]}, protéines {v['totals']['protein_g']} g.")
        return await stream_coach(f"{head}\n{body.text.strip()}", body.text, [])

    return router

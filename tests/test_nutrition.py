"""Nutrition page: the food table, meals made of foods, the AI scan, barcodes, the follow-up and the API."""
import json
from datetime import date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from core import nutrition, review
from core.config import load_config
from core.db import Database
from core.home import EXAMPLE_HOME
from core.program import load_program
from server.app import create_app
from server.auth import PasswordFile
from server.coach import PARIS, CoachClient
from server.life import LifeService
from server.store import WebStore

CONFIG_DIR = EXAMPLE_HOME / "config"
NOON = datetime(2026, 12, 12, 12, 0, tzinfo=PARIS)
PASSWORD = "correct horse battery"
SCAN_ANSWER = """Voilà :
```json
{"title": "Poulet riz", "items": [
  {"name": "Riz blanc cuit", "grams": 200, "per100": {"kcal": 155, "protein": 3.2, "carbs": 33, "fat": 0.7}, "confidence": 0.8, "x": 0.4, "y": 0.6},
  {"name": "Filet de poulet poêlé", "grams": 150, "per100": {"kcal": 141, "protein": 30, "carbs": 0, "fat": 2}, "confidence": 0.9, "x": 0.7, "y": 0.4},
  {"name": "Huile", "grams": 10, "per100": {"kcal": 900, "protein": 0, "carbs": 0, "fat": 100}, "confidence": 2}
], "kcal_range": [600, 760], "tip": "Pèse le riz une fois pour caler l'œil."}
```"""


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "db.sqlite")
    review.start_review_mode(db, date(2026, 12, 1))
    return db, load_config(CONFIG_DIR, db=db), load_program(CONFIG_DIR, db=db)


def test_search_finds_the_plain_food_first(setup):
    db, _, _ = setup
    assert nutrition.search(db, "banane")[0]["name"].startswith("Banane, chair")
    assert nutrition.search(db, "pomme")[0]["name"].startswith("Pomme,")
    rice = nutrition.search(db, "riz cuit")
    assert all("cuit" in f["name"] for f in rice[:4])
    assert nutrition.search(db, "Œuf")[0]["name"].lower().startswith("oeuf")
    assert nutrition.search(db, "") == []          # nothing used yet


def test_meal_from_foods_sums_lines_and_learns_recents(setup):
    db, config, program = setup
    rice = nutrition.search(db, "riz blanc cuit")[0]
    meal_id = nutrition.save_meal(db, date(2026, 12, 12), "lunch",
                                  [{"food_key": rice["key"], "grams": 200},
                                   {"name": "Sauce maison", "grams": 50, "per100": {"kcal": 120, "protein": 1, "carbs": 5, "fat": 10}}],
                                  NOON)
    row = db.meal(meal_id)
    expected = round(rice["per100"]["kcal"] * 2 + 60)
    assert row["kcal_low"] == row["kcal_high"] == expected
    assert row["fat_g"] == pytest.approx(rice["per100"]["fat"] * 2 + 5, abs=0.2)
    assert "200 g Riz blanc" in row["description"]
    recent = nutrition.search(db, "")
    assert recent[0]["key"] == rice["key"] and recent[0]["last_grams"] == 200
    # changing a weight keeps the meal in step
    nutrition.update_meal(db, meal_id, NOON, items=[{"food_key": rice["key"], "grams": 100}])
    assert db.meal(meal_id)["kcal_low"] == round(rice["per100"]["kcal"])
    assert len(nutrition.meal_items(db, meal_id)) == 1
    with pytest.raises(nutrition.NutritionError):
        nutrition.save_meal(db, date(2026, 12, 12), "lunch", [{"name": "x", "grams": 0}], NOON)
    with pytest.raises(nutrition.NutritionError):
        nutrition.save_meal(db, date(2026, 12, 12), "lunch", [{"food_key": "ciqual:1", "grams": 10}], NOON)


def test_scan_answer_is_parsed_and_checked():
    result = nutrition.parse_scan(SCAN_ANSWER)
    assert [i["name"] for i in result["items"]] == ["Riz blanc cuit", "Filet de poulet poêlé", "Huile"]
    assert result["items"][0]["kcal"] == 310
    assert result["items"][2]["confidence"] is None and result["items"][2]["x"] is None
    assert result["kcal_range"] == [600, 760] and result["total"]["kcal"] == pytest.approx(611.5)
    assert "Pèse" in result["tip"]
    with pytest.raises(nutrition.NutritionError):
        nutrition.parse_scan("Je ne vois pas bien la photo.")
    bare = nutrition.parse_scan('{"items": [{"name": "Pomme", "grams": 150, "per100": {"kcal": 54}}], "kcal_range": [1, 2]}')
    assert bare["kcal_range"] == [71, 91]          # a range that does not hold the total is replaced


def test_open_food_facts_product_and_cache(setup):
    db, _, _ = setup
    parsed = nutrition.from_off({"product_name_fr": "Skyr nature", "brands": "Siggi's, Arla",
                                 "nutriments": {"energy-kcal_100g": 63, "proteins_100g": "11", "carbohydrates_100g": 4,
                                                "fat_100g": 0.2}, "serving_quantity": "150", "nutriscore_grade": "a"})
    assert parsed["brand"] == "Siggi's" and parsed["per100"]["protein"] == 11 and parsed["serving_g"] == 150
    assert nutrition.from_off({"nutriments": {"energy_100g": 418.4}})["per100"]["kcal"] == 100
    assert nutrition.from_off({"nutriments": {}}) is None
    f = nutrition.add_food(db, parsed["name"], parsed["per100"], NOON, brand=parsed["brand"], source="off",
                           barcode="3760000000001", serving_g=150)
    assert nutrition.by_barcode(db, "3760000000001")["key"] == f["key"]
    assert nutrition.search(db, "skyr")[0]["key"] == f["key"]


def test_history_streaks_and_weight(setup):
    db, config, program = setup
    now = datetime(2026, 12, 12, 22, 0, tzinfo=PARIS)
    for back in range(1, 6):
        d = date(2026, 12, 12) - timedelta(days=back)
        kcal = 3000 if back != 3 else 1500
        db.log_meal(d.isoformat(), "lunch", "x", kcal // 2, kcal // 2, 40, "text", now)
        db.log_meal(d.isoformat(), "dinner", "y", kcal // 2 - 1000, kcal // 2 - 1000, 40, "text", now)
        db.log_weight(d.isoformat(), 70 + back / 10, now)
    days = nutrition.history(db, config, program, date(2026, 12, 7), date(2026, 12, 12), now)
    assert [d["date"] for d in days][0] == "2026-12-07" and len(days) == 6
    held = {d["date"]: d["held"] for d in days}
    assert held["2026-12-09"] is False
    s = nutrition.streaks(days)
    assert s["best"] >= 2
    # a day with nothing noted after the first meal is missed (it breaks the run); before it, not judged
    db.conn.execute("DELETE FROM meals WHERE date = '2026-12-10'")
    days = nutrition.history(db, config, program, date(2026, 12, 5), date(2026, 12, 12), now)
    held = {d["date"]: d["held"] for d in days}
    assert held["2026-12-10"] is False and held["2026-12-06"] is None and held["2026-12-12"] is None
    s = nutrition.streaks(days)
    assert s["current"] == 1 and s["judged_30"] == 5 and s["held_30"] == 3
    w = nutrition.weights(db, program, date(2026, 12, 12))
    assert w["last"]["date"] == "2026-12-11" and w["goal_kg"] == program.raw["goal_weight_kg"]


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DATA", str(tmp_path / "data"))
    store = WebStore(tmp_path / "db.sqlite")
    passwords = PasswordFile(tmp_path / "web_auth.json")
    passwords.set(PASSWORD)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({**json.loads(request.content), "session": request.headers.get("x-hermes-session-id")})
        chunk = json.dumps({"choices": [{"delta": {"content": SCAN_ANSWER}}]})
        return httpx.Response(200, content=f"data: {chunk}\n\ndata: [DONE]\n\n".encode(),
                              headers={"content-type": "text/event-stream"})

    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(handler))
    service = LifeService(Database(tmp_path / "db.sqlite"), CONFIG_DIR, clock=lambda: NOON)
    client = TestClient(create_app(store, passwords, coach, dist=dist, life=service), base_url="https://testserver")
    client.post("/api/login", json={"password": PASSWORD})
    return client, seen


def events(response):
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


def test_api_page_and_meals(api, tmp_path):
    client, _ = api
    page = client.get("/api/nutrition").json()
    assert page["day"]["date"] == "2026-12-12" and len(page["week"]) == 7
    assert page["day"]["default_slot"] in ("lunch", "snack", "breakfast")
    found = client.get("/api/nutrition/foods", params={"q": "riz blanc cuit"}).json()["foods"]
    photo = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    r = client.post("/api/nutrition/meals", json={"slot": "lunch", "source": "scan", "photo": photo,
                                                  "items": [{"food_key": found[0]["key"], "grams": 180}]})
    assert r.status_code == 200, r.text
    meal_id = r.json()["id"]
    lunch = next(s for s in r.json()["day"]["slots"] if s["slot"] == "lunch")
    assert lunch["meals"][0]["photo"] and lunch["meals"][0]["items"][0]["grams"] == 180
    assert client.get(f"/api/nutrition/photos/{meal_id}").content.startswith(b"\xff\xd8")
    r = client.put(f"/api/nutrition/meals/{meal_id}", json={"slot": "dinner", "items": [{"food_key": found[0]["key"], "grams": 90}]})
    assert r.json()["meal"]["slot"] == "dinner" and r.json()["meal"]["items"][0]["grams"] == 90
    assert client.put("/api/nutrition/foods/" + found[0]["key"] + "/favorite", json={"on": True}).json()["favorite"]
    assert client.get("/api/nutrition/foods", params={"scope": "favorites"}).json()["foods"][0]["key"] == found[0]["key"]
    custom = client.post("/api/nutrition/foods", json={"name": "Plat CROUS", "per100": {"kcal": 140, "protein": 8}}).json()
    assert custom["key"].startswith("food:") and custom["group"] == "Mes aliments"
    assert client.post("/api/nutrition/foods", json={"name": "x", "per100": {"kcal": 2000}}).status_code == 422
    assert client.delete(f"/api/nutrition/meals/{meal_id}").status_code == 200
    assert not list((tmp_path / "data" / "photos" / "meals").iterdir())
    assert client.post("/api/nutrition/meals", json={"slot": "brunch", "items": [{"name": "x", "grams": 1, "per100": {"kcal": 1}}]}).status_code == 422
    assert client.post("/api/nutrition/fixed", json={"slot": "breakfast", "eaten": False}).status_code == 200


def test_api_scan_returns_the_editable_list(api):
    client, seen = api
    r = client.post("/api/nutrition/scan", json={"slot": "lunch", "text": "riz et poulet",
                                                 "photo": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="})
    done = events(r)[-1]
    assert done["type"] == "done" and done["result"]["items"][1]["name"] == "Filet de poulet poêlé"
    prompt = seen[0]["messages"][0]["content"][0]["text"]
    assert prompt.startswith("[Page Nutrition · scan photo]") and "« riz et poulet »" in prompt and "assiette" in prompt
    # a temporary exchange: its own Hermes session, nothing in the chat or the day's conversation
    assert seen[0]["session"].startswith("scan-")
    assert client.get("/api/chat/coach").json()["messages"] == []
    assert client.post("/api/nutrition/scan", json={"slot": "lunch"}).status_code == 422


def test_api_barcode_uses_open_food_facts_once(api, monkeypatch):
    client, _ = api
    calls = []

    def off(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        assert request.headers["user-agent"].startswith("Eterland/")
        return httpx.Response(200, json={"status": 1, "product": {"product_name": "Granola chocolat", "brands": "Bjorg",
                                                                  "nutriments": {"energy-kcal_100g": 460, "proteins_100g": 9}}})

    real = httpx.AsyncClient
    monkeypatch.setattr("server.nutrition.httpx.AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(off), **kw))
    first = client.get("/api/nutrition/barcode/3229820794624").json()
    again = client.get("/api/nutrition/barcode/3229820794624").json()
    assert first["name"] == "Granola chocolat" and again["key"] == first["key"] and len(calls) == 1
    assert client.get("/api/nutrition/barcode/abc").status_code == 422


def test_api_targets_go_through_the_settings(api):
    client, _ = api
    r = client.put("/api/nutrition/targets", json={"kcal": [2800, 3100], "protein_g": [130, 150], "fat_g": [70, 90],
                                                   "kcal_success_ratio": 0.9, "goal_weight_kg": 66})
    assert r.status_code == 200, r.text
    page = client.get("/api/nutrition").json()
    assert page["targets"]["kcal"] == [2800, 3100] and page["targets"]["goal_weight_kg"] == 66
    assert client.put("/api/nutrition/targets", json={"kcal": [3100, 2800], "protein_g": [1, 2], "fat_g": [1, 2]}).status_code == 422

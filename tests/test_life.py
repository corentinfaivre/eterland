"""Life page: schedule states (pre-ticked, said, logged), trackers, the API, and what the 21:30 review reads."""
import json
from datetime import date, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from core import life, review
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
SATURDAY = date(2026, 12, 12)          # template day: wake 06:40, gym 10:00–11:15, lunch 14:00…
NOON = datetime(2026, 12, 12, 12, 0, tzinfo=PARIS)
NIGHT = datetime(2026, 12, 12, 22, 0, tzinfo=PARIS)
PASSWORD = "correct horse battery"


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "db.sqlite")
    review.start_review_mode(db, date(2026, 12, 1))
    return db, load_config(CONFIG_DIR, db=db), load_program(CONFIG_DIR, db=db)


def by_id(entries):
    return {e["id"]: e for e in entries}


def test_schedule_prechecks_routine_but_not_what_needs_an_answer(setup):
    db, config, program = setup
    entries = by_id(life.schedule(db, config, program, SATURDAY, NOON))
    assert entries["wake"]["state"] == "assumed"            # past routine line: ticked by default
    assert entries["bedtime"]["state"] == "later"
    assert entries["meal:breakfast"]["state"] == "assumed"  # fixed meal counted as eaten (review mode)
    assert entries["meal:lunch"]["state"] == "later"
    assert entries["weigh_in"]["state"] == "open"           # never assumed: needs the weight
    assert entries["gym"]["state"] == "open"                # never assumed: needs a yes or a log
    times = [e["time"] for e in life.schedule(db, config, program, SATURDAY, NOON)]
    assert times == sorted(times)


def test_precheck_can_be_turned_off(setup):
    db, config, program = setup
    life.set_precheck(db, False)
    entries = by_id(life.schedule(db, config, program, SATURDAY, NOON))
    assert entries["wake"]["state"] == "open"
    assert entries["meal:breakfast"]["state"] == "assumed"  # fixed meals follow the review rules


def test_ticks_write_where_the_rest_of_eterland_reads(setup):
    db, config, program = setup
    life.set_check(db, config, program, SATURDAY, "wake", False, NOON)
    life.set_check(db, config, program, SATURDAY, "meal:breakfast", False, NOON)
    life.set_check(db, config, program, SATURDAY, "habit:posture", True, NIGHT)
    life.set_check(db, config, program, SATURDAY, "gym", True, NOON)
    entries = by_id(life.schedule(db, config, program, SATURDAY, NIGHT))
    assert entries["wake"]["state"] == "off"
    assert entries["meal:breakfast"]["state"] == "off"
    assert review.fixed_meals_status(db, config, program, SATURDAY, NIGHT)["breakfast"] == "skipped"
    assert review.habits_for_day(db, program, SATURDAY)[0]["done"] is True
    assert entries["gym"]["state"] == "done"
    life.clear_check(db, SATURDAY, "wake", NIGHT)
    assert by_id(life.schedule(db, config, program, SATURDAY, NIGHT))["wake"]["state"] == "assumed"
    with pytest.raises(life.LifeError):
        life.set_check(db, config, program, SATURDAY, "meal:lunch", True, NOON)
    with pytest.raises(life.LifeError):
        life.set_check(db, config, program, SATURDAY, "nope", True, NOON)


def test_logged_meal_and_weight_tick_their_lines(setup):
    db, config, program = setup
    db.log_meal(SATURDAY.isoformat(), "lunch", "pâtes poulet", 800, 950, 45, "text", NOON, fat_g=25, carbs_g=110)
    life.log_weight(db, SATURDAY, 70.4, NOON)
    entries = by_id(life.schedule(db, config, program, SATURDAY, NIGHT))
    assert entries["meal:lunch"]["state"] == "done" and entries["meal:lunch"]["sub"] == "pâtes poulet"
    assert entries["weigh_in"]["state"] == "done" and entries["weigh_in"]["sub"] == "70,4 kg"
    food = life.nutrition(db, config, program, SATURDAY, NIGHT)
    assert food["fat_g"] >= 25 and food["carbs_g"] >= 110
    assert food["macros_partial"]          # the fixed meals of the example have no fat/carbs


def test_week_rings_and_page(setup):
    db, config, program = setup
    page = life.day_page(db, config, program, SATURDAY, NOON)
    assert [d["weekday"] for d in page["week"]] == ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
    assert page["week"][5]["today"] and page["week"][5]["progress"]["total"] > 0
    assert page["week"][6]["progress"] is None        # Sunday is still ahead
    assert page["water"]["glasses"] == 10             # 2.5 L in 250 ml glasses
    assert {m["slot"] for m in page["meals"]} >= {"breakfast", "lunch", "dinner"}
    assert page["mood"]["labels"][2] == "Correct"


def test_water_mood_energy_reminders_reach_the_review(setup):
    db, config, program = setup
    life.set_water(db, program, SATURDAY, 6, NIGHT)
    life.set_level(db, SATURDAY, "mood", 4, NIGHT)
    life.set_level(db, SATURDAY, "energy", 2, NIGHT)
    with pytest.raises(life.LifeError):
        life.set_level(db, SATURDAY, "energy", 9, NIGHT)
    rid = db.add_life_reminder("Rappeler le dentiste", NIGHT)
    life.set_check(db, config, program, SATURDAY, "gym", False, NIGHT)
    data = review.day_review(db, config, program, None, SATURDAY, NIGHT)["life"]
    assert data["water"] == {"glasses": 6, "target": 10, "glass_ml": 250}
    assert data["mood"] == "Bien" and data["energy"] == "2/5"
    assert "Salle" in data["not_done"]
    assert "Réveil" in data["assumed_done"]
    assert data["reminders_open"] == ["Rappeler le dentiste"]
    db.set_life_reminder_done(rid, True, NIGHT)
    assert life.reminders(db, NIGHT) == [{"id": rid, "text": "Rappeler le dentiste", "since": "2026-12-12",
                                          "done": True}]


def test_meal_columns_are_added_to_an_old_database(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE meals (id INTEGER PRIMARY KEY, date TEXT NOT NULL, slot TEXT NOT NULL, "
                 "description TEXT NOT NULL, kcal_low INTEGER NOT NULL, kcal_high INTEGER NOT NULL, "
                 "protein_g REAL NOT NULL, topup TEXT, source TEXT NOT NULL, logged_at TEXT NOT NULL)")
    conn.close()
    db = Database(path)
    db.log_meal("2026-12-12", "lunch", "x", 1, 2, 3, "text", NOON, fat_g=4, carbs_g=5)
    assert db.meals_for_date("2026-12-12")[0]["carbs_g"] == 5


# ---------------------------------------------------------------------- API
@pytest.fixture
def api(tmp_path):
    store = WebStore(tmp_path / "db.sqlite")
    passwords = PasswordFile(tmp_path / "web_auth.json")
    passwords.set(PASSWORD)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        body = 'data: {"choices": [{"delta": {"content": "≈ 850 kcal"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})

    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(handler))
    service = LifeService(Database(tmp_path / "db.sqlite"), CONFIG_DIR, clock=lambda: NOON)
    client = TestClient(create_app(store, passwords, coach, dist=dist, life=service), base_url="https://testserver")
    return client, seen


def test_api_needs_login(api):
    client, _ = api
    assert client.get("/api/life").status_code == 401


def test_api_day_and_changes(api):
    client, _ = api
    client.post("/api/login", json={"password": PASSWORD})
    page = client.get("/api/life").json()
    assert page["date"] == "2026-12-12"
    page = client.post("/api/life/check", json={"id": "wake", "checked": False}).json()
    assert by_id(page["schedule"])["wake"]["state"] == "off"
    assert client.post("/api/life/check", json={"id": "meal:lunch", "checked": True}).status_code == 422
    assert client.post("/api/life/water", json={"count": 3}).json()["water"]["count"] == 3
    assert client.post("/api/life/mood", json={"value": 5}).json()["mood"]["value"] == 5
    assert client.post("/api/life/energy", json={"value": 6}).status_code == 422
    assert by_id(client.post("/api/life/weight", json={"kg": 70.2}).json()["schedule"])["weigh_in"]["state"] == "done"
    page = client.post("/api/life/reminders", json={"text": "Acheter des œufs"}).json()
    rid = page["reminders"][0]["id"]
    assert client.patch(f"/api/life/reminders/{rid}", json={"done": True}).json()["reminders"][0]["done"]
    assert client.delete(f"/api/life/reminders/{rid}").json()["reminders"] == []
    assert client.post("/api/life/precheck", json={"on": False}).json()["precheck"] is False
    assert client.get("/api/life?day=nope").status_code == 422


def test_api_meal_goes_to_coach_with_the_photo(api):
    client, seen = api
    client.post("/api/login", json={"password": PASSWORD})
    photo = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    response = client.post("/api/life/meal", json={"slot": "lunch", "text": "pâtes", "photo": photo})
    events = [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]
    assert events[-1]["type"] == "done" and "850" in events[-1]["text"]
    content = seen[0]["messages"][0]["content"]
    assert content[0]["text"].startswith("[Page Life] Repas : Déjeuner (slot lunch), aujourd'hui.")
    assert content[1]["image_url"]["url"] == photo
    history = client.get("/api/chat/coach").json()["messages"]
    assert history[0]["content"].startswith("📷 [Page Life]")
    assert client.post("/api/life/meal", json={"slot": "lunch"}).status_code == 422
    assert client.post("/api/life/meal", json={"slot": "lunch", "photo": "data:text/html;base64,AA"}).status_code == 422
    assert client.post("/api/life/meal", json={"slot": "brunch", "text": "x"}).status_code == 422


def test_api_dashboard_settings(api):
    client, _ = api
    client.post("/api/login", json={"password": PASSWORD})
    page = client.put("/api/life/water/target", json={"glasses": 8, "glass_ml": 300}).json()
    assert page["water"]["glasses"] == 8 and page["water"]["custom"]
    assert client.put("/api/life/water/target", json={}).json()["water"]["glasses"] == 10
    assert client.post("/api/life/note", json={"text": "Journée calme"}).json() == {"ok": True}
    assert client.get("/api/life").json()["note"] == "Journée calme"
    assert client.put("/api/life/layout/life", json={"modules": [{"id": "eau", "hidden": True}]}).json()["modules"] == [
        {"id": "eau", "hidden": True}]
    assert client.get("/api/life/layout/life").json()["modules"][0]["id"] == "eau"
    assert client.put("/api/life/layout/other", json={"modules": []}).status_code == 422
    assert client.get("/api/gym/plans").json()["this_week"]["days"][5]["planned"]["source"] == "fixed"

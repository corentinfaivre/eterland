"""Dec 2026 (9/12): /courses (shopping list from the fixed meals of the coming days), the fuller
"Demain" block of the 21:30 card, and the meal slot deduced from the time when the message says nothing."""
import importlib
import json
from datetime import date, timedelta

import pytest

from core import review
from core.db import Database
from core.shopping import quantity_text, shopping_list, to_buy_text
from core.views import review_view, shopping_view
from tests.test_phase32 import check
from tests.test_phase5 import CONFIG, MONDAY, PROGRAM, TRAINING
from tests.test_week_simulation import DAYS, at, ev, timetable

TUESDAY, WEDNESDAY = DAYS[1], DAYS[2]


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    database.set_state("gym_rotation", json.dumps(TRAINING.rotation))
    review.start_review_mode(database, MONDAY)
    database.replace_events(MONDAY, MONDAY + timedelta(days=8), timetable())
    database.set_state("calendar_synced_through", (MONDAY + timedelta(days=8)).isoformat())
    return database


def by_id(data):
    return {line["id"]: line for line in data["items"]}


# ---------------------------------------------------------------------- /courses
def test_shopping_list_follows_the_meals_of_the_week(db):
    data = shopping_list(db, CONFIG, PROGRAM, MONDAY)
    meals = data["meals"]
    assert meals["breakfast"] == 7
    items = by_id(data)
    assert set(items) == {"eggs", "banana", "skyr", "milk", "granola", "cashews"}   # no compote, no cheese
    assert items["eggs"]["quantity"] == 3 * 7
    assert items["skyr"]["quantity"] == 200 * 7 and items["skyr"]["packs"] == 2      # 1,4 kg → 2 × 850 g
    assert items["cashews"]["quantity"] == 30 * meals.get("snack", 0)
    assert items["milk"]["quantity"] == 300 * meals.get("home_snack", 0)
    assert items["granola"]["quantity"] == 50 * 7 + 30 * meals.get("home_snack", 0)
    # One banana per breakfast; Saturday's 10:00 session adds the pre-session one
    assert items["banana"]["quantity"] == 7 + 1
    assert data["default_days"] == 0


def test_each_day_counts_its_own_meals(db, monkeypatch):
    """Monday ends 17:30: snack in the bag. Wednesday ends at 12:00: snack at home at 16:00, still
    cashews. A day without that snack (plan without the anchor) needs no cashews."""
    monday = shopping_list(db, CONFIG, PROGRAM, MONDAY, days=1)
    assert monday["meals"] == {"breakfast": 1, "snack": 1, "home_snack": 1}
    assert by_id(monday)["cashews"]["quantity"] == 30 and by_id(monday)["milk"]["quantity"] == 300
    from core import shopping
    from core.planner import build_day_plan

    def no_snack(database, config, day):
        plan = build_day_plan(database, config, day)
        plan.anchors.pop("snack", None)
        return plan
    monkeypatch.setattr(shopping, "build_day_plan", no_snack)
    assert "cashews" not in by_id(shopping_list(db, CONFIG, PROGRAM, WEDNESDAY, days=1))


def test_unknown_calendar_falls_back_to_the_template(tmp_path):
    database = Database(tmp_path / "empty.db")
    data = shopping_list(database, CONFIG, PROGRAM, MONDAY, days=14)
    assert data["default_days"] == 14 and by_id(data)["eggs"]["quantity"] == 42
    assert "semaine type" in shopping_view(data).text


def test_shopping_view_and_texts(db):
    view = shopping_view(shopping_list(db, CONFIG, PROGRAM, MONDAY))
    check(view)
    assert "🛒 Courses · du lundi 7/12 au dimanche 13/12" in view.text
    assert "Skyr : 2 pots de 850 g (1,4 kg)" in view.text
    assert "Œufs : 21" in view.text
    assert to_buy_text({"quantity": 600, "unit": "ml", "packs": 1, "pack_label": "bouteille de 1 L"}) == "1 bouteille de 1 L"
    assert to_buy_text({"quantity": 1500, "unit": "ml", "packs": 2, "pack_label": "bouteille de 1 L"}) == "2 bouteilles de 1 L"
    assert quantity_text({"quantity": 1500, "unit": "ml"}) == "1,5 L"
    assert quantity_text({"quantity": 2000, "unit": "ml"}) == "2 L"
    assert quantity_text({"quantity": 90, "unit": "g"}) == "90 g"


# ---------------------------------------------------------------------- 21:30 "Demain"
def test_tomorrow_block_has_everything_for_the_next_day(db):
    """Monday 21:30 → Tuesday: classes 10:00–17:30 (bus), 18:30 Upper A, neck planned on Tuesdays."""
    data = review.day_review(db, CONFIG, PROGRAM, TRAINING, MONDAY, at(MONDAY, "21:30"))
    t = data["tomorrow"]
    assert t["classes"] == "10:00–17:30" and t["wake"] and t["weigh_in"]
    assert t["habits"] == ["Cou"]                       # posture is every day: not repeated
    assert "bag_snack" in t and "cajou" in t["bag_snack"]
    assert "Upper A" in t["gym"] and [g["name"] for g in t["gym_targets"]] == [
        "Développé couché haltères", "Tractions lestées"]
    assert all(g["target"] == "trouve ta charge" for g in t["gym_targets"])   # no history yet
    assert "sac de salle" in t["prep"]
    view = review_view(data, at(MONDAY, "21:30"))
    check(view)
    assert "📅 Demain" in view.html and "🧘 le soir : Cou" in view.html
    assert "🏋️ <b>Upper A 18:30</b>" in view.html and "📦 à préparer ce soir" in view.html
    assert "- 🏫 Cours 10:00–17:30" in view.text
    assert "partir vers" in view.text and "min porte-à-porte" in view.text   # a duration, never a bus time


def test_tomorrow_targets_come_from_the_last_session(db):
    db.upsert_workout({"id": "csv:w1", "title": "Upper A", "session": "Upper A", "source": "csv",
                       "start": at(DAYS[0] - timedelta(days=3), "10:00"), "end": at(DAYS[0] - timedelta(days=3), "11:15"),
                       "exercises": [{"title": "Bench Press (Dumbbell)", "key": "db_bench",
                                      "sets": [{"weight_kg": 24, "reps": r} for r in (10, 9, 8)]}]},
                      at(MONDAY, "09:00"))
    t = review.day_review(db, CONFIG, PROGRAM, TRAINING, MONDAY, at(MONDAY, "21:30"))["tomorrow"]
    bench = next(g for g in t["gym_targets"] if g["name"] == "Développé couché haltères")
    assert bench["target"].startswith("24 × 10·10·")


def test_free_day_tomorrow(db):
    """Saturday → Sunday: no classes, no gym, nothing to prepare."""
    t = review.day_review(db, CONFIG, PROGRAM, TRAINING, DAYS[5], at(DAYS[5], "21:30"))["tomorrow"]
    assert "classes" not in t and "gym" not in t and "bag_snack" not in t and t["habits"] == []
    check(review_view(review.day_review(db, CONFIG, PROGRAM, TRAINING, DAYS[5], at(DAYS[5], "21:30")),
                      at(DAYS[5], "21:30")))


# ---------------------------------------------------------------------- slot from the time
@pytest.mark.parametrize("hhmm,slot", [("07:10", "breakfast"), ("12:05", "lunch"), ("13:40", "lunch"),
                                       ("16:00", None), ("19:00", "dinner"), ("21:15", "dinner"), ("01:00", None)])
def test_slot_for_time(db, hhmm, slot):
    from core.planner import build_day_plan
    assert review.slot_for_time(build_day_plan(db, CONFIG, MONDAY), at(MONDAY, hhmm).time()) == slot


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    monkeypatch.delenv("COACH_BOT_TOKEN", raising=False)
    import mcp_server.server as server
    server = importlib.reload(server)
    clock = {"now": at(MONDAY, "12:10")}
    monkeypatch.setattr(server, "now", lambda: clock["now"])
    review.start_review_mode(server.DB, MONDAY)
    server.clock = clock
    return server


def test_photo_at_noon_is_lunch_without_asking(mcp):
    logged = mcp.log_meal("auto", "Riz, poulet", 700, 850, 40)
    assert logged["slot"] == "lunch" and logged["slot_inferred"].startswith("lunch")
    mcp.clock["now"] = at(MONDAY, "20:05")
    assert mcp.log_meal("auto", "Pâtes", 800, 950, 35)["slot"] == "dinner"
    mcp.clock["now"] = at(MONDAY, "16:00")
    assert "ask" in mcp.log_meal("auto", "Barre", 200, 250, 10)
    assert "error" in mcp.log_meal("auto", "Pâtes", 800, 950, 35, day=MONDAY.isoformat())


def test_coach_gets_the_same_shopping_list(mcp):
    data = mcp.get_shopping_list()
    assert data["days"] == 7 and {i["id"] for i in data["items"]} >= {"eggs", "skyr"}

from core.home import EXAMPLE_HOME
import asyncio
import importlib
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from core.config import load_config
from core.db import Database
from core.dispatcher import Dispatcher
from core.planner import plan_day
from core.program import load_program, topup

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config", enable_all=True)
PROGRAM = load_program(EXAMPLE_HOME / "config")
TZ = CONFIG.settings.timezone
MONDAY = date(2026, 12, 7)


def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m), tzinfo=TZ)


class FakeTelegram:
    def __init__(self):
        self.sent = []

    async def send_items(self, items, retry, silent):
        self.sent.append([i["reminder_id"] for i in items])
        return len(self.sent)

    async def clear_keyboard(self, message_id):
        pass


class FakeCoach:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(text)
        return 900 + len(self.sent)


def test_topup_rounds_and_caps():
    cashew = PROGRAM.find_food("Noix de cajou")
    assert topup(cashew, 150)["grams"] == 30
    assert topup(cashew, 2000)["grams"] == cashew.max_portion_g and topup(cashew, 2000)["capped"]
    assert PROGRAM.find_food("fromage").name == "comté"


def test_meal_prompt_goes_through_coach_and_retries(tmp_path):
    db = Database(tmp_path / "t.db")
    tg, coach = FakeTelegram(), FakeCoach()
    disp = Dispatcher(db, CONFIG, tg, None, coach)
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    asyncio.run(disp.tick(at(MONDAY, "12:15")))
    assert coach.sent and "📸" in coach.sent[0]
    assert all("meal_lunch" not in ids for ids in tg.sent)
    asyncio.run(disp.tick(at(MONDAY, "12:30")))
    assert coach.sent[-1].startswith("🔁 Rappel")


def test_mark_done_logs_standard_meal_and_rotation(tmp_path):
    from telegram.ext import Application
    from core.reminders_bot import RemindersBot
    db = Database(tmp_path / "t.db")
    bot = RemindersBot(Application.builder().token("1:T").build(), db, CONFIG, 1, PROGRAM)
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    item = next(i for i in db.items_for_date(MONDAY.isoformat()) if i["reminder_id"] == "breakfast_standard")
    bot.mark_done(item, at(MONDAY, "07:00"))
    meals = db.meals_for_date(MONDAY.isoformat())
    assert len(meals) == 1 and meals[0]["kcal_low"] == 700
    saturday = MONDAY + timedelta(days=5)
    plan_day(db, CONFIG, saturday, at(saturday, "00:05"))
    gym = next(i for i in db.items_for_date(saturday.isoformat()) if i["reminder_id"] == "gym_done")
    bot.mark_done(gym, at(saturday, "11:30"))
    assert db.get_state("gym_next_index") == "1"


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    monkeypatch.setattr(server, "now", lambda: at(MONDAY, "12:20"))
    plan_day(server.DB, CONFIG, MONDAY, at(MONDAY, "00:05"))
    return server


def test_log_meal_resolves_reminder_and_suggests_topup(mcp):
    result = mcp.log_meal("lunch", "Pâtes poulet", 650, 850, 45)
    assert result["suggest_topup"] and result["kcal_gap"] == 200
    item = next(i for i in mcp.DB.items_for_date(MONDAY.isoformat()) if i["reminder_id"] == "meal_lunch")
    assert item["status"] == "done"
    assert mcp.log_meal("lunch", "x", 900, 800, 1)["error"]


def test_set_item_status_can_change_a_skipped_item(mcp):
    mcp.DB.resolve(next(i["id"] for i in mcp.DB.items_for_date(MONDAY.isoformat())
                        if i["reminder_id"] == "creatine_morning"), "skipped", at(MONDAY, "09:00"))
    assert mcp.set_item_status("creatine_morning", "done")["previous"] == "skipped"
    mcp.set_item_status("breakfast_standard", "done")
    assert len(mcp.list_meals()["logged"]) == 1
    mcp.set_item_status("breakfast_standard", "skipped")
    assert mcp.list_meals()["logged"] == []


def test_remaining_is_computed_server_side(mcp):
    mcp.log_meal("lunch", "Tacos", 1000, 1300, 40)
    summary = mcp.list_meals()
    assert summary["protein_remaining_g"] == [80, 110]
    assert summary["kcal_remaining"] == [1700, 2300]


def test_create_event_outside_agent_calendar_needs_confirmation(mcp):
    result = mcp.create_event("Dentiste", "2026-12-08", "18:00", "19:00", calendar="Santé")
    assert "confirmation" in result["error"]


def test_set_day_choice_validates(mcp):
    assert "error" in mcp.set_day_choice("2026-12-08", transport_in="train")


def test_mcp_server_lists_tools(mcp):
    names = {t.name for t in asyncio.run(mcp.server.list_tools())}
    assert {"log_meal", "get_pending", "propose_gym_slots", "create_event"} <= names
    assert "delete_everything" not in names

"""Review mode: no daytime reminders, fixed meals counted by default, 21:30 and Sunday cards."""
from core.home import EXAMPLE_HOME
import importlib
import json
from datetime import date, datetime, time
from pathlib import Path

import httpx
import pytest

from core import review
from core.config import load_config
from core.db import Database
from core.planner import plan_day
from core.program import load_program
from core.rich import View, send_rich_sync
from core.training import load_training
from core.views import progress_view, review_view, week_review_view
from tests.test_phase32 import check

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config")           # the real config: review mode
PROGRAM = load_program(EXAMPLE_HOME / "config")
TRAINING = load_training(PROGRAM)
TZ = CONFIG.settings.timezone
MONDAY, SUNDAY = date(2026, 12, 7), date(2026, 12, 13)


def at(day, hhmm):
    return datetime.combine(day, time.fromisoformat(hhmm), tzinfo=TZ)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    database.set_state("gym_rotation", json.dumps(TRAINING.rotation))
    review.start_review_mode(database, MONDAY)
    return database


def test_only_the_three_notifications_are_planned(db):
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    plan_day(db, CONFIG, SUNDAY, at(SUNDAY, "00:05"))
    monday = [(i["reminder_id"], i["due_at"][11:16], i["channel"]) for i in db.items_for_date(MONDAY.isoformat())]
    sunday = {i["reminder_id"] for i in db.items_for_date(SUNDAY.isoformat())}
    assert sorted(monday) == [("daily_review", "21:30", "pushover_high"), ("screens_off", "22:00", "pushover_high")]
    assert sunday == {"daily_review", "weekly_review", "screens_off"}


def test_fixed_meals_counted_by_default_with_exceptions(db):
    noon = review.meals_summary(db, CONFIG, PROGRAM, MONDAY, at(MONDAY, "12:00"))
    assert [m["slot"] for m in noon["logged"]] == ["breakfast"]           # snack not eaten yet
    evening = review.meals_summary(db, CONFIG, PROGRAM, MONDAY, at(MONDAY, "21:30"))
    slots = [m["slot"] for m in evening["logged"]]
    assert "breakfast" in slots and "snack" in slots and evening["missing_slots"][:2] == ["lunch", "dinner"]
    review.set_fixed_meal(db, MONDAY, "snack", eaten=False)
    db.log_meal(MONDAY.isoformat(), "breakfast", "Bol de céréales", 500, 600, 20, "text", at(MONDAY, "21:31"))
    after = review.meals_summary(db, CONFIG, PROGRAM, MONDAY, at(MONDAY, "21:31"))
    breakfast = [m for m in after["logged"] if m["slot"] == "breakfast"]
    assert len(breakfast) == 1 and breakfast[0]["source"] == "text"      # replaces the standard one
    assert "snack" not in [m["slot"] for m in after["logged"]]
    assert review.meals_summary(db, CONFIG, PROGRAM, date(2026, 12, 6), at(MONDAY, "21:30"))["logged"] == []


def test_day_card_and_week_card(db):
    db.log_meal(MONDAY.isoformat(), "lunch", "Tacos 2 viandes", 1100, 1400, 50, "photo", at(MONDAY, "12:40"))
    db.log_weight(MONDAY.isoformat(), 70.9, at(MONDAY, "07:30"))
    data = review.day_review(db, CONFIG, PROGRAM, TRAINING, MONDAY, at(MONDAY, "21:30"))
    view = review_view(data, at(MONDAY, "21:30"), "Réponds en une ligne")
    check(view)
    assert "Tacos 2 viandes 📸" in view.html and "<i>(prévu)</i>" in view.html
    assert "pas encore reçu" in view.html and "70,9 kg" in view.html and "Demain" in view.html
    review.confirm_day(db, MONDAY, at(MONDAY, "21:35"))
    week = review.week_review(db, CONFIG, PROGRAM, TRAINING, MONDAY, at(MONDAY, "21:40"))
    assert week["days"][-1]["confirmed"] and not week["days"][0]["confirmed"]
    check(week_review_view(week, at(MONDAY, "21:40")))
    check(progress_view(db, TRAINING, MONDAY))


def test_coach_card_sender_never_leaks_the_token():
    calls = []

    def ok(request):
        calls.append(request.url.path.rsplit("/", 1)[-1])
        if calls[-1] == "sendRichMessage":
            return httpx.Response(200, json={"ok": False, "description": "rich refused"})
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 9}})

    assert send_rich_sync("123:SECRET", 1, View("<p>x</p>", "x"), httpx.MockTransport(ok)) == 9
    assert calls == ["sendRichMessage", "sendMessage"]

    def down(request):
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(RuntimeError) as err:
        send_rich_sync("123:SECRET", 1, View("<p>x</p>", "x"), httpx.MockTransport(down))
    assert "SECRET" not in str(err.value) and err.value.__cause__ is None


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    monkeypatch.delenv("COACH_BOT_TOKEN", raising=False)
    import mcp_server.server as server
    server = importlib.reload(server)
    monkeypatch.setattr(server, "now", lambda: at(MONDAY, "21:30"))
    review.start_review_mode(server.DB, MONDAY)
    return server


def test_coach_review_tools(mcp, monkeypatch):
    card = mcp.send_day_card()
    assert card["sent"] is True and card["where"] == "app"       # web app by default (no Telegram)
    stored = mcp.DB.conn.execute("SELECT role, content FROM chat_messages WHERE agent = 'coach'").fetchall()
    assert [row[0] for row in stored] == ["card"] and "<" in stored[0][1]
    monkeypatch.setenv("COACH_DELIVERY", "telegram")
    assert "COACH_BOT_TOKEN" in mcp.send_day_card()["error"]     # no token in tests
    assert card["data"]["meals"]["missing_slots"][:2] == ["lunch", "dinner"]
    before = card["data"]["meals"]["kcal_total"]
    result = mcp.set_fixed_meal(MONDAY.isoformat(), "breakfast", False)
    assert result["day"]["kcal_total"][0] == before[0] - 700
    assert mcp.set_fixed_meal(MONDAY.isoformat(), "lunch", False)["error"]
    logged = mcp.log_meal("home_snack", "Skyr + miel", 200, 250, 15)
    assert "home_snack" in logged["day"]["per_slot"]
    assert mcp.confirm_day()["ok"] and mcp.get_day_summary()["confirmed"]
    assert mcp.send_week_card()["data"]["days"][-1]["confirmed"]

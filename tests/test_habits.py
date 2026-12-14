"""Posture and neck habits: asked at the 21:30 review, counted in the Sunday review."""
from core.home import EXAMPLE_HOME
import importlib
from datetime import date

from core import review
from core.db import Database
from core.program import load_program
from core.views import review_view, week_review_view
from tests.test_core import CONFIG, ROOT, at

PROGRAM = load_program(EXAMPLE_HOME / "config")
MONDAY, TUESDAY, SUNDAY = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 13)


def test_neck_is_planned_on_tuesday_only(tmp_path):
    db = Database(tmp_path / "t.db")
    monday = {h["id"]: h for h in review.habits_for_day(db, PROGRAM, MONDAY)}
    tuesday = {h["id"]: h for h in review.habits_for_day(db, PROGRAM, TUESDAY)}
    assert monday["posture"]["planned"] and not monday["neck"]["planned"]
    assert tuesday["neck"]["planned"] and tuesday["neck"]["done"] is None


def test_log_habit_and_cards(tmp_path):
    db = Database(tmp_path / "t.db")
    db.set_state(review.SINCE_KEY, MONDAY.isoformat())
    assert review.log_habit(db, PROGRAM, MONDAY, "posture", True, at(MONDAY, "21:35"))["ok"]
    review.log_habit(db, PROGRAM, TUESDAY, "posture", False, at(TUESDAY, "21:35"))
    result = review.log_habit(db, PROGRAM, TUESDAY, "neck", True, at(TUESDAY, "21:35"))
    assert {h["id"]: h["done"] for h in result["week"]} == {"posture": 1, "neck": 1}
    assert review.log_habit(db, PROGRAM, MONDAY, "yoga", True, at(MONDAY, "21:35"))["error"]

    day = review.day_review(db, CONFIG, PROGRAM, None, TUESDAY, at(TUESDAY, "21:40"))
    assert "Posture ✗ · Cou ✅" in review_view(day, at(TUESDAY, "21:40")).html
    week = review.week_review(db, CONFIG, PROGRAM, None, SUNDAY, at(SUNDAY, "19:00"))
    assert "Posture 1/7 · Cou 1/2" in week_review_view(week, at(SUNDAY, "19:00")).html


def test_mcp_log_habit(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    monkeypatch.setattr(server, "now", lambda: at(TUESDAY, "21:35"))
    assert server.log_habit("neck")["week"][1]["done"] == 1

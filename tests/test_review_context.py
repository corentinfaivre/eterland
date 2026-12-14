"""Evening review in context (7/12/2026 bug): what he said during the day is not asked again at
21:30, and a late answer is read as the answer to the review, not as "the review is at 21:30"."""
import importlib

import pytest

from core import review
from tests.test_phase5 import MONDAY, at


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    monkeypatch.delenv("COACH_BOT_TOKEN", raising=False)
    import mcp_server.server as server
    server = importlib.reload(server)
    clock = {"now": at(MONDAY, "17:53")}
    monkeypatch.setattr(server, "now", lambda: clock["now"])
    monkeypatch.setattr(server, "_coach_send", lambda view: {"sent": True, "message_id": 1})
    review.start_review_mode(server.DB, MONDAY)
    server.clock = clock
    return server


def test_what_he_said_during_the_day_is_not_asked_again(mcp):
    day = MONDAY.isoformat()
    # During the day: breakfast without banana, lunch, no snack, his own goûter, dinner
    mcp.log_meal("breakfast", "3 œufs, skyr, granola", 600, 620, 44)
    mcp.log_meal("lunch", "Pâtes, poulet", 770, 1100, 40)
    mcp.set_fixed_meal(day, "snack", False)
    mcp.log_meal("home_snack", "Cajou, banane, compote, lait", 470, 520, 17)
    mcp.log_meal("dinner", "Bol riz poulet", 800, 1000, 65)

    mcp.clock["now"] = at(MONDAY, "21:30")
    before = mcp.get_day_summary()
    assert before["review"]["state"] == "not_sent_yet"
    card = mcp.send_day_card()["data"]
    fixed = card["fixed_meals"]
    assert fixed.get("snack", "skipped") == "skipped" and fixed["breakfast"] == "logged"
    assert "assumed" not in fixed.values()
    # Only the posture is left to ask: no question on the collation or the goûter
    assert card["open_questions"] == ["Posture faite(s) ?"]
    assert card["review"]["state"] == "waiting_answer" and card["review"]["card_sent_at"]


def test_late_answer_is_the_answer_to_the_review(mcp):
    mcp.clock["now"] = at(MONDAY, "21:30")
    card = mcp.send_day_card()["data"]
    assert any("Pris comme d'habitude" in q for q in card["open_questions"])   # nothing said yet

    mcp.clock["now"] = at(MONDAY, "21:57")
    summary = mcp.get_day_summary()
    assert summary["now"].endswith("21:57") and summary["review"]["state"] == "waiting_answer"
    # « tout ok sauf collation » : posture done, collation removed, day confirmed
    mcp.set_fixed_meal(MONDAY.isoformat(), "snack", False)
    mcp.log_habit("posture", True)
    confirmed = mcp.confirm_day()
    assert confirmed["review"]["state"] == "confirmed"
    posture = next(h for h in confirmed["habits"] if h["id"] == "posture")
    assert posture["done"] is True
    assert not any("Posture" in q for q in mcp.get_day_summary()["open_questions"])


def test_card_not_sent_is_not_marked(mcp, monkeypatch):
    monkeypatch.setattr(mcp, "_coach_send", lambda view: {"sent": False, "error": "x"})
    mcp.clock["now"] = at(MONDAY, "21:30")
    assert mcp.send_day_card()["data"]["review"]["state"] == "not_sent_yet"


def test_past_day_without_card(mcp):
    mcp.clock["now"] = at(MONDAY.replace(day=8), "09:00")
    assert mcp.get_day_summary(MONDAY.isoformat())["review"]["state"] == "not_done"

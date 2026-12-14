"""Day boundary (8/12/2026 bug): at 11:59 on Tuesday Coach took Monday's lunch for "today's lunch".
The Coach chat spans several days and its prompt clock is frozen at the start of the conversation,
so every tool answer carries the real date, and these tests walk every half hour of two days."""
import importlib
from datetime import timedelta

import pytest

from core import review
from tests.test_phase5 import MONDAY, at

TUESDAY = MONDAY + timedelta(days=1)
HALF_HOURS = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    monkeypatch.delenv("COACH_BOT_TOKEN", raising=False)
    import mcp_server.server as server
    server = importlib.reload(server)
    clock = {"now": at(MONDAY, "12:30")}
    monkeypatch.setattr(server, "now", lambda: clock["now"])
    monkeypatch.setattr(server, "_coach_send", lambda view: {"sent": True, "message_id": 1})
    review.start_review_mode(server.DB, MONDAY)
    server.clock = clock
    return server


def expected_day(hhmm: str, day):
    """Before 04:00 it is still the evening before."""
    return day - timedelta(days=1) if hhmm < "04:00" else day


@pytest.mark.parametrize("hhmm", HALF_HOURS)
def test_current_day_and_clock_at_every_half_hour(hhmm):
    now = at(TUESDAY, hhmm)
    today = expected_day(hhmm, TUESDAY)
    assert review.current_day(now) == today
    clock = review.clock(now)
    assert clock["today"] == today.isoformat() and clock["now"] == hhmm
    assert clock["calendar_date"] == TUESDAY.isoformat()
    assert clock["after_midnight"] is (hhmm < "04:00")
    assert review.relative_day(today, now) == "aujourd'hui"
    assert review.relative_day(today - timedelta(days=1), now) == "hier"


def test_yesterdays_lunch_is_never_todays(mcp):
    """The exact 8/12 scenario: Monday's lunch, then Tuesday 11:59 « le midi d'aujourd'hui »."""
    mcp.clock["now"] = at(MONDAY, "12:40")
    mcp.log_meal("lunch", "Pâtes, aile de poulet, yaourt, beignet", 850, 1010, 38)

    mcp.clock["now"] = at(TUESDAY, "11:59")
    today = mcp.list_meals()
    assert today["date"] == TUESDAY.isoformat() and today["day_is"] == "aujourd'hui"
    assert not [m for m in today["logged"] if m["slot"] == "lunch"]
    assert today["clock"]["today"] == TUESDAY.isoformat()

    logged = mcp.log_meal("lunch", "Riz légumes, saucisse, yaourt fraise, banane", 800, 1000, 30)
    assert logged["logged_for"] == {"date": TUESDAY.isoformat(), "day_is": "aujourd'hui"}
    assert logged["slot_entries"] == 1   # alone in Tuesday's lunch, nothing to replace

    monday = mcp.list_meals(MONDAY.isoformat())
    assert monday["day_is"] == "hier"
    assert [m["description"] for m in monday["logged"] if m["slot"] == "lunch"] == [
        "Pâtes, aile de poulet, yaourt, beignet"]


@pytest.mark.parametrize("hhmm", HALF_HOURS)
def test_meal_without_day_lands_on_the_current_day(mcp, hhmm):
    mcp.clock["now"] = at(TUESDAY, hhmm)
    logged = mcp.log_meal("extra", "Skyr", 150, 170, 15)
    day = expected_day(hhmm, TUESDAY).isoformat()
    assert logged["logged_for"] == {"date": day, "day_is": "aujourd'hui"}
    summary = mcp.get_day_summary()
    assert summary["date"] == day and summary["day_is"] == "aujourd'hui"
    assert any(m["description"] == "Skyr" for m in summary["meals"]["logged"])
    # The other day never sees it
    other = (TUESDAY if day == MONDAY.isoformat() else MONDAY).isoformat()
    assert not any(m["description"] == "Skyr" for m in mcp.list_meals(other)["logged"])


@pytest.mark.parametrize("hhmm", HALF_HOURS)
def test_assumed_fixed_meals_follow_the_hour(mcp, hhmm):
    """A fixed meal is counted only once its time has passed, at every hour of the day."""
    mcp.clock["now"] = at(TUESDAY, hhmm)
    summary = mcp.get_day_summary()
    if hhmm < "04:00":   # still Monday evening: the whole day is behind
        assert summary["date"] == MONDAY.isoformat()
        assert "later" not in summary["fixed_meals"].values()
        return
    plan = review.build_day_plan(mcp.DB, mcp.CONFIG, TUESDAY)
    for slot, at_time in review.fixed_slots(plan):
        if slot not in mcp.PROGRAM.meals:
            continue
        expected = "later" if at_time.strftime("%H:%M") > hhmm else "assumed"
        assert summary["fixed_meals"][slot] == expected, (slot, at_time)


def test_review_answered_after_midnight_goes_to_the_evening_before(mcp):
    mcp.clock["now"] = at(MONDAY, "21:30")
    mcp.send_day_card()

    mcp.clock["now"] = at(TUESDAY, "00:40")
    summary = mcp.get_day_summary()
    assert summary["date"] == MONDAY.isoformat()
    assert summary["review"]["state"] == "waiting_answer"
    mcp.log_habit("posture", True)
    mcp.log_meal("dinner", "Pâtes bolo", 700, 850, 35)
    assert mcp.confirm_day()["review"]["state"] == "confirmed"
    assert mcp.list_meals(MONDAY.isoformat())["per_slot"]["dinner"]["entries"] == 1
    assert mcp.list_meals(TUESDAY.isoformat())["logged"] == [] or all(
        m["source"] == "prévu" for m in mcp.list_meals(TUESDAY.isoformat())["logged"])


def test_unanswered_card_is_shown_the_next_morning(mcp):
    mcp.clock["now"] = at(MONDAY, "21:30")
    mcp.send_day_card()

    mcp.clock["now"] = at(TUESDAY, "08:10")
    summary = mcp.get_day_summary()
    assert summary["date"] == TUESDAY.isoformat() and summary["review"]["state"] == "not_sent_yet"
    pending = summary["previous_day_review"]
    assert pending["date"] == MONDAY.isoformat() and pending["state"] == "waiting_answer"
    assert pending["day_is"] == "hier"

    mcp.confirm_day(MONDAY.isoformat())
    assert mcp.get_day_summary()["previous_day_review"] is None
    assert mcp.get_day_summary(MONDAY.isoformat())["previous_day_review"] is None   # not the current day


@pytest.mark.parametrize("hhmm", ["21:29", "21:30", "23:59", "00:00", "03:59"])
def test_review_state_around_the_evening(mcp, hhmm):
    """Monday not answered: still open until 04:00, then « not_done » for Tuesday's Coach."""
    mcp.clock["now"] = at(MONDAY if hhmm >= "21:00" else TUESDAY, hhmm)
    assert mcp.get_day_summary(MONDAY.isoformat())["review"]["state"] == "not_sent_yet"
    mcp.clock["now"] = at(TUESDAY, "04:00")
    assert mcp.get_day_summary(MONDAY.isoformat())["review"]["state"] == "not_done"


def test_week_card_after_midnight_still_ends_on_sunday(mcp):
    sunday = MONDAY + timedelta(days=6)
    mcp.clock["now"] = at(sunday + timedelta(days=1), "00:20")
    data = mcp.send_week_card()["data"]
    assert data["days"][-1]["date"] == sunday.isoformat()


@pytest.mark.parametrize("hhmm,warned", [("21:00", False), ("22:45", True), ("00:30", True)])
def test_wake_change_for_the_next_morning_warns_once_the_shortcut_ran(mcp, monkeypatch, hhmm, warned):
    """« Demain je me lève à 6h50 » : after 22:30, and after midnight too, the alarm is set by hand."""
    monkeypatch.setattr(mcp, "sync_alarm_event", lambda *a, **k: "alarme")
    evening = MONDAY if hhmm >= "12:00" else TUESDAY
    mcp.clock["now"] = at(evening, hhmm)
    tomorrow = review.current_day(mcp.clock["now"]) + timedelta(days=1)
    assert tomorrow == TUESDAY   # the morning after that evening
    result = mcp.set_wake(tomorrow.isoformat(), "06:50")
    assert ("raccourci de 22:30" in result.get("iphone_alarm", "")) is warned, result

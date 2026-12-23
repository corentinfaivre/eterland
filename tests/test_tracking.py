"""core.tracking: before the first day of the tracking, nothing is asked and nothing is judged."""
import asyncio
from datetime import timedelta

from core import agenda, consistency, life, notify, nutrition, review, tracking
from server.checkins import Checkins
from server.store import WebStore
from tests.test_day_boundary import mcp  # noqa: F401  (fixture)
from tests.test_phase5 import MONDAY, at

EVE = MONDAY - timedelta(days=1)


def _begin(db, day):
    db.set_state(tracking.START_KEY, day.isoformat())
    db.set_state(review.SINCE_KEY, day.isoformat())


def test_nothing_asked_the_evening_before(mcp):  # noqa: F811
    db, config, program = mcp.DB, mcp.CONFIG, mcp.PROGRAM
    now = at(EVE, "21:00")
    assert any(a["tag"].startswith("journal") for a in notify.day_alerts(db, config, program, now))
    db.set_state(f"notified:journal:{EVE}", None)
    _begin(db, MONDAY)
    assert notify.day_alerts(db, config, program, now) == []
    assert life.day_page(db, config, program, EVE, now)["starts_on"].startswith("demain, lundi")
    consistency.consistency(db, config, program, now)      # a start in the future breaks nothing
    agenda.habits(db, program, now)
    assert life.day_page(db, config, program, MONDAY, at(MONDAY, "21:00"))["starts_on"] is None
    assert any(a["tag"].startswith("journal") for a in notify.day_alerts(db, config, program, at(MONDAY, "21:00")))


def test_days_before_the_start_are_not_judged(mcp):  # noqa: F811
    db, config, program = mcp.DB, mcp.CONFIG, mcp.PROGRAM
    now = at(MONDAY, "12:00")
    db.set_habit(EVE.isoformat(), "posture", False, now)
    db.conn.execute("INSERT INTO meals (date, slot, description, kcal_low, kcal_high, protein_g, source, logged_at) "
                    "VALUES (?, 'dinner', 'x', 100, 100, 5, 'text', 'x')", ((EVE - timedelta(days=1)).isoformat(),))
    _begin(db, MONDAY)
    posture = next(h for h in agenda.habits(db, program, now) if h["id"] == "posture")
    assert posture["rate30"] is None
    days = nutrition.history(db, config, program, EVE - timedelta(days=2), MONDAY, now)
    assert [d["held"] for d in days] == [None] * 4


def test_no_evening_review_before_the_start(tmp_path):
    store = WebStore(tmp_path / "w.db")
    ran = []
    checkins = Checkins(store, None, None)

    async def run(checkin, now):
        ran.append(checkin.id)
    checkins.run = run
    store.conn.execute("INSERT INTO state (key, value) VALUES ('tracking_start', ?)", (MONDAY.isoformat(),))
    assert asyncio.run(checkins.tick(at(EVE, "21:30"))) == []
    assert asyncio.run(checkins.tick(at(MONDAY, "21:30"))) == ["evening"]
    assert ran == ["evening"]

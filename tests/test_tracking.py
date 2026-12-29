"""core.tracking: before the first day of the tracking, nothing is asked and nothing is judged."""
import asyncio
import json
from datetime import timedelta

from core import agenda, consistency, gym, life, notify, nutrition, review, tracking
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
    rings = life.week(db, config, program, MONDAY - timedelta(days=7), now)
    assert all(d["progress"] is None for d in rings)
    assert life.week(db, config, program, MONDAY, now)[0]["progress"] is not None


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


def test_the_sunday_before_prepares_the_week_without_a_review(tmp_path):
    store = WebStore(tmp_path / "w.db")
    checkins, ran = Checkins(store, None, None), []

    async def run(checkin, now):
        ran.append(checkin)
    checkins.run = run
    store.conn.execute("INSERT INTO state (key, value) VALUES ('tracking_start', ?)", (MONDAY.isoformat(),))
    assert asyncio.run(checkins.tick(at(EVE - timedelta(days=7), "19:00"))) == []
    assert asyncio.run(checkins.tick(at(EVE, "19:00"))) == ["weekly"]
    assert f"week_start={MONDAY}" in ran[0].prompt and "Ne fais aucun bilan" in ran[0].prompt
    assert "charge le skill" not in ran[0].prompt and "todo_list" in ran[0].prompt


def test_the_start_loads_are_the_first_targets(mcp):  # noqa: F811
    db, training = mcp.DB, mcp.TRAINING
    ex = next(e for s in training.sessions.values() for e in s if e.reps)
    free = "Bench Press (Barbell)"
    sets = [{"kg": 24.0, "reps": ex.reps[0], "s": None}] * ex.sets
    db.set_state("start_loads", json.dumps({ex.id: {"name": ex.name, "date": "2026-12-19", "sets": sets},
                                            free: {"name": free, "date": "2026-12-18", "sets": sets}}))
    catalog = gym.load_catalog(db)
    info = gym.exercise_info(db, catalog, training, gym.program_ref(catalog, ex))
    assert info["previous_date"] == "2026-12-19" and info["previous"][0]["kg"] == 24
    assert "24" in info["target"]["text"]
    assert gym.exercise_info(db, catalog, training, catalog.resolve(free).id)["previous_date"] == "2026-12-18"
    assert db.last_sets(ex.id)[0] == "2026-12-19" and db.last_sets(ex.id, "2026-12-19") == (None, [])


def test_notifications_open_the_right_tab(mcp):  # noqa: F811
    urls = [a["url"] for a in notify.day_alerts(mcp.DB, mcp.CONFIG, mcp.PROGRAM, at(MONDAY, "21:00"))]
    assert "/#calendrier?t=journal" in urls

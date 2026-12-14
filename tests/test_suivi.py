"""/suivi (9/12/2026): streaks, records and 4-week rates, gym counted in weeks of 3 sessions."""
import importlib
import json
from datetime import date, timedelta

import pytest

from core import review
from core.consistency import _streaks, consistency
from core.db import Database
from core.views import consistency_view
from tests.test_phase32 import check
from tests.test_phase5 import CONFIG, MONDAY, PROGRAM, TRAINING
from tests.test_week_simulation import at

DAY = [MONDAY + timedelta(days=i) for i in range(28)]   # Mon 7/12 → Sun 3/1


def workout(db, day, n):
    start = at(day, "18:30")
    db.upsert_workout({"id": f"csv:{day}:{n}", "title": "Upper A", "session": "Upper A", "source": "csv",
                       "start": start, "end": start + timedelta(minutes=75),
                       "exercises": [{"title": "Bench Press (Dumbbell)", "key": "db_bench",
                                      "sets": [{"weight_kg": 24, "reps": 8}]}]}, start)


def full_day(db, day, kcal=3200, posture=True, neck=None, weight=None):
    db.log_meal(day.isoformat(), "lunch", "CROUS", kcal // 3, kcal // 3, 40, "photo", at(day, "12:30"))
    db.log_meal(day.isoformat(), "dinner", "Pâtes", kcal // 3, kcal // 3, 40, "photo", at(day, "20:00"))
    if posture is not None:
        db.set_habit(day.isoformat(), "posture", posture, at(day, "21:40"))
    if neck is not None:
        db.set_habit(day.isoformat(), "neck", neck, at(day, "21:40"))
    if weight is not None:
        db.log_weight(day.isoformat(), round(weight, 2), at(day, "07:30"))
    review.confirm_day(db, day, at(day, "21:45"))


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    database.set_state("gym_rotation", json.dumps(TRAINING.rotation))
    review.start_review_mode(database, MONDAY)
    return database


def metric(data, key):
    return next(m for m in data["metrics"] if m["id"] == key)


def test_streaks_skip_unjudged_days():
    assert _streaks([True, True, None, True]) == (3, 3)
    assert _streaks([True, True, True, False, True, None]) == (1, 3)
    assert _streaks([]) == (0, 0)


def test_two_weeks_of_tracking(db):
    # Week 1: 3 sessions (held), posture every day but Thursday, neck Tue + Fri
    # Week 2: 2 sessions (missed), posture every day, neck once
    for i in range(14):
        day = DAY[i]
        full_day(db, day, kcal=3200 if i != 9 else 1200, posture=(i != 3),
                 neck=True if i in (1, 4, 8) else None, weight=70.5 + 0.05 * i)
    for i in (0, 2, 5, 8, 12):
        workout(db, DAY[i], 1)
    now = at(DAY[14], "12:00")                       # Monday of week 3, noon
    data = consistency(db, CONFIG, PROGRAM, now)
    assert data["since"] == MONDAY.isoformat()

    gym = data["gym"]
    assert gym["target"] == 3
    assert [w["held"] for w in gym["weeks"]] == [True, False, None]   # this week: in progress
    assert gym["current"] == 0 and gym["best"] == 1 and gym["rate"] == 50

    posture = metric(data, "posture")
    assert posture["best"] == 10 and posture["current"] == 10           # Thursday 10/12 missed
    assert posture["days"][DAY[14].isoformat()] is None                 # today not judged yet
    assert posture["rate"] == round(100 * 13 / 14)

    neck = metric(data, "neck")
    assert neck["weekly"] and neck["target"] == 2
    assert [w["held"] for w in neck["weeks"]] == [True, False, None]

    kcal = metric(data, "kcal")
    assert kcal["days"][DAY[9].isoformat()] is False and kcal["current"] == 4 and kcal["best"] == 9

    weigh = metric(data, "weigh_in")
    assert weigh["current"] == 14 and weigh["days"][DAY[14].isoformat()] is None

    w = data["weight"]
    assert w["weekly_change_kg"] == pytest.approx(0.325, abs=0.01) and w["verdict"] == "dans la cible"
    assert w["goal_date"] and w["goal_date"] > "2027-01-01"

    view = consistency_view(data)
    check(view)
    assert "📊 Suivi · depuis le 7/12" in view.text
    assert "Salle (≥ 3/sem.) : série 0 sem. · record 1 sem. · 50 % (1/2)" in view.text
    assert "Posture : série 10 j · record 10 j" in view.text
    assert "📅 Jour par jour" in view.html


def test_calories_held_from_90_percent(db):
    """Monday 7/12 for real: 2640–3240 kcal, 98 % on the card. From 90 % the day is held."""
    db.log_meal(DAY[0].isoformat(), "lunch", "Pâtes, poulet", 770, 1100, 40, "photo", at(DAY[0], "12:30"))
    db.log_meal(DAY[0].isoformat(), "dinner", "Bol riz poulet", 800, 1000, 65, "photo", at(DAY[0], "20:00"))
    db.log_meal(DAY[0].isoformat(), "breakfast", "Sans banane", 600, 620, 44, "photo", at(DAY[0], "07:00"))
    db.log_meal(DAY[0].isoformat(), "home_snack", "Cajou banane compote", 470, 520, 17, "photo", at(DAY[0], "16:00"))
    review.set_fixed_meal(db, DAY[0], "snack", eaten=False)
    review.confirm_day(db, DAY[0], at(DAY[0], "21:45"))
    assert review.meals_summary(db, CONFIG, PROGRAM, DAY[0], at(DAY[1], "10:00"))["kcal_total"] == [2640, 3240]
    day = metric(consistency(db, CONFIG, PROGRAM, at(DAY[1], "10:00")), "kcal")["days"][DAY[0].isoformat()]
    assert day is True
    db.log_meal(DAY[1].isoformat(), "lunch", "Petit", 500, 600, 20, "photo", at(DAY[1], "12:30"))
    db.log_meal(DAY[1].isoformat(), "dinner", "Petit", 500, 600, 20, "photo", at(DAY[1], "20:00"))
    review.confirm_day(db, DAY[1], at(DAY[1], "21:45"))
    assert metric(consistency(db, CONFIG, PROGRAM, at(DAY[2], "10:00")), "kcal")["days"][DAY[1].isoformat()] is False


def test_unknown_days_never_count_as_missed(db):
    """Lunch never sent and the day never reviewed: calories and posture are unknown, not missed."""
    db.log_meal(DAY[0].isoformat(), "dinner", "Pâtes", 900, 1000, 40, "photo", at(DAY[0], "20:00"))
    data = consistency(db, CONFIG, PROGRAM, at(DAY[1], "10:00"))
    assert metric(data, "kcal")["days"][DAY[0].isoformat()] is None
    assert metric(data, "posture")["days"][DAY[0].isoformat()] is None
    assert metric(data, "weigh_in")["days"][DAY[0].isoformat()] is False
    assert metric(data, "kcal")["rate"] is None
    check(consistency_view(data))


def test_week_cut_by_the_start_of_tracking_is_not_failed(tmp_path):
    database = Database(tmp_path / "mid.db")
    review.start_review_mode(database, DAY[3])           # Thursday
    workout(database, DAY[4], 1)
    data = consistency(database, CONFIG, PROGRAM, at(DAY[8], "12:00"))
    assert [w["held"] for w in data["gym"]["weeks"]] == [None, None]
    assert data["gym"]["rate"] is None


def test_empty_start(db):
    data = consistency(db, CONFIG, PROGRAM, at(MONDAY, "09:00"))
    view = consistency_view(data)
    check(view)
    assert "pas encore assez de pesées" in view.text


def test_coach_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    monkeypatch.setattr(server, "now", lambda: at(DAY[2], "21:00"))
    review.start_review_mode(server.DB, MONDAY)
    data = server.get_consistency()
    assert data["gym"]["target"] == 3 and {m["id"] for m in data["metrics"]} == {"posture", "neck", "kcal", "weigh_in"}

"""Coach reasons from travel durations, not bus timetables; morning sessions before classes."""
from core.home import EXAMPLE_HOME
from datetime import time

from core.day_context import compute_day, departure_text
from core.views import tomorrow_view
from tests.test_core import CONFIG, MONDAY, ev


def test_departure_is_a_duration_not_a_bus_time():
    plan = compute_day(MONDAY, [ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "13:30", "17:30")], CONFIG)
    text = departure_text(plan)
    assert "partir vers 09:15" in text and "~45 min porte-à-porte" in text
    assert "départ" not in text


def test_morning_gym_before_classes_leaves_from_the_gym():
    events = [ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "13:30", "17:30"),
              ev(MONDAY, "08:15", "09:30", "Salle — Upper A", "Eterland")]
    plan = compute_day(MONDAY, events, CONFIG)
    a = plan.anchors
    assert plan.departure_from_gym
    assert a["gym_departure"] == time(8, 5)          # from home
    assert a["departure"] == time(8, 5)              # he leaves home for the gym, not at 9:15
    assert plan.warnings == []                       # 9:30 + 15 min L5 = 9:45, before 10:00
    assert plan.context["gym_bag"]
    assert "salle d'abord" in departure_text(plan)
    assert "IUT" not in plan.context["pre_gym_food"]


def test_morning_gym_too_late_only_warns():
    events = [ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "08:45", "10:00", "Salle — Upper A", "Eterland")]
    plan = compute_day(MONDAY, events, CONFIG)
    assert plan.anchors["gym_start"] == time(8, 45)  # his choice is kept
    assert len(plan.warnings) == 1 and "arrivée vers 10:15" in plan.warnings[0]


def test_gym_slots_include_before_classes(tmp_path, monkeypatch):
    import importlib

    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    server.DB.set_state("calendar_synced_through", "2026-12-20")
    for e in (ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "13:30", "17:30")):
        server.DB.add_event(e)
    day = server.propose_gym_slots(MONDAY.isoformat())["days"][MONDAY.isoformat()]
    first = day["candidates"][0]
    assert first["start"] == "08:30" and first["why"].startswith("avant les cours")
    assert not first["rush_hour"]


def test_next_session_target_aims_higher_than_the_minimum():
    from core.training import load_training, suggestion
    from core.program import load_program
    from tests.test_core import ROOT

    training = load_training(load_program(EXAMPLE_HOME / "config"))
    bench = training.by_id["db_bench"]
    last = [{"set_type": "normal", "weight_kg": 24, "reps": r} for r in (10, 10, 8)]
    assert suggestion(bench, last, 2) == "24 × 10·10·10 (min 10·10·9)"   # the card he was shown
    last = [{"set_type": "normal", "weight_kg": 24, "reps": r} for r in (10, 9, 8)]
    assert suggestion(bench, last, 2) == "24 × 10·10·10 (min 10·9·9)"
    last = [{"set_type": "normal", "weight_kg": 24, "reps": r} for r in (7, 6, 6)]
    assert suggestion(bench, last, 2) == "24 × 8·7·7 (min 7·6·7)"


def test_week_review_ignores_days_before_tracking(tmp_path):
    from datetime import date, datetime

    from core import review
    from core.db import Database
    from core.program import load_program
    from core.views import week_review_view
    from tests.test_core import ROOT, at

    db = Database(tmp_path / "t.db")
    program = load_program(EXAMPLE_HOME / "config")
    db.set_state(review.SINCE_KEY, "2026-12-07")
    sunday = date(2026, 12, 6)
    week = review.week_review(db, CONFIG, program, None, sunday, at(sunday, "19:00"))
    assert week["days_tracked"] == 0 and week["unconfirmed_tracked_days"] == 0
    view = week_review_view(week, at(sunday, "19:00"))
    assert view.html.count("hors suivi") == 7 and "lun. 30 ·" not in view.html

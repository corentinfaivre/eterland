"""Life as a dashboard: the gym days of the week, the water target set from the page, the note of the day,
the module layout of Accueil and Life."""
from datetime import date, datetime, timedelta

import pytest

from core import life, review
from core.calendar_source import Event
from core.config import load_config
from core.db import Database
from core.home import EXAMPLE_HOME
from core.program import load_program
from server.coach import PARIS

CONFIG_DIR = EXAMPLE_HOME / "config"
MONDAY = date(2026, 12, 7)
NIGHT = datetime(2026, 12, 9, 22, 0, tzinfo=PARIS)


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "db.sqlite")
    review.start_review_mode(db, date(2026, 12, 1))
    return db, load_config(CONFIG_DIR, db=db), load_program(CONFIG_DIR, db=db)


def at(day: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=PARIS)


def test_gym_week_before_the_days_are_chosen(setup):
    db, config, program = setup
    week = life.gym_week(db, config, program, MONDAY + timedelta(days=2))
    assert not week["chosen"] and not week["calendar_known"]
    saturday = week["days"][5]
    assert saturday["planned"] == {"session": None, "time": "10:00", "source": "fixed"}   # Saturday stays a gym day
    assert all(d["planned"] is None for i, d in enumerate(week["days"]) if i != 5)
    assert week["goal"] >= 1 and week["done"] == 0


def test_gym_week_shows_the_days_chosen_with_coach(setup):
    db, config, program = setup
    tuesday, thursday = MONDAY + timedelta(days=1), MONDAY + timedelta(days=3)
    db.replace_events(MONDAY, MONDAY + timedelta(days=6), [
        Event("g1", "Perso", "Salle — Lower A", at(tuesday, "18:00"), at(tuesday, "19:15"), "", False, "icloud"),
        Event("g2", "Perso", "Salle — Upper B", at(thursday, "07:00"), at(thursday, "08:15"), "", False, "icloud"),
    ])
    db.set_state("calendar_synced_through", (MONDAY + timedelta(days=13)).isoformat())
    week = life.gym_week(db, config, program, MONDAY)
    assert week["chosen"]
    assert week["days"][1]["planned"] == {"session": "Lower A", "time": "18:00", "source": "calendar"}
    assert week["days"][3]["planned"]["time"] == "07:00"
    assert week["days"][2]["planned"] is None


def test_water_target_from_the_page(setup):
    db, config, program = setup
    assert life.water_target(program, db)["glasses"] == 10 and not life.water_target(program, db)["custom"]
    life.set_water_target(db, 12, 330)
    target = life.water_target(program, db)
    assert (target["glasses"], target["glass_ml"], target["litres"], target["custom"]) == (12, 330, 3.96, True)
    assert life.set_water(db, program, MONDAY, 14, NIGHT) == 14          # more than the target is fine
    with pytest.raises(life.LifeError):
        life.set_water_target(db, 0, 250)
    life.set_water_target(db, None, None)
    assert life.water_target(program, db)["glasses"] == 10


def test_note_of_the_day_reaches_the_page_and_the_review(setup):
    db, config, program = setup
    life.set_note(db, MONDAY, "  Bonne journée, un peu fatigué.  ", NIGHT)
    assert life.day_page(db, config, program, MONDAY, NIGHT)["note"] == "Bonne journée, un peu fatigué."
    assert life.review_block(db, config, program, MONDAY, NIGHT)["note"] == "Bonne journée, un peu fatigué."
    life.set_note(db, MONDAY, "", NIGHT)
    assert life.day_page(db, config, program, MONDAY, NIGHT)["note"] == ""
    with pytest.raises(life.LifeError):
        life.set_note(db, MONDAY, "x" * 5000, NIGHT)


def test_module_layout(setup):
    db, _, _ = setup
    assert life.layout(db, "home") is None
    life.set_layout(db, "home", [{"id": "salle", "hidden": False}, {"id": "equipe", "hidden": True, "extra": 1}])
    assert life.layout(db, "home") == [{"id": "salle", "hidden": False}, {"id": "equipe", "hidden": True}]
    life.set_layout(db, "home", None)
    assert life.layout(db, "home") is None
    with pytest.raises(life.LifeError):
        life.set_layout(db, "nope", [])


def test_history_leaves_out_what_was_not_noted(setup):
    from core import sleep
    db, config, program = setup[:3]
    now = at(date(2026, 12, 20), "13:00")
    glasses = life.water_target(program, db)["glasses"]
    empty = life.history(db, config, program, now, 30)
    assert len(empty["days"]) == 30 and empty["mood"]["avg"] is None and empty["water"]["streak"] == 0 and empty["links"] == []
    for back in range(1, 11):
        d = date(2026, 12, 20) - timedelta(days=back)
        long = back % 2 == 0
        sleep.save(db, d.isoformat(), "23:00", "07:00" if long else "05:00", now)
        life.set_level(db, d, "mood", 5 if long else 3, now)
    for back in (1, 2, 4):
        life.set_water(db, program, date(2026, 12, 20) - timedelta(days=back), glasses, now)
    page = life.history(db, config, program, now, 30)
    assert page["days"][-1]["date"] == "2026-12-20" and page["days"][-1]["water"] is None
    assert page["mood"] == {"avg": 4.0, "noted": 10}
    assert page["water"]["streak"] == 2 and page["water"]["held"] == 3 and page["water"]["avg"] == glasses
    assert page["links"][0]["key"] == "mood" and [g["avg"] for g in page["links"][0]["groups"]] == [5.0, 3.0]
    life.set_water(db, program, date(2026, 12, 20), glasses, now)       # today counts once it is reached
    assert life.history(db, config, program, now, 30)["water"]["streak"] == 3

"""Calendrier page: calendars and events (repeats, one occurrence deleted), to-dos (lists, repeat, stats),
habits added from the page (as configuration changes) with their streaks, the journal, alerts, the API."""
from datetime import date, datetime, timedelta

import pytest
import yaml

from core import agenda, overrides, review
from core.calendar_source import Event
from core.config import load_config
from core.db import Database
from core.home import EXAMPLE_HOME
from core.program import load_program
from server.coach import PARIS

CONFIG_DIR = EXAMPLE_HOME / "config"
DAY = date(2026, 12, 15)          # a Tuesday
NOW = datetime(2026, 12, 15, 14, 0, tzinfo=PARIS)


def at(day: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=PARIS)


def docs():
    return {name: yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8")) for name in overrides.FILES}


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "db.sqlite")
    review.start_review_mode(db, date(2026, 12, 1))
    config = load_config(CONFIG_DIR, db=db)
    agenda.ensure_calendars(db, config, NOW)
    agenda.ensure_lists(db, NOW)
    return db, config


def program(db):
    return load_program(CONFIG_DIR, db=db)


def test_calendars_from_the_snapshot_and_local(setup):
    db, config = setup
    db.replace_events(DAY, DAY, [Event("a", "Perso", "Dentiste", at(DAY, "17:00"), at(DAY, "17:30"), "", False, "icloud")])
    agenda.ensure_calendars(db, config, NOW)
    cals = {c["name"]: c for c in agenda.calendars(db)}
    assert cals["Eterland"]["editable"] and not cals["Perso"]["editable"]
    with pytest.raises(agenda.AgendaError):
        agenda.delete_calendar(db, cals["Perso"]["id"], NOW)
    agenda.update_calendar(db, cals["Perso"]["id"], NOW, hidden=True)
    assert agenda.events(db, DAY, DAY) == []
    assert len(agenda.events(db, DAY, DAY, include_hidden=True)) == 1


def test_repeating_event_and_one_occurrence_deleted(setup):
    db, config = setup
    eid = agenda.add_event(db, config, NOW, title="Course", day="2026-12-01", start="07:00", end="07:45",
                           repeat="weekly")["id"]
    found = agenda.events(db, date(2026, 12, 1), date(2026, 12, 31))
    assert [e["date"] for e in found] == ["2026-12-01", "2026-12-08", "2026-12-15", "2026-12-22", "2026-12-29"]
    agenda.delete_event(db, NOW, eid, only="2026-12-15")
    assert "2026-12-15" not in [e["date"] for e in agenda.events(db, date(2026, 12, 1), date(2026, 12, 31))]
    monthly = agenda.occurrences(date(2026, 1, 31), "monthly", date(2026, 2, 1), date(2026, 4, 30))
    assert monthly == [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    agenda.delete_event(db, NOW, eid)
    assert agenda.events(db, date(2026, 12, 1), date(2026, 12, 31)) == []


def test_all_day_and_multi_day_event(setup):
    db, config = setup
    agenda.add_event(db, config, NOW, title="Vacances", day="2026-12-20", end_day="2026-12-23", all_day=True)
    e = agenda.events(db, date(2026, 12, 21), date(2026, 12, 21))
    assert e and e[0]["all_day"] and e[0]["end"].startswith("2026-12-24")


def test_todo_repeat_spawns_the_next_one_and_stats(setup):
    db, config = setup
    tid = agenda.add_task(db, NOW, title="Sortir les poubelles", due_date="2026-12-15", due_time="20:00",
                          repeat="weekly")["id"]
    agenda.set_task_done(db, NOW, tid, True)
    open_tasks = [t for t in agenda.tasks(db, NOW) if not t["done"]]
    assert open_tasks[0]["due_date"] == "2026-12-22"
    stats = agenda.task_stats(db, NOW)
    assert stats["done_week"] == 1 and stats["streak"] == 1 and stats["on_time"] == 100


def test_todo_lists_delete_moves_open_to_inbox(setup):
    db, config = setup
    lid = agenda.add_list(db, "Courses", None, NOW)["id"]
    agenda.add_task(db, NOW, title="Skyr", list_id=lid)
    agenda.delete_list(db, lid, NOW)
    inbox = next(l for l in agenda.lists(db) if l["inbox"])
    assert agenda.tasks(db, NOW)[0]["list_id"] == inbox["id"]


def test_habit_added_from_the_page_and_streaks(setup):
    db, config = setup
    added = agenda.add_habit(db, docs(), program(db), NOW, label="Lecture 20 min", weekdays=["mon", "tue", "wed", "thu", "fri"])
    key = added["id"]
    assert key == "lecture_20_min"
    p = program(db)
    assert review.habits_config(p)[key]["per_week"] == 5
    for back in range(1, 6):
        d = DAY - timedelta(days=back)
        if d.weekday() < 5:
            agenda.log_habit(db, p, NOW, key, d, True)
    h = next(h for h in agenda.habits(db, p, NOW) if h["id"] == key)
    assert h["streak"] == 3 and h["done"] is None          # Mon + Fri + Thu (weekend skipped), today not said yet
    stats = agenda.habit_stats(db, p, NOW, key)
    assert stats["best"] >= 3 and stats["total"] == 3
    agenda.delete_habit(db, docs(), p, NOW, key)
    assert key not in review.habits_config(program(db))


def test_journal_entry_streak_and_memories(setup):
    db, config = setup
    agenda.save_journal(db, NOW, DAY - timedelta(days=7), text="Une bonne semaine", mood=4)
    agenda.save_journal(db, NOW, DAY - timedelta(days=1), gratitude=["soleil", "", ""])
    agenda.save_journal(db, NOW, DAY, text="Journée calme", highlight="Séance au top")
    day = agenda.journal_day(db, NOW, DAY)
    assert day["text"] == "Journée calme" and day["memories"][0]["label"] == "Il y a une semaine"
    assert agenda.journal_stats(db, NOW)["streak"] == 2
    assert db.life_marks(DAY.isoformat())[(DAY.isoformat(), "note")] == "Journée calme"   # the Life note


def test_alerts_once(setup):
    db, config = setup
    agenda.add_task(db, NOW, title="Appeler maman", due_date="2026-12-15", due_time="13:55")
    agenda.add_event(db, config, NOW, title="Réunion", day="2026-12-15", start="14:10", end="15:00", alert_min=15)
    first = agenda.due_alerts(db, NOW)
    assert {a["kind"] for a in first} == {"task", "event"}
    assert agenda.due_alerts(db, NOW) == []


def test_api(tmp_path):
    from fastapi.testclient import TestClient
    from server.app import create_app
    from server.auth import PasswordFile
    from server.coach import CoachClient
    from server.life import LifeService
    from server.store import WebStore

    db = Database(tmp_path / "db.sqlite")
    service = LifeService(db, CONFIG_DIR, clock=lambda: NOW)
    passwords = PasswordFile(tmp_path / "auth.json")
    passwords.set("pw")
    (tmp_path / "dist").mkdir()
    app = create_app(WebStore(tmp_path / "db.sqlite"), passwords, CoachClient(key=""), dist=tmp_path / "dist", life=service)
    client = TestClient(app, base_url="https://testserver")
    assert client.post("/api/login", json={"password": "pw"}).status_code == 200
    data = client.get("/api/agenda", params={"first": "2026-12-01", "last": "2026-12-31"}).json()
    cal = next(c for c in data["calendars"] if c["editable"])
    assert client.post("/api/agenda/events", json={"title": "Ciné", "day": "2026-12-18", "start": "20:00", "end": "22:00",
                                                   "calendar_id": cal["id"]}).status_code == 200
    assert client.post("/api/agenda/calendars", json={"name": "Sport"}).status_code == 200
    page = client.post("/api/agenda/tasks", json={"title": "Réviser", "due_date": "2026-12-16"}).json()
    task = next(t for t in page["tasks"] if t["title"] == "Réviser")
    page = client.patch(f"/api/agenda/tasks/{task['id']}", json={"done": True}).json()
    assert next(t for t in page["tasks"] if t["id"] == task["id"])["done"]
    page = client.post("/api/agenda/habits", json={"label": "Méditation"}).json()
    assert any(h["label"] == "Méditation" for h in page["habits"])
    assert client.post("/api/agenda/habits/meditation/log", json={"done": True}).status_code == 200
    assert client.get("/api/agenda/habits/meditation/stats").json()["total"] == 1
    assert client.put("/api/agenda/journal/2026-12-15", json={"text": "ok", "mood": 4}).json()["stats"]["entries"] == 1
    overview = client.get("/api/agenda/overview").json()
    assert overview["habits_today"]["done"] >= 1 and overview["journal"]["today"]
    assert client.get("/api/agenda/day", params={"day": "2026-12-18"}).json()["events"][0]["title"] == "Ciné"
    assert client.post("/api/agenda/presets/life", json={"name": "Matin", "modules": [{"id": "eau"}]}).json()["presets"]
    assert client.put("/api/journal/2026-12-15", json={}).status_code in (404, 405)

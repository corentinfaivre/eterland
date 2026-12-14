"""Phase 4: training program, Hevy (API + CSV), workout cards, rotation and Coach tools."""
from core.home import EXAMPLE_HOME
import asyncio
import importlib
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import httpx
import pytest

from core.config import load_config
from core.db import Database
from core.hevy import HevyClient, parse_csv, sync, workout_from_api
from core.planner import build_day_plan, plan_day
from core.program import load_program
from core.training import (advance_rotation, detect_session, ingest, load_training, next_session, suggestion)
from core.views import session_view, workout_view
from tests.test_phase32 import check

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config", enable_all=True)
PROGRAM = load_program(EXAMPLE_HOME / "config")
TRAINING = load_training(PROGRAM)
TZ = CONFIG.settings.timezone
NOW = datetime(2026, 12, 4, 19, 0, tzinfo=TZ)

CSV = '''"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"
"Afternoon workout 💪","Dec 3, 2026, 12:57 PM","Dec 3, 2026, 1:52 PM","","Lat Pulldown (Cable)",,"",0,"normal",52,10,,,
"Afternoon workout 💪","Dec 3, 2026, 12:57 PM","Dec 3, 2026, 1:52 PM","","Lat Pulldown (Cable)",,"",1,"normal",52,10,,,
"Afternoon workout 💪","Dec 3, 2026, 12:57 PM","Dec 3, 2026, 1:52 PM","","Hammer Curl (Dumbbell)",,"",0,"normal",10,10,,,
"Morning workout ☀️","Dec 1, 2026, 10:14 AM","Dec 1, 2026, 11:11 AM","","Bench Press (Dumbbell)",,"",0,"warmup",12,10,,,
"Morning workout ☀️","Dec 1, 2026, 10:14 AM","Dec 1, 2026, 11:11 AM","","Bench Press (Dumbbell)",,"",1,"normal",24,10,,,
"Morning workout ☀️","Dec 1, 2026, 10:14 AM","Dec 1, 2026, 11:11 AM","","Bench Press (Dumbbell)",,"",2,"normal",24,10,,,
"Morning workout ☀️","Dec 1, 2026, 10:14 AM","Dec 1, 2026, 11:11 AM","","Bench Press (Dumbbell)",,"",3,"normal",24,10,,,
"Morning workout ☀️","Dec 1, 2026, 10:14 AM","Dec 1, 2026, 11:11 AM","","Butterfly (Pec Deck)",,"",0,"normal",59,10,,,
'''


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    database.set_state("gym_rotation", json.dumps(TRAINING.rotation))
    return database


def api_workout(workout_id="w1", start="2026-12-04T16:00:00Z", routine_id=None, title="Upper A", updated="1"):
    return {"id": workout_id, "title": title, "routine_id": routine_id, "start_time": start,
            "end_time": "2026-12-04T17:05:00Z", "updated_at": updated, "exercises": [
                {"index": 0, "title": "Bench Press (Dumbbell)", "exercise_template_id": "X",
                 "sets": [{"type": "warmup", "weight_kg": 12, "reps": 10}] +
                         [{"type": "normal", "weight_kg": 24, "reps": r} for r in (10, 9, 8)]},
                {"index": 1, "title": "Pull Up (Weighted)", "sets": [{"type": "normal", "weight_kg": 5, "reps": 8}]}]}


def test_rest_format_and_weekdays(db):
    from core.training import fmt_rest
    assert [fmt_rest(180), fmt_rest(150), fmt_rest(45), fmt_rest(120, "après les 2 bras")] == [
        "3 min", "2 min 30", "45 s", "2 min (après les 2 bras)"]
    tuesday, wednesday = date(2026, 12, 8), date(2026, 12, 9)
    for day in (tuesday, wednesday):
        plan_day(db, CONFIG, day, datetime.combine(day, time(0, 5), tzinfo=TZ))
    ids = {d: {i["reminder_id"] for i in db.items_for_date(d.isoformat())} for d in (tuesday, wednesday)}
    assert "neck_home" in ids[tuesday] and "neck_home" not in ids[wednesday]


def test_program_loads():
    assert list(TRAINING.sessions) == TRAINING.rotation == ["Upper A", "Lower A", "Upper B", "Lower B"]
    assert [TRAINING.by_id[k].name for k in TRAINING.key_lifts] == [
        "Développé couché haltères", "Tractions lestées", "Squat barre"]
    assert TRAINING.by_id["db_bench"].scheme == "3 × 6–10"
    assert TRAINING.by_id["bulgarian_split_squat"].scheme == "2 × 8–12 /côté"
    assert TRAINING.exercise_for_title("bench press (dumbbell)").id == "db_bench"
    assert PROGRAM.raw["daily"]["kcal"] == [3000, 3300]


def test_csv_import_is_idempotent_and_skips_side_effects_for_history(db):
    workouts = parse_csv(CSV, TZ)
    assert [w["start"].isoformat() for w in workouts] == ["2026-12-03T12:57:00+01:00", "2026-12-01T10:14:00+01:00"]
    bench = workouts[1]["exercises"][0]
    assert len(bench["sets"]) == 4 and bench["sets"][0]["type"] == "warmup"
    added = ingest(db, TRAINING, workouts, NOW)
    assert len(added) == 2
    assert added[1]["session"] is None  # pull + hammer curl: outside the program
    assert next_session(db, TRAINING) == "Upper A"  # rotation untouched by off-program workouts
    assert ingest(db, TRAINING, parse_csv(CSV, TZ), NOW) == []
    with pytest.raises(ValueError):
        parse_csv("a,b\n1,2\n", TZ)


def test_progression_rule(db):
    ingest(db, TRAINING, parse_csv(CSV, TZ), NOW)
    _, last = db.last_sets("db_bench")
    assert suggestion(TRAINING.by_id["db_bench"], last, 2) == "↑ 26 kg · 6+ reps"  # 3 × 10 at 24 kg, warm-up ignored
    workout = workout_from_api(api_workout(), TZ)
    ingest(db, TRAINING, [workout], NOW)
    _, last = db.last_sets("db_bench")
    assert suggestion(TRAINING.by_id["db_bench"], last, 2) == "24 × 10·10·10 (min 10·9·9)"   # aim: +1 per set, lagging sets up to the best; min +1 on the weakest
    pull = [{"set_type": "normal", "weight_kg": None, "reps": r} for r in (8, 7, 6)]
    assert suggestion(TRAINING.by_id["weighted_pullup"], pull, 2) == "PDC × 9·8·8 (min 8·7·7)"
    short = [{"set_type": "normal", "weight_kg": 59, "reps": 10}, {"set_type": "normal", "weight_kg": 52, "reps": 9}]
    assert suggestion(TRAINING.by_id["pec_deck"], short, 2) == "59 × 11·11 (min 10·11)"  # missing set filled, then +1


def test_hevy_sync_routine_detection_rotation_and_twins(db):
    db.set_state("hevy_routines", json.dumps({"r-lower-a": "Lower A"}))
    # A photo log of the same session first, then the Hevy version: Hevy wins, no double count
    photo = {"id": "photo:2026-12-04:1", "source": "photo", "title": "Lower A", "session": "Lower A",
             "start": datetime(2026, 12, 4, 12, 0, tzinfo=TZ), "end": None, "routine_id": None, "updated_at": None,
             "exercises": [{"title": "Squat barre", "sets": [{"weight_kg": 60, "reps": 8}]}]}
    assert ingest(db, TRAINING, [photo], NOW)[0]["session"] == "Lower A"
    assert next_session(db, TRAINING) == "Upper B"
    pages = {1: {"page": 1, "page_count": 2, "events": [
                {"type": "updated", "workout": api_workout("w2", routine_id="r-lower-a", title="Jambes")}]},
             2: {"page": 2, "page_count": 2, "events": [{"type": "deleted", "id": "gone"}]}}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["api-key"] == "k"
        assert request.url.path == "/v1/workouts/events"
        return httpx.Response(200, json=pages[int(request.url.params["page"])])

    client = HevyClient("k", transport=httpx.MockTransport(handler))
    added = sync(client, db, TRAINING, TZ, NOW)
    assert added == []  # replaced the photo log: not a new workout
    rows = db.workouts_between("2026-12-04", "2026-12-04")
    assert [(r["id"], r["session"], r["source"]) for r in rows] == [("w2", "Lower A", "hevy")]
    assert next_session(db, TRAINING) == "Upper B"
    assert db.get_state("hevy_synced_at").endswith("Z")


def test_new_workout_closes_gym_done_and_moves_rotation(db):
    saturday = date(2026, 12, 5)
    plan_day(db, CONFIG, saturday, datetime.combine(saturday, time(0, 5), tzinfo=TZ))
    plan = build_day_plan(db, CONFIG, saturday)
    assert plan.context["gym_session"] == " (Upper A)"  # template day: next session of the rotation
    texts = {i["reminder_id"]: i for i in db.items_for_date(saturday.isoformat())}
    assert texts["gym_card"]["expects"] == "session" and "(Upper A)" in texts["gym_done"]["text"]
    now = datetime.combine(saturday, time(11, 20), tzinfo=TZ)
    workout = workout_from_api(api_workout("w3", start="2026-12-05T09:00:00Z"), TZ)
    assert detect_session(TRAINING, workout, {}) == "Upper A"  # title of the routine
    ingest(db, TRAINING, [workout], now)
    item = next(i for i in db.items_for_date(saturday.isoformat()) if i["reminder_id"] == "gym_done")
    assert item["status"] == "done" and next_session(db, TRAINING) == "Lower A"
    assert not advance_rotation(db, TRAINING, saturday.isoformat(), None)  # the button does not move it again


def test_views(db):
    ingest(db, TRAINING, parse_csv(CSV, TZ), NOW)
    for name in TRAINING.sessions:
        check(session_view(db, TRAINING, name, NOW.date(), is_next=name == "Upper A"))
    card = session_view(db, TRAINING, "Upper A", NOW.date())
    assert "24 × 10·10·10" in card.html and "↑ 26 kg" in card.html and "⭐" in card.html
    assert "Si la machine est prise" in card.html and "➕" not in card.html  # final program: no supersets
    assert "3 × 6–10<i> · 3 min</i>" in card.html and "~1h15" in card.html
    squat = session_view(db, TRAINING, "Lower A", NOW.date())
    assert "3–4 min" in squat.html and "2 min 30" not in squat.text.split("\n")[2]
    summary = workout_view(db, TRAINING, "csv:2026-12-03T12:57")
    check(summary)
    assert "hors programme" in summary.html and "Tirage vertical" in summary.html


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    monkeypatch.setattr(server, "now", lambda: NOW)
    return server


def test_coach_tools(mcp):
    session = mcp.get_session()
    assert session["session"] == "Upper A" and session["exercises"][0]["last"] is None
    result = mcp.log_workout("2026-12-04", [
        {"name": "Développé couché haltères", "sets": [{"weight_kg": 24, "reps": 10}] * 3},
        {"name": "Tractions lestées", "sets": [{"weight_kg": 0, "reps": 8}]},
        {"name": "Truc inconnu", "sets": [{"weight_kg": 5, "reps": 12}]}], session="upper a", start="17:00")
    assert result["ok"] and result["session"] == "Upper A" and result["next_session"] == "Lower A"
    assert result["not_recognised"] == ["Truc inconnu"]
    assert mcp.get_session("Upper A")["exercises"][0]["target"] == "↑ 26 kg · 6+ reps"
    listed = mcp.list_workouts(3)["workouts"]
    assert listed[0]["exercises"][0] == {"name": "Développé couché haltères", "sets": "24 × 10·10·10"}
    stats = mcp.get_training_stats(4)
    assert stats["key_lifts"]["Développé couché haltères"][0]["e1rm"] == 32.0
    assert mcp.delete_workout(result["workout_id"])["ok"]
    assert mcp.get_session("nope")["error"]
    names = {t.name for t in asyncio.run(mcp.server.list_tools())}
    assert {"get_session", "log_workout", "list_workouts", "get_training_stats", "delete_workout"} <= names


def test_session_card_is_sent_alone(db):
    from core.dispatcher import Dispatcher
    from tests.test_core import FakeTelegram
    saturday = date(2026, 12, 5)
    plan_day(db, CONFIG, saturday, datetime.combine(saturday, time(0, 5), tzinfo=TZ))
    tg = FakeTelegram()
    asyncio.run(Dispatcher(db, CONFIG, tg, None).tick(datetime.combine(saturday, time(9, 50), tzinfo=TZ)))
    groups = [call[0] for call in tg.sent]
    assert ["gym_card"] in groups
    card = next(i for i in db.items_for_date(saturday.isoformat()) if i["reminder_id"] == "gym_card")
    assert card["status"] == "info"


def test_meal_gap_counts_the_whole_slot(mcp):
    first = mcp.log_meal("dinner", "Galette complète", 450, 550, 30)
    assert first["kcal_gap"] == 400 and first["suggest_topup"]
    second = mcp.log_meal("dinner", "2e galette", 500, 650, 30)
    assert second["slot_entries"] == 2 and second["slot_kcal_total"] == [950, 1200]
    assert second["kcal_gap"] == 0 and not second["suggest_topup"]
    assert second["day"]["per_slot"]["dinner"]["kcal"] == [950, 1200]
    after = mcp.delete_meal(first["meal_id"])
    assert after["slot_kcal_total"] == [500, 650] and after["kcal_gap"] == 325
    assert mcp.update_meal(second["meal_id"], 700, 600, 30)["error"]
    assert mcp.update_meal(second["meal_id"], 900, 1000, 40)["kcal_gap"] == 0


def test_evening_prep_follows_tomorrow(db):
    texts = {}
    for day in (date(2026, 12, 4), date(2026, 12, 5), date(2026, 12, 6)):  # Fri, Sat, Sun
        plan_day(db, CONFIG, day, datetime.combine(day, time(0, 5), tzinfo=TZ))
        texts[day.weekday()] = next((i["text"] for i in db.items_for_date(day.isoformat())
                                     if i["reminder_id"] == "evening_prep_bag"), None)
    assert texts[4] == "🎒 Pour demain : sac de salle + 2e gourde"       # Saturday: gym only
    assert texts[5] is None                                              # Sunday: nothing
    assert texts[6].startswith("🎒 Pour demain : sac de cours")           # Monday: classes

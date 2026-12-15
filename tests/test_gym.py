"""Salle page: catalog, Hevy import, live session, stats, plans and the API."""
import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from core import gym
from core.db import Database
from core.home import EXAMPLE_HOME
from core.program import load_program
from core.training import load_training, next_session
from server.app import create_app
from server.auth import PasswordFile
from server.coach import PARIS, CoachClient
from server.life import LifeService
from server.store import WebStore

CONFIG_DIR = EXAMPLE_HOME / "config"
NOW = datetime(2026, 12, 15, 18, 30, tzinfo=PARIS)
PASSWORD = "correct horse battery"
CSV = """"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Bench Press (Dumbbell)",,"banc 3",0,"warmup",12,10,,,
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Bench Press (Dumbbell)",,"banc 3",1,"normal",24,10,,,
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Bench Press (Dumbbell)",,"banc 3",2,"normal",24,9,,,
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Lateral Raise (Cable)",0,,0,"normal",6,15,,,
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Triceps Rope Pushdown",0,,0,"normal",25,12,,,
"Upper A","8 Dec 2026, 17:40","8 Dec 2026, 18:50","Bonne séance","Zercher Carry Thing",,,0,"normal",30,8,,,
"""


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "db.sqlite")
    program = load_program(CONFIG_DIR, db=db)
    return db, program, load_training(program), gym.load_catalog(db)


def test_catalog_covers_the_example_program():
    catalog = gym.load_catalog()
    program = load_program(CONFIG_DIR)
    training = load_training(program)
    for exercises in training.sessions.values():
        for e in exercises:
            assert not gym.program_ref(catalog, e).startswith("x_"), e.name
    for plan in program.raw["training"]["plans"].values():
        for spec in (plan.get("sessions") or {}).values():
            for e in spec["exercises"]:
                assert not gym._ref_of(catalog, e).startswith("x_"), e["name"]
    for entry in catalog.entries:
        assert set(entry.primary + entry.secondary) <= set(gym.MUSCLES), entry.id
        assert entry.equipment in gym.EQUIPMENT, entry.id


def test_unknown_titles_get_guessed_muscles():
    assert gym.guess("Cable Curl Thing").primary == ("biceps",)
    assert gym.guess("Développé militaire barre").primary == ("front_delts",)
    assert gym.guess("Leg Curl (Band)").primary == ("hamstrings",)
    assert gym.guess("Something odd").primary == ("other",)


def test_hevy_import_keeps_notes_supersets_and_links_the_catalog(setup):
    db, _, training, catalog = setup
    assert gym.import_csv(db, catalog, training, CSV, PARIS, NOW) == {"read": 1, "added": 1}
    row = db.conn.execute("SELECT * FROM workouts").fetchone()
    assert row["note"] == "Bonne séance"
    sets = db.workout_sets(row["id"])
    assert {s["exercise_ref"] for s in sets} == {"bench_db", "lateral_cable", "rope_pushdown", "x_zercher_carry_thing"}
    assert [s["superset"] for s in sets if s["exercise_ref"] == "lateral_cable"] == [0]
    assert sets[0]["exercise_note"] == "banc 3"
    catalog = gym.load_catalog(db)
    assert "x_zercher_carry_thing" in catalog.by_id               # unknown title kept as a custom exercise
    info = gym.exercise_info(db, catalog, training, "bench_db")
    assert [(s["kg"], s["reps"]) for s in info["previous"] if s["type"] == "normal"] == [(24, 10), (24, 9)]
    assert info["target"]["text"] == "24 × 10·10·10 (min 10·9·10)"   # the program's double progression
    assert info["rest"] == 180


def test_muscle_sets_count_primary_and_half_secondary(setup):
    db, _, training, catalog = setup
    gym.import_csv(db, catalog, training, CSV, PARIS, NOW)
    sets = gym.muscle_sets(db, gym.load_catalog(db), "2026-12-08", "2026-12-08")
    assert sets["chest"] == 2                 # 2 working sets, the warm-up is left out
    assert sets["triceps"] == 1 + 1           # rope pushdown + half of each bench set
    assert gym.level(0) == 0 and gym.level(3) == 1 and gym.level(12) == 3 and gym.level(25) == 4


def test_live_session_is_saved_finished_and_moves_the_rotation(setup):
    db, _, training, catalog = setup
    gym.import_csv(db, catalog, training, CSV, PARIS, NOW)   # a week old: history, the rotation stays
    catalog = gym.load_catalog(db)
    first = next_session(db, training)
    live = gym.start_live(db, catalog, training, first, NOW - timedelta(minutes=70))
    assert gym.get_live(db)["session"] == first
    assert len(live["exercises"]) == len(training.sessions[first])
    with pytest.raises(gym.GymError):
        gym.finish_live(db, catalog, training, NOW, None, None)          # nothing ticked
    bench = next(e for e in live["exercises"] if e["ref"] == "bench_db")
    for s in bench["sets"]:
        s.update(kg=26, reps=8, done=True)
    gym.save_live(db, live)
    summary = gym.finish_live(db, catalog, training, NOW, "Upper A du soir", "fatigué")
    assert gym.get_live(db) is None
    assert summary["title"] == "Upper A du soir" and summary["note"] == "fatigué"
    assert summary["sets"] == 3 and summary["volume"] == 3 * 26 * 8 and summary["minutes"] == 70
    assert summary["records"] and summary["records"][0]["name"] == "Développé couché haltères"
    assert next_session(db, training) != first
    page = gym.overview(db, catalog, training, load_program(CONFIG_DIR, db=db).raw, NOW.date(), NOW)
    assert page["this_week"]["sessions"] == 1 and page["total"] == 2


def test_plans_and_switching_frequency(setup):
    db, program, training, catalog = setup
    data = gym.plans(catalog, training, program.raw)
    assert data["current"] == 4 and [p["n"] for p in data["plans"]] == [3, 4, 5]
    three = data["plans"][0]
    assert three["rotation"] == ["Full A", "Full B", "Full C"]
    assert sum(1 for d in three["week"] if d["session"]) == 3
    assert three["muscles"]["chest"] > 0
    docs = {name: __import__("yaml").safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
            for name in ("program", "settings")}
    gym.adopt_plan(db, docs, program.raw, 3, NOW)
    program = load_program(CONFIG_DIR, db=db)
    training = load_training(program)
    assert training.rotation == ["Full A", "Full B", "Full C"]
    assert program.raw["training"]["sessions_per_week"] == 3
    assert next_session(db, training) == "Full A"
    assert gym.plans(catalog, training, program.raw)["current"] == 3
    with pytest.raises(gym.GymError):
        gym.adopt_plan(db, docs, program.raw, 6, NOW)


def test_feel_marks_and_stats(setup):
    db, program, training, catalog = setup
    gym.import_csv(db, catalog, training, CSV, PARIS, NOW)
    catalog = gym.load_catalog(db)
    live = gym.start_live(db, catalog, training, None, NOW - timedelta(minutes=50))
    live["exercises"].append({"uid": "a", "ref": "bench_db", "name": "x", "rest": 120, "note": "", "superset": None,
                              "sets": [{"uid": "s", "type": "normal", "kg": 26, "reps": 8, "done": True}]})
    gym.save_live(db, live)
    done = gym.finish_live(db, catalog, training, NOW, None, None, rating=4, energy=2)
    assert done["rating"] == 4 and done["energy"] == 2
    with pytest.raises(gym.GymError):
        gym.update_workout(db, catalog, done["id"], {"rating": 9})
    edited = gym.update_workout(db, catalog, done["id"], {"energy": 5, "note": "en forme"})
    assert edited["rating"] == 4 and edited["energy"] == 5 and edited["note"] == "en forme"

    gym.add_mark(db, "2026-12-01", "start", "", NOW)
    with pytest.raises(gym.GymError):
        gym.add_mark(db, "hier", "start", "", NOW)
    data = gym.stats(db, catalog, training, program.raw, NOW.date(), "30")
    assert data["totals"]["sessions"] == 2 and data["totals"]["rating"] == 4
    assert data["marks"][0]["label"] == "Début"
    assert data["groups"]["now"]["Pectoraux"] > 0 and data["groups"]["before"]["Pectoraux"] == 0
    assert data["streak"]["since"] == 0 and data["streak"]["best"] >= 0
    assert data["sessions"][-1]["energy"] == 5
    assert gym.stats(db, catalog, training, program.raw, NOW.date(), "all")["first"] == "2026-12-08"
    with pytest.raises(gym.GymError):
        gym.stats(db, catalog, training, program.raw, NOW.date(), "7000")
    page = gym.overview(db, catalog, training, program.raw, NOW.date(), NOW)
    assert page["week"]["days"][1]["minutes"] == 50 and page["week"]["target"] > 0
    series = gym.exercise_history(db, catalog, training, "bench_db")["series"]
    assert series[-1]["kgs"] == [26] and series[0]["kgs"] == [24, 24]


# ---------------------------------------------------------------------- API
@pytest.fixture
def api(tmp_path):
    store = WebStore(tmp_path / "db.sqlite")
    passwords = PasswordFile(tmp_path / "web_auth.json")
    passwords.set(PASSWORD)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        body = 'data: {"choices": [{"delta": {"content": "Vise 26 kg"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})

    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(handler))
    service = LifeService(Database(tmp_path / "db.sqlite"), CONFIG_DIR, clock=lambda: NOW)
    client = TestClient(create_app(store, passwords, coach, dist=dist, life=service), base_url="https://testserver")
    return client, seen


def test_api_flow(api):
    client, seen = api
    assert client.get("/api/gym").status_code == 401
    client.post("/api/login", json={"password": PASSWORD})
    assert client.post("/api/gym/import", content=CSV.encode(), headers={"content-type": "text/csv"}).json()["added"] == 1
    page = client.get("/api/gym").json()
    assert page["total"] == 1 and page["next"]["name"] == "Upper A" and page["live"] is None
    catalog = client.get("/api/gym/catalog").json()
    assert next(e for e in catalog["exercises"] if e["id"] == "bench_db")["count"] == 1
    assert client.get("/api/gym/exercises/bench_db").json()["records"]["heaviest"] == 24
    assert client.get("/api/gym/exercises/nope").status_code == 404

    live = client.post("/api/gym/live", json={"session": None}).json()["live"]
    assert client.post("/api/gym/live", json={}).status_code == 409
    live["exercises"].append({"uid": "a", "ref": "bench_db", "name": "Développé couché haltères", "rest": 180, "note": "",
                              "superset": None, "sets": [{"uid": "s", "type": "normal", "kg": 26, "reps": 6, "done": True}]})
    assert client.put("/api/gym/live", json=live).json() == {"ok": True}
    assert client.get("/api/gym/live").json()["live"]["exercises"][0]["sets"][0]["kg"] == 26
    assert client.get("/api/gym/stats?span=90").json()["totals"]["sessions"] == 1
    mark = client.post("/api/gym/marks", json={"date": "2026-12-10", "kind": "program", "label": "Programme 4 jours"}).json()
    assert client.get("/api/gym").json()["marks"][0]["id"] == mark["id"]
    assert client.delete(f"/api/gym/marks/{mark['id']}").json() == {"ok": True}
    first = client.get("/api/gym/workouts").json()[0]["id"]
    assert client.put(f"/api/gym/workouts/{first}", json={"rating": 5}).json()["rating"] == 5
    info = client.get("/api/gym/info?refs=bench_db").json()["bench_db"]
    assert info["previous_date"] == "2026-12-08"

    answer = client.post("/api/gym/coach", json={"text": "Quel poids ?"})
    assert "Vise 26 kg" in answer.text
    assert seen[0]["messages"][0]["content"].startswith("[Page Salle] Séance en cours")

    done = client.post("/api/gym/live/finish", json={"title": "Libre"}).json()
    assert done["title"] == "Libre" and done["sets"] == 1
    history = client.get("/api/gym/workouts").json()
    assert [w["title"] for w in history] == ["Libre", "Upper A"]
    assert client.get(f"/api/gym/workouts/{history[0]['id']}").json()["exercises"][0]["ref"] == "bench_db"
    assert client.delete(f"/api/gym/workouts/{history[0]['id']}").json() == {"ok": True}
    plans = client.post("/api/gym/plans/5").json()
    assert plans["current"] == 5 and "Épaules & bras" in plans["plans"][-1]["sessions"]

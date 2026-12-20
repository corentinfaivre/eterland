import base64
from datetime import date, datetime

import pytest

from core import bodylog, meditation
from core.db import Database

NOW = datetime(2026, 12, 22, 8, 0)
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


def test_measures_photos_and_weight(tmp_path):
    db = Database(tmp_path / "e.db")
    bodylog.save_measures(db, "2026-12-01", {"waist": 80, "arm": 33.5}, NOW)
    bodylog.save_measures(db, "2026-12-22", {"waist": 79.2, "arm": None}, NOW)
    with pytest.raises(bodylog.BodyError):
        bodylog.save_measures(db, "2026-12-22", {"nose": 3}, NOW)
    with pytest.raises(bodylog.BodyError):
        bodylog.save_measures(db, "2026-12-22", {"waist": 900}, NOW)
    db.log_weight("2026-11-20", 70.0, NOW)
    db.log_weight("2026-12-22", 71.4, NOW)
    bodylog.set_height(db, 180)
    pid = bodylog.save_photo(db, "2026-12-22", "front", PNG, NOW)
    with pytest.raises(bodylog.BodyError):
        bodylog.save_photo(db, "2026-12-22", "front", "not a photo", NOW)
    data = bodylog.overview(db, date(2026, 12, 22), bodylog.height(db))
    waist = next(m for m in data["measures"] if m["key"] == "waist")
    assert waist["first"]["cm"] == 80 and waist["last"]["cm"] == 79.2
    arm = next(m for m in data["measures"] if m["key"] == "arm")
    assert arm["last"]["date"] == "2026-12-01"
    assert data["weight"]["kg"] == 71.4 and data["weight_month_delta"] == 1.4 and data["bmi"] == 22.0
    assert data["photos"][0]["id"] == pid and bodylog.photo(db, pid)[0] == "image/png"
    bodylog.delete_photo(db, pid)
    assert bodylog.photo(db, pid) is None


def test_meditation_streak_week_and_habit(tmp_path):
    db = Database(tmp_path / "e.db")
    for day in ("2026-12-19", "2026-12-20", "2026-12-21"):
        meditation.save(db, day, "coherence", 300, NOW, 2, 4, habits={"meditation": {}})
    meditation.save(db, "2026-12-22", "box", 240, NOW)
    with pytest.raises(meditation.MeditationError):
        meditation.save(db, "2026-12-22", "nope", 240, NOW)
    data = meditation.overview(db, date(2026, 12, 22))
    assert data["streak"] == 4 and data["done_today"] and data["count"] == 4
    assert data["week_minutes"] == 9 and data["mood_lift"] == 2.0
    assert meditation.overview(db, date(2026, 12, 23))["streak"] == 4      # today still open
    assert meditation.overview(db, date(2026, 12, 24))["streak"] == 0
    assert {r["habit"] for r in db.habits_between("2026-12-19", "2026-12-21") if r["done"]} == {"meditation"}


def test_health_tabs_api(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    client, _ = tn.api.__wrapped__(tmp_path, monkeypatch)
    r = client.post("/api/health/corps", json={"values": {"waist": 81}, "weight": 72.3, "height": 178})
    assert r.status_code == 200 and r.json()["weight"]["kg"] == 72.3 and r.json()["bmi"]
    r = client.post("/api/health/photos", json={"pose": "side", "photo": PNG})
    pid = r.json()["photos"][0]["id"]
    assert client.get(f"/api/health/photos/{pid}").content.startswith(b"\x89PNG")
    r = client.post("/api/health/meditation", json={"kind": "478", "seconds": 120, "mood_before": 3, "mood_after": 4})
    assert r.status_code == 200 and r.json()["count"] == 1
    assert client.post("/api/health/meditation", json={"kind": "478", "seconds": 5}).status_code == 422


def _night(day, minutes, quality=None):
    return {"last": {"date": day, "minutes": minutes, "quality": quality}, "goal_minutes": 480,
            "month": {"avg_bed": "23:30"}}


def test_meditation_plan_and_suggestion(tmp_path):
    db = Database(tmp_path / "e.db")
    monday = date(2026, 12, 21)
    tip = meditation.suggestion(db, monday)
    assert tip["kind"] == "coherence" and tip["at"] == "07:15" and tip["why"] == "plan" and not tip["done"]
    # a short night: 4-7-8 before the usual bedtime
    tip = meditation.suggestion(db, monday, _night("2026-12-21", 340))
    assert tip["kind"] == "478" and tip["at"] == "23:15" and "5 h 40" in tip["reason"]
    # a low morning form: body scan at the planned time
    tip = meditation.suggestion(db, monday, _night("2026-12-21", 470), {"score": 42, "recent_sets": 0})
    assert tip["kind"] == "scan" and tip["at"] == "07:15" and tip["minutes"] >= 8
    tip = meditation.suggestion(db, monday, _night("2026-12-21", 470), {"score": 80, "recent_sets": 0}, gym_at="17:00")
    assert tip["kind"] == "coherence" and "17:00" in tip["reason"]
    # the program can be changed, a free day still gets a short session
    meditation.set_plan(db, {**meditation.DEFAULT_PLAN, "mon": None, "tue": {"at": "21:05", "kind": "box", "minutes": 4}})
    assert meditation.plan(db)["tue"] == {"at": "21:05", "kind": "box", "minutes": 4}
    tip = meditation.suggestion(db, monday)
    assert tip["why"] == "libre" and tip["planned"] is None
    with pytest.raises(meditation.MeditationError):
        meditation.set_plan(db, {"mon": {"at": "07:00", "kind": "yoga", "minutes": 5}})
    meditation.set_plan(db, None)
    assert meditation.plan(db) == meditation.DEFAULT_PLAN
    # days without a session: back gently; a session today marks it done
    meditation.save(db, "2026-12-16", "box", 240, NOW)
    assert meditation.suggestion(db, monday)["minutes"] == 3
    meditation.save(db, "2026-12-21", "coherence", 300, NOW)
    data = meditation.overview(db, monday)
    assert data["suggestion"]["done"] and data["week_done"] == ["2026-12-21"]


def test_meditation_notification(tmp_path):
    from core import notify
    from core.config import load_config
    from core.home import EXAMPLE_HOME
    from core.program import load_program
    from server.coach import PARIS
    db = Database(tmp_path / "n.db")
    cfg = EXAMPLE_HOME / "config"
    config, program = load_config(cfg, db=db), load_program(cfg, db=db)
    at = datetime(2026, 12, 21, 7, 20, tzinfo=PARIS)
    mine = lambda: [a for a in notify.day_alerts(db, config, program, at) if a["tag"].startswith("meditation")]  # noqa: E731
    first = mine()
    assert len(first) == 1 and "Cohérence" in first[0]["title"] and first[0]["url"] == "/#sante?t=meditation"
    assert not mine()      # once a day


def test_meditation_api_plan(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    client, _ = tn.api.__wrapped__(tmp_path, monkeypatch)
    data = client.get("/api/health/meditation").json()
    assert data["suggestion"]["label"] and data["plan"]["mon"]["kind"] == "coherence"
    r = client.post("/api/health/meditation/plan", json={"days": {**data["plan"], "sun": None}})
    assert r.status_code == 200 and r.json()["plan"]["sun"] is None
    assert client.post("/api/health/meditation/plan", json={"days": {"mon": {"at": "x", "kind": "box", "minutes": 3}}}).status_code == 422
    assert client.post("/api/health/meditation/plan", json={"days": None}).json()["plan"]["sun"]["kind"] == "free"

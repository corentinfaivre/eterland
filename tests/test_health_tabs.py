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

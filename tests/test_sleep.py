from datetime import date, datetime

import pytest

from core import sleep
from core.db import Database

NOW = datetime(2026, 12, 22, 8, 0)


def test_night_before_midnight_and_after():
    assert sleep.minutes("23:30", "07:15") == 465
    assert sleep.minutes("00:40", "08:10") == 450
    assert sleep.minutes("23h", "7h") == 480
    with pytest.raises(sleep.SleepError):
        sleep.minutes("07:00", "07:10")
    with pytest.raises(sleep.SleepError):
        sleep.minutes("25:00", "07:00")


def test_overview_averages_and_one_night_per_day(tmp_path):
    db = Database(tmp_path / "e.db")
    sleep.save(db, "2026-12-20", "23:30", "07:30", NOW, 4)
    sleep.save(db, "2026-12-21", "00:30", "07:30", NOW)
    sleep.save(db, "2026-12-22", "23:00", "07:00", NOW, 5, "réveillé une fois")
    sleep.save(db, "2026-12-22", "22:45", "7:00", NOW, 5)                 # same day: replaced
    data = sleep.overview(db, date(2026, 12, 22), 8)
    assert [n["date"] for n in data["nights"]] == ["2026-12-20", "2026-12-21", "2026-12-22"]
    assert data["logged_today"] and data["last"]["bed"] == "22:45" and data["last"]["minutes"] == 495
    assert data["month"]["avg_bed"] == "23:35"          # 23:30, 00:30, 22:45 around midnight
    assert data["week"]["avg_minutes"] == round((480 + 420 + 495) / 3)
    assert data["week"]["at_goal"] == 2 and data["month"]["avg_quality"] == 4.5
    sleep.delete(db, "2026-12-22")
    assert not sleep.overview(db, date(2026, 12, 22))["logged_today"]


def test_health_api_asks_once_a_day_then_stores(tmp_path, monkeypatch):
    import tests.test_nutrition as tn  # same app setup as the Nutrition API tests
    client, _ = tn.api.__wrapped__(tmp_path, monkeypatch)
    first = client.get("/api/health").json()["sleep"]
    assert first["ask"] is True and first["nights"] == []
    saved = client.post("/api/health/sleep", json={"bed": "23:40", "wake": "07:10", "quality": 4}).json()
    assert saved["night"]["date"] == "2026-12-12" and saved["night"]["minutes"] == 450
    assert saved["sleep"]["ask"] is False and saved["sleep"]["logged_today"]
    assert client.post("/api/health/sleep", json={"bed": "07:00", "wake": "07:05"}).status_code == 422
    assert client.delete("/api/health/sleep/2026-12-12").json()["sleep"]["ask"] is True


def test_form_score_from_sleep_and_recent_sets(tmp_path):
    from core import body
    db = Database(tmp_path / "e.db")
    today = date(2026, 12, 22)
    assert body.form_score(sleep.overview(db, today, 8), {}, today)["score"] is None   # no night yet
    sleep.save(db, "2026-12-21", "23:00", "07:00", NOW, 4)
    sleep.save(db, "2026-12-22", "23:00", "07:00", NOW, 5)
    good = body.form_score(sleep.overview(db, today, 8), {}, today)
    assert good["score"] == 100 and good["label"] == "En forme"
    tired = body.form_score(sleep.overview(db, today, 8), {"2026-12-21": 30, "2026-12-20": 15}, today)
    assert tired["score"] < good["score"] and tired["parts"]["recovery"] == 0
    sleep.save(db, "2026-12-22", "02:00", "07:00", NOW, 2)
    short = body.form_score(sleep.overview(db, today, 8), {}, today)
    assert short["parts"]["duration"] == 0 and short["score"] < 60


def test_health_api_has_the_body(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    client, _ = tn.api.__wrapped__(tmp_path, monkeypatch)
    data = client.get("/api/health").json()
    assert "form" in data["body"]
    keys = {m["key"] for m in data["body"]["muscles"]}
    assert {"chest", "quads", "lats"} <= keys and "cardio" not in keys

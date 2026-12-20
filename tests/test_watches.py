import json
from datetime import date, datetime

import pytest

from core import sleep, watches
from core.db import Database

NOW = datetime(2026, 12, 21, 9, 0)


class FakeTokens:
    def __init__(self, tokens="t1"):
        self.tokens = tokens

    def dumps(self):
        return json.dumps({"di_token": self.tokens})


class FakeGarmin:
    """Stands for garminconnect.Garmin: MFA when the e-mail says so, a few days of data."""
    calls = []

    def __init__(self, email=None, password=None, return_on_mfa=False):
        self.email, self.password = email, password
        self.client = FakeTokens()

    def login(self, tokenstore=None):
        if tokenstore:
            if "expired" in tokenstore:
                raise RuntimeError("401 Unauthorized")
            self.client = FakeTokens("t2")      # refreshed
            return None, None
        if self.password == "bad":
            raise RuntimeError("Authentication failed (401 Unauthorized)")
        if "mfa" in self.email:
            return "needs_mfa", {"cookies": "x"}
        return None, None

    def resume_login(self, state, code):
        if code != "123456":
            raise RuntimeError("Invalid MFA code")
        return None, None

    def get_sleep_data(self, d):
        FakeGarmin.calls.append(d)
        if d == "2026-12-20":
            return {}
        return {"dailySleepDTO": {"sleepTimeSeconds": 7 * 3600 + 1200, "deepSleepSeconds": 5400, "lightSleepSeconds": 13200,
                                  "remSleepSeconds": 6600, "awakeSleepSeconds": 900,
                                  "sleepStartTimestampLocal": 1766273700000,
                                  "sleepEndTimestampLocal": "2026-12-21T07:10:00.0",
                                  "sleepScores": {"overall": {"value": 84}}}, "restingHeartRate": 51}

    def get_user_summary(self, d):
        return {"restingHeartRate": 52, "bodyBatteryHighestValue": 88, "bodyBatteryLowestValue": 21,
                "averageStressLevel": 27, "totalSteps": 9120, "maxHeartRate": 171}

    def get_hrv_data(self, d):
        return {"hrvSummary": {"lastNightAvg": 63, "status": "BALANCED"}}

    def get_max_metrics(self, d):
        return [{"generic": {"vo2MaxPreciseValue": 49.36}}]


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    monkeypatch.setattr(watches, "CLIENT", FakeGarmin)
    FakeGarmin.calls = []


def test_login_mfa_and_errors():
    assert watches.garmin_login("me@x.fr", "pw")["tokens"]
    r = watches.garmin_login("mfa@x.fr", "pw")
    assert r["mfa"] == {"cookies": "x"}
    assert watches.garmin_resume("mfa@x.fr", r["mfa"], " 123456 ")["tokens"]
    with pytest.raises(watches.WatchError, match="Code refusé"):
        watches.garmin_resume("mfa@x.fr", r["mfa"], "000000")
    with pytest.raises(watches.WatchError, match="refusé par Garmin"):
        watches.garmin_login("me@x.fr", "bad")


def test_fetch_store_and_sleep(tmp_path):
    db = Database(tmp_path / "w.db")
    today = date(2026, 12, 21)
    days = watches.days_to_sync(db, "garmin", today)
    assert len(days) == watches.FIRST_DAYS and days[-1] == today
    rows, tokens = watches.garmin_fetch("tokens", [date(2026, 12, 20), today])
    assert json.loads(tokens)["di_token"] == "t2"
    r = rows["2026-12-21"]
    assert r["sleep_min"] == 440 and r["deep_min"] == 90 and r["sleep_score"] == 84
    assert r["bed"] == "23:35" and r["wake"] == "07:10" and r["rhr"] == 52 and r["hrv"] == 63 and r["vo2max"] == 49.4
    # a hand-typed night wins over the watch, a free day is filled
    sleep.save(db, "2026-12-20", "00:10", "08:00", NOW, 3, "")
    rows["2026-12-20"].update(bed="22:00", wake="06:00", sleep_min=480)
    assert watches.store(db, "garmin", rows, NOW) == 2
    assert sleep.get(db, "2026-12-20")["bed"] == "00:10"
    night = sleep.get(db, "2026-12-21")
    assert night["bed"] == "23:35" and night["quality"] == 4 and night["note"] == "Garmin"
    assert len(watches.days_to_sync(db, "garmin", today)) == watches.SYNC_DAYS
    data = watches.overview(db, today)
    assert data["latest"]["rhr"]["value"] == 52 and data["today"]["bb_high"] == 88 and data["hrv_avg"] == 63
    with pytest.raises(watches.WatchError, match="expiré"):
        watches.garmin_fetch("expired", [today])


def test_watch_api(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    client, _ = tn.api.__wrapped__(tmp_path, monkeypatch)
    assert client.get("/api/watches").json()["garmin"]["connected"] is False
    assert client.post("/api/watches/garmin/login", json={"email": "me@x.fr", "password": "bad"}).status_code == 422
    r = client.post("/api/watches/garmin/login", json={"email": "mfa@x.fr", "password": "pw"}).json()
    assert r["mfa"] and r["ticket"]
    assert client.post("/api/watches/garmin/code", json={"ticket": r["ticket"], "code": "000000"}).status_code == 422
    r = client.post("/api/watches/garmin/code", json={"ticket": r["ticket"], "code": "123456"}).json()
    g = r["watches"]["garmin"]
    assert g["connected"] and g["email"] == "mfa@x.fr" and g["days"] >= 1 and g["last_sync"] and "tokens" not in g
    assert "tokens" not in json.dumps(r)
    health = client.get("/api/health").json()
    assert health["watch"]["connected"] and health["watch"]["latest"]["hrv"]["value"] == 63
    assert client.get("/api/health/corps").json()["watch"]["latest"]["vo2max"]["value"] == 49.4
    assert client.post("/api/watches/garmin/sync").json()["days"] >= 1
    assert client.delete("/api/watches/garmin").json()["garmin"]["connected"] is False
    assert client.post("/api/watches/garmin/sync").status_code == 422

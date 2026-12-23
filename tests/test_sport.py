import json
from datetime import date, datetime, timedelta

import pytest

from core import sleep, sport, sport_import, watches
from core.db import Database

NOW = datetime(2026, 12, 23, 16, 0)
TODAY = NOW.date()


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "s.db")


def run(ext="1", start="2026-12-22T18:00", **more):
    return {"ext_id": ext, "sport": "run", "name": "Course", "start": start, "duration_s": 1800, "distance_m": 5200, **more}


def test_recognise_french_english_and_garmin_keys():
    for text, key in (("treadmill_running", "run"), ("Course à pied en extérieur", "run"), ("Outdoor Walk", "walk"), ("Marche", "walk"),
                      ("Vélo", "ride"), ("indoor_cycling", "ride"), ("Traditional Strength Training", "gym"), ("soccer", "football"),
                      ("Natation", "swim"), ("hiking", "hike"), ("kitesurfing", "other"), ("breathwork", None), ("rowing_v2", "row"),
                      ("motorcycling", None), ("padel", "racket")):
        assert sport.recognise(text) == key, text


def test_same_outing_is_kept_once_and_deleted_stays_deleted(db):
    mine = sport.add(db, NOW, sport="run", start="2026-12-22T18:05", minutes=30, effort=7, note="dur")
    assert sport.store(db, "garmin", [run(avg_hr=150)], NOW) == 0       # fills the hand-typed one
    a = sport.detail(db, mine)
    assert a["source"] == "garmin" and a["avg_hr"] == 150 and a["effort"] == 7 and a["note"] == "dur"
    assert sport.store(db, "apple", [run("apple-1", "2026-12-22T18:01")], NOW) == 0
    assert sport.store(db, "apple", [run("apple-2", "2026-12-22T20:00")], NOW) == 1
    sport.delete(db, mine)
    sport.store(db, "garmin", [run()], NOW)
    assert [x["start"] for x in sport.history(db, TODAY)["items"]] == ["2026-12-22T20:00"]


def test_watch_measures_cannot_be_edited_but_effort_can(db):
    sport.store(db, "garmin", [run()], NOW)
    i = sport.history(db, TODAY)["items"][0]["id"]
    sport.edit(db, i, NOW, {"km": 42, "effort": 9})
    assert sport.detail(db, i)["distance_m"] == 5200 and sport.detail(db, i)["effort"] == 9
    for bad in ({"effort": 11}, ):
        with pytest.raises(sport.SportError):
            sport.edit(db, i, NOW, bad)
    for bad in ({"sport": "gym"}, {"sport": "nope"}, {"minutes": 0}, {"start": "2027-01-01T10:00"}, {"start": "hier"}, {"km": -1}):
        with pytest.raises(sport.SportError):
            sport.add(db, NOW, **{"sport": "run", "start": "2026-12-22T10:00", "minutes": 30, **bad})


def test_gym_session_counts_once_with_the_watch(db):
    db.conn.execute("INSERT INTO workouts (id, date, title, session, start, end, source, logged_at) VALUES "
                    "('w', '2026-12-22', 'Upper A', 'Upper A', '2026-12-22T18:00:00+01:00', '2026-12-22T19:00:00+01:00', 'eterland', 'x')")
    sport.store(db, "garmin", [{**run(), "sport": "gym", "avg_hr": 118, "kcal": 320, "duration_s": 3500}], NOW)
    acts = sport.activities(db, "2026-12-21", "2026-12-23")
    assert len(acts) == 1 and acts[0]["workout"] == "w" and acts[0]["avg_hr"] == 118 and acts[0]["minutes"] == 60


def test_splits_and_records(db):
    samples = [{"t": t, "d": t * 3.0 if t <= 1000 else 3000 + (t - 1000) * 4, "hr": 150, "lat": 47 + t / 1e5, "lon": 5.0} for t in range(0, 2001, 5)]
    track = sport.build_track(samples)
    assert [k["s"] for k in track["km"]] == [333, 333, 333, 250, 250, 250, 250]
    assert len(track["t"]) <= sport.MAX_SAMPLES + 1 and track["d"][-1] == 7000
    sport.store(db, "garmin", [run(distance_m=7000, track=track)], NOW)
    best = {r["key"]: r["value"] for r in sport.records(db, "run")}
    assert best["km1"] == 250 and best["km5"] == 1333 and best["distance"] == 7000 and "km10" not in best
    sport.store(db, "garmin", [run(distance_m=7000)], NOW)                 # a list-only read keeps the track
    assert sport.records(db, "run")[1]["key"] == "km1"


def test_overview_goals_streak_and_load(db):
    for back in range(1, 40, 2):
        sport.add(db, NOW, sport="walk", start=f"{TODAY - timedelta(days=back)}T09:00", minutes=60, effort=4)
    data = sport.overview(db, TODAY)
    assert data["week"]["minutes"] == 60 and data["streak"] >= 4 and data["load"]["level"] == "ok"
    sport.set_goals(db, minutes=60, sports={"run": 2, "gym": 3, "nope": 1})
    assert sport.goals(db)["sports"] == {"run": 2}
    key = sport.add_sport(db, "Pétanque")
    assert sport.add_sport(db, "petanque") == key
    assert sport.overview(Database(db.path) if hasattr(db, "path") else db, TODAY)["sports"][-1]["label"] == "Pétanque"
    assert sport.progress(db, TODAY, "walk", 60)["totals"]["count"] == 20


def test_empty_page(db):
    data = sport.overview(db, TODAY)
    assert data["last"] is None and data["load"] is None and data["steps"]["avg"] is None and data["streak"] == 0
    assert sport.history(db, TODAY) == {"items": [], "more": False, "counts": {}}


class Garmin:
    """The activity list and detail as Garmin answers them."""
    asked: list = []

    def __init__(self, *_):
        self.client = self

    def login(self, tokenstore=None):
        return None, None

    def dumps(self):
        return "t2"

    def get_activities_by_date(self, first, last):
        return [{"activityId": 7, "activityName": "Dijon Course à pied", "activityType": {"typeKey": "running"},
                 "startTimeLocal": "2026-12-22 18:00:03", "duration": 1500.4, "distance": 5012.3, "averageHR": 152.0, "maxHR": 171.0,
                 "calories": 402.0, "elevationGain": 31.0, "hrTimeInZone_1": 60.0, "hrTimeInZone_2": 300.0, "hrTimeInZone_3": 900.0,
                 "hrTimeInZone_4": 200.0, "hrTimeInZone_5": 0.0},
                {"activityId": 8, "activityName": "Souffle", "activityType": {"typeKey": "breathwork"}, "startTimeLocal": "2026-12-22 07:00:00",
                 "duration": 300.0}]

    def get_activity_details(self, i, *_):
        Garmin.asked.append(i)
        return {"metricDescriptors": [{"metricsIndex": 0, "key": "sumElapsedDuration"}, {"metricsIndex": 1, "key": "sumDistance"},
                                      {"metricsIndex": 2, "key": "directHeartRate"}],
                "activityDetailMetrics": [{"metrics": [t, t * 3.34, 150]} for t in range(0, 1501, 10)]}


def test_garmin_activities(db, monkeypatch):
    monkeypatch.setattr(watches, "CLIENT", Garmin)
    Garmin.asked = []
    items, tokens = sport_import.garmin_fetch("t", TODAY, TODAY, set())
    assert tokens == "t2" and len(items) == 1
    assert sport.store(db, "garmin", items, NOW) == 1
    a = sport.detail(db, 1)
    assert a["zones"] == [60, 300, 900, 200, 0] and len(a["track"]["km"]) == 5 and a["distance_m"] == 5012
    sport_import.garmin_fetch("t", TODAY, TODAY, sport.tracked_ids(db, "garmin"))
    assert Garmin.asked.count("7") == 1 and a["start"] == "2026-12-22T18:00"


HAE = {"data": {
    "metrics": [
        {"name": "step_count", "units": "count", "data": [{"qty": 4000, "date": "2026-12-22 09:00:00 +0100"}, {"qty": 3500.4, "date": "2026-12-22 18:00:00 +0100"}]},
        {"name": "resting_heart_rate", "units": "count/min", "data": [{"qty": 54, "date": "2026-12-22 00:00:00 +0100"}]},
        {"name": "sleep_analysis", "units": "hr", "data": [
            {"date": "2026-12-22", "totalSleep": 7.5, "core": 4.2, "deep": 1.3, "rem": 2, "awake": 0.3, "sleepStart": "2026-12-21 23:30:00 +0100",
             "sleepEnd": "2026-12-22 07:20:00 +0100"}]},
        {"name": "dietary_sugar", "units": "g", "data": [{"qty": 3, "date": "2026-12-22 00:00:00 +0100"}]}],
    "workouts": [
        {"id": "A-1", "name": "Outdoor Run", "start": "2026-12-22 18:00:00 +0100", "end": "2026-12-22 18:30:00 +0100", "duration": 1800,
         "activeEnergyBurned": {"qty": 1600, "units": "kJ"}, "distance": {"qty": 3, "units": "mi"}, "elevationUp": {"qty": 100, "units": "ft"},
         "avgHeartRate": {"qty": 149.6, "units": "count/min"}, "maxHeartRate": {"qty": 170, "units": "count/min"},
         "heartRateData": [{"date": "2026-12-22 18:01:00 +0100", "Min": 120, "Avg": 130, "Max": 140, "units": "count/min"}],
         "route": [{"latitude": 47.32 + i / 1000, "longitude": 5.04, "altitude": 240, "timestamp": f"2026-12-22 18:{i:02d}:00 +0100"} for i in range(25)]}]}}


def test_apple_health_auto_export(db):
    days, workouts = sport_import.read_apple(HAE, TODAY)
    row = days["2026-12-22"]
    assert row["steps"] == 7500 and row["rhr"] == 54 and row["deep_min"] == 78 and row["bed"] == "23:30"
    w = workouts[0]
    assert w["sport"] == "run" and w["distance_m"] == 4828 and w["kcal"] == 382 and w["elev_m"] == 30 and w["avg_hr"] == 150
    assert len(w["track"]["km"]) == 2 and w["track"]["hr"][-1] == 130
    assert sport_import.store_apple(db, days, workouts, NOW) == {"days": 1, "activities": 1}
    assert sleep.get(db, "2026-12-22")["note"] == "Apple Santé"
    sport_import.store_apple(db, {"2026-12-22": {"steps": 900}}, [], NOW)      # a partial upload erases nothing
    day = watches.overview(db, TODAY)["days"][0]
    assert day["steps"] == 7500 and day["rhr"] == 54


def test_apple_sleep_segments_and_shortcut(db):
    seg = lambda a, b, v: {"startDate": f"2026-12-{a}:00 +0100", "endDate": f"2026-12-{b}:00 +0100", "value": v}  # noqa: E731
    days = sport_import.apple_days([{"name": "sleep_analysis", "data": [
        seg("21 23:10", "22 02:00", "Core"), seg("22 02:00", "22 03:00", "Deep"), seg("22 03:00", "22 03:10", "Awake"),
        seg("22 03:10", "22 06:40", "REM"), seg("22 14:00", "22 14:30", "Core")]}])
    assert days == {"2026-12-22": {"light_min": 170, "deep_min": 60, "awake_min": 10, "rem_min": 210, "sleep_min": 440, "bed": "23:10", "wake": "06:40"}}
    days, _ = sport_import.read_apple({"steps": "8 123,6", "rhr": "52 count/min", "hrv": "61,23456789", "bed": "23:40", "wake": "7:10", "vo2max": 900}, TODAY)
    assert days == {"2026-12-23": {"steps": 8124, "rhr": 52, "hrv": 61, "bed": "23:40", "wake": "07:10", "sleep_min": 450}}


def test_garmin_wins_over_apple_and_hand_over_both(db):
    night = lambda bed: {"2026-12-22": {"bed": bed, "wake": "07:00", "sleep_min": 420, "hrv": 60, "steps": None}}  # noqa: E731
    watches.store(db, "apple", {"2026-12-22": {**night("23:00")["2026-12-22"], "steps": 5000}}, NOW)
    watches.store(db, "garmin", night("23:30"), NOW)
    watches.store(db, "apple", night("22:00"), NOW)
    assert sleep.get(db, "2026-12-22")["bed"] == "23:30"
    data = watches.overview(db, TODAY)
    assert len(data["days"]) == 1 and data["source"] == "Garmin"


def test_api(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    client, seen = tn.api.__wrapped__(tmp_path, monkeypatch)
    assert client.post("/api/apple", json={"steps": 1}).status_code == 401        # no key made yet
    r = client.post("/api/watches/apple/key").json()
    key = r["key"]
    assert key not in json.dumps(client.get("/api/watches").json()) and r["watches"]["apple"]["connected"]
    client.cookies.clear()
    head = {"Authorization": f"Bearer {key}"}
    assert client.post("/api/apple", json={"steps": 1}, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.post("/api/apple", content="{", headers=head).status_code == 422
    assert client.post("/api/apple", json=[1], headers=head).status_code == 422
    assert client.post("/api/apple", json={"data": {"metrics": "x", "workouts": {"a": 1}}}, headers=head).status_code == 422
    early = json.loads(json.dumps(HAE).replace("2026-12-22", "2026-12-11").replace("2026-12-21", "2026-12-10"))
    assert client.post("/api/apple", json=early, headers=head).json()["ok"]
    assert client.get("/api/sport", headers=head).status_code == 401              # the key opens nothing else
    client.post("/api/login", json={"password": tn.PASSWORD})
    page = client.get("/api/sport").json()
    assert page["watch"] == ["Apple Santé"]
    day = tn.NOON.date().isoformat()
    made = client.post("/api/sport/activities", json={"sport": "ride", "start": f"{day}T08:00", "minutes": 45, "km": 15.5})
    i = made.json()["id"]
    assert client.patch(f"/api/sport/activities/{i}", json={"effort": 6}).json()["effort"] == 6
    assert client.get("/api/sport").json()["last"]["sport"] == "ride"
    assert client.get("/api/sport/progress/ride").json()["totals"]["count"] == 1
    assert client.put("/api/sport/goals", json={"minutes": 5}).status_code == 422
    assert client.post("/api/sport/sports", json={"label": "Golf"}).json()["id"] == "x_golf"
    client.post("/api/sport/coach", json={"text": "Je cours demain ?"})
    assert "[Page Sport]" in json.dumps(seen[-1], ensure_ascii=False)
    assert client.delete(f"/api/sport/activities/{i}").status_code == 200
    assert client.get(f"/api/sport/activities/{i}").status_code == 422
    assert client.delete("/api/watches/apple").json()["apple"]["connected"] is False
    assert client.post("/api/apple", json=HAE, headers=head).status_code == 401

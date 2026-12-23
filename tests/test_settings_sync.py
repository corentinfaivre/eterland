"""Réglages (étape 6): options and accounts, calendar providers (RRULE mapping, iCal/Google conversions),
two-way sync with a fake provider (pull, push, conflicts, deletions, writing off by default), the API."""
import json
from datetime import date, datetime, timedelta

import pytest

from core import agenda, settings, sync
from core.config import load_config
from core.db import Database
from core.home import EXAMPLE_HOME
from core.providers import RemoteCalendar, RemoteEvent
from core.providers.base import from_vevent, repeat_from_rule, rule_for, to_ical
from core.providers.google import from_google, to_google
from server.coach import PARIS

CONFIG_DIR = EXAMPLE_HOME / "config"
NOW = datetime(2026, 12, 16, 14, 0, tzinfo=PARIS)
DAY = date(2026, 12, 18)


def at(day: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=PARIS)


class FakeProvider:
    """An agenda server in memory: one calendar 'Perso'."""
    kind = "fake"
    read_only = False

    def __init__(self):
        self.cal = RemoteCalendar("https://dav/perso/", "Perso")
        self.items: dict[str, RemoteEvent] = {}
        self.writes = []
        self.n = 0

    def put(self, event: RemoteEvent, when: datetime = NOW) -> RemoteEvent:
        self.n += 1
        event.etag, event.modified = f"e{self.n}", when
        self.items[event.uid] = event
        return event

    def calendars(self):
        return [self.cal]

    def occurrences(self, cal, first, last, tz):
        from core.calendar_source import Event
        return [Event(e.uid, cal.name, e.title, e.start, e.end, e.location, e.all_day, "icloud")
                for e in self.items.values() if first <= e.start.date() < last]

    def events(self, cal, first, last, tz):
        return [RemoteEvent(**{**e.__dict__}) for e in self.items.values()]

    def create(self, cal, event, tz):
        self.writes.append(("create", event.title))
        event.uid = event.uid or f"eterland-{len(self.items) + 1}"
        return self.put(event)

    def update(self, cal, event, tz):
        self.writes.append(("update", event.title))
        return self.put(event)

    def delete(self, cal, event):
        self.writes.append(("delete", event.uid))
        self.items.pop(event.uid, None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("ICLOUD_USERNAME", raising=False)
    monkeypatch.delenv("ENT_ICAL_URL", raising=False)
    db = Database(tmp_path / "db.sqlite")
    config = load_config(CONFIG_DIR, db=db)
    agenda.ensure_calendars(db, config, NOW)
    fake = FakeProvider()
    settings.save_account(db, "caldav-1", "caldav", "moi", {"url": "https://dav", "username": "u", "password": "p"},
                          NOW)
    monkeypatch.setattr(sync, "provider_for", lambda db_, acc: fake)
    return db, config, fake


def run(db, config, now=NOW):
    return sync.sync(db, now, PARIS, config.settings.calendars.school_calendar, date(2026, 12, 1), date(2027, 1, 31))


def perso(db):
    return next(c for c in agenda.calendars(db) if c["name"] == "Perso")


def test_options_defaults_and_human_only(env):
    db, *_ = env
    assert settings.get(db, "agenda.write") is False and settings.get(db, "appearance.glass") is False
    with pytest.raises(settings.SettingsError):
        settings.put(db, "agenda.write", True, NOW, actor="themis")
    settings.put(db, "appearance.glass", True, NOW, actor="themis")
    assert settings.get(db, "appearance.glass") is True
    with pytest.raises(settings.SettingsError):
        settings.put(db, "agenda.every_min", 7, NOW)
    # the glass intensity stays when glass is turned off and on again
    settings.put(db, "appearance.glass_level", 100, NOW)
    settings.put(db, "appearance.glass", False, NOW)
    settings.put(db, "appearance.glass", True, NOW)
    assert settings.get(db, "appearance.glass_level") == 100
    for bad in (101, -1, True, "50"):
        with pytest.raises(settings.SettingsError):
            settings.put(db, "appearance.glass_level", bad, NOW)


def test_accounts_never_show_secrets(env, monkeypatch):
    db, *_ = env
    monkeypatch.setenv("ICLOUD_USERNAME", "me@icloud.com")
    monkeypatch.setenv("ICLOUD_APP_PASSWORD", "abcd-efgh")
    monkeypatch.setenv("ENT_ICAL_URL", "https://ent.example/ade/custom/secretkey123456789")
    accs = settings.accounts(db, "IUT")
    shown = json.dumps([settings.public(a) for a in accs])
    assert "abcd-efgh" not in shown and "secretkey123456789" not in shown and "me@icloud.com" in shown
    with pytest.raises(settings.SettingsError):
        settings.remove_account(db, "icloud", NOW)       # from .env: removed there


def test_rrule_mapping_round_trip():
    for repeat in ("daily", "weekdays", "weekly", "biweekly", "monthly", "yearly"):
        assert repeat_from_rule(rule_for(repeat)) == (repeat, False)
    assert repeat_from_rule({"FREQ": "MONTHLY", "BYSETPOS": -1, "BYDAY": ["FR"]}) == ("never", True)
    assert repeat_from_rule({"FREQ": "WEEKLY", "COUNT": 5}) == ("never", True)


def test_ical_and_google_conversions():
    import icalendar
    event = RemoteEvent(uid="x1", title="Course", start=at(DAY, "07:00"), end=at(DAY, "07:45"), repeat="weekly",
                        skips=["2026-12-25"], notes="parc", location="Lyon")
    back = from_vevent(icalendar.Calendar.from_ical(to_ical(event, PARIS)).walk("VEVENT")[0], PARIS)
    assert (back.title, back.repeat, back.skips, back.start, back.notes) == ("Course", "weekly", ["2026-12-25"],
                                                                            event.start, "parc")
    g = to_google(event, PARIS)
    assert g["recurrence"][0] == "RRULE:FREQ=WEEKLY"
    item = {"id": "abc", "etag": '"1"', "summary": "Course", "start": g["start"], "end": g["end"],
            "recurrence": ["RRULE:FREQ=WEEKLY", "EXDATE;TZID=Europe/Paris:20261225T070000"], "updated": "2026-12-16T10:00:00Z"}
    parsed = from_google(item, PARIS)
    assert (parsed.uid, parsed.repeat, parsed.skips, parsed.start) == ("abc", "weekly", ["2026-12-25"], event.start)
    allday = from_google({"id": "d", "summary": "Off", "start": {"date": "2026-12-24"}, "end": {"date": "2026-12-26"}},
                         PARIS)
    assert allday.all_day and allday.end.date() == date(2026, 12, 26)


def test_read_mode_fills_the_snapshot_read_only(env):
    db, config, fake = env
    fake.put(RemoteEvent(uid="r1", title="Dentiste", start=at(DAY, "17:00"), end=at(DAY, "17:30")))
    result = run(db, config)
    assert result["ok"] and perso(db)["sync_mode"] == "read"
    shown = agenda.events(db, DAY, DAY)
    assert [(e["title"], e["editable"]) for e in shown] == [("Dentiste", False)]
    with pytest.raises(agenda.AgendaError):
        agenda.add_event(db, config, NOW, title="x", day=DAY.isoformat(), calendar_id=perso(db)["id"])


def test_two_way_pull_then_local_changes_wait_until_writing_is_on(env):
    db, config, fake = env
    fake.put(RemoteEvent(uid="r1", title="Dentiste", start=at(DAY, "17:00"), end=at(DAY, "17:30")))
    run(db, config)
    sync.set_mode(db, perso(db)["id"], "two_way", NOW)
    run(db, config)
    shown = agenda.events(db, DAY, DAY)
    assert [(e["title"], e["editable"]) for e in shown] == [("Dentiste", True)]     # no duplicate
    # created and changed in Eterland while writing is off: nothing leaves
    agenda.add_event(db, config, NOW, title="Ciné", day=DAY.isoformat(), start="20:00", end="22:00",
                     calendar_id=perso(db)["id"])
    dentist = next(e for e in shown if e["title"] == "Dentiste")
    agenda.update_event(db, config, NOW + timedelta(minutes=1), dentist["event_id"], title="Dentiste (Dr B)")
    result = run(db, config, NOW + timedelta(minutes=2))
    assert fake.writes == [] and result["two_way"]["Perso"]["pending"] == 2 and sum(sync.pending(db).values()) == 2
    # the person turns writing on
    settings.put(db, "agenda.write", True, NOW)
    run(db, config, NOW + timedelta(minutes=3))
    assert sorted(fake.writes) == [("create", "Ciné"), ("update", "Dentiste (Dr B)")]
    assert sorted(e.title for e in fake.items.values()) == ["Ciné", "Dentiste (Dr B)"]
    assert sum(sync.pending(db).values()) == 0
    fake.writes.clear()
    run(db, config, NOW + timedelta(minutes=4))
    assert fake.writes == []                                              # stable: nothing to do
    assert sorted(e["title"] for e in agenda.events(db, DAY, DAY)) == ["Ciné", "Dentiste (Dr B)"]


def test_remote_change_conflict_and_deletions(env):
    db, config, fake = env
    fake.put(RemoteEvent(uid="r1", title="Dentiste", start=at(DAY, "17:00"), end=at(DAY, "17:30")))
    fake.put(RemoteEvent(uid="r2", title="Foot", start=at(DAY, "19:00"), end=at(DAY, "20:00")))
    run(db, config)
    sync.set_mode(db, perso(db)["id"], "two_way", NOW)
    settings.put(db, "agenda.write", True, NOW)
    run(db, config)
    # changed in iCloud only -> pulled
    fake.put(RemoteEvent(uid="r1", title="Dentiste 17h15", start=at(DAY, "17:15"), end=at(DAY, "17:45")),
             NOW + timedelta(minutes=5))
    run(db, config, NOW + timedelta(minutes=6))
    assert any(e["title"] == "Dentiste 17h15" for e in agenda.events(db, DAY, DAY))
    # changed on both sides -> the last modified wins (here: Eterland, later)
    foot = next(e for e in agenda.events(db, DAY, DAY) if e["title"] == "Foot")
    fake.put(RemoteEvent(uid="r2", title="Foot (iCloud)", start=at(DAY, "19:00"), end=at(DAY, "20:00")),
             NOW + timedelta(minutes=7))
    agenda.update_event(db, config, NOW + timedelta(minutes=8), foot["event_id"], title="Foot (Eterland)")
    run(db, config, NOW + timedelta(minutes=9))
    assert fake.items["r2"].title == "Foot (Eterland)"
    # deleted in Eterland -> deleted in iCloud
    agenda.delete_event(db, NOW, foot["event_id"])
    run(db, config, NOW + timedelta(minutes=10))
    assert "r2" not in fake.items
    # deleted in iCloud -> deleted in Eterland
    fake.items.pop("r1")
    run(db, config, NOW + timedelta(minutes=11))
    assert agenda.events(db, DAY, DAY) == []


def test_leaving_two_way_removes_the_mirror_not_the_remote(env):
    db, config, fake = env
    fake.put(RemoteEvent(uid="r1", title="Dentiste", start=at(DAY, "17:00"), end=at(DAY, "17:30")))
    run(db, config)
    sync.set_mode(db, perso(db)["id"], "two_way", NOW)
    run(db, config)
    sync.set_mode(db, perso(db)["id"], "read", NOW)
    assert db.conn.execute("SELECT COUNT(*) FROM agenda_links").fetchone()[0] == 0
    assert [e["editable"] for e in agenda.events(db, DAY, DAY)] == [False] and "r1" in fake.items
    sync.set_mode(db, perso(db)["id"], "off", NOW)
    assert agenda.events(db, DAY, DAY, include_hidden=True) == []


def test_default_calendar_for_new_events(env):
    db, config, fake = env
    run(db, config)
    sync.set_mode(db, perso(db)["id"], "two_way", NOW)
    settings.put(db, "agenda.default_calendar", perso(db)["id"], NOW)
    eid = agenda.add_event(db, config, NOW, title="Ciné", day=DAY.isoformat(), start="20:00")["id"]
    assert db.conn.execute("SELECT calendar_id FROM agenda_events WHERE id = ?", (eid,)).fetchone()[0] == perso(db)["id"]


def test_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from server.app import create_app
    from server.auth import PasswordFile
    from server.coach import CoachClient
    from server.life import LifeService
    from server.store import WebStore
    from server.themis import ThemisClient

    monkeypatch.setenv("AGENDA_SYNC_LOOP", "off")
    monkeypatch.delenv("ICLOUD_USERNAME", raising=False)
    monkeypatch.delenv("ENT_ICAL_URL", raising=False)
    db = Database(tmp_path / "db.sqlite")
    service = LifeService(db, CONFIG_DIR, clock=lambda: NOW)
    passwords = PasswordFile(tmp_path / "auth.json")
    passwords.set("pw")
    (tmp_path / "dist").mkdir()
    app = create_app(WebStore(tmp_path / "db.sqlite"), passwords, CoachClient(key=""), dist=tmp_path / "dist",
                     life=service, themis=ThemisClient(binary=""))
    client = TestClient(app, base_url="https://testserver")
    assert client.get("/api/settings").status_code == 401
    assert client.post("/api/login", json={"password": "pw"}).status_code == 200
    data = client.get("/api/settings").json()
    assert data["options"]["agenda.write"]["value"] is False and data["themis"]["engine"] == "coach"
    assert {p["id"] for p in data["catalog"]["calendar"]} == {"icloud", "google", "caldav", "ics"}
    assert client.put("/api/settings/options/appearance.glass", json={"value": True}).json()[
        "options"]["appearance.glass"]["value"] is True
    assert client.put("/api/settings/options/mail.provider", json={"value": "gmail"}).status_code == 200
    assert client.put("/api/settings/options/nope", json={"value": 1}).status_code == 422
    assert client.post("/api/settings/accounts", json={"provider": "ics", "url": "ftp://x"}).status_code == 422
    # Google: consent URL with a single-use state; a wrong state never reaches Google
    assert client.post("/api/settings/google/start", json={}).status_code == 422
    start = client.post("/api/settings/google/start", json={"client_id": "cid", "client_secret": "s3cr3t-xyz"}).json()
    assert "accounts.google.com" in start["url"] and "state=" in start["url"] and "access_type=offline" in start["url"]
    assert start["redirect_uri"] == "https://testserver/api/settings/google/callback"
    bad = client.get("/api/settings/google/callback", params={"state": "forged", "code": "x"}, follow_redirects=False)
    assert bad.status_code == 303 and bad.headers["location"].endswith("google=expire")
    assert "s3cr3t-xyz" not in json.dumps(client.get("/api/settings").json())
    assert client.get("/api/chat/themis").status_code == 200


def test_two_way_with_a_real_caldav_server(tmp_path, monkeypatch):
    """The whole sync against Radicale (a CalDAV server, like iCloud) started for the test."""
    pytest.importorskip("radicale")
    import socket
    import subprocess
    import sys
    import time

    import caldav

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "radicale.conf").write_text(
        f"[server]\nhosts = 127.0.0.1:{port}\n[auth]\ntype = none\n[storage]\nfilesystem_folder = {tmp_path}/dav\n"
        "[rights]\ntype = owner_only\n")
    proc = subprocess.Popen([sys.executable, "-m", "radicale", "--config", str(tmp_path / "radicale.conf")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for var in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(var, "127.0.0.1")
    monkeypatch.delenv("ICLOUD_USERNAME", raising=False)
    monkeypatch.delenv("ENT_ICAL_URL", raising=False)
    url = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        with caldav.DAVClient(url=url, username="me", password="x") as client:
            cal = client.principal().make_calendar(name="Perso")
            cal.save_event(to_ical(RemoteEvent(uid="phone-1", title="Dentiste", start=at(DAY, "17:00"),
                                               end=at(DAY, "17:30")), PARIS))
        db = Database(tmp_path / "db.sqlite")
        config = load_config(CONFIG_DIR, db=db)
        settings.save_account(db, "caldav-1", "caldav", "me", {"url": url, "username": "me", "password": "x"}, NOW)
        assert run(db, config)["ok"]
        sync.set_mode(db, perso(db)["id"], "two_way", NOW)
        settings.put(db, "agenda.write", True, NOW)
        run(db, config)
        agenda.add_event(db, config, NOW, title="Ciné", day=DAY.isoformat(), start="20:00", end="22:00",
                         calendar_id=perso(db)["id"], repeat="weekly")
        stats = run(db, config, NOW + timedelta(minutes=1))["two_way"]["Perso"]
        assert stats["pushed"] == 1 and not stats["errors"]
        stats = run(db, config, NOW + timedelta(minutes=2))["two_way"]["Perso"]
        assert stats == {"pulled": 0, "pushed": 0, "deleted": 0, "pending": 0, "errors": []}   # stable
        with caldav.DAVClient(url=url, username="me", password="x") as client:
            titles = sorted(str(o.icalendar_component.get("SUMMARY"))
                            for o in client.principal().calendars()[0].events())
        assert titles == ["Ciné", "Dentiste"]
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_sync_tells_the_planner_how_far_the_agenda_is_known(env):
    """The planner falls back on a default school day past `calendar_synced_through`: each sync moves it on."""
    from core.calendar_source import Event
    from core.planner import calendar_known
    db = env[0]
    db.set_state(sync.KNOWN_KEY, "2026-12-16")
    today, last = NOW.date(), date(2027, 6, 1)
    mark = lambda found, ok, read=True: sync._mark_known(db, found, today, last, "Cours", ok, read)  # noqa: E731
    mark([], ok=True, read=False)                    # nothing could be read
    assert not calendar_known(db, DAY)
    mark([], ok=False)                               # school link down and no class kept
    assert not calendar_known(db, DAY)
    mark([], ok=True)                                # read, no class: holidays
    assert calendar_known(db, today + timedelta(days=21)) and not calendar_known(db, today + timedelta(days=22))
    exam = Event("x", "Cours", "Maths", at(date(2027, 1, 22), "08:00"), at(date(2027, 1, 22), "10:00"), "", False, "ent")
    mark([exam], ok=False)                           # link down: known up to the last class read
    assert db.get_state(sync.KNOWN_KEY) == "2027-01-22"
    mark([], ok=True)                                # never moves back
    assert db.get_state(sync.KNOWN_KEY) == "2027-01-22"


def test_a_real_sync_moves_it_on(env, monkeypatch):
    db, config = env[0], env[1]
    fake = FakeProvider()
    monkeypatch.setattr(sync, "provider_for", lambda db, acc: fake)
    monkeypatch.setattr(sync.settings, "accounts", lambda db, school: [
        {"id": "a", "provider": "icloud", "label": "x", "data": {}, "from_env": False}])
    assert sync.sync(db, NOW, PARIS, config.settings.calendars.school_calendar)["ok"]
    assert db.get_state(sync.KNOWN_KEY) == (NOW.date() + timedelta(days=21)).isoformat()

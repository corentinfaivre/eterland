"""Page Système: agent registry, measures, alerts, Hermes spend, backups, the run journal and the API."""
import sqlite3
import time
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from core import agents as agents_mod
from core import system
from core.home import EXAMPLE_HOME
from core.system import Monitor, SystemStore
from server.app import create_app
from server.auth import PasswordFile
from server.coach import CoachClient
from server.store import WebStore
from server.system import RunJournal

PASSWORD = "correct horse battery"


class FakeSampler:
    def __init__(self, **values):
        self.values = {"cpu": 10.0, "ram": 40.0, "disk": 30.0, "net_in": 1000.0, "net_out": 500.0, "load1": 0.2, **values}

    def read(self):
        return dict(self.values)

    def facts(self):
        return {"available": True, "cpus": 2, "ram_total": 4e9, "ram_used": 1.6e9, "disk_total": 4e10,
                "disk_used": 1.2e10, "boot": 1, "os": "Debian", "host": "test"}


def config(**alerts):
    cfg = system.load_config(EXAMPLE_HOME / "config" / "system.yaml")
    cfg["services"] = [{"id": "eterland", "name": "Eterland", "kind": "self", "about": ""}]
    cfg["alerts"].update(alerts)
    return cfg


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("HERMES_STATE_DB", str(tmp_path / "hermes" / "state.db"))
    return tmp_path


def test_registry_reads_agent_yaml(tmp_path):
    (tmp_path / "coach").mkdir()
    (tmp_path / "coach" / "agent.yaml").write_text("nom: Milon\npole: Gymnase\nmoteur: hermes\nchat: coach\n")
    (tmp_path / "later").mkdir()
    (tmp_path / "later" / "agent.yaml").write_text("nom: Argos\nactif: false\n")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "agent.yaml").write_text(": : :\n")
    (tmp_path / "nofile").mkdir()
    found = agents_mod.registry(tmp_path)
    assert [a.nom for a in found] == ["Milon", "Argos"]          # active first
    assert agents_mod.by_chat(found, "coach").id == "coach"
    assert found[0].public()["engine_label"] == "Hermes"


def test_example_home_has_agents():
    names = {a.nom for a in agents_mod.registry(EXAMPLE_HOME / "agents")}
    assert {"Milon", "Thémis"} <= names


def test_monitor_alerts_open_and_resolve(data):
    store = SystemStore(data / "db.sqlite")
    sent = []
    sampler = FakeSampler(cpu=97.0, disk=90.0)
    clock = [time.time()]
    monitor = Monitor(store, config(), sampler=sampler, notify=lambda *a: sent.append(a[0]), clock=lambda: clock[0])
    import asyncio
    for _ in range(3):
        asyncio.run(monitor.tick())
        clock[0] += 60
    open_keys = {a["key"] for a in store.alerts(0) if a["resolved_at"] is None}
    assert {"cpu", "disk", "backup"} <= open_keys
    time.sleep(0.05)
    assert "Processeur très chargé" in sent and sent.count("Processeur très chargé") == 1   # notified once
    sampler.values.update(cpu=5.0, disk=20.0)
    for _ in range(6):
        asyncio.run(monitor.tick())
        clock[0] += 60
    open_keys = {a["key"] for a in store.alerts(0) if a["resolved_at"] is None}
    assert "cpu" not in open_keys and "disk" not in open_keys


def test_service_down_after_two_checks(data):
    store = SystemStore(data / "db.sqlite")
    monitor = Monitor(store, config(), sampler=FakeSampler())
    now = int(time.time())
    store.add_check("eterland", now - 120, False)
    store.add_check("eterland", now - 60, False)
    monitor.evaluate(now)
    assert store.open_alert("service:eterland")["level"] == "crit"
    store.add_check("eterland", now, True)
    monitor.evaluate(now)
    assert store.open_alert("service:eterland") is None
    bars = system.uptime_bars(store, "eterland", now, 30)
    assert len(bars["bars"]) == 30 and abs(bars["share"] - 1 / 3) < 0.01


def test_hermes_spend_and_budget_alert(data):
    path = data / "hermes" / "state.db"
    path.parent.mkdir()
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE sessions (id TEXT, started_at REAL, input_tokens INT, output_tokens INT, "
                 "estimated_cost_usd REAL, actual_cost_usd REAL)")
    now = time.time()
    conn.execute("INSERT INTO sessions VALUES ('a', ?, 1000, 200, 5.0, NULL)", (now,))
    conn.execute("INSERT INTO sessions VALUES ('b', ?, 1000, 200, 0.5, 5.0)", (now,))
    conn.execute("INSERT INTO sessions VALUES ('old', 0, 1, 1, 99, NULL)")
    conn.commit()
    conn.close()
    store = SystemStore(data / "db.sqlite")
    monitor = Monitor(store, config(), sampler=FakeSampler())
    spend = monitor.spend()
    assert spend["available"] and spend["usd"] == 10.0 and spend["eur"] == 8.6 and spend["sessions"] == 2
    monitor.evaluate(int(now))
    assert store.open_alert("budget")["level"] == "warn"


def test_spend_without_hermes(data):
    assert system.hermes_spend(0)["available"] is False


def test_backup_keeps_last_copies(data):
    db = data / "live.db"
    sqlite3.connect(db).execute("CREATE TABLE t (x)").connection.commit()
    (data / "data" / "backups").mkdir(parents=True)
    (data / "data" / "backups" / "eterland-avant-x.db").write_text("manual")
    for minute in range(4):
        system.backup_now(db, keep=2, now=datetime(2026, 12, 16, 3, minute))
    names = sorted(b["name"] for b in system.backups_list())
    assert names == ["auto-eterland-20261216-0302.db", "auto-eterland-20261216-0303.db", "eterland-avant-x.db"]
    assert sqlite3.connect(data / "data" / "backups" / names[0]).execute("SELECT * FROM t").fetchall() == []


def test_agent_errors_raise_alert(data):
    store = SystemStore(data / "db.sqlite")
    journal = RunJournal(store, registry=lambda: agents_mod.registry(EXAMPLE_HOME / "agents"))
    for _ in range(3):
        run = journal.start("coach", "chat", "salut", "s")
        journal.end(run, False, "Hermes a répondu 502")
    monitor = Monitor(store, config(), sampler=FakeSampler(),
                      agents=lambda: agents_mod.registry(EXAMPLE_HOME / "agents"))
    monitor.evaluate(int(time.time()))
    alert = store.open_alert("agent:coach")
    assert alert and "502" in alert["detail"]


def hermes_ok():
    def handler(request):
        return httpx.Response(200, content=b'data: {"choices": [{"delta": {"content": "ok"}}]}\n\ndata: [DONE]\n\n',
                              headers={"content-type": "text/event-stream"})
    return httpx.MockTransport(handler)


def test_api_overview_and_journal(data, monkeypatch):
    monkeypatch.setenv("SYSTEM_LOOP", "off")
    db = data / "db.sqlite"
    store = WebStore(db)
    passwords = PasswordFile(data / "web_auth.json")
    passwords.set(PASSWORD)
    dist = data / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    monitor = Monitor(SystemStore(db), config(), sampler=FakeSampler())
    monitor.store.add_sample(int(time.time()) - 30, cpu=12.0, ram=40.0, disk=30.0, net_in=10.0, net_out=5.0, load1=0.1)
    coach = CoachClient(base_url="http://hermes", key="k", transport=hermes_ok())
    client = TestClient(create_app(store, passwords, coach, dist=dist, monitor=monitor), base_url="https://testserver")
    assert client.get("/api/system").status_code == 401
    client.post("/api/login", json={"password": PASSWORD})
    with client.stream("POST", "/api/chat/coach", json={"text": "salut"}) as r:
        "".join(r.iter_text())
    page = client.get("/api/system").json()
    assert page["current"]["cpu"] == 12.0
    assert page["services"][0]["id"] == "eterland" and page["services"][0]["ok"] in (True, None)
    milon = next(a for a in page["agents"] if a["id"] == "coach")
    assert milon["runs_day"] == 1 and milon["last"]["ok"] == 1 and milon["last"]["kind"] == "chat"
    assert client.get("/api/system/metrics?span=24h").status_code == 200
    assert client.get("/api/system/metrics?span=x").status_code == 400
    detail = client.get("/api/system/agents/coach").json()
    assert detail["runs"][0]["label"] == "salut"
    assert client.get("/api/system/services/eterland").json()["bars"]
    assert client.post("/api/system/backup").json()["ok"]
    assert client.get("/api/system").json()["backups"]["count"] == 1


def test_every_example_agent_yaml_loads():
    # a ":" left unquoted in a value (modele: sonnet (secours : Hermes)) made an agent vanish silently
    from pathlib import Path
    from core import agents as agents_mod
    root = Path(__file__).resolve().parent.parent / "examples" / "home" / "agents"
    folders = sorted(p.name for p in root.iterdir() if (p / "agent.yaml").is_file())
    assert sorted(a.id for a in agents_mod.registry(root)) == folders

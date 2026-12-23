"""The QG: missions given to Athéna, shared memory, planning, Heimdall and the daily limits."""
import asyncio
import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core import agents as agents_mod
from core import qg, system
from core.atelier import AtelierStore
from core.home import EXAMPLE_HOME
from core.system import Monitor, SystemStore
from server import heimdall as heimdall_mod
from server.atelier import AtelierService
from server.briefing import BriefingService
from server.briefing import router as briefing_router
from server.coach import CoachClient, CoachError
from server.qg import QGService, qg_router, split_steps
from server.store import WebStore
from server.system import RunJournal
from tests.test_system import FakeSampler, config

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 23, 15, 0, tzinfo=PARIS)            # a Wednesday
EXAMPLES = lambda: agents_mod.registry(EXAMPLE_HOME / "agents")  # noqa: E731


@pytest.fixture
def store(tmp_path):
    return qg.QGStore(tmp_path / "db.sqlite")


class Team:
    """Fake agents: each answers with the next line of its script and remembers what it was asked."""

    def __init__(self, **scripts):
        self.scripts, self.asked = {k: list(v) for k, v in scripts.items()}, []

    def runner(self, name):
        def run(text):
            async def events():
                self.asked.append((name, text))
                answer = self.scripts[name].pop(0)
                if isinstance(answer, Exception):
                    raise answer
                yield {"type": "tool", "name": "x"}
                yield {"type": "delta", "text": answer}
            return f"{name}-day", events()
        return run

    def service(self, store, tmp_path, **more):
        self.runs = SystemStore(tmp_path / "db.sqlite")
        self.chats = WebStore(tmp_path / "db.sqlite")
        return QGService(store, self.chats, {k: self.runner(k) for k in self.scripts}, RunJournal(self.runs, EXAMPLES),
                         registry=EXAMPLES, now=lambda: NOW, **more)


def play(service, *calls):
    """Runs each call, waiting for the missions to settle in between."""
    async def go():
        out = []
        for call in calls:
            out.append(call())
            while service.tasks:
                await asyncio.gather(*service.tasks)
        return out
    return asyncio.run(go())


def hand(*steps):
    return "Je confie ça.\n```confier\n" + json.dumps([{"agent": a, "tache": t} for a, t in steps]) + "\n```"


def test_a_mission_goes_to_the_right_agents(store, tmp_path):
    team = Team(athena=[hand(("joseph", "Combien d'abonnements ?"), ("inconnu", "x"))], joseph=["Six, pour 43 €."])
    pushed = []
    service = team.service(store, tmp_path, push=type("P", (), {"notify": lambda self, *a: pushed.append(a)})())
    play(service, lambda: service.start("Fais le point sur mes abonnements"))
    m = store.missions()[0]
    assert (m["state"], m["note"]) == ("livre", "Je confie ça.")
    assert [(s["agent"], s["state"], s["result"]) for s in m["steps"]] == [("joseph", "livre", "Six, pour 43 €.")]
    assert "joseph = Joseph" in team.asked[0][1]
    # the exchange is in Joseph's own conversation and in the journal; Athéna never saw his figures
    assert [x["content"] for x in team.chats.messages("joseph")] == ["Combien d'abonnements ?", "Six, pour 43 €."]
    assert sorted((r["agent"], r["kind"], r["ok"]) for r in team.runs.runs()) == [("athena", "mission", 1), ("joseph", "mission", 1)]
    assert len(team.asked) == 2 and pushed[0][0] == "Mission terminée"


def test_athena_does_it_herself_or_asks_first(store, tmp_path):
    team = Team(athena=["Pour quel jour ? [QUESTION]", "C'est noté pour demain."])
    service = team.service(store, tmp_path)
    play(service, lambda: service.start("Ajoute une to-do"))
    m = store.missions()[0]
    assert m["state"] == "question" and m["steps"][0]["result"] == "Pour quel jour ?"
    play(service, lambda: service.answer(m["id"], m["steps"][0]["id"], "Demain"))
    m = store.missions()[0]
    assert m["state"] == "livre" and team.asked[1][1].endswith("Demain")


def test_question_of_an_agent_then_error_then_retry(store, tmp_path):
    team = Team(athena=[hand(("reglages", "Mets l'eau à 10 verres"), ("joseph", "Note 12 €"))],
                themis=["Je propose 10 verres, d'accord ? [QUESTION]", "Fait."], joseph=[CoachError("limite atteinte"), "Noté."])
    service = team.service(store, tmp_path)
    play(service, lambda: service.start("Deux choses"))
    m = store.missions()[0]
    assert [s["state"] for s in m["steps"]] == ["question", "erreur"] and m["state"] == "question"
    play(service, lambda: service.answer(m["id"], m["steps"][0]["id"], "oui"))
    m = store.missions()[0]
    assert m["state"] == "erreur"
    play(service, lambda: service.again(m["id"]))
    m = store.missions()[0]
    assert m["state"] == "livre" and [s["result"] for s in m["steps"]] == ["Fait.", "Noté."]
    assert [n for n, _ in team.asked] == ["athena", "themis", "joseph", "themis", "joseph"]     # Thémis not asked twice


def test_a_task_from_athena_is_not_an_agreement(store, tmp_path):
    team = Team(athena=[hand(("reglages", "oui, applique"))], themis=["D'accord ? [QUESTION]"])
    service = team.service(store, tmp_path)
    play(service, lambda: service.start("Change l'eau"))
    assert "ne vaut pas accord" in team.asked[1][1]


def test_crash_and_restart_never_leave_a_mission_running(store, tmp_path):
    team = Team(athena=[RuntimeError("boom")])
    service = team.service(store, tmp_path)
    play(service, lambda: service.start("x"))
    assert store.missions()[0]["state"] == "erreur" and team.runs.runs()[0]["ok"] == 0
    m = store.add_mission("y", NOW)
    store.add_step(m["id"], "joseph", "y", NOW, "cours")
    team.service(store, tmp_path)
    assert store.mission(m["id"])["state"] == "erreur" and "redémarrage" in store.mission(m["id"])["steps"][0]["result"]


def test_a_refused_agent_is_not_called(store, tmp_path):
    team = Team(athena=[hand(("joseph", "x"))], joseph=["jamais"])
    service = team.service(store, tmp_path, refuse=lambda chat: "Joseph est en pause." if chat == "joseph" else None)
    play(service, lambda: service.start("x"))
    assert store.missions()[0]["steps"][0]["result"] == "Joseph est en pause." and len(team.asked) == 1


def test_split_steps_ignores_bad_blocks():
    assert split_steps("Ok\n```confier\npas du json\n```", {"joseph"}) == ("Ok", [])
    assert split_steps('```confier\n{"agent": "joseph", "tache": "a"}\n```', {"joseph"}) == ("", [{"agent": "joseph", "task": "a"}])


# ---------------------------------------------------------------------- memory
def test_memory_proposed_then_kept_and_told_once(store):
    memory = qg.Memory(store)
    assert memory.wrap("coach", "salut", "s1") == "salut"
    mine = store.remember("Je suis allergique aux noix", NOW)
    theirs = store.remember("Il préfère le matin", NOW, "preference", source="coach")
    store.remember("Secret de Joseph", NOW, scope="joseph")
    told = memory.wrap("coach", "salut", "s1")
    assert "noix" in told and "matin" not in told and "Secret" not in told and told.endswith("salut")
    assert memory.wrap("coach", "encore", "s1") == "encore"          # same conversation, nothing new
    assert "noix" in memory.wrap("coach", "salut", "s2")
    store.remember("Il préfère le matin", NOW, "preference", memory_id=theirs)
    assert "matin" in memory.wrap("coach", "x", "s1")
    store.forget(mine), store.forget(theirs)
    assert "oublie" in memory.wrap("coach", "x", "s1")
    assert store.remember("Secret de joseph", NOW, scope="joseph") == store.memory()[0]["id"]    # no duplicate
    with pytest.raises(qg.QGError):
        store.remember("x", NOW, "autre")


# ---------------------------------------------------------------------- planning
def test_planning_next_passage_and_today(tmp_path):
    folder = tmp_path / "pheme"
    folder.mkdir()
    (folder / "agent.yaml").write_text("nom: Phémé\nplanning:\n  - {quoi: Relevé, toutes_les: 20}\n"
                                       "  - {quoi: Bilan, heure: '09:00', jours: [mer, dim]}\n  - {quoi: Cassé, heure: 'midi'}\n")
    jobs = qg.yaml_jobs(agents_mod.registry(tmp_path))
    assert [j["title"] for j in jobs] == ["Relevé", "Bilan"]
    ran = {"agent": "pheme", "kind": "planifié", "ok": 1, "started_at": int(NOW.replace(hour=9, minute=1).timestamp())}
    plan = qg.planning(jobs, NOW, [ran])
    assert plan[0]["next"].startswith("2026-12-27T09:00") and plan[0]["today"] == "ok"
    assert plan[1]["every"] == 20 and plan[1]["next"] is None


# ---------------------------------------------------------------------- Heimdall
def hermes(answer, calls):
    def handler(request):
        calls.append(json.loads(request.content)["messages"][0]["content"])
        if answer is None:
            return httpx.Response(500)
        body = json.dumps({"choices": [{"delta": {"content": answer}}]})
        return httpx.Response(200, content=f"data: {body}\n\ndata: [DONE]\n\n".encode(), headers={"content-type": "text/event-stream"})
    return CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(handler))


@pytest.fixture
def guard(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("HERMES_STATE_DB", str(tmp_path / "none.db"))
    sent, calls = [], []

    def make(answer='{"explication": "Le disque se remplit.", "action": "Fais de la place."}', refuse=None):
        monitor = Monitor(SystemStore(tmp_path / "db.sqlite"), config(), sampler=FakeSampler())
        monitor.notify = lambda title, body: sent.append((title, body))
        watch = heimdall_mod.Heimdall(monitor, hermes(answer, calls), RunJournal(monitor.store, EXAMPLES), refuse, EXAMPLES)
        monitor.watchman = lambda: watch.on_duty
        return monitor, watch
    return make, sent, calls


def raise_it(monitor, key="disk", ago=0):
    monitor._set(key, True, "warn", "Disque presque plein", "91 %", int(time.time()) - ago)


def test_heimdall_explains_a_new_alert_with_one_notification(guard):
    make, sent, calls = guard
    monitor, watch = make()
    assert asyncio.run(watch.tick()) == 0 and calls == []              # no alert, no call
    raise_it(monitor)
    assert sent == []                                                  # he announces it, not the monitor
    assert asyncio.run(watch.tick()) == 1
    assert sent == [("Disque presque plein", "Le disque se remplit. Fais de la place.")]
    assert monitor.store.open_alert("disk")["why"] == "Le disque se remplit."
    raise_it(monitor)
    assert asyncio.run(watch.tick()) == 0 and len(calls) == 1 and "91 %" in calls[0]
    monitor.store.resolve_alert("disk", int(time.time()))              # back within the day: same words, no new call
    raise_it(monitor)
    assert asyncio.run(watch.tick()) == 1 and len(calls) == 1 and len(sent) == 2


@pytest.mark.parametrize("answer,key,refuse,asked", [
    (None, "disk", None, 1), ("pas du json", "disk", None, 1), ("x", "budget", None, 0), ("x", "service:hermes", None, 0),
    ("x", "disk", lambda agent: "limite", 0)])
def test_heimdall_always_has_something_to_say(guard, answer, key, refuse, asked):
    make, sent, calls = guard
    monitor, watch = make(answer, refuse)
    raise_it(monitor, key)
    asyncio.run(watch.tick())
    assert len(sent) == 1 and heimdall_mod.known(key)[0] in sent[0][1] and len(calls) == asked


def test_heimdall_says_nothing_of_an_alert_already_over(guard):
    make, sent, calls = guard
    monitor, watch = make()
    raise_it(monitor)
    monitor.store.resolve_alert("disk", int(time.time()))
    assert asyncio.run(watch.tick()) == 0 and sent == [] and calls == []


def test_old_database_gets_the_new_columns(tmp_path):
    store = SystemStore(tmp_path / "old.db")
    store.conn.execute("ALTER TABLE sys_alerts DROP COLUMN why")
    store.conn.execute("ALTER TABLE sys_alerts DROP COLUMN advice")
    again = SystemStore(tmp_path / "old.db")
    again.raise_alert("cpu", "warn", "t", "d", 10)
    assert again.unexplained(0)[0]["why"] == ""


# ---------------------------------------------------------------------- daily limits
def test_daily_limit_holds_for_argos_too(tmp_path):
    runs = SystemStore(tmp_path / "db.sqlite")
    studio = AtelierService(AtelierStore(tmp_path / "db.sqlite"), runs=runs, registry=EXAMPLES, now=lambda: NOW)
    cap = next(a.max_par_jour for a in EXAMPLES() if a.id == "argos")
    for k in range(cap):
        runs.start_run("argos", "claude", "planifié", "Briefing", "", int(NOW.timestamp()) - k)
    app = FastAPI()
    life = type("Life", (), {"now": staticmethod(lambda: NOW), "db": None})()
    app.include_router(briefing_router(BriefingService(life, None, refuse=studio.refuse), lambda: None))
    answer = TestClient(app).post("/api/briefing/run")
    assert answer.status_code == 423 and "limite" in answer.json()["detail"]
    studio.now = lambda: NOW + timedelta(days=1)
    assert studio.refuse("argos") is None


def test_every_agent_that_costs_has_a_limit():
    assert [a.id for a in EXAMPLES() if a.actif and a.moteur in ("hermes", "claude") and not a.max_par_jour] == []


# ---------------------------------------------------------------------- API
def test_api(store, tmp_path):
    team = Team(athena=["Fait."])
    service = team.service(store, tmp_path)
    app = FastAPI()
    app.include_router(qg_router(service, lambda: None, Monitor(team.runs, system.load_config(EXAMPLE_HOME / "config" / "system.yaml"))))
    with TestClient(app) as api:
        made = api.post("/api/qg/missions", json={"text": "Ajoute du lait"}).json()
        for _ in range(100):
            m = api.get("/api/qg/missions").json()["missions"][0]
            if m["state"] == "livre":
                break
            time.sleep(0.02)
        assert m["id"] == made["id"] and m["state"] == "livre"
        assert api.post(f"/api/qg/missions/{m['id']}/again").status_code == 422
        assert api.post(f"/api/qg/missions/{m['id']}/done").json()["missions"][0]["state"] == "fini"
        assert api.delete(f"/api/qg/missions/{m['id']}").json() == {"missions": []}
        plan = api.get("/api/qg/planning").json()["jobs"]
        assert {"argos", "coach", "heimdall"} <= {j["agent"] for j in plan}
        brain = api.post("/api/qg/brain", json={"text": "Je cours le mardi", "kind": "fait"}).json()
        assert brain["memory"][0]["state"] == "actif"
        guide = brain["guides"][0]
        assert api.get(f"/api/qg/guides/{guide['agent']}/{guide['file']}").json()["text"]
        assert api.get("/api/qg/guides/coach/agent.yaml").status_code == 404
        assert api.get("/api/qg/guides/coach/../../config/system.yaml").status_code == 404

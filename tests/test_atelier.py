"""The video workshop: queue, hours, retries, pauses, notifications, API, and the worker with fake agents."""
import json
import os
import stat
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atelier import script_lint, worker
from core import claude_runner, pauses
from core.atelier import AtelierError, AtelierStore, clean, slugify
from core.system import SystemStore
from server import atelier as api

PARIS = ZoneInfo("Europe/Paris")
T0 = datetime(2027, 1, 4, 12, 0, tzinfo=PARIS)
TOKEN = "t" * 32


@pytest.fixture
def store(tmp_path):
    return AtelierStore(tmp_path / "db.sqlite")


def at(day, hour, minute=0):
    return T0.replace(day=day, hour=hour, minute=minute)


def step(store, now, name, result="ok", **kw):
    job = store.claim(now)
    assert job and job["step"] == name, job
    return store.finish(job["id"], name, result, now, **kw)


def to_voiced(store, day=4):
    step(store, at(day, 21), "script")
    step(store, at(day, 21, 30), "factcheck")
    step(store, at(day, 21, 45), "script_review")
    return step(store, at(day, 22, 20), "preview")


# ---------------------------------------------------------------------- the queue
def test_a_video_goes_from_topic_to_published(store):
    job = store.add("Œdipe et le Sphinx", T0)
    assert job["slug"] == "oedipe-et-le-sphinx" and job["planned_date"] == "2027-01-05"
    assert store.claim(at(4, 20, 59)) is None                       # the script starts the evening before
    assert to_voiced(store)["preview_until"].startswith("2027-01-05T00:30")
    assert store.claim(at(5, 0, 29)) is None                        # waits for the answer
    step(store, at(5, 0, 30), "render")
    assert step(store, at(5, 2), "critique", score=86)["score"] == 86
    assert step(store, at(5, 3), "final")["state"] == "ready"
    store.tick(at(5, 19, 29))
    assert store.job(job["id"])["state"] == "ready"
    store.tick(at(5, 19, 30))
    assert store.job(job["id"])["state"] == "notified"
    store.published(job["id"], at(5, 19, 40), "https://www.tiktok.com/@x/video/1")
    store.tick(at(5, 19, 51))
    titles = [n["title"] for n in store.to_send(at(5, 19, 52))]
    assert any("heure de publier" in t for t in titles) and any("Épingle" in t for t in titles)


def test_preview_ok_starts_the_render_at_once_and_a_correction_goes_back(store):
    job = store.add("Icare", T0)
    to_voiced(store)
    store.preview_answer(job["id"], at(4, 22, 40), False, "voix trop lente")
    again = store.claim(at(4, 22, 41))
    assert again["step"] == "preview" and again["note"] == "voix trop lente"
    store.finish(job["id"], "preview", "ok", at(4, 22, 50))
    store.preview_answer(job["id"], at(4, 22, 55), True)
    assert store.claim(at(4, 22, 56))["step"] == "render"
    with pytest.raises(AtelierError):
        store.preview_answer(job["id"], at(4, 22, 57), True)


def test_refused_script_twice_then_blocked_then_retry(store):
    job = store.add("Icare", T0, asap=True)
    for _ in range(2):
        step(store, T0, "script")
        assert step(store, T0, "factcheck", "fix", text="date fausse")["state"] == "needs_fix"
    step(store, T0, "script")
    assert step(store, T0, "factcheck", "fix", text="date fausse")["state"] == "blocked"
    assert store.claim(T0) is None
    assert store.retry(job["id"], T0)["state"] == "needs_fix"
    assert store.claim(T0)["step"] == "script"


def test_under_the_bar_waits_for_the_person(store):
    job = store.add("Icare", T0, asap=True)
    for name in ("script", "factcheck", "script_review", "preview"):
        step(store, T0, name)
    store.preview_answer(job["id"], T0, True)
    for expected in ("needs_rework", "needs_rework", "held"):
        step(store, T0, "render")
        assert step(store, T0, "critique", "fix", text="plan 4 vide", score=61)["state"] == expected
    assert store.claim(T0) is None
    assert store.accept(job["id"], T0)["forced"] == 1
    assert step(store, T0, "final")["state"] == "ready"
    assert store.feedback(job["id"], T0, "refais la fin", redo=True)["state"] == "needs_rework"


def test_technical_failures_limit_and_restart(store):
    job = store.add("Icare", T0, asap=True)
    step(store, T0, "script", "fail", text="panne")
    assert store.claim(T0 + timedelta(minutes=9)) is None
    late = T0 + timedelta(minutes=11)
    step(store, late, "script", "limit", retry_at=late + timedelta(hours=2))
    assert store.claim(late + timedelta(hours=1)) is None
    later = late + timedelta(hours=2)
    assert store.claim(later)["step"] == "script"
    again = store.claim(later)                          # the worker restarted in the middle
    assert again["step"] == "script" and store.job(job["id"])["tries"] == 1
    store.finish(job["id"], "script", "fail", later)
    far = later + timedelta(hours=1)
    assert step(store, far, "script", "fail", text="panne")["state"] == "blocked"
    with pytest.raises(AtelierError):
        store.finish(job["id"], "script", "ok", far)


def test_late_video_moves_and_pushes_only_what_collides(store):
    a = store.add("Icare", T0)
    b = store.add("Orphée", T0)
    c = store.add("Méduse", T0, day=date(2027, 1, 9))
    store.tick(at(5, 19, 30))
    assert [store.job(j["id"])["planned_date"] for j in (a, b, c)] == ["2027-01-06", "2027-01-07", "2027-01-09"]
    with pytest.raises(AtelierError):
        store.add("Persée", T0, day=date(2027, 1, 9))


def test_pauses_hold_every_level_and_end_alone(store):
    store.add("Icare", T0, asap=True)
    for scope, target in (("pole", "Atelier des Muses"), ("agent", "sheherazade"), ("step", "script")):
        pauses.pause(store.conn, scope, target, T0, T0 + timedelta(days=2))
        assert store.claim(T0) is None
        assert store.waiting(store.jobs()[0], T0) == "en pause"
        pauses.resume(store.conn, scope, target)
    pauses.pause(store.conn, "pole", "atelier des muses", T0, T0 + timedelta(hours=1))
    after = T0 + timedelta(hours=1)
    store.tick(after)
    assert pauses.active(store.conn, after) == [] and store.claim(after)
    assert any(n["title"] == "Pause terminée" for n in store.to_send(after))
    pauses.pause(store.conn, "step", "script", after)
    assert store.must_stop(after)
    assert store.finish(1, "script", "wait", after)["tries"] == 0
    with pytest.raises(pauses.PauseError):
        pauses.pause(store.conn, "pole", "x", T0, T0)


def test_short_of_music_credits_or_the_day_s_runs(store):
    store.heartbeat(T0, {"music": 1, "credits_left": 1200, "disk_free_gb": 18})
    store.add("Icare", T0)
    assert store.claim(at(4, 21)) is None                           # needs 5 tracks, except for a trial
    trial = store.add("Essai", T0, asap=True)
    assert store.claim(T0, lambda a: 4, {"sheherazade": 4}) is None
    for name in ("script", "factcheck", "script_review"):
        step(store, T0, name)
    assert store.claim(T0) is None and "Crédits" in store.waiting(store.job(trial["id"]), T0)
    keys = [n["title"] for n in store.open_notes()]
    assert "Il manque des musiques" in keys and "Limite du jour atteinte" in keys


def test_agent_notes_are_limited_quiet_at_night_and_never_carry_a_key(store):
    night = at(5, 2)
    sent = [store.agent_note("dedale", "info", f"t{i}", "", "", night, "") for i in range(5)]
    assert sent == [True, True, True, False, False]
    assert not store.agent_note("clio", "info", "x", "", "k", night, "") or \
        not store.agent_note("clio", "info", "y", "", "k", night, "")
    assert store.to_send(night) == []
    store.agent_note("momos", "urgent", "Alerte", "clé sk_abcdef1234567890", "", night, "")
    (one,) = store.to_send(night)
    assert "sk_" not in one["body"] and len(store.to_send(at(5, 8))) == 4
    assert "act.abc" not in clean("jeton act.abcdefgh12345") and slugify("  L'Été ! ") == "l-ete"


# ---------------------------------------------------------------------- claude -p
def test_claude_answers():
    ok = claude_runner.parse(json.dumps({"is_error": False, "result": "fait", "total_cost_usd": 2.5,
                                         "modelUsage": {"a": {"costUSD": 0.1}, "b": {"costUSD": 2.4}}}), "", T0)
    assert ok.text == "fait" and ok.model == "b" and ok.cost_usd == 2.5
    limit = {"is_error": True, "subtype": "success", "api_error": "usage_limit_reached",
             "result": "You've hit your limit · your 5-hour limit resets 4:10am (Europe/Paris)"}
    with pytest.raises(claude_runner.LimitReached) as hit:
        claude_runner.parse(json.dumps(limit), "", T0)
    assert hit.value.until == datetime(2027, 1, 5, 4, 12, tzinfo=PARIS)
    assert claude_runner.limit_until("resets Jan 9, 11am", T0) == datetime(2027, 1, 9, 11, 2, tzinfo=PARIS)
    assert claude_runner.limit_until("?", T0) == T0 + timedelta(hours=1)
    with pytest.raises(claude_runner.ClaudeError):
        claude_runner.parse("", "boom", T0)


def test_environment_never_carries_keys(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "ATELIER_WORKER_TOKEN"):
        monkeypatch.setenv(k, "x")
    env = claude_runner.environment(("ELEVENLABS_", "ATELIER_WORKER"), TMPDIR="/t")
    assert env["TMPDIR"] == "/t" and not [k for k in env if "KEY" in k and k.startswith(("ANTH", "ELEV"))]
    assert "ATELIER_WORKER_TOKEN" not in env


def lines(n=25, words=10):
    return [{"id": f"l{i}", "text": " ".join(["mot"] * words)} for i in range(n)]


def test_script_lint():
    assert script_lint.lint(lines()) == []
    bad = lines(25, 10)
    bad[3]["text"] = " ".join(["mot"] * 30)
    bad[4]["id"] = "l3"
    bad[5]["say"] = "[whispers mot"
    assert len(script_lint.lint(bad)) == 3
    assert "mots" in script_lint.lint(lines(25, 4))[0] and script_lint.lint({}) != []


# ---------------------------------------------------------------------- API + worker
@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv("ATELIER_WORKER_TOKEN", TOKEN)
    monkeypatch.setenv("ATELIER_HOME", str(tmp_path / "shop"))
    clock = [T0]
    service = api.AtelierService(AtelierStore(tmp_path / "db.sqlite"), runs=SystemStore(tmp_path / "db.sqlite"),
                                 registry=lambda: [], now=lambda: clock[0])
    app = FastAPI()
    app.include_router(api.router(service, lambda: None))
    app.include_router(api.pauses_router(service, lambda: None))
    client = TestClient(app)
    client.clock, client.service = clock, service
    return client


def auth(**extra):
    return {"Authorization": f"Bearer {TOKEN}", **extra}


def test_worker_routes_need_the_token_and_are_local(studio, monkeypatch):
    assert studio.post("/api/atelier/worker/next").status_code == 401
    assert studio.post("/api/atelier/worker/next", headers=auth(**{"X-Forwarded-For": "1.2.3.4"})).status_code == 401
    assert studio.post("/api/atelier/worker/next", headers=auth()).json() == {"job": None}
    monkeypatch.setenv("ATELIER_WORKER_TOKEN", "")
    assert studio.post("/api/atelier/worker/next", headers={"Authorization": "Bearer "}).status_code == 503


def test_files_stay_in_the_folder(studio, tmp_path):
    job = studio.post("/api/atelier/jobs", json={"title": "Icare"}).json()
    folder = tmp_path / "shop/videos/icare"
    folder.mkdir(parents=True)
    (folder / "icare.mp4").write_bytes(b"0123456789")
    (folder / "publication.md").write_text("# x\n\n## Légende (à copier)\n\n```\nIcare\n#mythe\n```\n\n"
                                           "## Commentaire des sources à épingler (à copier)\n```\nOvide\n```\n")
    (tmp_path / "shop/videos/secret.md").write_text("non")
    d = studio.get(f"/api/atelier/jobs/{job['id']}").json()
    assert d["caption"] == "Icare\n#mythe" and d["comment"] == "Ovide" and d["files"] == {"video": "icare.mp4"}
    part = studio.get(f"/api/atelier/jobs/{job['id']}/files/icare.mp4", headers={"Range": "bytes=2-4"})
    assert part.status_code == 206 and part.content == b"234"
    for name in ("..%2Fsecret.md", "nope.mp4", "verdicts"):
        assert studio.get(f"/api/atelier/jobs/{job['id']}/files/{name}").status_code == 404


def test_pause_api(studio):
    r = studio.post("/api/pauses", json={"scope": "agent", "target": "coach", "hours": 48}).json()["pauses"]
    assert r[0]["until"].startswith("2027-01-06T12:00")
    assert studio.app and studio.service.refuse("coach") and not studio.service.refuse("themis")
    assert studio.delete("/api/pauses/agent/coach").json()["pauses"] == []


FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
text = sys.stdin.read()
task, slug = re.search(r"TASK (\\w+) (\\S+)", text).groups()
home = Path.cwd(); d = home / "videos" / slug; out = home / "work/engine/out"
open(home / "calls.txt", "a").write(task + ("*" if text.startswith("REPRISE") else "") + "\\n")
plan = json.loads((home / "plan.json").read_text())
todo = plan.get(task, [])
act = todo.pop(0) if todo else {}
(home / "plan.json").write_text(json.dumps(plan))
if act.get("limit"):
    print(json.dumps({"is_error": True, "api_error": "usage_limit_reached", "result": "hit your limit, resets 4am"})); sys.exit(1)
assert not [k for k in os.environ if k.startswith(("ELEVENLABS", "ATELIER_WORKER"))]
def w(name, value="x"): (d / name).write_text(value)
if task.startswith("script"):
    w("script.md"); w("publication.md")
    w("lines.json", json.dumps([{"id": f"l{i}", "text": " ".join(["mot"] * act.get("words", 10))} for i in range(25)]))
if task == "factcheck": w("factcheck.md")
if task == "wording": w("wording-review.md")
if task == "voice": w("timing.json", json.dumps({"fps": 30, "total": 2400})); w("hook-10s.mp3")
if task.startswith("characters"): w("character-sheet.jpg")
if task in ("sound", "rework"):
    w("sfx-cues.json"); w("mix-report.txt", "RESULT: OK"); w("mix-report-sans-musique.txt", "RESULT: OK")
    out.mkdir(parents=True, exist_ok=True)
    for n in ("mix", "mix-nomusic"): (out / f"{slug}-{n}.wav").write_text("x")
(d / "verdicts" / f"{task}.json").write_text(json.dumps({"result": "ok", "score": 88, "text": "bien", **act}))
print(json.dumps({"is_error": False, "result": "fait", "total_cost_usd": 1.5, "modelUsage": {"claude-x": {"costUSD": 1.5}}}))
"""
FAKE_TOOL = """#!/usr/bin/env python3
import json, sys
from pathlib import Path
name, args = Path(sys.argv[0]).name, sys.argv[1:]
if name == "npx": Path(args[4]).write_text("silent")
elif name == "ffmpeg": Path(args[-1]).write_text("made")
"""
FAKE_GATE = """import json, sys
from pathlib import Path
slug = sys.argv[1]; draft = "--video" in sys.argv
plan = Path("gate.json"); todo = json.loads(plan.read_text()) if plan.exists() else []
ok = todo.pop(0) if todo else True
plan.write_text(json.dumps(todo))
Path(f"videos/{slug}/quality{'-draft' if draft else ''}.json").write_text(json.dumps({"pass": ok, "score": 90,
    "measures": [{"label": "Pic", "value": 0, "unit": "dB", "block": "-1", "block_ok": ok}]}))
sys.exit(0 if ok else 1)
"""


@pytest.fixture
def shop(tmp_path, monkeypatch, studio):
    home = tmp_path / "shop"
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in (("claude", FAKE_CLAUDE), ("npx", FAKE_TOOL), ("ffmpeg", FAKE_TOOL), ("node", FAKE_TOOL)):
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(0o755 | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")
    monkeypatch.setattr(worker, "CLAUDE", str(bin_ / "claude"))
    for folder in ("pipeline/tasks", "pipeline/scripts", "agents", "work/engine/src/icare"):
        (home / folder).mkdir(parents=True)
    for task in ("script", "script_fix", "factcheck", "wording", "voice", "characters", "sheet_review",
                 "characters_fix", "drawing", "sound", "rework", "critique"):
        (home / f"pipeline/tasks/{task}.md").write_text(f"TASK {task} {{slug}}\n{{note}} {{{{x}}}} {{autre}}")
    (home / "pipeline/scripts/quality_gate.py").write_text(FAKE_GATE)
    (home / "pipeline/feedback-log.md").write_text("# Retours\n")
    (home / "pipeline/atelier-settings.yaml").write_text(
        "switches: { character_preview: on }\nproduction: { script_at: '21:00', max_critique_loops: 1, music_min: 5 }\n"
        "publishing: { current_slot: '20:30' }\nmodels:\n  dedale: { model: claude-x, effort: high }\n")
    (home / "plan.json").write_text("{}")

    class Local(worker.Eterland):
        def post(self, path, body=None, tries=1):
            r = studio.post(f"/api/atelier/worker/{path}", json=body or {}, headers=auth())
            assert r.status_code == 200, r.text
            return r.json()

    w = worker.Worker(Local(token=TOKEN), home)
    w.studio = studio
    w.plan = lambda **p: (home / "plan.json").write_text(json.dumps(p))
    w.calls = lambda: (home / "calls.txt").read_text().split()
    w.state = lambda: studio.get("/api/atelier").json()["jobs"][0]["state"]
    monkeypatch.setattr(worker, "now", lambda: studio.clock[0])
    free = type("Usage", (), {"free": 20e9})        # not the disk of the machine that runs the tests
    monkeypatch.setattr(worker.shutil, "disk_usage", lambda path: free)
    return w


def test_worker_makes_a_whole_video(shop):
    shop.beat()
    assert shop.studio.get("/api/atelier").json()["settings"]["slot"] == "20:30"
    job = shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True}).json()
    shop.plan(script=[{"words": 3}], sheet_review=[{"result": "fix", "text": "trop proche"}],
              critique=[{"result": "fix", "text": "plan 4"}])
    for _ in range(4):
        assert shop.once()
    assert shop.state() == "voiced" and not shop.once()
    shop.studio.post(f"/api/atelier/jobs/{job['id']}/preview", json={"ok": True})
    while shop.once():
        pass
    assert shop.state() == "ready"
    assert shop.calls() == ["script", "script_fix", "factcheck", "wording", "voice", "characters", "sheet_review",
                            "characters_fix", "drawing", "sound", "critique", "rework", "critique"]
    d = shop.studio.get(f"/api/atelier/jobs/{job['id']}").json()
    assert d["files"]["video"] == "icare.mp4" and d["files"]["plain"] and d["score"] == 88
    assert sum(e["cost_usd"] or 0 for e in d["events"]) == 1.5 * 13
    assert shop.studio.service.runs_today("dedale") >= 0
    shop.studio.post(f"/api/atelier/jobs/{job['id']}/feedback", json={"text": "bravo\npour la fin"})
    shop.beat()
    shop.beat()
    log = (shop.home / "pipeline/feedback-log.md").read_text()
    assert log.count("« bravo pour la fin »") == 1


def test_worker_resumes_after_the_limit_without_paying_twice(shop):
    shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True})
    for _ in range(3):
        shop.once()
    shop.plan(characters=[{"limit": True}])
    shop.once()
    assert shop.state() == "approved" and not shop.once()
    shop.studio.clock[0] = datetime(2027, 1, 5, 4, 5, tzinfo=PARIS)
    shop.once()
    assert shop.state() == "voiced"
    assert shop.calls()[3:] == ["voice", "characters", "characters*", "sheet_review"]


def test_measures_out_of_range_go_back_without_a_model(shop):
    job = shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True}).json()
    shop.beat()
    for _ in range(4):
        shop.once()
    shop.studio.post(f"/api/atelier/jobs/{job['id']}/preview", json={"ok": True})
    (shop.home / "gate.json").write_text("[false, true, false]")        # draft, draft, final
    shop.once(), shop.once()
    assert shop.state() == "needs_rework" and "critique" not in shop.calls()
    while shop.once():
        pass
    assert shop.state() == "held"
    shop.studio.post(f"/api/atelier/jobs/{job['id']}/accept")
    (shop.home / "gate.json").write_text("[false]")
    shop.once()
    assert shop.state() == "ready"


def test_a_pause_stops_between_two_runs(shop, monkeypatch):
    shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True})
    for _ in range(3):
        shop.once()
    real = worker.run

    def pause_after(cmd, cwd, env, timeout, text=None):
        out = real(cmd, cwd, env, timeout, text)
        shop.studio.post("/api/pauses", json={"scope": "agent", "target": "dedale", "hours": 1})
        return out
    monkeypatch.setattr(worker, "run", pause_after)
    shop.once()
    monkeypatch.setattr(worker, "run", real)
    assert shop.state() == "approved" and shop.calls()[3:] == ["voice"]
    shop.studio.delete("/api/pauses/agent/dedale")
    shop.once()
    assert shop.calls()[3:] == ["voice", "characters", "sheet_review"]


# ---------------------------------------------------------------------- songs sent from the page
FAKE_ADD = """import json, pathlib, sys
data = pathlib.Path(sys.argv[1]).read_bytes()
pathlib.Path("added.json").write_text(json.dumps(sys.argv[2:]))
print("mesure..."); print(json.dumps({"usable": len(data) > 20000, "text": "82 s à partir de 2:00"}))
"""


def test_a_song_goes_from_the_page_to_the_library(shop):
    send = lambda name, size, **q: shop.studio.post("/api/atelier/music", params={"name": name, **q}, content=b"x" * size)
    assert send("virus.exe", 50000).status_code == 422
    assert send("vide.mp3", 3).status_code == 422
    assert send("Army_Of_Lovers.mp3", 50000, note="commence à 2:06; rm -rf").json()["title"] == "Army Of Lovers"
    assert send("court.mp3", 15000).status_code == 200
    (shop.home / "pipeline/scripts/music_add.py").write_text(FAKE_ADD)

    def fetch(path, out):
        out.write_bytes(shop.studio.get(f"/api/atelier/worker/{path}", headers=auth()).content)
    shop.api.fetch = fetch
    shop.beat()
    songs = {s["title"]: s for s in shop.studio.get("/api/atelier").json()["songs"]}
    assert songs["Army Of Lovers"]["state"] == "ok" and songs["Army Of Lovers"]["text"] == "82 s à partir de 2:00"
    assert songs["court"]["state"] == "refused"
    assert not list(shop.studio.service.store.inbox.iterdir()) and not list((shop.home / "work/music-inbox").iterdir())
    assert shop.studio.get("/api/atelier/worker/music/1").status_code == 401


def test_the_composition_has_the_name_given_by_new_video():
    assert [worker.composition(s) for s in ("icare-2", "300-spartiates")] == ["Icare2", "300Spartiates"]

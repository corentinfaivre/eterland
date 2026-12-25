"""The video workshop: queue, hours, retries, pauses, notifications, API, and the worker with fake agents."""
import json
import os
import stat
from datetime import date, datetime, timedelta
from pathlib import Path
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
if "/usage" in sys.argv: print(json.dumps({"result": "Current week (all models): 14% used · resets Dec 27, 11am (Europe/Paris)"})); sys.exit()
text = sys.stdin.read()
task, slug = re.search(r"TASK (\\w+) (\\S+)", text).groups()
task = "making" if "TASK drawing" in text and "TASK sound" in text else "boards" if "boards.json, pas" in text else task
home = Path.cwd(); d = home / "videos" / slug; out = home / "work/engine/out"
went = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else ""
open(home / "talks.txt", "a").write(f"{task}:{went}\\n")
if went == "gone": sys.stderr.write("No conversation found with session ID: gone"); sys.exit(1)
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
if "DEUXIÈME CONTRÔLE" in text: w("wording-review.md")
if task == "wording": w("wording-review.md")
if task == "making": (d / "boards").mkdir(exist_ok=True); w("boards/1.jpg")
if task in ("voice", "making"): w("timing.json", json.dumps({"fps": 30, "total": 2400})); w("hook-10s.mp3")
if task.startswith("characters"): w("character-sheet.jpg")
if task in ("sound", "rework", "making"):
    w("sfx-cues.json"); w("mix-report.txt", "RESULT: OK"); w("mix-report-sans-musique.txt", "RESULT: OK")
    out.mkdir(parents=True, exist_ok=True)
    for n in ("mix", "mix-nomusic"): (out / f"{slug}-{n}.wav").write_text("x")
(d / "verdicts" / f"{task}.json").write_text(json.dumps({"result": "ok", "score": 88, "text": "bien", **act}))
print(json.dumps({"is_error": False, "result": "fait", "session_id": went or f"s-{task}", "num_turns": 10,
    "usage": {"input_tokens": 10, "cache_read_input_tokens": act.get("read", 100000)}, "total_cost_usd": 1.5, "modelUsage": {"claude-x": {"costUSD": 1.5}}}))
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


def test_one_maker_keeps_its_conversation(shop):
    conf = shop.home / "pipeline/atelier-settings.yaml"
    conf.write_text(conf.read_text().replace("character_preview: on", "character_preview: off")
                    .replace("production: {", "production: { one_maker: true, image_review: true,"))
    shop.beat()
    shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True})
    shop.plan(script=[{"words": 3}], drawing=[{"read": 3_000_000}], critique=[{"result": "fix", "text": "plan 4"}])
    for _ in range(4):
        assert shop.once()
    file = shop.home / "videos/icare/sessions.json"
    talks = lambda: (shop.home / "talks.txt").read_text().split()
    # the voice's conversation goes on with the characters; both checks of the text are one reading, never resumed
    assert talks() == ["script:", "script_fix:s-script", "factcheck:", "voice:", "characters:s-voice"]
    kept = json.loads(file.read_text())
    kept["dedale"]["id"] = "gone"
    file.write_text(json.dumps(kept))
    shop.once()                         # lost conversation, then one that has become too long
    assert talks()[5:] == ["drawing:gone", "drawing:", "sound:"]
    kept = json.loads(file.read_text())
    kept["dedale"]["at"] -= 2 * worker.WARM
    file.write_text(json.dumps(kept))
    while shop.once():
        pass
    assert shop.state() == "ready" and talks()[8:] == ["critique:", "rework:", "critique:"]


def test_one_conversation_makes_the_video_and_renders_once(shop):
    conf = shop.home / "pipeline/atelier-settings.yaml"
    conf.write_text(conf.read_text().replace("character_preview: on", "character_preview: off")
                    .replace("production: {", "production: { one_conversation: true, image_review: true,"))
    shop.beat()
    shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True})
    shop.plan(script=[{"words": 3}], factcheck=[{"result": "fix", "text": "le nom du père"}],
              boards=[{"result": "fix", "text": "plan 4"}])
    (shop.home / "gate.json").write_text("[false]")          # the only render comes back once, without a model to say so
    while shop.once():
        pass
    talks = (shop.home / "talks.txt").read_text().split()
    assert talks == ["script:", "script_fix:s-script", "factcheck:", "script_fix:s-script", "factcheck:",
                     "making:s-script", "boards:", "rework:s-script", "rework:s-script"]
    assert shop.state() == "ready" and not (shop.home / "videos/icare/draft.mp4").exists()


# ---------------------------------------------------------------------- songs sent from the page
FAKE_ADD = """import json, pathlib, sys
data = pathlib.Path(sys.argv[1]).read_bytes()
pathlib.Path("added.json").write_text(json.dumps(sys.argv[2:]))
print("mesure..."); print(json.dumps({"usable": len(data) > 20000, "text": "82 s à partir de 2:00"}))
"""


def test_one_maker_alone_with_the_measures_of_the_code(shop):
    conf = shop.home / "pipeline/atelier-settings.yaml"
    conf.write_text(conf.read_text().replace("character_preview: on", "character_preview: off")
                    .replace("production: {", "production: { one_maker: true,"))
    shop.beat()
    cache = shop.home / "work/engine/node_modules/.cache"
    (cache / "webpack").mkdir(parents=True)
    shop.studio.post("/api/atelier/jobs", json={"title": "Icare", "asap": True})
    while shop.once():
        pass
    assert shop.state() == "ready"
    assert shop.calls() == ["script", "factcheck", "voice", "characters", "drawing", "sound"]
    assert cache.parent.is_dir() and not cache.exists()     # hundreds of MB per render on the server
    events = shop.studio.get("/api/atelier/jobs/1").json()["events"]
    # the fake always answers 1.5 $: the three tasks that go on with the voice's conversation cost nothing more
    assert sum(e["cost_usd"] or 0 for e in events) == 1.5 * 3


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


# ---------------------------------------------------------------------- the days before the automatic start
def test_the_clock_waits_for_the_first_day(store):
    store.put("auto_from", "2027-01-07")
    late = store.add("Icare", T0)
    assert late["planned_date"] == "2027-01-07"
    soon = store.add("Médée", T0, day=date(2027, 1, 5))
    assert store.claim(at(4, 22)) is None and "07/01" in store.waiting(soon, at(4, 22))
    early = store.add("Charlemagne", T0, day=date(2027, 1, 6), asap=True)
    assert (early["asap"], early["early"], early["planned_date"]) == (0, 1, "2027-01-06")
    assert store.claim(T0)["id"] == early["id"]                     # made at once, published on its day


def test_a_trial_can_get_a_day(store):
    job = store.add("Charlemagne", T0, asap=True)
    job = store.move(job["id"], T0, date(2027, 1, 7))
    assert (job["asap"], job["early"], job["planned_date"]) == (0, 1, "2027-01-07")


def test_one_video_in_five_asks_to_follow(store):
    asked = []
    for i in range(11):
        store.add(f"Sujet {i}", T0, asap=True)
        job = store.claim(T0)
        asked.append(job["follow"])
        store.finish(job["id"], "script", "ok", T0)
        store.cancel(job["id"], T0) if i == 0 else store._set(job["id"], T0, state="published")
    assert asked[1:].count(1) == 2
    first = asked.index(1)
    assert asked[first + 5] == 1


# ---------------------------------------------------------------------- videos made elsewhere
MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 5000


def send_video(studio, data=MP4, token="ab" * 8, piece=2000, **body):
    at_ = 0
    while at_ < len(data):
        r = studio.post(f"/api/atelier/upload/{token}?at={at_}", content=data[at_:at_ + piece])
        assert r.status_code == 200, r.text
        at_ = r.json()["size"]
    return studio.post("/api/atelier/own", json={"upload": token, "name": "film.mp4", "title": "Thésée", **body})


def test_my_own_video_waits_for_its_day(studio):
    store = studio.service.store
    r = send_video(studio, day="2027-01-05", caption="Une légende", comment="Une question ?")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["own"] and d["state"] == "ready" and d["caption"] == "Une légende" and d["files"]["video"] == "thesee.mp4"
    assert studio.get(f"/api/atelier/jobs/{d['id']}/files/thesee.mp4").content == MP4
    assert store.claim(at(5, 12)) is None                           # the agents never touch it
    assert studio.post(f"/api/atelier/jobs/{d['id']}/feedback", json={"text": "x", "redo": True}).status_code == 422
    d = studio.post(f"/api/atelier/jobs/{d['id']}/texts", json={"caption": "Autre", "comment": ""}).json()
    assert d["caption"] == "Autre"
    store.tick(at(5, 19, 30))
    assert store.job(d["id"])["state"] == "notified"
    assert send_video(studio, day="2027-01-05").status_code == 422   # the day is taken
    studio.post(f"/api/atelier/jobs/{d['id']}/cancel")
    assert not (store.own_videos / "thesee").exists()


def test_uploads_are_checked(studio):
    assert send_video(studio, data=b"pas une video" * 200).status_code == 422
    assert studio.post("/api/atelier/upload/..%2Fx?at=0", content=b"x").status_code in (404, 422)
    assert studio.post("/api/atelier/own", json={"upload": "cd" * 8, "name": "a.mp4", "title": "Rien"}).status_code == 422
    studio.post(f"/api/atelier/upload/{'ef' * 8}?at=0", content=b"abc")
    assert studio.post(f"/api/atelier/upload/{'ef' * 8}?at=9", content=b"zz").json() == {"size": 3}


# ---------------------------------------------------------------------- library, weekly limit
def test_songs_can_be_played(studio, tmp_path):
    folder = tmp_path / "shop/pipeline/music-library"
    folder.mkdir(parents=True)
    (folder / "a.mp3").write_bytes(b"0123456789")
    (folder / "INDEX.md").write_text("x")
    r = studio.get("/api/atelier/library/a.mp3", headers={"Range": "bytes=0-3"})
    assert r.status_code == 206 and r.content == b"0123"
    for name in ("INDEX.md", "..%2F..%2Fdb.sqlite", "b.mp3"):
        assert studio.get(f"/api/atelier/library/{name}").status_code == 404


USAGE = """You are currently using your subscription

Current session: 2% used · 17m of 5h · resets Dec 22, 5:50pm (Europe/Paris)
Current week (all models): 14% used · day 3 of 7 · resets Dec 27, 11am (Europe/Paris)
"""


def test_the_weekly_limit_is_measured_around_each_step(store):
    seen = claude_runner.plan_usage(USAGE)
    assert seen == {"five": 2.0, "five_resets": "Dec 22, 5:50pm", "week": 14.0, "resets": "Dec 27, 11am"}
    assert claude_runner.plan_usage("rien") == {}
    job = store.add("Icare", T0, asap=True)
    for a, b in ((10, 12), (12, 12), (12, 13)):
        store.usage(T0, {"week": a, "resets": "x"}, {"week": b, "resets": "x"}, job["id"])
    store.usage(T0, {"week": 99, "resets": "x"}, {"week": 1, "resets": "y"}, job["id"])     # a new week began
    assert store.usage_of(job["id"]) == 3
    view = store.usage_view(T0)
    assert view["week"] == 1 and view["studio_7d"] == 3 and view["per_video"] is None
    store._set(job["id"], T0, state="ready")
    assert store.usage_view(T0)["per_video"] == 3


# ---------------------------------------------------------------------- Calliope
def talk(studio, events, text="Salut", **kw):
    """Plays the worker's side of the chat with these events, and returns what the page receives."""
    import asyncio
    service = studio.service

    service.asks = asyncio.Queue()          # one event loop per call here
    async def both():
        got = []

        async def page():
            async for e in service.chat(text, **kw):
                got.append(e)

        async def shop():
            ask = await service.asks.get()
            for e in events:
                await service.talks[ask["id"]].put({"text": "", "cost_usd": None, **e})
            return ask
        ask, _ = await asyncio.gather(shop(), page())
        return ask, got
    return asyncio.run(both())


def test_calliope_acts_only_through_the_listed_actions(studio):
    answer = ('C\'est noté.\n```actions\n[{"do": "add", "title": "Médée", "day": "2027-01-08"}, {"do": "publish", "id": 1}, '
              '{"do": "pause", "who": "dedale", "hours": 3}, {"do": "move", "id": 99}, {"do": "add"}]\n```')
    ask, got = talk(studio, [{"type": "session", "text": "s1"}, {"type": "delta", "text": answer}, {"type": "end"}])
    text = got[0]["text"]
    assert "```" not in text and "✓ Sujet ajouté : **Médée**, 08/01" in text and "✓ En pause : dedale, 3 h" in text
    assert text.count("✗ Pas fait") == 3
    assert ask["session"] == "" and ask["state"]["videos"] == []
    ask, _ = talk(studio, [{"type": "end"}])
    assert ask["session"] == "s1" and ask["state"]["videos"][0]["titre"] == "Médée"


def test_calliope_answers_while_the_workshop_is_paused(studio):
    studio.post("/api/pauses", json={"scope": "pole", "target": "Atelier des Muses", "hours": 48})
    assert studio.service.refuse("calliope") is None
    _, got = talk(studio, [{"type": "delta", "text": '```actions\n{"do": "resume", "who": "tout"}\n```'}, {"type": "end"}])
    assert got[0]["text"] == "✓ Reprise : tout" and pauses.active(studio.service.store.conn, T0) == []


def test_chat_says_when_the_worker_is_away(studio, monkeypatch):
    import asyncio
    from server.coach import CoachError
    monkeypatch.setattr(api, "PICKED_UP", 0.05)

    async def go():
        async for _ in studio.service.chat("Salut"):
            pass
    with pytest.raises(CoachError):
        asyncio.run(go())


CHAT_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
text = sys.stdin.read()
if "/usage" in sys.argv: sys.exit(0)
Path("asked.json").write_text(json.dumps([sys.argv[1:], text]))
if "--resume" in sys.argv: sys.exit(1)
Path("pipeline/atelier-settings.yaml").write_text("production: [cassé")
for e in ({"type": "system", "session_id": "s9"},
          {"type": "assistant", "session_id": "s9", "message": {"content": [{"type": "tool_use", "name": "Read"}]}},
          {"type": "assistant", "session_id": "s9", "message": {"content": [{"type": "text", "text": "Bonjour"}]}},
          {"type": "result", "total_cost_usd": 0.2}):
    print(json.dumps(e), flush=True)
"""


def test_worker_side_of_the_chat(shop, monkeypatch):
    Path(worker.CLAUDE).write_text(CHAT_CLAUDE)
    before = (shop.home / "pipeline/atelier-settings.yaml").read_text()
    sent = []

    class Fake:
        def post(self, path, body=None, tries=1):
            if path == "chat":
                return {"ask": {"id": "a1", "text": "Salut", "state": {"x": 1}, "session": "vieux", "images": ["c.png"], "week": "2027-01"}}
            sent.append(body)

        def fetch(self, path, target):
            assert path == "stats/2027-01/c.png"
            target.write_bytes(b"png")
    monkeypatch.setattr(shop, "api", Fake())
    assert shop.chat()
    assert [e["type"] for e in sent] == ["session", "tool", "delta", "usage", "end"]
    args, text = json.loads((shop.home / "asked.json").read_text())
    assert "--resume" not in args and "stream-json" in args and "Salut" in text and "captures/2027-01/c.png" in text
    tools = args[args.index("--allowedTools") + 1]
    assert "Bash" not in tools and "Write" not in tools
    assert (shop.home / "pipeline/atelier-settings.yaml").read_text() == before


def test_stats_captures(studio):
    assert studio.post("/api/atelier/stats", content=b"%PDF").status_code == 422
    name = studio.post("/api/atelier/stats", content=b"\x89PNG....").json()["name"]
    r = studio.get(f"/api/atelier/worker/stats/2027-01/{name}", headers=auth())
    assert r.status_code == 200 and r.content == b"\x89PNG...."
    assert studio.get("/api/atelier/worker/stats/..%2F..%2Fx/y", headers=auth()).status_code == 404


# ---------------------------------------------------------------------- series, register, publishing, figures
def two_series(store):
    store.heartbeat(T0, {}, {"max_per_day": 2})
    store.set_series("bible", "La Bible", "12:00", "13:30")
    store.set_series("mythologie", "La mythologie", "18:30", "20:30")
    for n in range(1, 10):
        store.add_story(f"Récit {n}", T0, "bible")
    store.add_story("Cronos dévore ses enfants", T0, "mythologie", "avaler l'avenir")
    store.add_story("Prométhée vole le feu", T0, "mythologie")


def test_each_series_has_its_place_in_the_day(store):
    two_series(store)
    store.fill(T0)
    store.fill(T0)
    jobs = store.jobs()
    bible = [j for j in jobs if j["series"] == "bible"]
    assert [(j["title"], j["planned_date"], j["episode"]) for j in bible[:2]] == [
        ("Récit 1", "2027-01-05", 1), ("Récit 2", "2027-01-06", 2)]
    assert len(bible) == 7 and len(jobs) == 9 and [s["title"] for s in store.to_tell("bible")] == ["Récit 8", "Récit 9"]
    hours = [store.hour_of(j) for j in bible]
    assert all("12:00" <= h <= "13:30" for h in hours) and len(set(hours)) > 3
    myth = next(j for j in jobs if j["title"].startswith("Cronos"))
    assert "18:30" <= store.hour_of(myth) <= "20:30" and myth["angle"] == "avaler l'avenir"
    brief = store.series_brief(bible[1])
    assert brief["before"] == ["Récit 1"] and brief["next"] == "Récit 3" and brief["episode"] == 2


def test_a_late_episode_pushes_only_its_series_and_numbers_follow(store):
    two_series(store)
    store.fill(T0)
    first, second = [j for j in store.jobs() if j["series"] == "bible"][:2]
    store.move(first["id"], T0)
    assert store.job(second["id"])["planned_date"] == "2027-01-07"
    assert [j["planned_date"] for j in store.jobs() if j["series"] == "mythologie"] == ["2027-01-05", "2027-01-06"]
    store.cancel(first["id"], T0)
    store.fill(T0)
    assert store.job(second["id"])["episode"] == 1                  # not written yet: takes the free number
    mine = store.add("Jeanne d'Arc", T0, day=date(2027, 1, 7))      # a day I choose moves an episode, not my video
    assert mine["planned_date"] == "2027-01-07"
    assert sum(j["planned_date"] == "2027-01-07" for j in store.jobs()) == 2


def test_a_story_is_never_told_twice(store):
    two_series(store)
    store.add_story("Thésée et le Minotaure", T0, made=True)
    for title in ("Thésée", "Le Minotaure de Thésée", "Récit 3"):
        with pytest.raises(AtelierError, match="déjà racontée"):
            store.add(title, T0)
    store.add_story("Hercule et l'hydre", T0, "mythologie")
    with pytest.raises(AtelierError):
        store.add_story("Héraclès contre l'hydre", T0, "mythologie")
    assert store.add("Thésée", T0, again=True)["title"] == "Thésée"
    assert store.add("Ariane abandonnée", T0)
    assert "Thésée et le Minotaure" in [r["title"] for r in store.register()]


class FakeOutlet:
    def __init__(self):
        self.sent, self.answers, self.fail = [], [], None

    def account(self):
        return {"id": "a", "name": "chaine", "followers": 120}

    def publish(self, video, caption, key):
        self.sent.append((video.name, caption, key))
        if self.fail:
            raise self.fail
        return f"p{len(self.sent)}"

    def look(self, remote_id):
        return self.answers.pop(0)

    def stats(self, remote_id):
        return {"views": 900, "likes": 80, "follows": 12, "avg_s": 31.5, "full": None}


@pytest.fixture
def outlet(studio):
    studio.service.outlet = lambda box=FakeOutlet(): box
    return studio.service.outlet()


def my_video(studio, title="Icare", caption="Il vole trop haut.\n#mythologie #icare", day="2027-01-04"):
    token = "a" * 20
    studio.post(f"/api/atelier/upload/{token}?at=0", content=b"\0\0\0\x18ftypmp42" + b"0" * 3000)
    r = studio.post("/api/atelier/own", json={"upload": token, "name": "i.mp4", "title": title, "day": day, "slot": "19:00",
                                              "caption": caption, "comment": "Sources : Ovide, Métamorphoses, VIII"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_nothing_leaves_while_publishing_is_off(studio, outlet):
    job = my_video(studio)
    studio.clock[0] = at(4, 19, 1)
    studio.service.store.tick(studio.clock[0])
    studio.service.publish()
    assert outlet.sent == [] and studio.service.store.job(job)["state"] == "notified"


def test_a_ready_video_is_published_at_its_hour(studio, outlet):
    s = studio.service.store
    job = my_video(studio)
    assert studio.put("/api/atelier/publish", json={"on": True}).json() == {"on": True}
    s.tick(at(4, 18, 59))
    assert s.job(job)["state"] == "ready"
    studio.clock[0] = at(4, 19)
    s.tick(studio.clock[0])
    studio.service.publish()
    name, caption, _ = outlet.sent[0]
    assert name == "icare.mp4" and "Ovide" in caption and caption.endswith("#mythologie #icare")
    outlet.answers = [{"state": "waiting"}, {"state": "published", "url": "https://www.tiktok.com/@x/video/7"}]
    studio.service.publish()
    studio.service.publish()
    done = s.job(job)
    assert done["state"] == "published" and done["url"].endswith("/7") and len(outlet.sent) == 1
    s.tick(at(4, 19, 30))
    assert not [n for n in s.to_send(at(4, 19, 31)) if n["level"] != "info" or "Épingle" in n["title"] or "heure" in n["title"]]
    studio.service.read_stats()
    assert s.stats()[0]["views"] == 900 and studio.get("/api/atelier").json()["audience"]["followers"] == 120


def test_a_failed_publication_tries_again_with_the_same_key_then_calls_the_person(studio, outlet):
    s = studio.service.store
    job = my_video(studio)
    s.put("auto_publish", True)
    outlet.fail = api.publisher.PublishError("coupure")
    for minute in (0, 10, 30, 59):
        studio.clock[0] = at(4, 19, minute) + timedelta(minutes=1 if minute == 59 else 0)
        s.tick(studio.clock[0])
        studio.service.publish()
    assert len(outlet.sent) == 4 and len({k for *_, k in outlet.sent}) == 1
    assert s.job(job)["state"] == "notified"
    assert any(n["level"] == "urgent" and "impossible" in n["title"] for n in s.to_send(studio.clock[0]))


def test_a_refused_video_is_a_new_post_and_a_bad_account_stops_at_once(studio, outlet):
    s = studio.service.store
    job = my_video(studio)
    s.put("auto_publish", True)
    studio.clock[0] = at(4, 19)
    s.tick(studio.clock[0])
    studio.service.publish()
    outlet.answers = [{"state": "failed", "text": "traitement impossible", "again": True}]
    studio.service.publish()
    studio.clock[0] = at(4, 19, 10)
    studio.service.publish()
    assert len({k for *_, k in outlet.sent}) == 2
    outlet.answers = [{"state": "failed", "text": "compte délié", "again": False}]
    studio.service.publish()
    assert s.job(job)["state"] == "notified"


def test_never_more_than_the_day_s_number_and_never_at_night(studio, outlet):
    s = studio.service.store
    s.put("auto_publish", True)
    one = my_video(studio)
    s.tick(at(5, 1))                                                    # the server was off: not at one in the morning
    assert s.job(one)["state"] == "ready" and s.job(one)["planned_date"] > "2027-01-05"
    s._set(one, T0, planned_date="2027-01-04")
    s.add("Orphée", T0, day=date(2027, 1, 6), own=True)
    s.conn.execute("UPDATE video_jobs SET planned_date = '2027-01-04'")
    s.tick(at(4, 20))
    assert sum(j["state"] == "publishing" for j in s.jobs()) == 1


def test_publishing_needs_a_linked_account(studio):
    assert studio.put("/api/atelier/publish", json={"on": True}).status_code == 422
    assert not studio.service.store.auto_publish()


def test_the_week_ends_with_a_review_and_a_choice_about_the_files(studio, outlet):
    import asyncio
    s = studio.service.store
    job = my_video(studio)
    s.put("auto_publish", True)
    studio.clock[0] = at(4, 19)
    s.tick(studio.clock[0])
    studio.service.publish()
    link = "https://www.tiktok.com/@chronoglyphe.fr/video/12"
    outlet.answers = [{"state": "published", "url": ""}, {"state": "published", "url": link}]
    studio.service.publish()
    studio.service.read_stats()
    assert s.jobs(30)[0]["url"] == link             # the link came after the publication
    studio.clock[0] = at(10, 17)
    s.tick(studio.clock[0])
    assert s.get("review_due") == "2027-01"

    async def answer(text, *_):
        assert "900" in text
        yield {"type": "delta", "text": "Icare a bien marché."}
    studio.service.chat = answer
    asyncio.run(studio.service.review())
    page = studio.get("/api/atelier").json()
    assert page["review"]["text"].startswith("Icare") and [v["id"] for v in page["storage"]] == [job]
    assert any("bilan" in n["title"] for n in s.to_send(studio.clock[0]))
    folder = studio.service.folder(s.job(job))
    assert studio.post("/api/atelier/clean", json={"ids": [job]}).json() == {"storage": []}
    assert not (folder / "icare.mp4").exists()


def test_the_worker_removes_what_the_person_let_go(shop):
    s = shop.studio.service.store
    job = s.add("Icare", T0, asap=True)
    folder = shop.home / "videos/icare"
    folder.mkdir(parents=True)
    for name in ("icare.mp4", "icare-sans-musique.mp4", "publication.md"):
        (folder / name).write_text("x")
    s._set(job["id"], T0, state="published", published_at=T0.isoformat())
    shop.studio.post("/api/atelier/clean", json={"ids": [job["id"]]})
    shop.beat()
    assert [p.name for p in folder.iterdir()] == ["publication.md"] and s.to_remove() == []


def test_agents_know_the_series(shop, monkeypatch):
    s, asked, real = shop.studio.service.store, [], worker.run
    two_series(s)
    s.put("settings", {"max_per_day": 2, "music_min": 0})
    s.fill(T0)
    monkeypatch.setattr(worker, "run", lambda cmd, cwd, env, timeout, text=None: asked.append(text or "") or real(cmd, cwd, env, timeout, text))
    shop.studio.clock[0] = at(4, 21)
    assert shop.once()
    assert "SÉRIE « La Bible », épisode 1" in asked[0] and "Prochaine histoire : « Récit 2 »" in asked[0]
    assert "ne demande pas de s'abonner" not in asked[0]


def test_zernio_speaks_its_protocol(tmp_path, monkeypatch):
    from core import publisher
    calls = []
    z = publisher.Zernio("k")
    answers = {"accounts?platform=tiktok": {"accounts": [{"_id": "a1", "platform": "tiktok", "username": "x", "isActive": True}]},
               "media/presign": {"uploadUrl": "https://up.example/x", "publicUrl": "https://m.example/x.mp4"},
               "posts": {"post": {"_id": "p1"}},
               "posts/p1": {"post": {"platforms": [{"platform": "tiktok", "status": "failed", "errorMessage": "non",
                                                    "errorCategory": "auth_expired"}]}},
               "analytics?postId=p1": {"analytics": {"views": 5, "igReelsAvgWatchTime": 31500, "completionRate": 0.2}}}
    monkeypatch.setattr(z, "_call", lambda method, path, body=None, headers=None: calls.append((method, path, body, headers)) or answers[path])

    class Put:
        def __enter__(self): return self
        def __exit__(self, *_): return False
    monkeypatch.setattr(publisher.urllib.request, "urlopen", lambda req, timeout: Put())
    video = tmp_path / "x.mp4"
    video.write_bytes(b"0" * 50)
    assert z.publish(video, "salut #a", "key-1") == "p1"
    method, path, body, headers = calls[-1]
    assert headers == {"Idempotency-Key": "key-1"} and body["tiktokSettings"]["privacy_level"] == "PUBLIC_TO_EVERYONE"
    assert not [k for k in body["tiktokSettings"] if "ai" in k.split("_")]       # the person does not want the AI label
    assert z.look("p1") == {"state": "failed", "text": "non", "again": False}
    assert z.stats("p1")["avg_s"] == 31.5 and z.stats("p1")["full"] == 0.2


def test_the_sources_go_with_the_caption():
    from core.publisher import CAPTION_MAX, caption_of
    assert caption_of("Il tombe. Toutes les sources sont dans le commentaire épinglé.\n#icare", "Ovide, VIII") == "Il tombe.\n\nOvide, VIII\n\n#icare"
    assert caption_of("Il tombe. Sources : Ovide.\n#icare", "Ovide, VIII") == "Il tombe. Sources : Ovide.\n#icare"
    assert caption_of("a" * CAPTION_MAX, "Ovide") == "a" * CAPTION_MAX


def test_free_stories_have_no_number_and_ask_to_follow_in_turn(store):
    two_series(store)
    store.set_series("mythologie", numbered=False)
    store.put("settings", {"max_per_day": 2, "follow_every": 1})
    store.fill(T0)
    free = next(j for j in store.jobs() if j["series"] == "mythologie")
    episode = next(j for j in store.jobs() if j["series"] == "bible")
    assert free["episode"] is None and store.series_brief(free) is None and episode["episode"] == 1
    assert store._asks_to_follow(free) and not store._asks_to_follow(episode)


def test_a_planned_video_starts_when_the_person_says_so(studio):
    s = studio.service.store
    two_series(s)
    s.fill(T0)
    s.put("auto_from", "2027-01-20")
    job = s.jobs()[0]
    assert s.claim(T0) is None
    assert studio.post(f"/api/atelier/jobs/{job['id']}/launch").json()["early"] == 1
    assert studio.post(f"/api/atelier/jobs/{job['id']}/launch").status_code == 200
    assert s.claim(T0)["id"] == job["id"]
    assert studio.post(f"/api/atelier/jobs/{job['id']}/launch").status_code == 422
    other = s.jobs()[1]
    s.tick(at(5, 23))                                       # not launched: moves on without a word
    assert s.job(other["id"])["planned_date"] == "2027-01-06"
    assert not [n for n in s.to_send(at(5, 23)) if other["title"] in n["title"]]


def test_one_video_is_paused_and_the_others_go_on(studio):
    s = studio.service.store
    first, second = (studio.post("/api/atelier/jobs", json={"title": t, "asap": True}).json() for t in ("Icare", "Thésée"))
    assert s.claim(T0)["id"] == first["id"] and not s.must_stop(T0)
    assert studio.post(f"/api/atelier/jobs/{first['id']}/pause").json()["stopped"] == 1
    assert s.must_stop(T0)
    s.finish(first["id"], "script", "wait", T0)
    assert s.claim(T0)["id"] == second["id"]
    s.finish(second["id"], "script", "wait", T0)
    assert s.waiting(s.job(first["id"]), T0) == "en pause"
    studio.post(f"/api/atelier/jobs/{first['id']}/resume")
    assert s.claim(T0)["id"] == first["id"]


def test_the_share_of_the_five_hours(store):
    job = store.add("Icare", T0)["id"]
    week = {"week": 10, "resets": "a"}
    store.usage(T0, {**week, "five": 20, "five_resets": "x"}, {**week, "week": 11, "five": 32, "five_resets": "x"}, job)
    store.usage(T0, {**week, "five": 90, "five_resets": "x"}, {**week, "five": 6, "five_resets": "y"}, job)
    assert store.usage_five(job) == 18 and store.usage_of(job) == 1


def test_the_person_changes_only_the_hour(studio, outlet):
    s, job = studio.service.store, my_video(studio)
    r = studio.post(f"/api/atelier/jobs/{job}/move", json={"slot": "17:00"})
    assert r.status_code == 200 and (r.json()["planned_date"], r.json()["slot"]) == ("2027-01-04", "17:00")
    r = studio.post(f"/api/atelier/jobs/{job}/move", json={"day": "2027-01-05", "slot": "22:00"}).json()
    assert (r["planned_date"], r["slot"]) == ("2027-01-05", "22:00")
    studio.clock[0] = at(5, 21)
    assert studio.post(f"/api/atelier/jobs/{job}/move", json={"slot": "20:59"}).status_code == 422
    assert "✓" in studio.service.do({"do": "move", "id": job, "slot": "21:30"}) and s.hour_of(s.job(job)) == "21:30"
    assert "✗" in studio.service.do({"do": "move", "id": job, "slot": "9h"})


def test_a_video_deleted_from_tiktok_goes_out_again_as_a_new_post(studio, outlet):
    s, job = studio.service.store, my_video(studio)
    s.put("auto_publish", True)
    assert studio.post(f"/api/atelier/jobs/{job}/repost", json={"slot": "22:00"}).status_code == 422       # not online yet
    studio.clock[0] = at(4, 19, 1)
    s.tick(studio.clock[0])
    studio.service.publish()
    outlet.answers = [{"state": "published", "url": "https://www.tiktok.com/@chronoglyphe.fr/video/1"}]
    studio.service.publish()
    studio.service.read_stats()
    first = s.job(job)["remote_id"]
    assert s.job(job)["state"] == "published" and first
    for wrong in ({}, {"slot": "18:00"}):               # no hour, an hour already gone
        assert studio.post(f"/api/atelier/jobs/{job}/repost", json=wrong).status_code == 422
    r = studio.post(f"/api/atelier/jobs/{job}/repost", json={"slot": "22:00"}).json()
    assert (r["state"], r["planned_date"], r["slot"], r["url"]) == ("ready", "2027-01-04", "22:00", "")
    assert not s.conn.execute("SELECT 1 FROM video_stats").fetchone()
    s.tick(at(4, 21, 59))
    assert s.job(job)["state"] == "ready"
    studio.clock[0] = at(4, 22)
    s.tick(studio.clock[0])
    studio.service.publish()
    assert s.job(job)["state"] == "publishing" and s.job(job)["remote_id"] not in ("", first)
    assert len({x[-1] for x in outlet.sent}) == 2       # two keys: two posts


def test_a_copy_refused_by_the_service_is_never_shown_as_online(studio, outlet):
    s, job = studio.service.store, my_video(studio)
    s.put("auto_publish", True)
    s._set(job, at(4, 12), state="published", published_at=at(4, 12).isoformat(), remote_id="old")
    studio.clock[0] = at(4, 13)
    studio.post(f"/api/atelier/jobs/{job}/repost", json={"slot": "22:00"})
    outlet.publish = lambda *_: "old"
    studio.clock[0] = at(4, 22)
    s.tick(studio.clock[0])
    studio.service.publish()
    assert s.job(job)["state"] == "notified" and any("Publication impossible" in n["title"] for n in s.to_send(at(4, 22, 1)))

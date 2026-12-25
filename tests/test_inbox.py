"""The videos made in another project: from the private branch to the calendar."""
import random
import shutil
import subprocess
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from core import pauses
from core.atelier import POLE, SOCIAL, AtelierError, AtelierStore
from core.system import SystemStore
from server import inbox
from server.atelier import AtelierService

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 23, 10, 0, tzinfo=PARIS)


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv("ATELIER_HOME", str(tmp_path / "shop"))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")     # git refuses to download later from a folder without it
    store = AtelierStore(tmp_path / "data/e.db")
    store.put("settings", {"max_per_day": 2})
    store.put("auto_from", "2026-12-29")
    store.put("maker", SOCIAL)
    store.set_series("libre", "Libres", "18:30", "20:30", False)
    service = AtelierService(store, runs=SystemStore(tmp_path / "data/e.db"), registry=lambda: [], now=lambda: NOW)
    monkeypatch.setattr(inbox, "faults", lambda video: "pas de son" if b"muet" in video.read_bytes() else "")
    return service


@pytest.fixture
def box(tmp_path):
    work, clone = tmp_path / "work", tmp_path / "clone"
    git = lambda *c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(work), *c], check=True, capture_output=True)  # noqa: E731
    work.mkdir()
    git("init", "-q", "-b", inbox.BRANCH)
    git("config", "uploadpack.allowFilter", "true"), git("config", "uploadpack.allowAnySHA1InWant", "true")
    (work / "queue.yaml").write_text("[]")
    git("add", "-A"), git("commit", "-qm", "0")
    subprocess.run(["git", "clone", "-q", str(work), str(clone)], check=True, capture_output=True)

    def leave(name, card, body=b"0000ftyp video"):
        (work / f"{name}.mp4").write_bytes(body + name.encode())
        if card:
            (work / f"{name}.yaml").write_text(card)
        git("add", "-A"), git("commit", "-qm", name)
    found = inbox.Box(clone)
    found.leave = leave
    return found


def plan(store, *titles, first=25):
    return [store.add(t, NOW, day=date(2026, 12, first + i), series="libre", story=store.add_story(t, NOW, "libre", "x")["id"])
            for i, t in enumerate(titles)]


def test_a_video_takes_the_place_that_was_planned(studio, box):
    store = studio.store
    planned, _ = plan(store, "Jeanne d'Arc", "Les Titans")
    box.leave("jeanne", "title: Jeanne d'Arc\ncaption: Une légende\n")
    box.leave("sans-fiche", "")
    assert inbox.take_all(studio, box, NOW) == 1 and inbox.take_all(studio, box, NOW) == 0
    job = next(j for j in store.jobs() if j["source"])
    assert (job["planned_date"], job["series"], job["state"], job["caption"]) == ("2026-12-25", "libre", "ready", "Une légende")
    assert store.job(planned["id"])["state"] == "cancelled"
    assert [r["title"] for r in store.register()].count("Jeanne d'Arc") == 1
    assert store.events(job["id"])[0]["who"] == "pheme"
    assert {r["agent"] for r in studio.runs.runs()} == {"pheme", "dedale"}


def test_an_earlier_day_moves_the_next_stories_up(studio, box):
    store = studio.store
    plan(store, "Jeanne d'Arc", "Les Titans", "Pompéi")
    box.leave("jeanne", "title: Jeanne d'Arc\nday: 2026-12-23\nslot: 19:10\ncaption: x\n")
    inbox.take_all(studio, box, NOW)
    days = {j["title"]: j["planned_date"] for j in store.jobs() if j["state"] != "cancelled"}
    assert days == {"Jeanne d'Arc": "2026-12-23", "Les Titans": "2026-12-25", "Pompéi": "2026-12-26"}
    assert next(j for j in store.jobs() if j["source"])["slot"] == "19:10"


def test_a_full_or_past_day_never_loses_the_video(studio, box):
    store = studio.store
    plan(store, "Jeanne d'Arc")
    for t in ("A1", "A2"):
        store.add(t, NOW, day=date(2026, 12, 24))
    box.leave("jeanne", "title: Jeanne d'Arc\nday: 2026-12-24\ncaption: x\n")
    box.leave("attila", "title: Attila\nday: 2026-12-01\ncaption: x\n")
    assert inbox.take_all(studio, box, NOW) == 2
    got = {j["title"]: j["planned_date"] for j in store.jobs() if j["source"]}
    assert got["Jeanne d'Arc"] == "2026-12-25" and got["Attila"] > "2026-12-23"


def test_a_bad_file_is_refused_once_and_the_place_stays(studio, box):
    store = studio.store
    planned, = plan(store, "Jeanne d'Arc")
    box.leave("jeanne", "title: Jeanne d'Arc\ncaption: x\n", b"muet")
    box.leave("vide", "- pas une fiche\n")
    inbox.take_all(studio, box, NOW), inbox.take_all(studio, box, NOW)
    assert store.job(planned["id"])["state"] == "planned"
    assert sorted(n["title"] for n in store.open_notes()) == ["Vidéo refusée : Jeanne d'Arc", "Vidéo refusée : vide"]
    assert not list(store.own_videos.glob("*.part"))


def test_replace_a_ready_video_only_when_asked(studio, box):
    store = studio.store
    old = store.add("Adam", NOW, day=date(2026, 12, 24), own=True)
    box.leave("adam", "title: Adam\nreplace: true\ncaption: x\n")
    inbox.take_all(studio, box, NOW)
    assert store.job(old["id"])["state"] == "cancelled"
    assert next(j for j in store.jobs() if j["source"])["planned_date"] == "2026-12-24"


def test_a_second_new_version_replaces_the_first_one(studio, box):
    store = studio.store
    plan(store, "Adam", "Caïn")
    for n in range(3):
        box.leave("adam", "title: Adam\nreplace: true\ncaption: x\n", b"0000ftyp video %d" % n)
        assert inbox.take_all(studio, box, NOW) == 1
    adam = [j for j in store.jobs() if j["title"] == "Adam" and j["state"] != "cancelled"]
    assert [(j["planned_date"], j["series"], j["state"]) for j in adam] == [("2026-12-25", "libre", "ready")]
    assert [r["title"] for r in store.register()].count("Adam") == 1


def test_one_copy_of_a_video_stays_on_the_server(studio, box):
    size = lambda: sum(f.stat().st_size for f in (box.repo / ".git").rglob("*") if f.is_file())  # noqa: E731
    before = size()
    for n in range(2):
        box.leave("adam", "title: Adam\nreplace: true\ncaption: x\n", b"0000ftyp" + random.Random(n).randbytes(300_000))
        reader = inbox.Box(box.repo)
        names = reader.files()
        assert names.keys() == {"queue.yaml", "adam.mp4", "adam.yaml"} and size() - before < 200_000     # nothing downloaded yet
        assert inbox.take_all(studio, reader, NOW) == 1
        reader._reader.cleanup()
    assert size() == before
    assert len(list(studio.store.own_videos.glob("*/*.mp4"))) == 1       # the version whose place was taken is gone too
    kept = next(j for j in studio.store.jobs() if j["state"] == "ready")
    assert studio._readable(studio.folder(kept) / f"{kept['slug']}.mp4")


def test_a_pause_of_the_pole_stops_the_round(studio, box):
    pauses.pause(studio.store.conn, "pole", POLE, NOW)
    box.leave("adam", "title: Adam\ncaption: x\n")
    assert inbox.take_all(studio, box, NOW) == 0


def test_the_workshop_starts_nothing_while_another_project_makes_the_videos(studio):
    store = studio.store
    assert store.auto_from() is None
    job, = plan(store, "Jeanne d'Arc", first=24)
    late = datetime(2026, 12, 23, 23, 0, tzinfo=PARIS)
    assert store.claim(late) is None and "Eterland Social" in store.waiting(job, late)
    with pytest.raises(AtelierError):
        store.launch(job["id"], NOW)
    assert studio.do({"do": "add", "title": "Orphée", "now": True}).startswith("✗")
    assert studio.do({"do": "add", "title": "Orphée"}).startswith("✓")
    assert studio.do({"do": "pause", "who": "pheme"}).startswith("✓")
    inbox.missing(store, NOW)
    assert not store.open_notes()
    inbox.missing(store, late)
    assert "Jeanne d'Arc" in store.open_notes()[0]["title"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_the_file_is_measured(tmp_path):
    small = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=108x192:d=1", str(small)], check=True)
    assert inbox.faults(small).startswith("format 108 x 192")
    small.write_bytes(b"no")
    assert inbox.faults(small) == "fichier illisible"


def test_the_marks_travel_with_the_video(studio, box):
    store = studio.store
    plan(store, "Ragnar", "Adam", "Samson")
    box.leave("ragnar", "title: Ragnar\ncaption: x\nscores: {overall: 84, script: 88, hook: 79.6, animation: 82, drawings: 85}\n")
    box.leave("adam", "title: Adam\ncaption: x\n")
    box.leave("samson", "title: Samson\ncaption: x\nscores: {overall: 140, script: très bon, hook: true, drawings: 70}\n")
    assert inbox.take_all(studio, box, NOW) == 3
    seen = {j["title"]: studio.view(j) for j in store.jobs() if j["state"] == "ready"}
    assert (seen["Ragnar"]["score"], seen["Ragnar"]["scores"]) == (84, {"script": 88, "hook": 80, "animation": 82, "drawings": 85})
    assert (seen["Adam"]["score"], seen["Adam"]["scores"]) == (None, {})
    assert (seen["Samson"]["score"], seen["Samson"]["scores"]) == (None, {"drawings": 70})

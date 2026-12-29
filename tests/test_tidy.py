"""Published videos leave the private branch, and only them."""
import subprocess
from datetime import datetime, timedelta

import pytest

from server import inbox, tidy
from tests.test_inbox import PARIS, box, studio  # noqa: F401

NIGHT = datetime(2027, 1, 5, 4, 10, tzinfo=PARIS)


def branch(box):  # noqa: F811
    work = box.repo.parent / "work"
    out = lambda *c: subprocess.run(["git", "-C", str(work), *c], check=True, capture_output=True).stdout.decode().split("\n")[:-1]  # noqa: E731
    return out("ls-tree", "--name-only", inbox.BRANCH), len(out("rev-list", inbox.BRANCH))


@pytest.fixture
def ready(studio, box, monkeypatch):  # noqa: F811
    work = box.repo.parent / "work"
    for key, value in (("receive.denyCurrentBranch", "ignore"), ("uploadpack.allowFilter", "true"),
                       ("uploadpack.allowAnySHA1InWant", "true")):
        subprocess.run(["git", "-C", str(work), "config", key, value], check=True)
    subprocess.run(["git", "-C", str(box.repo), "remote", "add", "stats", str(work)], check=True)
    monkeypatch.setattr(tidy, "QUIET", timedelta(days=-9999))
    for name, title in (("samson", "Samson"), ("jeanne", "Jeanne"), ("david", "David")):
        box.leave(name, f"title: {title}\ncaption: x\n")
    inbox.take_all(studio, box, NIGHT)
    for title, days in (("Samson", 5), ("Jeanne", 3)):
        job = next(j for j in studio.store.jobs() if j["title"] == title)
        studio.store._set(job["id"], NIGHT, state="published", published_at=(NIGHT - timedelta(days=days)).isoformat())
    return studio, box


def run(ready, now=NIGHT):
    return tidy.run(*ready, now, inbox.REF, inbox.BRANCH)


def test_only_old_published_videos_leave_with_the_history(ready):
    assert run(ready) == 1 and run(ready) == 0
    assert branch(ready[1]) == (["david.mp4", "david.yaml", "jeanne.mp4", "jeanne.yaml", "queue.yaml"], 1)
    assert inbox.take_all(*ready, NIGHT) == 0                 # what stays is not received twice
    assert run(ready, NIGHT + timedelta(days=2)) == 1
    assert branch(ready[1])[0] == ["david.mp4", "david.yaml", "queue.yaml"]


def test_nothing_outside_the_quiet_hours(ready, monkeypatch):
    assert run(ready, NIGHT.replace(hour=12)) == 0
    monkeypatch.setattr(tidy, "QUIET", timedelta(days=9999))
    assert run(ready) == 0 and branch(ready[1])[1] == 4


def test_a_video_without_its_copy_stays(ready):
    studio, box = ready  # noqa: F811
    job = next(j for j in studio.store.jobs() if j["title"] == "Samson")
    (studio.folder(job) / f"{job['slug']}{job['ext']}").unlink()
    assert run(ready) == 0 and "samson.mp4" in branch(box)[0]
    studio.store._set(job["id"], NIGHT, cleaned=2)            # the person removed it: it may leave
    assert run(ready, NIGHT + timedelta(days=1)) >= 1


def test_a_new_version_waiting_keeps_the_video(ready):
    studio, box = ready  # noqa: F811
    studio.store.add("Samson", NIGHT, again=True)
    assert run(ready) == 0 and "samson.mp4" in branch(box)[0]


def test_a_branch_that_moved_is_never_overwritten(ready, monkeypatch):
    studio, box = ready  # noqa: F811
    found = tidy.leaving

    def slow(*a):
        names = found(*a)
        box.leave("hercule", "title: Hercule\ncaption: x\n")
        return names
    monkeypatch.setattr(tidy, "leaving", slow)
    assert run(ready) == 0
    assert {"hercule.mp4", "samson.mp4"} <= set(branch(box)[0]) and branch(box)[1] == 5
    assert "Le ménage du dépôt des vidéos n'a pas marché" in [n["title"] for n in studio.store.open_notes()]


def test_a_new_version_starts_its_own_four_days(ready):
    studio, box = ready  # noqa: F811
    box.leave("samson", "title: Samson\nreplace: true\ncaption: y\n", b"0000ftyp second")
    assert run(ready) == 0                                    # delivered, not received yet
    inbox.take_all(studio, box, NIGHT)
    new = next(j for j in studio.store.jobs() if j["title"] == "Samson" and j["state"] != "published")
    studio.store._set(new["id"], NIGHT, state="published", published_at=(NIGHT - timedelta(days=1)).isoformat())
    studio.store.put("inbox_tidied", None)
    assert run(ready) == 0 and "samson.mp4" in branch(box)[0]


def test_a_refused_version_stays_and_the_lists_do_not_change(ready):
    studio, box = ready  # noqa: F811
    before = box.files()["queue.yaml"]
    box.leave("samson", "title: Samson\ncaption: y\n", b"muet")
    inbox.take_all(studio, box, NIGHT)
    assert run(ready) == 0 and "samson.mp4" in branch(box)[0]
    assert run(ready, NIGHT + timedelta(days=2)) == 1 and box.files()["queue.yaml"] == before

"""The Sunday night review: figures out, conclusions back."""
import json
import subprocess
from datetime import datetime, timedelta

import pytest

from server import inbox, weekly
from tests.test_inbox import PARIS, box, studio  # noqa: F401

SUNDAY = datetime(2026, 12, 27, 23, 5, tzinfo=PARIS)
REVIEW = "week: 2026-52\ntext: Les accroches courtes marchent.\nchanges:\n- {rule: Accroche, before: 11 s, after: 9 s, why: Samson}\n"


@pytest.fixture
def ready(studio, box, tmp_path):  # noqa: F811
    store = studio.store
    for i, (title, hours) in enumerate((("Samson", 24 * 6), ("Jeanne", 20), ("Vieille", 24 * 12))):
        job = store.add(title, SUNDAY, day=SUNDAY.date() + timedelta(days=1 + i), own=True)
        store._set(job["id"], SUNDAY, state="published", published_at=(SUNDAY - timedelta(hours=hours)).isoformat())
        store.save_stats(job["id"], SUNDAY - timedelta(days=2), {"views": 90})
        store.save_stats(job["id"], SUNDAY, {"views": 155, "avg_s": 22.7, "full": 0.13})
    out = tmp_path / "private.git"
    subprocess.run(["git", "init", "-q", "--bare", str(out)], check=True)
    box._run(box.repo, "remote", "add", "stats", str(out))
    box.sent = lambda: json.loads(subprocess.run(["git", "-C", str(out), "show", "videos-stats:figures.json"], check=True,
                                                 capture_output=True).stdout)
    return studio, box


def note_titles(studio):  # noqa: F811
    return [n["title"] for n in studio.store.open_notes()]


def test_figures_leave_once_on_sunday_night(ready):
    studio, box = ready
    studio.now = lambda: SUNDAY
    assert not weekly.send(studio, box, SUNDAY.replace(hour=22))
    assert weekly.send(studio, box, SUNDAY) and not weekly.send(studio, box, SUNDAY + timedelta(hours=2))
    got = box.sent()
    videos = {v["title"]: (v["this_week"], v["too_recent"]) for v in got["videos"]}
    assert got["week"] == "2026-52"
    assert videos == {"Samson": (True, False), "Jeanne": (True, True), "Vieille": (False, False)}
    samson = next(v for v in got["videos"] if v["title"] == "Samson")
    assert (samson["name"], samson["avg_s"]) == ("samson", 22.7)
    assert [(d["day"], d["views"]) for d in samson["daily"]] == [("2026-12-25", 90), ("2026-12-27", 155)]
    assert samson["daily"][0]["at"] == "2026-12-25T23:05:00+01:00"


def test_a_failed_push_is_told_and_tried_again_after_midnight(ready):
    studio, box = ready
    studio.now = lambda: SUNDAY
    url = box._run(box.repo, "remote", "get-url", "stats").decode().strip()
    box._run(box.repo, "remote", "set-url", "stats", url + "-missing")
    assert not weekly.send(studio, box, SUNDAY)
    assert note_titles(studio) == ["Les chiffres de la semaine ne sont pas partis"]
    box._run(box.repo, "remote", "set-url", "stats", url)
    assert weekly.send(studio, box, SUNDAY + timedelta(hours=1)) and box.sent()["week"] == "2026-52"


def test_the_review_comes_back_to_the_studio(ready):
    studio, box = ready
    studio.now = lambda: SUNDAY
    weekly.send(studio, box, SUNDAY)
    (box.repo.parent / "work" / "review.yaml").write_text(REVIEW)
    box.leave("sans-fiche", "")
    assert inbox.take_all(studio, box, SUNDAY) == 0 and "review.yaml" in box.files()      # not taken for a video
    assert weekly.take(studio, box, SUNDAY) and not weekly.take(studio, box, SUNDAY)
    review = studio.store.get("review")
    assert (review["week"], review["by"]) == ("2026-52", "Eterland Social")
    assert "**Accroche** : 9 s (avant : 11 s)" in review["text"]
    assert "Le bilan de la semaine est prêt" in [n["title"] for n in studio.store.to_send(SUNDAY + timedelta(hours=10))]


@pytest.mark.parametrize("card", ["- rien\n", "week: 2026-51\ntext: x\n", "week: 2026-52\n",
                                  "week: 2026-52\ntext: x\nchanges: [" + ", ".join(["{rule: a, after: b}"] * 4) + "]\n"])
def test_an_unusable_review_is_refused(ready, card):
    studio, box = ready
    studio.now = lambda: SUNDAY
    weekly.send(studio, box, SUNDAY)
    (box.repo.parent / "work" / "review.yaml").write_text(card)
    box.leave("x", "")
    assert not weekly.take(studio, box, SUNDAY) and studio.store.get("review") is None
    assert "Bilan de la semaine refusé" in note_titles(studio)


def test_a_missing_review_is_told_on_monday(ready):
    studio, box = ready
    studio.now = lambda: SUNDAY
    weekly.send(studio, box, SUNDAY)
    weekly.late(studio, SUNDAY + timedelta(hours=8))
    assert "Bilan de la semaine pas encore reçu" not in note_titles(studio)
    weekly.late(studio, SUNDAY + timedelta(hours=14))
    assert "Bilan de la semaine pas encore reçu" in note_titles(studio)


def test_calliope_does_not_review_what_is_made_elsewhere(ready):
    studio, _ = ready
    studio.store.tick(SUNDAY.replace(hour=18))
    assert studio.store.get("review_due") is None

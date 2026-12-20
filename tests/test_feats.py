from datetime import datetime

import pytest

from core import feats
from core.db import Database

NOW = datetime(2026, 12, 21, 18, 0)


def test_records_keep_every_try_and_flag_the_best(tmp_path):
    db = Database(tmp_path / "e.db")
    first = feats.add(db, "pompes", "reps_1min", 63, "2026-12-20", NOW)
    assert first["record"] and first["exercise"] == "Pompes"
    assert feats.add(db, "Pompes", "reps_1min", 58, None, NOW)["record"] is False
    third = feats.add(db, "Pompes", "reps_1min", 66, None, NOW)
    assert third["record"] and third["previous_best"] == 63
    feats.add(db, "Tractions", "reps", 12, None, NOW)
    items = feats.overview(db)["items"]
    push = next(i for i in items if i["exercise"] == "Pompes")
    assert push["best"] == 66 and push["last"]["value"] == 66 and len(push["tries"]) == 3
    assert [i["exercise"] for i in items] == ["Pompes", "Tractions"]
    feats.delete(db, third["id"])
    assert feats.best(db, "pompes", "reps_1min") == 63


@pytest.mark.parametrize("args", [("", "reps", 3), ("Pompes", "poids", 3), ("Pompes", "reps", 0),
                                  ("Pompes", "reps", "x")])
def test_bad_records_are_refused(tmp_path, args):
    with pytest.raises(feats.FeatError):
        feats.add(Database(tmp_path / "e.db"), *args, None, NOW)

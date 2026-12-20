"""Dec 2026 "prêt pour lundi": fixed meals are ticked by hand, not counted by default."""
import pytest

from core import review, settings
from tests.test_day_boundary import mcp  # noqa: F401  (fixture)
from tests.test_phase5 import MONDAY, at

pytestmark = pytest.mark.ticked_meals


def test_fixed_meal_counts_only_once_ticked(mcp):  # noqa: F811
    db, config, program = mcp.DB, mcp.CONFIG, mcp.PROGRAM
    now = at(MONDAY, "22:00")
    status = review.fixed_meals_status(db, config, program, MONDAY, now)
    assert status and set(status.values()) == {"open"}
    assert review.assumed_meals(db, config, program, MONDAY, now) == []
    missing = review.meals_summary(db, config, program, MONDAY, now)["missing_slots"]
    assert all(slot in missing for slot in status)
    slot = next(iter(status))
    review.set_fixed_meal(db, MONDAY, slot, True)
    assert review.fixed_meals_status(db, config, program, MONDAY, now)[slot] == "eaten"
    assert [m["slot"] for m in review.assumed_meals(db, config, program, MONDAY, now)] == [slot]
    assert slot not in review.meals_summary(db, config, program, MONDAY, now)["missing_slots"]
    settings.put(db, "nutrition.assume_fixed", True, now)
    assert "open" not in review.fixed_meals_status(db, config, program, MONDAY, now).values()

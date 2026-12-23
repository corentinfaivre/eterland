"""The day the tracking starts (state `tracking_start`, set by scripts/reset_tracking.py). Until that day
nothing is asked or judged: no reminder of the plan, no evening review, no sleep question."""
from __future__ import annotations

from datetime import date, datetime

from .db import Database
from .review import current_day

START_KEY = "tracking_start"


def start(db: Database) -> date | None:
    raw = db.get_state(START_KEY)
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def waiting(db: Database, now: datetime) -> date | None:
    """The first day when it is still to come, None once the tracking runs."""
    first = start(db)
    return first if first and first > current_day(now) else None

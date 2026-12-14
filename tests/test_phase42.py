"""Phase 4.2: moving the wake-up time of a day, review fixes."""
from core.home import EXAMPLE_HOME
import json
from datetime import date, datetime, time
from pathlib import Path

import pytest

import core.wake as wake_module
from core.config import load_config
from core.db import Database
from core.dispatcher import Dispatcher, SendError
from core.planner import build_day_plan, plan_day
from core.wake import parse_wake, set_wake, sync_alarm_event

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config", enable_all=True)
TZ = CONFIG.settings.timezone
SATURDAY, SUNDAY, MONDAY = date(2026, 12, 5), date(2026, 12, 6), date(2026, 12, 7)
FRIDAY_EVENING = datetime(2026, 12, 4, 21, 0, tzinfo=TZ)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    database.set_state("gym_rotation", json.dumps(["Upper A", "Lower A", "Upper B", "Lower B"]))
    return database


def anchors(db, day):
    return {k: f"{v:%H:%M}" for k, v in build_day_plan(db, CONFIG, day).anchors.items()}


def test_parse_wake():
    assert [parse_wake(x) for x in ("8", "8h", "8h30", "08:15", "7.45")] == [
        time(8), time(8), time(8, 30), time(8, 15), time(7, 45)]
    assert parse_wake("demain") is None and parse_wake("25h") is None


def test_saturday_late_wake_shifts_the_morning(db):
    before = anchors(db, SATURDAY)
    assert before["pre_gym"] == "09:00"
    result = set_wake(db, CONFIG, SATURDAY, time(8, 0), FRIDAY_EVENING, actor="user")
    after = anchors(db, SATURDAY)
    assert (after["wake"], after["breakfast"], after["weigh_in"]) == ("08:00", "08:20", "08:50")
    assert "pre_gym" not in after                      # breakfast < 2 h before 10:00 = pre-session meal
    assert after["gym_start"] == "10:00" and after["snack"] == "11:30" and after["bedtime"] == "22:30"
    assert result["program_note"] and result["morning"][0]["time"] == "08:01"
    assert set_wake(db, CONFIG, SATURDAY, None, FRIDAY_EVENING, actor="user")["wake"] == "06:40"
    assert anchors(db, SATURDAY) == before


def test_sunday_snack_moves_and_school_day_warns(db):
    set_wake(db, CONFIG, SUNDAY, time(9, 30), FRIDAY_EVENING, actor="user")
    a = anchors(db, SUNDAY)
    assert a["breakfast"] == "09:50" and a["snack"] == "12:20"   # 2 h 30 after breakfast, before 14:00 lunch
    assert "trop tard" in set_wake(db, CONFIG, MONDAY, time(8, 0), FRIDAY_EVENING, actor="user")["error"]
    result = set_wake(db, CONFIG, MONDAY, time(7, 10), FRIDAY_EVENING, actor="user")  # template: leave 07:30
    a = anchors(db, MONDAY)
    assert result["warnings"] and a["weigh_in"] == "07:23" and a["wake"] < a["breakfast"] < a["weigh_in"]
    assert "error" in set_wake(db, CONFIG, MONDAY, time(12, 0), FRIDAY_EVENING, actor="user")


def test_today_change_replans_and_early_wake_opens_quiet_hours(db):
    now = datetime(2026, 12, 5, 0, 30, tzinfo=TZ)
    plan_day(db, CONFIG, SATURDAY, now)
    set_wake(db, CONFIG, SATURDAY, time(6, 0), now, actor="user")
    creatine = next(i for i in db.items_for_date(SATURDAY.isoformat()) if i["reminder_id"] == "creatine_morning")
    assert creatine["due_at"].startswith("2026-12-05T06:01")
    dispatcher = Dispatcher(db, CONFIG, None, None)
    assert dispatcher.quiet_end(datetime(2026, 12, 5, 6, 1, tzinfo=TZ)) == time(5, 55)
    assert dispatcher.quiet_end(datetime(2026, 12, 6, 6, 1, tzinfo=TZ)) == CONFIG.settings.quiet_end
    late = datetime(2026, 12, 5, 7, 0, tzinfo=TZ)
    assert "error" in set_wake(db, CONFIG, SATURDAY, time(8, 0), late, actor="user")


def test_alarm_event_is_kept_unique(db, monkeypatch):
    created, deleted = [], []
    monkeypatch.setattr(wake_module, "create_icloud_event",
                        lambda u, p, cal, title, start, end: created.append((cal, title, start)) or f"uid{len(created)}")
    monkeypatch.setattr(wake_module, "delete_icloud_event", lambda u, p, cal, uid: deleted.append(uid))
    set_wake(db, CONFIG, SATURDAY, time(8, 0), FRIDAY_EVENING, actor="user")
    assert "écrit" in sync_alarm_event(db, CONFIG, SATURDAY, ("u", "p"))
    set_wake(db, CONFIG, SATURDAY, time(8, 30), FRIDAY_EVENING, actor="user")
    sync_alarm_event(db, CONFIG, SATURDAY, ("u", "p"))
    assert [c[1] for c in created] == ["⏰ Réveil 08:00", "⏰ Réveil 08:30"] and deleted == ["uid1"]
    assert [e.title for e in db.events_for_date(SATURDAY)] == ["⏰ Réveil 08:30"]
    assert "📌" not in build_day_plan(db, CONFIG, SATURDAY).context.get("extras", "")  # not an appointment
    set_wake(db, CONFIG, SATURDAY, None, FRIDAY_EVENING, actor="user")
    assert "habituel" in sync_alarm_event(db, CONFIG, SATURDAY, ("u", "p")) and deleted == ["uid1", "uid2"]
    assert "iCloud" in sync_alarm_event(db, CONFIG, SATURDAY, None)


def test_weekend_texts(db):
    plan_day(db, CONFIG, SATURDAY, datetime(2026, 12, 5, 0, 5, tzinfo=TZ))
    texts = {i["reminder_id"]: i["text"] for i in db.items_for_date(SATURDAY.isoformat())}
    assert texts["meal_lunch"].startswith("🍽️ Repas ·")                       # no more "Repas ()"
    assert texts["snack_bag"].startswith("🥜 Collation : 30 g cajou + 40 g fromage (après la séance)")


def test_one_failing_channel_does_not_block_the_others(db):
    class Broken:
        async def send_text(self, text):
            raise OSError("coach down")

    sent = []

    class Telegram:
        async def send_items(self, items, retry, silent):
            sent.append([i["reminder_id"] for i in items])
            return 1

        async def clear_keyboard(self, message_id):
            pass

    now = datetime(2026, 12, 5, 0, 5, tzinfo=TZ)
    plan_day(db, CONFIG, SATURDAY, now)
    dispatcher = Dispatcher(db, CONFIG, Telegram(), None, Broken())
    with pytest.raises(SendError):
        import asyncio
        asyncio.run(dispatcher.tick(datetime(2026, 12, 5, 14, 15, tzinfo=TZ)))
    assert any("breathing_lunch" in group for group in sent)         # Telegram went out anyway
    lunch = next(i for i in db.items_for_date(SATURDAY.isoformat()) if i["reminder_id"] == "meal_lunch")
    assert lunch["status"] == "pending"                               # retried at the next tick


def test_backup_rotation(db, tmp_path):
    db.set_state("x", "1")
    for n in range(4):
        db.backup(tmp_path / "backups", keep=3, stamp=f"2026120{n}-0330")
    copies = sorted(p.name for p in (tmp_path / "backups").glob("*.db"))
    assert copies == ["eterland-20261201-0330.db", "eterland-20261202-0330.db", "eterland-20261203-0330.db"]
    assert Database(tmp_path / "backups" / copies[-1]).get_state("x") == "1"

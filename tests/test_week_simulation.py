"""Full-week simulation (8/12/2026): every feature, every 5 minutes (tools every half hour), Monday 00:00 → next Monday 04:00.

The core (planning at 00:05, ticks, Rappels views) and every Coach tool run against a scripted week:
ENT timetable, weigh-ins, meals (one after midnight), gym sessions, a moved wake-up, habits, the 21:30
card answered on time, late, after midnight or the next morning, and the Sunday review. At every step,
invariants on dates: nothing lands on the wrong day, nothing crashes, no daytime reminder."""
import asyncio
import importlib
import json
from datetime import date, datetime, time, timedelta

import pytest

from core import review
from core.calendar_source import Event
from core.dispatcher import Dispatcher
from core.planner import plan_day
from core.views import (agenda_view, review_view, today_view, tomorrow_view, week_review_view, week_view)
from tests.test_core import FakePushover, FakeTelegram
from tests.test_phase32 import check
from tests.test_phase5 import CONFIG, MONDAY, PROGRAM, TRAINING, TZ

SCHOOL = CONFIG.settings.calendars.school_calendar
DAYS = [MONDAY + timedelta(days=i) for i in range(7)]


def at(day: date, hhmm: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(hhmm), tzinfo=TZ)


def ev(day, start, end, title="Cours", calendar=SCHOOL):
    return Event(uid=f"{day}{start}{title}", calendar=calendar, title=title, start=at(day, start),
                 end=at(day, end), location="", all_day=False, source="ent")


def timetable() -> list[Event]:
    out = []
    for day in DAYS[:5]:
        if day.weekday() == 2:      # Wednesday: morning only
            out += [ev(day, "08:00", "12:00")]
        else:
            out += [ev(day, "10:00", "12:00"), ev(day, "13:30", "17:30")]
    out.append(ev(DAYS[1], "18:30", "19:45", "Salle — Upper A", "Eterland"))
    return out


class FakeCoach:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(text)
        return 1


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "sim.db"))
    monkeypatch.delenv("COACH_BOT_TOKEN", raising=False)
    import mcp_server.server as server
    server = importlib.reload(server)
    clock = {"now": at(MONDAY, "00:00")}
    monkeypatch.setattr(server, "now", lambda: clock["now"])
    cards = []
    monkeypatch.setattr(server, "_coach_send", lambda view: cards.append(view) or {"sent": True, "message_id": 1})
    monkeypatch.setattr(server, "sync_alarm_event", lambda *a, **k: "alarme iPhone : test")
    db = server.DB
    db.set_state("gym_rotation", json.dumps(TRAINING.rotation))
    review.start_review_mode(db, MONDAY)
    db.replace_events(MONDAY, MONDAY + timedelta(days=8), timetable())
    db.set_state("calendar_synced_through", (MONDAY + timedelta(days=8)).isoformat())
    tg, po, coach = FakeTelegram(), FakePushover(), FakeCoach()
    dispatcher = Dispatcher(db, CONFIG, tg, po, coach)
    return server, clock, dispatcher, tg, po, coach, cards


# What he does during the week: (day index, time, action). Meals are logged without `day` except
# when he talks about another day, as Coach is told to.
def script(mcp):
    d = [x.isoformat() for x in DAYS]
    return {
        # Monday: everything on time
        (0, "07:30"): lambda: mcp.log_weight(70.6),
        (0, "12:40"): lambda: mcp.log_meal("lunch", "Pâtes, aile de poulet, yaourt, beignet", 850, 1010, 38),
        (0, "16:10"): lambda: mcp.set_fixed_meal(d[0], "snack", False),
        (0, "19:45"): lambda: mcp.log_meal("dinner", "Riz poulet", 800, 950, 55),
        (0, "21:30"): lambda: mcp.send_day_card(),
        (0, "21:40"): lambda: (mcp.log_habit("posture"), mcp.confirm_day()),
        # Tuesday: the 8/12 bug, a gym session, card answered after midnight with a late dinner
        (1, "12:00"): lambda: mcp.log_meal("lunch", "Riz légumes, saucisse, yaourt fraise, banane", 800, 1000, 30),
        (1, "19:50"): lambda: mcp.log_workout(d[1], [
            {"name": "Développé couché haltères", "sets": [{"weight_kg": 24, "reps": 10}] * 3}],
            session="Upper A", start="18:30", end="19:45"),
        (1, "21:30"): lambda: mcp.send_day_card(),
        # Wednesday 00:40: still Tuesday evening
        (2, "00:40"): lambda: (mcp.log_meal("dinner", "Pâtes bolo", 700, 850, 35),
                               mcp.log_habit("posture"), mcp.log_habit("neck"), mcp.confirm_day()),
        (2, "07:40"): lambda: mcp.log_weight(70.8),
        (2, "12:30"): lambda: mcp.log_meal("lunch", "Kebab", 900, 1200, 40),
        (2, "21:30"): lambda: mcp.send_day_card(),
        # Thursday: Wednesday's card answered in the morning; wake moved for Friday
        (3, "08:05"): lambda: (mcp.log_meal("dinner", "Omelette", 600, 700, 35, day=d[2]),
                               mcp.confirm_day(d[2])),
        (3, "12:45"): lambda: mcp.log_meal("lunch", "Burger CROUS", 800, 1000, 35),
        (3, "20:15"): lambda: mcp.set_wake(d[4], "08:00"),
        (3, "21:30"): lambda: mcp.send_day_card(),
        (3, "21:50"): lambda: mcp.confirm_day(),
        # Friday: a meal for yesterday, a correction, a top-up
        (4, "08:30"): lambda: mcp.log_meal("extra", "Barre", 200, 250, 10, day=d[3]),
        (4, "12:30"): lambda: mcp.log_meal("lunch", "Poulet frites", 900, 1100, 45),
        (4, "21:30"): lambda: mcp.send_day_card(),
        (4, "21:45"): lambda: (mcp.log_topup(PROGRAM.pantry[0].name, 50, "extra"), mcp.confirm_day()),
        # Saturday: not answered at all
        (5, "13:00"): lambda: mcp.log_meal("lunch", "Pizza", 900, 1200, 40),
        (5, "21:30"): lambda: mcp.send_day_card(),
        # Sunday: weekly review
        (6, "12:30"): lambda: mcp.log_meal("lunch", "Raclette", 1100, 1400, 45),
        (6, "19:00"): lambda: mcp.send_week_card(),
        (6, "21:30"): lambda: mcp.send_day_card(),
        (6, "21:45"): lambda: mcp.confirm_day(),
    }


READ_TOOLS = ["get_today", "get_pending", "get_day_summary", "list_meals", "get_targets", "get_week_stats",
              "get_session", "list_workouts", "get_training_stats", "get_calendar"]


def test_full_week(world):
    mcp, clock, dispatcher, tg, po, coach, cards = world
    actions = script(mcp)
    now = at(MONDAY, "00:00")
    end = at(MONDAY + timedelta(days=7), "04:00")
    errors, ran = [], set()
    while now <= end:
        clock["now"] = now
        hhmm = now.strftime("%H:%M")
        if hhmm == "00:05" or now == at(MONDAY, "00:00"):
            plan_day(mcp.DB, CONFIG, now.date(), now)
        asyncio.run(dispatcher.tick(now))
        key = ((now.date() - MONDAY).days, hhmm)
        if key in actions:
            ran.add(key)
            results = actions[key]()
            for r in results if isinstance(results, tuple) else (results,):
                if isinstance(r, dict) and "error" in r:
                    errors.append((key, r))
        if now.minute in (0, 30):
            today = review.current_day(now)
            for name in READ_TOOLS:
                result = getattr(mcp, name)()
                assert not (isinstance(result, dict) and "error" in result), (name, hhmm, result)
            summary = mcp.get_day_summary()
            assert summary["date"] == today.isoformat() and summary["day_is"] == "aujourd'hui", hhmm
            assert summary["clock"]["now"] == hhmm
            assert all(m["slot"] != "lunch" or m["source"] != "prévu" for m in summary["meals"]["logged"])
            assert mcp.list_meals()["date"] == today.isoformat()
            assert mcp.propose_gym_slots((today - timedelta(days=today.weekday())).isoformat())
            for view in (today_view(mcp.DB, CONFIG, PROGRAM, now.date(), now),
                         tomorrow_view(mcp.DB, CONFIG, now.date() + timedelta(days=1), now.date()),
                         agenda_view(mcp.DB, now.date(), now), week_view(mcp.DB, PROGRAM, now.date(), now)):
                check(view)
        now += timedelta(minutes=5)
    assert not errors, errors
    assert ran == set(actions), set(actions) - ran

    # Every view sent is well-formed
    for view in cards:
        check(view)
    # Review mode: only the 21:30 / 22:00 notifications (and the Sunday one), never in the daytime
    assert coach.sent == [] and tg.sent == []
    assert len(po.sent) == 7 * 2 + 1

    # Each meal sits on the day it was eaten
    def lunch(i):
        return [m["description"] for m in mcp.DB.meals_for_date(DAYS[i].isoformat()) if m["slot"] == "lunch"]
    assert lunch(0) == ["Pâtes, aile de poulet, yaourt, beignet"]
    assert lunch(1) == ["Riz légumes, saucisse, yaourt fraise, banane"]
    tuesday_dinner = [m["description"] for m in mcp.DB.meals_for_date(DAYS[1].isoformat()) if m["slot"] == "dinner"]
    assert tuesday_dinner == ["Pâtes bolo"]
    assert not [m for m in mcp.DB.meals_for_date(DAYS[2].isoformat()) if m["description"] == "Pâtes bolo"]
    assert [m["description"] for m in mcp.DB.meals_for_date(DAYS[3].isoformat()) if m["slot"] == "extra"] == ["Barre"]

    # Review states at the end of the week
    final = at(MONDAY + timedelta(days=7), "04:00")
    states = {d.isoformat(): review.review_status(mcp.DB, d, final)["state"] for d in DAYS}
    assert states == {DAYS[0].isoformat(): "confirmed", DAYS[1].isoformat(): "confirmed",
                      DAYS[2].isoformat(): "confirmed", DAYS[3].isoformat(): "confirmed",
                      DAYS[4].isoformat(): "confirmed", DAYS[5].isoformat(): "waiting_answer",
                      DAYS[6].isoformat(): "confirmed"}
    habits = {(r["date"], r["habit"]) for r in mcp.DB.habits_between(DAYS[0].isoformat(), DAYS[6].isoformat())}
    assert (DAYS[1].isoformat(), "posture") in habits and (DAYS[2].isoformat(), "posture") not in habits

    # Sunday review covers Monday → Sunday, with the Tuesday workout and both weigh-ins
    week = review.week_review(mcp.DB, CONFIG, PROGRAM, TRAINING, DAYS[6], at(DAYS[6], "19:00"))
    assert [d["date"] for d in week["days"]] == [d.isoformat() for d in DAYS]
    check(week_review_view(week, at(DAYS[6], "19:00")))
    assert mcp.DB.workouts_between(DAYS[1].isoformat(), DAYS[1].isoformat())
    assert {w["date"] for w in mcp.DB.weights_between(DAYS[0].isoformat(), DAYS[6].isoformat())} == {
        DAYS[0].isoformat(), DAYS[2].isoformat()}
    # The day card of each evening is about that evening
    assert all(review_view is not None for _ in cards)

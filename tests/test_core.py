from core.home import EXAMPLE_HOME
import asyncio
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from core.calendar_source import Event, NotACalendar, parse_ics
from core.config import load_config
from core.day_context import compute_day, describe_tomorrow, tomorrow_question_needed
from core.db import Database
from core.dispatcher import Dispatcher, in_quiet_hours
from core.planner import build_day_plan, plan_day, plan_reminders, resolve_at

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config", enable_all=True)
TZ = CONFIG.settings.timezone
MONDAY = date(2026, 12, 7)
THURSDAY = date(2026, 12, 10)
SATURDAY = date(2026, 12, 12)
SCHOOL = CONFIG.settings.calendars.school_calendar


class FakeTelegram:
    def __init__(self):
        self.sent = []
        self.next_id = 100

    async def send_items(self, items, retry, silent):
        self.next_id += 1
        self.sent.append(([i["reminder_id"] for i in items], retry, silent))
        return self.next_id

    async def clear_keyboard(self, message_id):
        pass


class FakePushover:
    def __init__(self):
        self.sent = []
        self.ack = False

    async def send(self, message, priority=0, title="Eterland", retry=120, expire=900):
        self.sent.append((message, priority))
        return "rcpt" if priority == 2 else None

    async def acknowledged(self, receipt):
        return self.ack, False


def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m), tzinfo=TZ)


def ev(day, start, end, title="Cours", calendar=SCHOOL, all_day=False):
    return Event(uid=f"{title}-{start}", calendar=calendar, title=title, start=at(day, start),
                 end=at(day, end), location="", all_day=all_day, source="test")


def full_day(day):
    return [ev(day, "08:00", "10:00"), ev(day, "10:15", "12:00"), ev(day, "13:30", "15:30"),
            ev(day, "15:30", "17:30")]


def ids(plan):
    return {r.id: due for r, due, _ in plan_reminders(plan, CONFIG, {})}


@pytest.fixture
def setup(tmp_path):
    db = Database(tmp_path / "test.db")
    tg, po = FakeTelegram(), FakePushover()
    return db, tg, po, Dispatcher(db, CONFIG, tg, po)


def sync(db, events, first, last):
    db.replace_events(first, last, events)
    db.set_state("calendar_synced_through", last.isoformat())


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- anchors
def test_resolve_at():
    anchors = {"lunch": time(12, 0)}
    assert resolve_at("lunch+15m", anchors) == time(12, 15)
    assert resolve_at("lunch-90m", anchors) == time(10, 30)
    assert resolve_at("10:00", anchors) == time(10, 0)
    assert resolve_at("gym_start", anchors) is None


def test_unknown_calendar_uses_static_template():
    plan = compute_day(MONDAY, None, CONFIG)
    planned = ids(plan)
    assert planned["departure_alert"] == at(MONDAY, "07:30")
    assert not plan.calendar_known


def test_full_school_day():
    plan = compute_day(MONDAY, full_day(MONDAY), CONFIG)
    a = plan.anchors
    assert (plan.transport_in, plan.transport_out, plan.lunch) == ("car", "car", "iut")
    assert a["departure"] == time(7, 30) and a["departure_check"] == time(7, 25)
    assert a["lunch"] == time(12, 0)
    assert a["snack"] == time(16, 0) and plan.context["snack_where"] == " (sac)"
    assert a["home_arrival"] == time(17, 55) and a["home_snack"] == time(18, 0)


def test_late_start_takes_the_bus():
    plan = compute_day(MONDAY, [ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "13:30", "17:30")], CONFIG)
    assert plan.transport_in == "bus"
    assert plan.anchors["departure"] == time(9, 15)  # 35 min + 10 margin


def test_morning_only_lunch_at_home():
    plan = compute_day(THURSDAY, [ev(THURSDAY, "08:00", "12:00")], CONFIG)
    a = plan.anchors
    assert plan.transport_out == "bus" and plan.lunch == "home"
    assert a["home_arrival"] == time(12, 35) and a["lunch"] == time(12, 35)
    assert a["snack"] == time(16, 0) and plan.context["snack_where"] == ""
    assert a["home_snack"] == time(18, 0)
    assert plan.lunch_uncertain


def test_overrides_change_transport_and_lunch():
    plan = compute_day(THURSDAY, [ev(THURSDAY, "08:00", "12:00")], CONFIG,
                       {"transport_out": "car", "lunch": "iut"})
    assert plan.anchors["lunch"] == time(12, 0)
    assert plan.anchors["home_arrival"] == time(13, 10)  # 45 min lunch + 25 car


def test_weekday_without_classes_is_free():
    plan = compute_day(MONDAY, [ev(MONDAY, "18:00", "19:00", "Dentiste", "Santé")], CONFIG)
    assert plan.day_type == "free" and "departure" not in plan.anchors


def test_gym_event_after_morning_classes():
    events = [ev(THURSDAY, "08:00", "12:00"), ev(THURSDAY, "14:00", "15:10", "Salle — Upper B", "Eterland")]
    plan = compute_day(THURSDAY, events, CONFIG)
    planned = ids(plan)
    assert planned["gym_departure"] == at(THURSDAY, "13:50")  # from home: 10 min
    assert planned["gym_pre_snack"] == at(THURSDAY, "12:30")
    assert plan.context["gym_session"] == " (Upper B)"
    assert plan.context["gym_bag"] == " · sac de salle + 2e gourde"


def test_other_events_in_checklist():
    events = full_day(MONDAY) + [ev(MONDAY, "18:30", "19:00", "Dentiste", "Santé")]
    plan = compute_day(MONDAY, events, CONFIG)
    texts = {r.id: text for r, _, text in plan_reminders(plan, CONFIG, {})}
    assert "📌 18:30 Dentiste" in texts["departure_checklist"]
    assert "🚗 voiture" in texts["departure_checklist"]


def test_tomorrow_question_and_card():
    bus_day = compute_day(THURSDAY, [ev(THURSDAY, "08:00", "12:00")], CONFIG)
    car_day = compute_day(MONDAY, full_day(MONDAY), CONFIG)
    assert tomorrow_question_needed(bus_day) and not tomorrow_question_needed(car_day)
    assert "Retour : 🚌 bus" in describe_tomorrow(bus_day)


def test_saturday_template_and_gym():
    planned = ids(compute_day(SATURDAY, [], CONFIG))
    assert planned["gym_departure"] == at(SATURDAY, "09:50")
    assert "departure_alert" not in planned and "water_mid_morning" not in planned


def test_module_override_disables_module():
    planned = {r.id for r, _, _ in plan_reminders(compute_day(MONDAY, None, CONFIG), CONFIG, {"water": False})}
    assert not any(i.startswith("water_") for i in planned)


# ---------------------------------------------------------------- ICS
def test_parse_ics():
    ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:abc
DTSTART:20261207T070000Z
DTEND:20261207T090000Z
SUMMARY:R1.07 TP Outils
LOCATION:INFO-201-PC
END:VEVENT
END:VCALENDAR
"""
    events = parse_ics(ics, SCHOOL, MONDAY, MONDAY + timedelta(days=1), TZ)
    assert len(events) == 1 and events[0].start == at(MONDAY, "08:00")
    assert events[0].title == "R1.07 TP Outils"


# ---------------------------------------------------------------- planner + db
def test_plan_day_is_idempotent(setup):
    db, *_ = setup
    now = at(MONDAY, "00:05")
    assert plan_day(db, CONFIG, MONDAY, now) > 15
    assert plan_day(db, CONFIG, MONDAY, now) == 0


def test_replan_follows_calendar_changes(setup):
    db, *_ = setup
    now = at(MONDAY, "00:05")
    sync(db, full_day(MONDAY), MONDAY, MONDAY + timedelta(days=1))
    plan_day(db, CONFIG, MONDAY, now)
    # the first class moves to 10:00: departure follows, by bus
    sync(db, [ev(MONDAY, "10:00", "12:00"), ev(MONDAY, "13:30", "17:30")], MONDAY, MONDAY + timedelta(days=1))
    plan_day(db, CONFIG, MONDAY, now)
    items = {i["reminder_id"]: i for i in db.items_for_date(MONDAY.isoformat())}
    assert items["departure_alert"]["due_at"] == at(MONDAY, "09:15").isoformat()
    assert "🚌 bus" in items["departure_alert"]["text"]


def test_removed_gym_session_is_cancelled(setup):
    db, *_ = setup
    now = at(THURSDAY, "00:05")
    gym = ev(THURSDAY, "14:00", "15:10", "Salle — Upper B", "Eterland")
    sync(db, [ev(THURSDAY, "08:00", "12:00"), gym], THURSDAY, THURSDAY + timedelta(days=1))
    plan_day(db, CONFIG, THURSDAY, now)
    sync(db, [ev(THURSDAY, "08:00", "12:00")], THURSDAY, THURSDAY + timedelta(days=1))
    plan_day(db, CONFIG, THURSDAY, now)
    statuses = {i["reminder_id"]: i["status"] for i in db.items_for_date(THURSDAY.isoformat())}
    assert statuses["gym_departure"] == "cancelled"


def test_tomorrow_question_planned_the_evening_before(setup):
    db, *_ = setup
    wednesday = THURSDAY - timedelta(days=1)
    sync(db, full_day(wednesday) + [ev(THURSDAY, "08:00", "12:00")], wednesday, THURSDAY)
    plan_day(db, CONFIG, wednesday, at(wednesday, "00:05"))
    items = {i["reminder_id"]: i for i in db.items_for_date(wednesday.isoformat())}
    assert items["tomorrow_question"]["due_at"] == at(wednesday, "20:30").isoformat()


# ---------------------------------------------------------------- dispatcher
def test_morning_items_are_grouped_in_one_message(setup):
    db, tg, po, disp = setup
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    run(disp.tick(at(MONDAY, "06:41")))
    sent_ids, retry, silent = tg.sent[0]
    assert set(sent_ids) == {"creatine_morning", "water_wake"}
    assert not retry and not silent


def test_retry_then_missed(setup):
    db, tg, po, disp = setup
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    run(disp.tick(at(MONDAY, "06:41")))
    run(disp.tick(at(MONDAY, "06:56")))
    assert tg.sent[-1][1] is True
    run(disp.tick(at(MONDAY, "07:26")))
    run(disp.tick(at(MONDAY, "07:56")))
    statuses = {i["reminder_id"]: i["status"] for i in db.items_for_date(MONDAY.isoformat())}
    assert statuses["creatine_morning"] == "missed"


def test_tomorrow_card_sent_alone(setup):
    db, tg, po, disp = setup
    wednesday = THURSDAY - timedelta(days=1)
    sync(db, full_day(wednesday) + [ev(THURSDAY, "08:00", "12:00")], wednesday, THURSDAY)
    plan_day(db, CONFIG, wednesday, at(wednesday, "00:05"))
    run(disp.tick(at(wednesday, "20:30")))
    assert (["tomorrow_question"], False, False) in tg.sent


def test_emergency_pushover_acknowledged(setup):
    db, tg, po, disp = setup
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    run(disp.tick(at(MONDAY, "07:30")))
    assert any(priority == 2 for _, priority in po.sent)
    po.ack = True
    run(disp.tick(at(MONDAY, "07:31")))
    statuses = {i["reminder_id"]: i["status"] for i in db.items_for_date(MONDAY.isoformat())}
    assert statuses["departure_alert"] == "done"


def test_late_start_does_not_flood(setup):
    db, tg, po, disp = setup
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "15:00"))
    statuses = {i["reminder_id"]: i["status"] for i in db.items_for_date(MONDAY.isoformat())}
    assert statuses["creatine_morning"] == "expired" and statuses["snack_bag"] == "pending"


def test_pause_blocks_sending(setup):
    db, tg, po, disp = setup
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    db.set_state("paused_until", at(MONDAY, "12:00").isoformat())
    run(disp.tick(at(MONDAY, "06:41")))
    assert tg.sent == []


def test_quiet_hours():
    assert in_quiet_hours(time(23, 0), time(22, 35), time(6, 35))
    assert in_quiet_hours(time(5, 0), time(22, 35), time(6, 35))
    assert not in_quiet_hours(time(6, 40), time(22, 35), time(6, 35))


def test_bot_builds_and_keyboards(setup):
    from telegram.ext import Application
    from core.reminders_bot import RemindersBot, build_keyboard, tomorrow_keyboard
    db, *_ = setup
    app = Application.builder().token("123456:TEST").build()
    RemindersBot(app, db, CONFIG, chat_id=1)
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    items = [i for i in db.items_for_date(MONDAY.isoformat()) if i["due_at"].startswith("2026-12-07T06:41")]
    labels = [b.text for row in build_keyboard(items).inline_keyboard for b in row]
    assert "✅ Tout" in labels and "⏰ +10 min" in labels
    weigh = [i for i in db.items_for_date(MONDAY.isoformat()) if i["expects"] == "weight"]
    assert [b.text for row in build_keyboard(weigh).inline_keyboard for b in row] == ["⏰ +10 min", "❌ Pas aujourd'hui"]
    kb = tomorrow_keyboard(THURSDAY, "car", "bus", "home", 5)
    texts = [b.text for row in kb.inline_keyboard for b in row]
    assert "● Aller 🚗" in texts and "● Retour 🚌" in texts and "● Midi maison" in texts
    assert all(len(b.callback_data.encode()) <= 64 for row in kb.inline_keyboard for b in row)


def test_tomorrow_card_without_calendar():
    assert "pas encore synchronisé" in describe_tomorrow(compute_day(MONDAY, None, CONFIG))


def test_html_page_is_rejected_clearly():
    with pytest.raises(NotACalendar):
        parse_ics("<!DOCTYPE html><html><body>Portail</body></html>", SCHOOL, MONDAY, MONDAY, TZ)


def test_fetch_ics_retries_on_408(monkeypatch):
    import httpx
    from core import calendar_source
    ics = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
    answers = iter([httpx.Response(408, text="timeout"), httpx.Response(408, text="timeout"),
                    httpx.Response(200, content=ics)])
    transport = httpx.MockTransport(lambda request: next(answers))
    real_client = httpx.Client
    monkeypatch.setattr(calendar_source.httpx, "Client", lambda **kw: real_client(transport=transport, **kw))
    assert calendar_source.fetch_ics("https://ent.test/cal", SCHOOL, MONDAY, MONDAY, TZ, pause=0) == []


def test_early_finish_lunch_not_before_noon():
    friday = THURSDAY + timedelta(days=1)
    plan = compute_day(friday, [ev(friday, "08:00", "10:00")], CONFIG)
    assert plan.anchors["home_arrival"] == time(10, 35) and plan.anchors["lunch"] == time(12, 0)


def test_events_between_keeps_school_snapshot(setup):
    db, *_ = setup
    sync(db, full_day(MONDAY) + [ev(MONDAY, "18:00", "19:00", "Dentiste", "Santé")], MONDAY, MONDAY)
    kept = db.events_between(MONDAY, MONDAY, calendar=SCHOOL)
    assert len(kept) == 4 and all(e.calendar == SCHOOL for e in kept)


def test_gourde_reminders_only_at_school():
    full = ids(compute_day(MONDAY, full_day(MONDAY), CONFIG))
    assert {"water_mid_morning", "water_check_noon", "water_mid_afternoon", "water_check_home"} <= set(full)
    morning = ids(compute_day(THURSDAY, [ev(THURSDAY, "08:00", "12:00")], CONFIG))
    assert "water_mid_morning" in morning
    assert not {"water_check_noon", "water_mid_afternoon", "water_check_home"} & set(morning)
    free = ids(compute_day(SATURDAY, [], CONFIG))
    assert "water_mid_morning" not in free and "water_last" in free

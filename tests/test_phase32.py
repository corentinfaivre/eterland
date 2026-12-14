"""Phase 3.2: rich views (Telegram Rich Messages) and their plain-text fallback."""
from core.home import EXAMPLE_HOME
import asyncio
from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from telegram import InlineKeyboardMarkup
from telegram.error import BadRequest, EndPointNotFound

from core.calendar_source import Event
from core.config import load_config
from core.db import Database
from core.planner import plan_day
from core.program import load_program
from core.rich import RichSender, View, text_to_html
from core.views import (agenda_view, day_report_view, help_view, modules_view, reminder_view, today_view,
                        tomorrow_view, week_view)

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(EXAMPLE_HOME / "config", enable_all=True)
PROGRAM = load_program(EXAMPLE_HOME / "config")
TZ = CONFIG.settings.timezone
MONDAY = date(2026, 12, 7)
SCHOOL = CONFIG.settings.calendars.school_calendar

# Tags documented for rich HTML (Bot API 10.1-10.3) that these views may use
ALLOWED = {"b", "strong", "i", "em", "u", "s", "code", "mark", "sub", "sup", "a", "h1", "h2", "h3", "h4",
           "p", "pre", "footer", "hr", "br", "ul", "ol", "li", "input", "blockquote", "cite", "table",
           "caption", "tr", "th", "td", "details", "summary"}
INLINE = {"b", "strong", "i", "em", "u", "s", "code", "mark", "sub", "sup", "a", "br"}
VOID = {"input", "br", "hr"}


class RichChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.depth, self.blocks, self.errors = [], 0, 0, []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED:
            self.errors.append(f"tag {tag} not allowed")
        if any(t in ("td", "th") for t in self.stack) and tag not in INLINE:
            self.errors.append(f"block {tag} inside a table cell")
        if tag in ("p", "li", "tr", "details", "blockquote", "h2", "h3", "table", "ul", "ol"):
            self.blocks += 1
        if tag not in VOID:
            self.stack.append(tag)
            self.depth = max(self.depth, len(self.stack))

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unbalanced </{tag}> (open: {self.stack[-3:]})")
            return
        self.stack.pop()


def check(view: View) -> None:
    checker = RichChecker()
    checker.feed(view.html)
    checker.close()
    assert not checker.errors, checker.errors
    assert not checker.stack, f"unclosed {checker.stack}"
    assert checker.depth <= 16 and checker.blocks <= 500
    assert len(view.html) <= 32768
    assert view.text.strip() and not any(t in view.text for t in ("<b>", "<p>", "<code>", "<td>", "&amp;"))


def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m), tzinfo=TZ)


def ev(day, start, end, title="Cours R1.01", calendar=SCHOOL):
    return Event(uid=f"{day}{start}{title}", calendar=calendar, title=title, start=at(day, start),
                 end=at(day, end), location="Salle 105", all_day=False, source="ent")


@pytest.fixture
def busy_day(tmp_path):
    """Monday with classes and a gym session, some answers, meals and a weight."""
    db = Database(tmp_path / "t.db")
    events = [ev(MONDAY, "08:00", "10:00"), ev(MONDAY, "10:15", "12:15", "TP <Réseaux> & Linux"),
              ev(MONDAY, "13:30", "17:30"), ev(MONDAY, "18:30", "19:45", "Salle — Upper A", "Eterland")]
    tuesday = MONDAY + timedelta(days=1)
    events += [ev(tuesday, "10:00", "12:00"), ev(tuesday, "13:30", "15:30")]
    db.replace_events(MONDAY, MONDAY + timedelta(days=7), events)
    db.set_state("calendar_synced_through", (MONDAY + timedelta(days=7)).isoformat())
    db.set_state("calendar_synced_at", at(MONDAY, "16:30").isoformat())
    db.set_state("school_source", "ent")
    plan_day(db, CONFIG, MONDAY, at(MONDAY, "00:05"))
    now = at(MONDAY, "16:40")
    for item in db.items_for_date(MONDAY.isoformat()):
        if item["due_at"] < at(MONDAY, "08:00").isoformat():
            db.resolve(item["id"], "done", now)
        elif item["due_at"] < at(MONDAY, "12:00").isoformat():
            db.resolve(item["id"], "skipped", now)
        elif item["due_at"] < at(MONDAY, "16:00").isoformat():
            db.update_item(item["id"], status="sent", sends=1)
    db.log_meal(MONDAY.isoformat(), "breakfast", "Petit-déj standard", 700, 700, 45, "standard", now)
    db.log_meal(MONDAY.isoformat(), "lunch", "Tacos 2 viandes, sauce barbecue", 1100, 1400, 50, "photo", now)
    db.log_weight(MONDAY.isoformat(), 70.9, now)
    return db, now


def test_today_view(busy_day):
    db, now = busy_day
    view = today_view(db, CONFIG, PROGRAM, MONDAY, now)
    check(view)
    assert "<h2>📅 Aujourd'hui · lundi 7 décembre</h2>" in view.html
    assert "En attente de ta réponse" in view.html and "À venir" in view.html
    assert "<details><summary>Déjà passé" in view.html
    assert 'type="checkbox" checked' in view.html and "<s>" in view.html
    assert "1800–2100 / 3000–3300" in view.html and "70,9 kg" in view.html
    assert "Calories : 1800–2100" in view.text


def test_other_views(busy_day):
    db, now = busy_day
    tuesday = MONDAY + timedelta(days=1)
    views = [tomorrow_view(db, CONFIG, tuesday, MONDAY), agenda_view(db, MONDAY, now),
             day_report_view(db, PROGRAM, MONDAY, now), week_view(db, PROGRAM, MONDAY, now),
             modules_view(CONFIG, db.module_overrides()), help_view(),
             today_view(db, CONFIG, PROGRAM, MONDAY - timedelta(days=1), now),
             today_view(db, CONFIG, None, tuesday, now), agenda_view(db, MONDAY + timedelta(days=30), now)]
    for view in views:
        check(view)
    tomorrow, agenda, report, week = views[:4]
    assert "Rappels prévus" in tomorrow.html and "🚌 bus" in tomorrow.html
    assert "TP &lt;Réseaux&gt; &amp; Linux" in agenda.html  # escaped
    assert "Tacos 2 viandes" in report.html and "<b>1800–2100</b>" in report.html
    assert "Reste" in report.html and "Petit-déj" in report.text
    assert "70,9" in week.html and "Séances 0/4" in week.html


def test_reminder_views():
    meal = {"text": CONFIG.modules["meals"].reminders[1].text, "status": "sent"}
    view = reminder_view([meal], retry=True)
    check(view)
    assert "<ol><li>Vue de dessus" in view.html and view.html.startswith("<p><b>🔁 Rappel</b></p>")
    checklist_item = {"text": "🎒 Checklist départ : gourde 750 ml pleine · collation · 🚌 bus", "status": "pending"}
    assert text_to_html(checklist_item["text"]).count('type="checkbox"') == 3
    group = [{"text": "💊 Créatine 3,6 g", "status": "done"}, {"text": "🌬️ 2 min de respiration", "status": "skipped"},
             {"text": "💧 300 ml d'eau", "status": "sent"}]
    view = reminder_view(group, retry=False)
    check(view)
    assert view.html.count('type="checkbox" checked') == 1 and "<s>" in view.html
    assert "1/3 fait(s)" in view.html


class FakeBot:
    def __init__(self, rich_error=None):
        self.rich_error, self.calls = rich_error, []

    async def do_api_request(self, endpoint, api_kwargs=None, return_type=None, **_):
        self.calls.append((endpoint, api_kwargs))
        if self.rich_error:
            raise self.rich_error
        return type("Msg", (), {"message_id": 42})()

    async def send_message(self, **kwargs):
        self.calls.append(("sendMessage", kwargs))
        return type("Msg", (), {"message_id": 7})()

    async def edit_message_text(self, **kwargs):
        self.calls.append(("editMessageText/plain", kwargs))


def test_rich_sender_and_fallbacks():
    view, keyboard = View("<p><b>x</b></p>", "x"), InlineKeyboardMarkup([])
    bot = FakeBot()
    message = asyncio.run(RichSender(bot).send(1, view, keyboard, silent=True))
    endpoint, kwargs = bot.calls[0]
    assert message.message_id == 42 and endpoint == "sendRichMessage"
    assert kwargs["rich_message"] == {"html": view.html, "skip_entity_detection": True}
    assert kwargs["disable_notification"] is True and kwargs["reply_markup"] is keyboard

    bot = FakeBot(BadRequest("Can't parse rich message"))
    sender = RichSender(bot)
    assert asyncio.run(sender.send(1, view)).message_id == 7 and sender.enabled  # this message only

    bot = FakeBot(EndPointNotFound("Not Found"))
    sender = RichSender(bot)
    asyncio.run(sender.send(1, view))
    assert not sender.enabled  # unknown method: plain text until restart
    asyncio.run(sender.send(1, view))
    assert [c[0] for c in bot.calls] == ["sendRichMessage", "sendMessage", "sendMessage"]

    bot = FakeBot(BadRequest("Message is not modified"))
    asyncio.run(RichSender(bot).edit(1, 5, view))
    assert [c[0] for c in bot.calls] == ["editMessageText"]  # nothing else to do

    bot = FakeBot()
    asyncio.run(RichSender(bot, enabled=False).send(1, view))  # rich_* = false in settings.yaml
    assert [c[0] for c in bot.calls] == ["sendMessage"]


def test_keyboards_and_module_toggle(busy_day, monkeypatch):
    from telegram.ext import Application
    from core.reminders_bot import RemindersBot, modules_keyboard, view_keyboard
    db, now = busy_day
    for kind in ("today", "bilan", "agenda", "week"):
        kb = view_keyboard(kind, MONDAY)
        assert all(len(b.callback_data.encode()) <= 64 for row in kb.inline_keyboard for b in row)
    assert view_keyboard("week", MONDAY).inline_keyboard[0][0].callback_data == "v:week:20261130"
    bot = RemindersBot(Application.builder().token("1:T").build(), db, CONFIG, 1, PROGRAM)
    monkeypatch.setattr(bot, "now", lambda: now)
    bot._set_module("water", False)
    water = [i for i in db.items_for_date(MONDAY.isoformat()) if i["module"] == "water"]
    assert all(i["status"] not in ("pending", "sent") for i in water)
    labels = [b.text for row in modules_keyboard(CONFIG, db.module_overrides()).inline_keyboard for b in row]
    assert "⚪️ water" in labels and "🟢 gym" in labels
    bot._set_module("water", True)
    assert any(i["status"] == "pending" for i in db.items_for_date(MONDAY.isoformat()) if i["module"] == "water")
    for kind in ("today", "bilan", "agenda", "week"):
        check(bot.build_view(kind, MONDAY))


def test_coach_link_and_marker(busy_day):
    from core.reminders_bot import view_keyboard
    db, now = busy_day
    last = view_keyboard("today", MONDAY, "https://t.me/coach_bot").inline_keyboard[-1][0]
    assert last.url == "https://t.me/coach_bot"
    assert len(view_keyboard("today", MONDAY).inline_keyboard) == 2
    assert "💬 🍽️ Dîner" in today_view(db, CONFIG, PROGRAM, MONDAY, now).html


def test_timeout_is_not_resent_and_buttons_adopt_the_message(busy_day, monkeypatch):
    from telegram.error import TimedOut
    from telegram.ext import Application
    from core.reminders_bot import RemindersBot
    bot = FakeBot(TimedOut())
    assert asyncio.run(RichSender(bot).send(1, View("<p>x</p>", "x"))) is None
    assert [c[0] for c in bot.calls] == ["sendRichMessage"]  # no plain duplicate
    asyncio.run(RichSender(bot).edit(1, 5, View("<p>x</p>", "x")))
    assert [c[0] for c in bot.calls][-1] == "editMessageText"

    db, now = busy_day
    rb = RemindersBot(Application.builder().token("1:T").build(), db, CONFIG, 1, PROGRAM)
    evening = [i for i in db.items_for_date(MONDAY.isoformat()) if i["due_at"].startswith("2026-12-07T21:00")]
    for i in evening:
        db.update_item(i["id"], status="sent", sends=1, sent_at=now.isoformat(), tg_message_id=None)
    rb._adopt_message(db.item(evening[0]["id"]), 555)
    assert len(db.items_for_message(555)) == len(evening) == 3

"""Telegram "Rappels" bot: sends reminders with buttons and handles answers. No LLM."""
from __future__ import annotations

import asyncio

import re
from datetime import date, datetime, timedelta
from typing import Sequence

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from .config import Config
from .db import Database
from .hevy import parse_csv
from .planner import build_day_plan, plan_day
from .program import Program
from .rich import RichSender, View
from .training import Training, advance_rotation, ingest, load_training, next_session
from .wake import parse_wake, set_wake, sync_alarm_event
from .review import current_day, day_review, week_review, weight_info
from .shopping import shopping_list
from .consistency import consistency
from .views import (agenda_view, consistency_view, shopping_view, help_view, modules_view, progress_view, reminder_view, review_view,
                    session_view, today_view, tomorrow_view, wake_view, week_review_view, workout_view)

MAX_CSV_BYTES = 5 * 1024 * 1024

WEIGHT_PATTERN = re.compile(r"^\s*(\d{2,3}(?:[.,]\d{1,2})?)\s*(?:kg)?\s*$", re.IGNORECASE)
HELP = help_view().text


def build_keyboard(items: Sequence) -> InlineKeyboardMarkup | None:
    open_items = [i for i in items if i["status"] in ("pending", "sent")]
    if not open_items:
        return None
    buttons = [InlineKeyboardButton(f"✅ {i['label']}", callback_data=f"d:{i['id']}")
               for i in open_items if i["expects"] == "buttons"]
    rows = [buttons[n:n + 2] for n in range(0, len(buttons), 2)]
    anchor = open_items[0]["id"]
    if len(buttons) > 1:
        rows.append([InlineKeyboardButton("✅ Tout", callback_data=f"a:{anchor}")])
    rows.append([
        InlineKeyboardButton("⏰ +10 min", callback_data=f"z:{anchor}"),
        InlineKeyboardButton("❌ Pas aujourd'hui", callback_data=f"k:{anchor}"),
    ])
    return InlineKeyboardMarkup(rows)


def tomorrow_keyboard(day: date, transport_in: str | None, transport_out: str | None,
                      lunch: str | None, item_id: int) -> InlineKeyboardMarkup:
    key = day.strftime("%Y%m%d")

    def button(label: str, field: str, value: str, current: str | None) -> InlineKeyboardButton:
        mark = "● " if current == value else ""
        return InlineKeyboardButton(f"{mark}{label}", callback_data=f"t:{key}:{field}:{value}")

    return InlineKeyboardMarkup([
        [button("Aller 🚗", "transport_in", "car", transport_in), button("Aller 🚌", "transport_in", "bus", transport_in)],
        [button("Retour 🚗", "transport_out", "car", transport_out), button("Retour 🚌", "transport_out", "bus", transport_out)],
        [button("Midi CROUS", "lunch", "iut", lunch), button("Midi maison", "lunch", "home", lunch)],
        [InlineKeyboardButton("✅ C'est bon", callback_data=f"o:{key}:{item_id}")],
    ])


TABS = [("today", "📋 Jour"), ("agenda", "🗓️ Agenda"), ("week", "📈 Semaine")]


def view_keyboard(kind: str, day: date, coach_url: str | None = None) -> InlineKeyboardMarkup:
    """◀ 🔄 ▶ to move in time, then tabs to switch view on the same message."""
    step = timedelta(days=7 if kind == "week" else 1)

    def cb(target_kind: str, target: date) -> str:
        return f"v:{target_kind}:{target:%Y%m%d}"

    rows = [
        [InlineKeyboardButton("◀", callback_data=cb(kind, day - step)),
         InlineKeyboardButton("🔄", callback_data=cb(kind, day)),
         InlineKeyboardButton("▶", callback_data=cb(kind, day + step))],
        [InlineKeyboardButton(("● " if k == kind else "") + label, callback_data=cb(k, day)) for k, label in TABS],
    ]
    if coach_url:
        rows.append([InlineKeyboardButton("💬 Ouvrir Coach (photo, repas, questions)", url=coach_url)])
    return InlineKeyboardMarkup(rows)


def modules_keyboard(config: Config, overrides: dict[str, bool]) -> InlineKeyboardMarkup:
    buttons = [InlineKeyboardButton(f"{'🟢' if overrides.get(m.id, m.enabled) else '⚪️'} {m.id}",
                                    callback_data=f"m:{m.id}") for m in config.modules.values()]
    return InlineKeyboardMarkup([buttons[n:n + 3] for n in range(0, len(buttons), 3)])


def session_keyboard(training: Training, current: str, day: date) -> InlineKeyboardMarkup:
    """current: a session name, or "progress" for the key-lift history."""
    buttons = [InlineKeyboardButton(("● " if name == current else "") + name,
                                    callback_data=f"g:{index}:{day:%Y%m%d}")
               for index, name in enumerate(training.sessions)]
    rows = [buttons[n:n + 2] for n in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(("● " if current == "progress" else "") + "📈 Progression",
                                      callback_data=f"g:p:{day:%Y%m%d}")])
    return InlineKeyboardMarkup(rows)


def render_text(items: Sequence, retry: bool) -> str:
    return reminder_view(items, retry).text


class RemindersBot:
    """Implements the TelegramSender protocol used by the dispatcher, plus the user handlers."""

    def __init__(self, app: Application, db: Database, config: Config, chat_id: int,
                 program: Program | None = None):
        self.app = app
        self.db = db
        self.config = config
        self.chat_id = chat_id
        self.program = program
        self.coach_url: str | None = None  # https://t.me/<coach bot>, set at startup
        self.icloud: tuple[str, str] | None = None  # (user, app password), set by core.main
        self.training = load_training(program) if program is not None and program.raw["training"].get("sessions") else None
        self.views = RichSender(app.bot, config.settings.rich_views)
        self.reminders = RichSender(app.bot, config.settings.rich_reminders)
        only_me = filters.Chat(chat_id=chat_id)
        app.add_handler(CommandHandler(["start", "help"], self.cmd_help, filters=only_me))
        app.add_handler(CommandHandler("today", self.cmd_today, filters=only_me))
        app.add_handler(CommandHandler("bilan", self.cmd_report, filters=only_me))
        app.add_handler(CommandHandler("semaine", self.cmd_week, filters=only_me))
        app.add_handler(CommandHandler("modules", self.cmd_modules, filters=only_me))
        app.add_handler(CommandHandler("off", self.cmd_off, filters=only_me))
        app.add_handler(CommandHandler("on", self.cmd_on, filters=only_me))
        app.add_handler(CommandHandler("skip", self.cmd_skip, filters=only_me))
        app.add_handler(CommandHandler("pause", self.cmd_pause, filters=only_me))
        app.add_handler(CommandHandler("demain", self.cmd_tomorrow, filters=only_me))
        app.add_handler(CommandHandler("agenda", self.cmd_agenda, filters=only_me))
        app.add_handler(CommandHandler("courses", self.cmd_shopping, filters=only_me))
        app.add_handler(CommandHandler("suivi", self.cmd_consistency, filters=only_me))
        app.add_handler(CommandHandler(["salle", "seance"], self.cmd_session, filters=only_me))
        app.add_handler(CommandHandler("reveil", self.cmd_wake, filters=only_me))
        app.add_handler(MessageHandler(only_me & filters.Document.FileExtension("csv"), self.on_csv))
        app.add_handler(CallbackQueryHandler(self.on_button))
        app.add_handler(MessageHandler(only_me & filters.TEXT & ~filters.COMMAND, self.on_text))

    def now(self) -> datetime:
        return datetime.now(self.config.settings.timezone)

    # ------------------------------------------------------------------ sender protocol
    async def send_items(self, items: Sequence, retry: bool, silent: bool) -> int | None:
        if len(items) == 1 and items[0]["expects"] == "session":
            return await self.send_session_card(date.fromisoformat(items[0]["date"]))
        if len(items) == 1 and items[0]["expects"] == "tomorrow":
            day = date.fromisoformat(items[0]["date"]) + timedelta(days=1)
            return await self.send_tomorrow_card(day, items[0]["id"])
        message = await self.reminders.send(self.chat_id, reminder_view(items, retry),
                                            reply_markup=None if silent else build_keyboard(items),
                                            silent=silent)
        return message.message_id if message else None

    def _card(self, day: date, item_id: int) -> tuple[View, InlineKeyboardMarkup | None]:
        plan = build_day_plan(self.db, self.config, day)
        view = tomorrow_view(self.db, self.config, day, self.now().date())
        if plan.day_type != "school" or not plan.calendar_known:
            return view, None
        return view, tomorrow_keyboard(day, plan.transport_in, plan.transport_out, plan.lunch, item_id)

    async def send_tomorrow_card(self, day: date, item_id: int = 0) -> int | None:
        view, keyboard = self._card(day, item_id)
        message = await self.views.send(self.chat_id, view, reply_markup=keyboard)
        return message.message_id if message else None

    def session_for(self, day: date) -> str | None:
        if self.training is None:
            return None
        name = build_day_plan(self.db, self.config, day).context.get("gym_session", "").strip(" ()")
        return self.training.canonical_session(name) or next_session(self.db, self.training)

    async def send_session_card(self, day: date, name: str | None = None) -> int | None:
        if self.training is None:
            return None
        name = name or self.session_for(day)
        view = session_view(self.db, self.training, name, day, is_next=name == next_session(self.db, self.training))
        message = await self.views.send(self.chat_id, view,
                                        reply_markup=session_keyboard(self.training, name, day), silent=True)
        return message.message_id if message else None

    async def send_workouts(self, workouts: list[dict]) -> None:
        """Summary card for freshly imported workouts (recent ones only)."""
        if self.training is None:
            return
        for workout in workouts[-3:]:
            await self.views.send(self.chat_id, workout_view(self.db, self.training, workout["id"]))

    async def clear_keyboard(self, message_id: int) -> None:
        await self.app.bot.edit_message_reply_markup(chat_id=self.chat_id, message_id=message_id,
                                                     reply_markup=None)

    # ------------------------------------------------------------------ views
    def build_view(self, kind: str, day: date) -> View:
        now = self.now()
        if kind == "agenda":
            return agenda_view(self.db, day, now)
        if self.program is None:
            return today_view(self.db, self.config, None, day, now)
        if kind == "week":
            return week_review_view(week_review(self.db, self.config, self.program, self.training, day, now), now)
        return review_view(day_review(self.db, self.config, self.program, self.training, day, now), now)

    async def send_view(self, kind: str, day: date) -> None:
        await self.views.send(self.chat_id, self.build_view(kind, day), reply_markup=view_keyboard(kind, day, self.coach_url))

    # ------------------------------------------------------------------ buttons
    async def on_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None or update.effective_chat is None or update.effective_chat.id != self.chat_id:
            return
        await query.answer()
        data = query.data or ""
        if data.startswith(("t:", "o:")):
            await self.on_tomorrow_button(query)
            return
        if data.startswith("v:"):
            await self.on_view_button(query)
            return
        if data.startswith("m:"):
            await self.on_module_button(query)
            return
        if data.startswith("g:"):
            await self.on_session_button(query)
            return
        action, _, raw_id = data.partition(":")
        if not raw_id.isdigit():
            return
        item = self.db.item(int(raw_id))
        if item is None:
            return
        if item["tg_message_id"] is None:  # send timed out: adopt the message the button belongs to
            self._adopt_message(item, query.message.message_id)
            item = self.db.item(item["id"])
        now = self.now()
        group = [i for i in self.db.items_for_message(item["tg_message_id"]) if i["status"] in ("pending", "sent")]
        if action == "d" and item["status"] in ("pending", "sent"):
            self.mark_done(item, now)
        elif action == "a":
            for i in group:
                if i["expects"] == "buttons":
                    self.mark_done(i, now)
        elif action == "k":
            for i in group:
                self.db.resolve(i["id"], "skipped", now)
        elif action == "z":
            later = (now + timedelta(minutes=self.config.settings.snooze_minutes)).isoformat()
            for i in group:
                self.db.update_item(i["id"], next_at=later, snoozed=1)
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(f"⏰ Je te le renvoie dans {self.config.settings.snooze_minutes} min.")
            return
        self.db.audit(now, "user", f"button:{action}", item["reminder_id"])
        refreshed = self.db.items_for_message(item["tg_message_id"])
        await self.reminders.edit(self.chat_id, query.message.message_id,
                                  reminder_view(refreshed, retry=False), reply_markup=build_keyboard(refreshed))

    def _adopt_message(self, item, message_id: int) -> None:
        """Items sent in the same batch share sent_at: give them all the real message id."""
        for other in self.db.items_for_date(item["date"]):
            if other["tg_message_id"] is None and other["sent_at"] == item["sent_at"] and other["sent_at"]:
                self.db.update_item(other["id"], tg_message_id=message_id)
        self.db.update_item(item["id"], tg_message_id=message_id)

    async def on_view_button(self, query) -> None:
        parts = (query.data or "").split(":")
        try:
            kind, day = parts[1], datetime.strptime(parts[2], "%Y%m%d").date()
        except (IndexError, ValueError):
            return
        if kind == "bilan":  # old buttons
            kind = "today"
        if kind not in ("today", "agenda", "week"):
            return
        await self.views.edit(self.chat_id, query.message.message_id, self.build_view(kind, day),
                              reply_markup=view_keyboard(kind, day, self.coach_url))

    async def on_session_button(self, query) -> None:
        parts = (query.data or "").split(":")
        if self.training is None or len(parts) != 3:
            return
        if parts[1] == "p":
            try:
                day = datetime.strptime(parts[2], "%Y%m%d").date()
            except ValueError:
                return
            await self.views.edit(self.chat_id, query.message.message_id, progress_view(self.db, self.training, day),
                                  reply_markup=session_keyboard(self.training, "progress", day))
            return
        if not parts[1].isdigit():
            return
        names = list(self.training.sessions)
        try:
            name, day = names[int(parts[1])], datetime.strptime(parts[2], "%Y%m%d").date()
        except (IndexError, ValueError):
            return
        view = session_view(self.db, self.training, name, day, is_next=name == next_session(self.db, self.training))
        await self.views.edit(self.chat_id, query.message.message_id, view,
                              reply_markup=session_keyboard(self.training, name, day))

    async def on_module_button(self, query) -> None:
        module_id = (query.data or "")[2:]
        if module_id not in self.config.modules:
            return
        module = self.config.modules[module_id]
        enabled = not self.db.module_overrides().get(module_id, module.enabled)
        self._set_module(module_id, enabled)
        overrides = self.db.module_overrides()
        await self.views.edit(self.chat_id, query.message.message_id, modules_view(self.config, overrides),
                              reply_markup=modules_keyboard(self.config, overrides))

    def _set_module(self, module_id: str, enabled: bool) -> None:
        now = self.now()
        self.db.set_module_override(module_id, enabled)
        if enabled:
            plan_day(self.db, self.config, now.date(), now)
        else:
            self._close_module_today(module_id, "cancelled")
        self.db.audit(now, "user", "module_on" if enabled else "module_off", module_id)

    async def on_tomorrow_button(self, query) -> None:
        parts = (query.data or "").split(":")
        try:
            day = datetime.strptime(parts[1], "%Y%m%d").date()
        except (IndexError, ValueError):
            return
        now = self.now()
        if parts[0] == "o":
            item_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
            if item_id and (item := self.db.item(item_id)) and item["status"] in ("pending", "sent"):
                self.db.resolve(item_id, "done", now)
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text("✅ Noté pour demain.")
            return
        if len(parts) != 4 or parts[2] not in ("transport_in", "transport_out", "lunch") \
                or parts[3] not in ("car", "bus", "iut", "home"):
            return
        self.db.set_day_override(day, parts[2], parts[3])
        self.db.audit(now, "user", "day_override", f"{day.isoformat()} {parts[2]}={parts[3]}")
        if day == now.date():
            plan_day(self.db, self.config, day, now)
        item_id = 0
        markup = query.message.reply_markup
        if markup:
            last = markup.inline_keyboard[-1][0].callback_data or ""
            item_id = int(last.split(":")[-1]) if last.split(":")[-1].isdigit() else 0
        view, keyboard = self._card(day, item_id)
        await self.views.edit(self.chat_id, query.message.message_id, view, reply_markup=keyboard)

    def mark_done(self, item, now: datetime) -> None:
        """Resolve an item and apply its side effects (standard meal log, gym rotation)."""
        self.db.resolve(item["id"], "done", now)
        if self.program is None:
            return
        meal = self.program.meal_for_reminder(item["reminder_id"])
        if meal and meal.standard:
            self.db.log_meal(item["date"], meal.slot, f"{meal.label} standard", meal.kcal, meal.kcal,
                             meal.protein_g, "standard", now)
        if item["reminder_id"] == "gym_done" and self.training is not None:
            advance_rotation(self.db, self.training, item["date"], None)  # once per day, imports win

    # ------------------------------------------------------------------ text (weight)
    async def on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        now = self.now()
        match = WEIGHT_PATTERN.match(update.message.text or "")
        if match:  # the weight, any time of the day
            kg = float(match.group(1).replace(",", "."))
            if not 30 <= kg <= 200:
                await update.message.reply_text("Ce poids me paraît faux, renvoie-le (ex. 70.9).")
                return
            self.db.log_weight(now.date().isoformat(), kg, now)
            self.db.audit(now, "user", "weight", f"{kg}")
            item = self.db.open_weight_item(now.date().isoformat())
            if item:  # reminder mode only
                self.db.resolve(item["id"], "done", now)
                if item["tg_message_id"]:
                    try:
                        await self.clear_keyboard(item["tg_message_id"])
                    except Exception:
                        pass
            info = weight_info(self.db, now.date())
            extra = f" · moyenne 7 j {info['avg_7d']:.2f}".replace(".", ",") if info["avg_7d"] else ""
            await update.message.reply_text(f"⚖️ Noté : {kg:.1f} kg".replace(".", ",") + extra)
            return
        await update.message.reply_text(
            "Ici : ton poids (ex. 70.9), l'export Hevy et les commandes. Repas, photos et questions : Coach.\n\n" + HELP
        )

    # ------------------------------------------------------------------ commands
    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.views.send(self.chat_id, help_view())

    async def cmd_today(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.send_view("today", current_day(self.now()))

    async def cmd_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.send_view("today", current_day(self.now()))

    async def cmd_week(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.send_view("week", current_day(self.now()))

    async def cmd_agenda(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.send_view("agenda", self.now().date())

    async def cmd_consistency(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """/suivi: streaks, records and 4-week rates (gym, posture, neck, calories, weigh-in), weight trend."""
        if self.program is None:
            await update.message.reply_text("Pas de programme dans config/program.yaml.")
            return
        await self.views.send(self.chat_id, consistency_view(consistency(self.db, self.config, self.program, self.now())))

    async def cmd_shopping(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """/courses [jours]: the fixed meals of the coming days (7 by default), in packs."""
        if self.program is None:
            await update.message.reply_text("Pas de programme dans config/program.yaml.")
            return
        days = 7
        if context.args:
            try:
                days = max(1, min(21, int(context.args[0])))
            except ValueError:
                await update.message.reply_text("Usage : /courses ou /courses 14 (nombre de jours)")
                return
        data = shopping_list(self.db, self.config, self.program, current_day(self.now()), days)
        await self.views.send(self.chat_id, shopping_view(data))

    async def cmd_session(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if self.training is None:
            await update.message.reply_text("Pas de séances dans config/program.yaml.")
            return
        wanted = " ".join(context.args or []).strip()
        name = self.training.canonical_session(wanted) if wanted else None
        await self.send_session_card(self.now().date(), name or next_session(self.db, self.training))

    async def on_csv(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Hevy export (Profil → Paramètres → Exporter les données → workouts.csv), sent as a file."""
        document = update.message.document
        if self.training is None:
            return
        if document.file_size and document.file_size > MAX_CSV_BYTES:
            await update.message.reply_text("Fichier trop gros (max 5 Mo).")
            return
        raw = await (await document.get_file()).download_as_bytearray()
        now = self.now()
        try:
            workouts = parse_csv(bytes(raw).decode("utf-8-sig"), self.config.settings.timezone)
        except (ValueError, UnicodeDecodeError) as exc:
            await update.message.reply_text(f"Import impossible : {exc}")
            return
        added = ingest(self.db, self.training, workouts, now)
        recent = [w for w in added if (now.date() - w["start"].date()).days <= 2]
        sessions = ", ".join(sorted({w["session"] or "hors programme" for w in recent}))
        known = len(workouts) - len(added)
        await update.message.reply_text(
            f"📥 Export lu : {len(workouts)} séance(s) · {len(added)} nouvelle(s) · {known} déjà connue(s)."
            + (f" Récentes : {sessions}. Prochaine : {next_session(self.db, self.training)}." if recent else ""))
        await self.send_workouts(recent)

    async def cmd_wake(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """/reveil 8h · /reveil demain 7h30 · /reveil off · /reveil (état de demain)."""
        now = self.now()
        args = [a.lower() for a in (context.args or [])]
        day = None
        if args and args[0] in ("demain", "aujourd'hui", "aujourdhui"):
            day = now.date() + timedelta(days=1 if args[0] == "demain" else 0)
            args = args[1:]
        if day is None:  # the next wake-up to come
            usual_today = build_day_plan(self.db, self.config, now.date()).anchors.get("wake")
            day = now.date() if usual_today and now.time() < usual_today else now.date() + timedelta(days=1)
        if not args:
            current = self.db.day_overrides(day).get("wake")
            wake_at = build_day_plan(self.db, self.config, day).anchors.get("wake")
            state = (f"⏰ {'Réveil changé' if current else 'Réveil habituel'} le {day:%d/%m} : {wake_at:%H:%M}."
                     if wake_at else "⏰ Pas de réveil prévu ce jour-là.")
            await update.message.reply_text(
                state + "\nChanger : /reveil 8h · /reveil demain 7h30 · revenir à l'heure habituelle : /reveil off")
            return
        wake = None if args[0] in ("off", "normal", "habituel") else parse_wake(args[0])
        if wake is None and args[0] not in ("off", "normal", "habituel"):
            await update.message.reply_text("Heure illisible. Exemples : /reveil 8h · /reveil demain 7h30 · /reveil off")
            return
        result = set_wake(self.db, self.config, day, wake, now, actor="user")
        if "error" in result:
            await update.message.reply_text(f"⚠️ {result['error']}")
            return
        alarm = await asyncio.to_thread(sync_alarm_event, self.db, self.config, day, self.icloud)
        await self.views.send(self.chat_id, wake_view(result, alarm, now))

    async def cmd_modules(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        overrides = self.db.module_overrides()
        await self.views.send(self.chat_id, modules_view(self.config, overrides),
                              reply_markup=modules_keyboard(self.config, overrides))

    async def _module_arg(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> str | None:
        module_id = (context.args or [""])[0].strip().lower()
        if module_id not in self.config.modules:
            names = ", ".join(self.config.modules)
            await update.message.reply_text(f"Module inconnu. Modules : {names}")
            return None
        return module_id

    def _close_module_today(self, module_id: str, status: str) -> int:
        now = self.now()
        count = 0
        for item in self.db.items_for_date(now.date().isoformat()):
            if item["module"] == module_id and item["status"] in ("pending", "sent"):
                self.db.resolve(item["id"], status, now)
                count += 1
        return count

    async def cmd_off(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        module_id = await self._module_arg(update, context)
        if module_id:
            self._set_module(module_id, False)
            await update.message.reply_text(f"⚪️ {module_id} désactivé. /on {module_id} pour le remettre.")

    async def cmd_on(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        module_id = await self._module_arg(update, context)
        if module_id:
            self._set_module(module_id, True)
            await update.message.reply_text(f"🟢 {module_id} réactivé.")

    async def cmd_skip(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        module_id = await self._module_arg(update, context)
        if module_id:
            count = self._close_module_today(module_id, "skipped")
            self.db.audit(self.now(), "user", "module_skip", module_id)
            await update.message.reply_text(f"⏭️ {count} rappel(s) de {module_id} sautés aujourd'hui.")

    async def cmd_tomorrow(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.send_tomorrow_card(self.now().date() + timedelta(days=1))

    async def cmd_pause(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        arg = (context.args or [""])[0].strip().lower()
        now = self.now()
        if arg == "off":
            self.db.set_state("paused_until", None)
            self.db.audit(now, "user", "pause_off")
            await update.message.reply_text("▶️ Pause terminée, les rappels reprennent.")
            return
        match = re.fullmatch(r"(\d+)([dh])", arg)
        if not match:
            await update.message.reply_text("Usage : /pause 3d, /pause 12h ou /pause off")
            return
        amount, unit = int(match.group(1)), match.group(2)
        until = now + (timedelta(days=amount) if unit == "d" else timedelta(hours=amount))
        self.db.set_state("paused_until", until.isoformat())
        self.db.audit(now, "user", "pause", until.isoformat())
        await update.message.reply_text(f"⏸️ Pause jusqu'au {until:%d/%m à %H:%M}. /pause off pour reprendre.")

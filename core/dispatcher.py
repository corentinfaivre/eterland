"""Send what is due, handle retries, quiet hours, pause and Pushover acknowledgements."""
from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Protocol, Sequence

from .config import Config
from .db import Database
from .planner import LATE_GRACE

log = logging.getLogger(__name__)
FINAL_WAIT = timedelta(minutes=30)  # after the last retry, wait this long before "missed"


class TelegramSender(Protocol):
    async def send_items(self, items: Sequence, retry: bool, silent: bool) -> int | None: ...
    async def clear_keyboard(self, message_id: int) -> None: ...


class CoachSender(Protocol):
    async def send_text(self, text: str) -> int | None: ...


class PushoverSender(Protocol):
    async def send(self, message: str, priority: int = 0, title: str = "Eterland",
                   retry: int = 120, expire: int = 900) -> str | None: ...
    async def acknowledged(self, receipt: str) -> tuple[bool, bool]: ...


class SendError(RuntimeError):
    """Some channel failed during a tick (the others were still sent)."""


def in_quiet_hours(moment: time, start: time, end: time) -> bool:
    if start <= end:
        return start <= moment < end
    return moment >= start or moment < end


class Dispatcher:
    def __init__(self, db: Database, config: Config, telegram: TelegramSender,
                 pushover: PushoverSender | None, coach: CoachSender | None = None):
        self.db = db
        self.config = config
        self.telegram = telegram
        self.pushover = pushover
        self.coach = coach

    def paused_until(self) -> datetime | None:
        raw = self.db.get_state("paused_until")
        return datetime.fromisoformat(raw) if raw else None

    def quiet_end(self, now: datetime) -> time:
        """Quiet hours end earlier on a day whose wake-up time was moved before the usual end."""
        end = self.config.settings.quiet_end
        wake = self.db.day_overrides(now.date()).get("wake")
        if wake:
            early = (datetime.combine(now.date(), time.fromisoformat(wake)) - timedelta(minutes=5)).time()
            end = min(end, early)
        return end

    async def tick(self, now: datetime) -> None:
        settings = self.config.settings
        quiet_end = self.quiet_end(now)
        paused = self.paused_until()
        if paused and paused <= now:
            self.db.set_state("paused_until", None)
            paused = None

        to_send, to_resend = [], []
        for item in self.db.open_items():
            next_at = datetime.fromisoformat(item["next_at"])
            if item["channel"] == "pushover_emergency" and item["status"] == "sent":
                await self._check_receipt(item, next_at, now)
                continue
            if next_at > now:
                continue
            if paused:
                self.db.resolve(item["id"], "paused", now)
            elif item["status"] == "pending" and now - next_at > LATE_GRACE:
                self.db.resolve(item["id"], "expired", now)
            elif item["status"] == "sent":
                policy = settings.retry_policies[item["retry"]]
                if item["sends"] > len(policy) or in_quiet_hours(now.time(), settings.quiet_start, quiet_end):
                    self.db.resolve(item["id"], "missed", now)
                else:
                    to_resend.append(item)
            elif in_quiet_hours(now.time(), settings.quiet_start, quiet_end):
                self.db.resolve(item["id"], "missed", now)
            else:
                to_send.append(item)

        # Each channel on its own: one failing channel must not hold back the others. A failed item stays
        # due and is tried again at the next tick (30 s), until it expires.
        failures = []
        for name, send in (
            ("coach", self._send_coach([i for i in to_send + to_resend if i["channel"] == "coach"], now)),
            ("telegram", self._send_telegram([i for i in to_send if i["channel"] != "coach"],
                                             [i for i in to_resend if i["channel"] != "coach"], now)),
            ("pushover", self._send_pushover([i for i in to_send if i["channel"].startswith("pushover")], now)),
        ):
            try:
                await send
            except Exception as exc:  # network, Telegram outage…
                log.exception("%s send failed", name)
                failures.append(f"{name}: {exc.__class__.__name__}")
        if failures:
            raise SendError(", ".join(failures))

    # ------------------------------------------------------------------ coach (Hermes bot, answered there)
    async def _send_coach(self, items: list, now: datetime) -> None:
        for item in items:
            retry = item["status"] == "sent"
            if self.coach is None:  # Coach not configured: fall back to the Rappels bot with buttons
                message_id = await self.telegram.send_items([item], retry=retry, silent=False)
            else:
                message_id = await self.coach.send_text(("🔁 Rappel\n" if retry else "") + item["text"])
            sends = item["sends"] if item["snoozed"] else item["sends"] + 1
            policy = self.config.settings.retry_policies[item["retry"]]
            delay = timedelta(minutes=policy[sends - 1]) if sends <= len(policy) else FINAL_WAIT
            self.db.update_item(item["id"], status="sent", sends=sends, snoozed=0, tg_message_id=message_id,
                                sent_at=item["sent_at"] or now.isoformat(), next_at=(now + delay).isoformat())

    # ------------------------------------------------------------------ telegram
    async def _send_telegram(self, to_send: list, to_resend: list, now: datetime) -> None:
        silent = [i for i in to_send if i["channel"] == "telegram_silent"]
        tracked = [i for i in to_send if i["channel"] == "telegram"] + to_resend
        if silent:
            cards = [i for i in silent if i["expects"] == "session"]
            notes = [i for i in silent if i["expects"] != "session"]
            for group in ([notes] if notes else []) + [[c] for c in cards]:
                await self.telegram.send_items(group, retry=False, silent=True)
            for item in silent:
                self.db.update_item(item["id"], status="info", sends=1, sent_at=now.isoformat(),
                                    resolved_at=now.isoformat())
        if not tracked:
            return
        for message_id in {i["tg_message_id"] for i in to_resend if i["tg_message_id"]}:
            try:
                await self.telegram.clear_keyboard(message_id)
            except Exception:  # old message deleted or too old: not important
                log.debug("could not clear keyboard of %s", message_id)
        regular = [i for i in tracked if i["expects"] != "tomorrow"]
        groups = ([regular] if regular else []) + [[i] for i in tracked if i["expects"] == "tomorrow"]
        for group in groups:
            message_id = await self.telegram.send_items(
                group, retry=any(i["status"] == "sent" for i in group), silent=False)
            for item in group:
                sends = item["sends"] if item["snoozed"] else item["sends"] + 1
                policy = self.config.settings.retry_policies[item["retry"]]
                delay = timedelta(minutes=policy[sends - 1]) if sends <= len(policy) else FINAL_WAIT
                self.db.update_item(
                    item["id"], status="sent", sends=sends, snoozed=0, tg_message_id=message_id,
                    sent_at=item["sent_at"] or now.isoformat(), next_at=(now + delay).isoformat(),
                )

    # ------------------------------------------------------------------ pushover
    async def _send_pushover(self, items: list, now: datetime) -> None:
        settings = self.config.settings
        for item in items:
            if self.pushover is None:
                self.db.resolve(item["id"], "failed", now)
                continue
            emergency = item["channel"] == "pushover_emergency"
            try:
                receipt = await self.pushover.send(
                    item["text"], priority=2 if emergency else 1,
                    retry=settings.emergency_retry, expire=settings.emergency_expire,
                )
            except Exception:
                log.exception("pushover send failed for %s", item["reminder_id"])
                self.db.resolve(item["id"], "failed", now)
                continue
            if emergency and receipt:
                deadline = now + timedelta(seconds=settings.emergency_expire + 60)
                self.db.update_item(item["id"], status="sent", sends=1, sent_at=now.isoformat(),
                                    pushover_receipt=receipt, next_at=deadline.isoformat())
            else:
                self.db.update_item(item["id"], status="info", sends=1, sent_at=now.isoformat(),
                                    resolved_at=now.isoformat())

    async def _check_receipt(self, item, deadline: datetime, now: datetime) -> None:
        if self.pushover is None or not item["pushover_receipt"]:
            return
        try:
            acknowledged, expired = await self.pushover.acknowledged(item["pushover_receipt"])
        except Exception:
            log.warning("pushover receipt check failed for %s", item["reminder_id"])
            return
        if acknowledged:
            self.db.resolve(item["id"], "done", now)
        elif expired or now >= deadline:
            self.db.resolve(item["id"], "missed", now)

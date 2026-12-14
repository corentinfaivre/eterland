"""Telegram rich messages (Bot API 10.1+) with an automatic plain-text fallback.

python-telegram-bot 22.8 speaks Bot API 10.0, so sendRichMessage / editMessageText(rich_message)
go through Bot.do_api_request. Every view is built twice: rich HTML and plain text. If Telegram
refuses the rich version (old client, unsupported tag, endpoint missing), the plain one is sent.
"""
from __future__ import annotations

import html
import logging
import re
import time
import warnings
from dataclasses import dataclass
from typing import Iterable, Sequence

from telegram import InlineKeyboardMarkup, Message
from telegram.error import BadRequest, EndPointNotFound, TimedOut

log = logging.getLogger(__name__)
PLAIN_LIMIT = 4096
# Telegram takes longer to answer for rich messages than PTB's 5 s default read timeout. On a timeout
# the message is usually delivered anyway: never resend it (that would duplicate it).
RICH_TIMEOUT = 30.0


@dataclass(frozen=True)
class View:
    html: str
    text: str


# ---------------------------------------------------------------------- HTML helpers
def esc(value: object) -> str:
    return html.escape(str(value), quote=False)  # text only: no attribute is built from data


def heading(text: str, level: int = 2) -> str:
    return f"<h{level}>{esc(text)}</h{level}>"


def para(inner_html: str) -> str:
    return f"<p>{inner_html}</p>"


def checklist(entries: Iterable[tuple[bool, str]]) -> str:
    """entries: (checked, inner html)."""
    rows = "".join(f"<li><input type=\"checkbox\"{' checked' if done else ''}>{inner}</li>"
                   for done, inner in entries)
    return f"<ul>{rows}</ul>" if rows else ""


def bullets(entries: Iterable[str]) -> str:
    rows = "".join(f"<li>{inner}</li>" for inner in entries)
    return f"<ul>{rows}</ul>" if rows else ""


def table(rows: Sequence[Sequence[str]], header: Sequence[str] | None = None,
          caption: str | None = None, compact: bool = True) -> str:
    """Cells are inline html (already escaped). Telegram allows inline formatting only in cells."""
    attrs = " bordered striped" + (" compact" if compact else "")
    out = [f"<table{attrs}>"]
    if caption:
        out.append(f"<caption>{esc(caption)}</caption>")
    if header:
        out.append("<tr>" + "".join(f"<th>{cell}</th>" for cell in header) + "</tr>")
    for row in rows:
        out.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
    out.append("</table>")
    return "".join(out)


def details(summary: str, inner_html: str, opened: bool = False) -> str:
    return f"<details{' open' if opened else ''}><summary>{esc(summary)}</summary>{inner_html}</details>"


def footer(text: str) -> str:
    return f"<footer>{esc(text)}</footer>"


def bar(ratio: float, width: int = 10) -> str:
    filled = max(0, min(width, round(ratio * width)))
    return "▓" * filled + "░" * (width - filled)


NUMBERED = re.compile(r"^\d+\.\s+")


def text_to_html(text: str) -> str:
    """Reminder text (config) -> rich html. First line in bold; '1. …' lines -> ordered list;
    '→ …' -> italic; 'Titre : a · b · c' on the first line -> checklist."""
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    if not lines:
        return ""
    out: list[str] = []
    head, sep, rest = lines[0].partition(" : ")
    parts = [p.strip() for p in rest.split(" · ") if p.strip()] if sep else []
    if len(parts) >= 2:
        out.append(para(f"<b>{esc(head)}</b>"))
        out.append(checklist((False, esc(p)) for p in parts))
    else:
        out.append(para(f"<b>{esc(lines[0])}</b>"))
    numbered: list[str] = []

    def flush() -> None:
        if numbered:
            out.append("<ol>" + "".join(f"<li>{esc(n)}</li>" for n in numbered) + "</ol>")
            numbered.clear()

    for line in lines[1:]:
        if NUMBERED.match(line):
            numbered.append(NUMBERED.sub("", line))
            continue
        flush()
        if line.startswith("→"):
            out.append(para(f"<i>{esc(line)}</i>"))
        else:
            out.append(para(esc(line)))
    flush()
    return "".join(out)


# ---------------------------------------------------------------------- sender
def _log_slow(what: str, started: float) -> None:
    elapsed = time.monotonic() - started
    if elapsed > 3:
        log.info("rich %s took %.1f s on Telegram's side", what, elapsed)


class RichSender:
    """Sends/edits a View with a given bot. Falls back to plain text on refusal."""

    def __init__(self, bot, enabled: bool = True):
        self.bot = bot
        self.enabled = enabled

    @staticmethod
    def _payload(view: View) -> dict:
        return {"html": view.html, "skip_entity_detection": True}

    def _refused(self, exc: Exception, what: str) -> None:
        if isinstance(exc, EndPointNotFound):
            self.enabled = False  # the API does not know rich messages: stop trying until restart
        log.warning("rich %s refused, plain text instead: %s", what, exc)

    async def send(self, chat_id: int, view: View, reply_markup: InlineKeyboardMarkup | None = None,
                   silent: bool = False) -> Message | None:
        """Returns None when the rich call timed out (the message id is then unknown)."""
        if self.enabled:
            kwargs = {"chat_id": chat_id, "rich_message": self._payload(view),
                      "disable_notification": silent}
            if reply_markup is not None:
                kwargs["reply_markup"] = reply_markup
            started = time.monotonic()
            try:
                message = await self.bot.do_api_request("sendRichMessage", api_kwargs=kwargs,
                                                        return_type=Message, read_timeout=RICH_TIMEOUT,
                                                        write_timeout=RICH_TIMEOUT)
                _log_slow("send", started)
                return message
            except TimedOut:
                log.warning("rich send timed out after %.0f s (probably delivered, not resent)", RICH_TIMEOUT)
                return None
            except (BadRequest, EndPointNotFound) as exc:
                self._refused(exc, "send")
        return await self.bot.send_message(chat_id=chat_id, text=view.text[:PLAIN_LIMIT],
                                           reply_markup=reply_markup, disable_notification=silent)

    async def edit(self, chat_id: int, message_id: int, view: View,
                   reply_markup: InlineKeyboardMarkup | None = None) -> None:
        try:
            if self.enabled:
                kwargs = {"chat_id": chat_id, "message_id": message_id, "rich_message": self._payload(view)}
                if reply_markup is not None:
                    kwargs["reply_markup"] = reply_markup
                started = time.monotonic()
                try:
                    with warnings.catch_warnings():  # PTB suggests its own editMessageText (no rich support)
                        warnings.simplefilter("ignore")
                        await self.bot.do_api_request("editMessageText", api_kwargs=kwargs,
                                                      read_timeout=RICH_TIMEOUT, write_timeout=RICH_TIMEOUT)
                    _log_slow("edit", started)
                    return
                except TimedOut:
                    log.warning("rich edit timed out after %.0f s (probably applied)", RICH_TIMEOUT)
                    return
                except (BadRequest, EndPointNotFound) as exc:
                    if "not modified" in str(exc).lower():
                        return
                    self._refused(exc, "edit")
            await self.bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                             text=view.text[:PLAIN_LIMIT], reply_markup=reply_markup)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise


def send_rich_sync(token: str, chat_id: int, view: View, transport=None) -> int | None:
    """Blocking send for the MCP server (Coach): rich first, plain text if refused. Errors never carry
    the bot token (it is part of Telegram URLs): only a generic message is raised."""
    import httpx

    base = f"https://api.telegram.org/bot{token}/"
    try:
        with httpx.Client(timeout=30, transport=transport) as client:
            data = client.post(base + "sendRichMessage", json={
                "chat_id": chat_id, "rich_message": {"html": view.html, "skip_entity_detection": True}}).json()
            if data.get("ok"):
                return data["result"]["message_id"]
            log.warning("rich card refused: %s", data.get("description"))
            data = client.post(base + "sendMessage", json={"chat_id": chat_id, "text": view.text[:PLAIN_LIMIT]}).json()
            if data.get("ok"):
                return data["result"]["message_id"]
            raise RuntimeError(f"Telegram a refusé le message : {data.get('description')}")
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Telegram injoignable ({exc.__class__.__name__})") from None

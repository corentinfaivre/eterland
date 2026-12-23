"""Mail adapters: Gmail (with the linked Google account) and any IMAP mailbox (iCloud Mail, Fastmail, OVH...).

What an adapter can do is the whole of what Eterland can do with a mailbox: list, read, fetch an attachment and
put a DRAFT in the drafts folder. There is no method to send, move or delete, on purpose: a mail leaves only when
the person sends it from their own mail app. Google has no "drafts only" permission (gmail.compose can also send),
so the absence of a send call here is what holds that promise; tests check it.
"""
from __future__ import annotations

import base64
import email
import email.policy
import imaplib
import re
import ssl
import time as time_module
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, getaddresses, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Protocol

import httpx

from .base import ProviderError
from .google import GoogleProvider

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_LIST = 60
MAX_ATTACHMENT = 25 * 1024 * 1024
BIG = 4 * 1024 * 1024                     # over that, an IMAP message is only read in part when sorting


@dataclass
class Mail:
    remote_id: str
    from_name: str
    from_addr: str
    subject: str
    at: datetime
    text: str = ""
    thread: str = ""
    message_id: str = ""
    references: str = ""
    reply_to: str = ""
    bulk: bool = False                    # a newsletter or an automatic list (List-Unsubscribe, Precedence)
    auth_failed: bool = False             # the receiving server says the sender is not who it claims to be
    attachments: list[dict] = field(default_factory=list)      # {"name", "mime", "size"}


class MailProvider(Protocol):
    kind: str
    name: str

    def recent(self, since: datetime, known: set[str]) -> tuple[list[Mail], int]: ...
    def get(self, remote_id: str) -> Mail: ...
    def attachment(self, remote_id: str, index: int) -> tuple[str, str, bytes]: ...
    def answered(self, mails: list[dict]) -> set[str]: ...
    def create_draft(self, to: tuple[str, str], subject: str, body: str, mail: Mail) -> dict: ...


# ---------------------------------------------------------------------- reading a message
class _Text(HTMLParser):
    """The text a person would see: scripts, styles and hidden blocks are left out (that is where instructions
    aimed at an AI are usually buried)."""
    SKIP = {"script", "style", "head", "title", "template", "noscript"}
    VOID = {"br", "img", "hr", "input", "meta", "link", "col", "area", "base", "source", "wbr", "embed", "track"}
    BLOCK = {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table", "section", "blockquote"}
    HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d]*[1-9])|"
                        r"opacity\s*:\s*0(?![.\d]*[1-9])|max-height\s*:\s*0(?![.\d]*[1-9])", re.I)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[tuple[str, bool]] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if tag in ("br", "hr"):
                self.out.append("\n")
            return
        a = dict(attrs)
        hidden = tag in self.SKIP or "hidden" in a or bool(self.HIDDEN.search(a.get("style") or ""))
        self.stack.append((tag, hidden or self._hidden()))
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in self.BLOCK:
            self.out.append("\n")

    def _hidden(self) -> bool:
        return bool(self.stack and self.stack[-1][1])

    def handle_data(self, data):
        if not self._hidden():
            self.out.append(data)


INVISIBLE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f"
                       "\ufe00-\ufe0f\ufeff\U000e0000-\U000e007f]")


def tidy(text: str) -> str:
    text = INVISIBLE.sub("", text).replace("\r", "").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n\s*", "\n\n", text).strip()


def html_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    parser.close()
    return tidy("".join(parser.out))


def one_line(value, limit: int = 200) -> str:
    return re.sub(r"\s+", " ", INVISIBLE.sub("", str(value or ""))).strip()[:limit]


def attachment_parts(msg) -> list:
    return [p for p in msg.walk() if not p.is_multipart() and p.get_filename()
            and p.get_content_disposition() != "inline"]


def safe_name(name: str) -> str:
    """A file name that cannot leave its folder nor hide its extension."""
    name = one_line(name, 400).replace("\\", "/").split("/")[-1]
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(". ")
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem[:110]}.{ext[:8]}" if dot else name[:120]
    return name or "piece-jointe"


def _part_text(part) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeError, KeyError, ValueError):
        return (part.get_payload(decode=True) or b"").decode("utf-8", "replace")


def parse_message(raw: bytes, remote_id: str, thread: str = "", at: datetime | None = None) -> Mail:
    msg = email.message_from_bytes(raw, policy=email.policy.default)

    def head(name: str) -> str:
        try:
            return str(msg.get(name) or "")
        except Exception:  # noqa: BLE001 - a header made to break parsers
            return ""

    sender = next(iter(getaddresses([head("From")])), ("", ""))
    reply = next(iter(getaddresses([head("Reply-To")])), ("", ""))
    if at is None:
        try:
            at = parsedate_to_datetime(head("Date"))
        except (ValueError, TypeError):
            at = datetime.now(timezone.utc)
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    plain, html = "", ""
    for part in msg.walk():
        if part.is_multipart() or part.get_filename():
            continue
        kind = part.get_content_type()
        if kind == "text/plain":
            plain += _part_text(part)
        elif kind == "text/html":
            html += _part_text(part)
    auth = " ".join(str(v) for v in msg.get_all("Authentication-Results", [])[:1])
    return Mail(
        remote_id=remote_id, from_name=one_line(sender[0], 80), from_addr=one_line(sender[1], 200).lower(),
        subject=one_line(head("Subject")), at=at, text=tidy(plain) if plain.strip() else html_text(html), thread=thread,
        message_id=one_line(head("Message-ID"), 400), references=one_line(head("References"), 2000),
        reply_to=one_line(reply[1], 200).lower(),
        bulk=bool(head("List-Unsubscribe") or head("List-Id") or head("Precedence").lower() in ("bulk", "list", "junk")),
        auth_failed=bool(re.search(r"\bdmarc=fail\b", auth, re.I)),
        attachments=[{"name": safe_name(p.get_filename()), "mime": p.get_content_type(),
                      "size": len(p.get_payload(decode=True) or b"")} for p in attachment_parts(msg)])


def pick_attachment(raw: bytes, index: int) -> tuple[str, str, bytes]:
    parts = attachment_parts(email.message_from_bytes(raw, policy=email.policy.default))
    if not 0 <= index < len(parts):
        raise ProviderError("pièce jointe introuvable")
    data = parts[index].get_payload(decode=True) or b""
    if len(data) > MAX_ATTACHMENT:
        raise ProviderError("pièce jointe trop lourde (25 Mo au plus)")
    return safe_name(parts[index].get_filename()), parts[index].get_content_type(), data


def reply_message(to: tuple[str, str], subject: str, body: str, mail: Mail) -> EmailMessage:
    msg = EmailMessage()
    msg["To"] = formataddr((one_line(to[0], 80), to[1]))
    msg["Subject"] = one_line(subject, 250)
    if mail.message_id:
        msg["In-Reply-To"] = mail.message_id
        msg["References"] = f"{mail.references} {mail.message_id}".strip()
    msg.set_content(body)
    return msg


# ---------------------------------------------------------------------- Gmail
class GmailProvider:
    kind, name = "gmail", "Gmail"

    def __init__(self, data: dict, save=None, transport=None):
        self.auth, self.transport = GoogleProvider(data, save=save, transport=transport), transport

    def _call(self, method: str, path: str, **kwargs) -> dict:
        with httpx.Client(timeout=40, transport=self.transport,
                          headers={"Authorization": f"Bearer {self.auth._token()}"}) as client:
            r = client.request(method, GMAIL + path, **kwargs)
        if r.status_code == 403:
            raise ProviderError("Gmail refuse l'accès : autorise Gmail dans Réglages, et active l'API Gmail dans Google Cloud")
        if r.status_code == 404:
            raise ProviderError("ce mail n'est plus dans Gmail")
        if r.status_code >= 400:
            raise ProviderError(f"Gmail a répondu {r.status_code}")
        return r.json()

    def _ids(self, query: str, limit: int) -> list[dict]:
        return self._call("GET", "/messages", params={"q": query, "maxResults": limit}).get("messages", [])

    def _raw(self, remote_id: str) -> tuple[bytes, dict]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", remote_id):
            raise ProviderError("mail inconnu")
        item = self._call("GET", f"/messages/{remote_id}", params={"format": "raw"})
        raw = item["raw"]
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)), item

    def recent(self, since: datetime, known: set[str]) -> tuple[list[Mail], int]:
        after = int(since.timestamp())
        tabs = "category:promotions OR category:social OR category:forums"
        # promotions and social mails are only counted: never read, never shown to a model
        noise = len(self._ids(f"in:inbox after:{after} ({tabs})", 100))
        ids = self._ids(f"in:inbox after:{after} -category:promotions -category:social -category:forums", MAX_LIST)
        return [self.get(i["id"]) for i in ids if i["id"] not in known], noise

    def get(self, remote_id: str) -> Mail:
        raw, item = self._raw(remote_id)
        stamp = item.get("internalDate")
        at = datetime.fromtimestamp(int(stamp) / 1000, timezone.utc) if stamp else None
        return parse_message(raw, remote_id, item.get("threadId", ""), at)

    def attachment(self, remote_id: str, index: int) -> tuple[str, str, bytes]:
        return pick_attachment(self._raw(remote_id)[0], index)

    def answered(self, mails: list[dict]) -> set[str]:
        if not mails:
            return set()
        first = min(datetime.fromisoformat(m["at"]) for m in mails)
        sent = {i.get("threadId") for i in self._ids(f"in:sent after:{int(first.timestamp())}", 100)}
        return {m["remote_id"] for m in mails if m["thread"] and m["thread"] in sent}

    def create_draft(self, to: tuple[str, str], subject: str, body: str, mail: Mail) -> dict:
        raw = base64.urlsafe_b64encode(reply_message(to, subject, body, mail).as_bytes()).decode()
        message = {"raw": raw, **({"threadId": mail.thread} if mail.thread else {})}
        made = self._call("POST", "/drafts", json={"message": message})
        return {"id": made.get("id", ""), "url": "https://mail.google.com/mail/#drafts"}


# ---------------------------------------------------------------------- IMAP
class ImapProvider:
    kind = "imap"

    def __init__(self, data: dict, name: str = "Boîte mail", connect=None):
        self.data, self.name = data, name
        self.connect = connect or self._connect

    def _connect(self):
        try:
            box = imaplib.IMAP4_SSL(self.data["host"], int(self.data.get("port") or 993),
                                    ssl_context=ssl.create_default_context(), timeout=30)
            box.login(self.data["username"], self.data["password"])
            return box
        except imaplib.IMAP4.error:
            raise ProviderError(f"{self.name} refuse l'identifiant ou le mot de passe pour app") from None
        except (OSError, KeyError, ValueError):
            raise ProviderError(f"{self.name} est injoignable") from None

    def _with(self, work):
        box = self.connect()
        try:
            return work(box)
        except (imaplib.IMAP4.error, OSError) as exc:
            raise ProviderError(f"{self.name} a coupé la connexion ({exc.__class__.__name__})") from None
        finally:
            try:
                box.logout()
            except (imaplib.IMAP4.error, OSError):
                pass

    @staticmethod
    def _open(box) -> str:
        ok, _ = box.select("INBOX", readonly=True)            # readonly: opening a mail never marks it as read
        if ok != "OK":
            raise ProviderError("boîte de réception introuvable")
        return ((box.response("UIDVALIDITY")[1] or [b"0"])[0] or b"0").decode()

    @staticmethod
    def _fetch(box, uid: str, what: str) -> bytes:
        ok, data = box.uid("FETCH", uid, f"({what})")
        found = next((d[1] for d in data or [] if isinstance(d, tuple)), None)
        if ok != "OK" or found is None:
            raise ProviderError("ce mail n'est plus dans la boîte")
        return found

    def _uid(self, remote_id: str, valid: str) -> str:
        box, _, uid = remote_id.partition(":")
        if box != valid or not uid.isdigit():
            raise ProviderError("ce mail n'est plus dans la boîte")
        return uid

    def check(self) -> None:
        self._with(self._open)

    def recent(self, since: datetime, known: set[str]) -> tuple[list[Mail], int]:
        def work(box):
            valid = self._open(box)
            months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
            day = since.astimezone(timezone.utc) - timedelta(days=1)       # SINCE only knows days, in the server's time
            _, data = box.uid("SEARCH", None, "SINCE", f"{day.day:02d}-{months[day.month - 1]}-{day.year}")
            out = []
            for uid in (data[0] or b"").decode().split()[-MAX_LIST:]:
                rid = f"{valid}:{uid}"
                if rid in known:
                    continue
                _, size = box.uid("FETCH", uid, "(RFC822.SIZE)")
                big = int((re.search(rb"RFC822\.SIZE (\d+)", size[0] or b"") or [0, 0])[1]) > BIG
                mail = parse_message(self._fetch(box, uid, "BODY.PEEK[]<0.400000>" if big else "BODY.PEEK[]"), rid)
                if mail.at >= since:
                    out.append(mail)
            return out, 0
        return self._with(work)

    def _whole(self, remote_id: str) -> bytes:
        return self._with(lambda box: self._fetch(box, self._uid(remote_id, self._open(box)), "BODY.PEEK[]"))

    def get(self, remote_id: str) -> Mail:
        return parse_message(self._whole(remote_id), remote_id)

    def attachment(self, remote_id: str, index: int) -> tuple[str, str, bytes]:
        return pick_attachment(self._whole(remote_id), index)

    def answered(self, mails: list[dict]) -> set[str]:
        if not mails:
            return set()

        def work(box):
            valid = self._open(box)
            _, data = box.uid("SEARCH", None, "ANSWERED")
            return {f"{valid}:{u}" for u in (data[0] or b"").decode().split()} & {m["remote_id"] for m in mails}
        return self._with(work)

    def create_draft(self, to: tuple[str, str], subject: str, body: str, mail: Mail) -> dict:
        msg = reply_message(to, subject, body, mail)
        msg["From"] = self.data["username"]

        def work(box):
            _, rows = box.list()
            lines = [r.decode("utf-8", "replace") for r in rows or [] if isinstance(r, bytes)]
            line = next((x for x in lines if r"\Drafts" in x), None) or \
                next((x for x in lines if re.search(r"(drafts|brouillons)\"?$", x, re.I)), "")
            folder = re.search(r'("(?:[^"\\]|\\.)*"|\S+)$', line)
            ok, _ = box.append(folder[1] if folder else "Drafts", r"(\Draft)",
                               imaplib.Time2Internaldate(time_module.time()), msg.as_bytes())
            if ok != "OK":
                raise ProviderError("impossible d'écrire dans les brouillons")
            return {"id": "", "url": ""}
        return self._with(work)


def domains(addresses: Iterable[str]) -> set[str]:
    return {a.rsplit("@", 1)[-1].lower() for a in addresses if "@" in a}

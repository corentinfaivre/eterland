"""Iris, the messenger: she sorts the mail every morning before the briefing, writes drafts, and uses the Drive.

She runs on `claude -p` (the person's own plan) and nothing else: mail is private, so without Claude Code the mails
wait, sorted only by their headers; no other model ever sees them.

Who can do what (a mail may be written to trick her, so reading and acting are kept apart):
  - the calls that read a mail or a file (sort, draft, read) have NO tool, no memory of the chat, and return text
    that this code checks. The worst a hostile mail can get is a wrong summary or a bad draft the person reads;
  - the chat sees only the sorted list. What she may ask for there is the short list in `MailService.do`;
  - nobody can send: a draft goes to the mailbox's drafts folder when the person clicks, and is sent from there.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
from collections.abc import AsyncIterator
from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import agenda, claude_runner, home, mail, settings
from core.providers import ProviderError
from core.providers.mail import ImapProvider

from .atelier import split_actions
from .coach import CoachError
from .life import LOCK, LifeService

log = logging.getLogger("eterland.iris")
MORNING, EVENING = time(6, 0), time(18, 0)
LATE = timedelta(hours=5)
BATCH = 20
TIMEOUT = 5 * 60
DENY = ("Bash", "Edit", "Write", "Read", "Glob", "Grep", "NotebookEdit", "Task", "WebFetch", "WebSearch")
MISSING = "Iris n'est pas joignable : Claude Code doit être installé et connecté sur le serveur."
OUR_LINKS = re.compile(r"https://(?:drive|docs|mail)\.google\.com/[^\s)]*$")


class IrisSessions:
    """Claude Code session of the day for the chat, in the database state table."""

    def __init__(self, db):
        self.db = db

    def get(self, day: str) -> str | None:
        with LOCK:
            return self.db.get_state(f"iris_session:{day}")

    def set(self, day: str, sid: str) -> None:
        with LOCK:
            self.db.set_state(f"iris_session:{day}", sid)


def plain_links(text: str) -> str:
    """A link written by the model could carry private words to a stranger's site in one tap: only the label stays."""
    return re.sub(r"\[([^\]]*)\]\(([^)]*)\)", lambda m: m[0] if OUR_LINKS.match(m[2]) else m[1], text)


class IrisClient:
    def __init__(self, binary: str | None = None, sessions=None):
        self.binary = binary if binary is not None else (os.environ.get("CLAUDE_BIN") or shutil.which("claude"))
        self.sessions = sessions

    @property
    def available(self) -> bool:
        return bool(self.binary)

    def command(self, model: str, resume: str = "") -> list[str]:
        guide = home.agents_dir() / "iris" / "INSTRUCTIONS.md"
        return claude_runner.command(self.binary, model=model, tools=(), deny=DENY, lean=True, resume=resume,
                                     system_file=str(guide) if guide.is_file() else "")

    async def ask(self, prompt: str, model: str, day: str = "") -> claude_runner.Run:
        """One answer, without any tool. `day`: goes on with that day's chat; without it the call knows nothing else."""
        if not self.binary:
            raise CoachError(MISSING)
        workdir = home.data_dir() / "iris"
        workdir.mkdir(parents=True, exist_ok=True)
        resume = (self.sessions.get(day) if day and self.sessions else None) or ""
        cmd = self.command(model, resume) + ([] if day else ["--no-session-persistence"])     # no copy of a mail on the disk
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=workdir, env=claude_runner.environment(), stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(prompt.encode()), TIMEOUT)
            run = claude_runner.parse(out, err, datetime.now())
        except asyncio.TimeoutError:
            raise CoachError("Iris ne répond plus, réessaie dans un moment.") from None
        except claude_runner.LimitReached:
            raise CoachError("La limite de ton abonnement Claude est atteinte : Iris reprendra après.") from None
        except claude_runner.ClaudeError as exc:
            log.warning("iris claude -p: %s", exc)
            raise CoachError("Iris n'a pas pu répondre (connexion Claude sur le serveur).") from None
        finally:
            if proc.returncode is None:
                proc.kill()
        if day and self.sessions and run.raw.get("session_id"):
            self.sessions.set(day, run.raw["session_id"])
        if not run.text.strip():
            raise CoachError("Iris n'a rien répondu, réessaie.")
        return run


def light() -> str:
    return os.environ.get("IRIS_SORT_MODEL", "haiku")


def writer() -> str:
    return os.environ.get("IRIS_MODEL", "sonnet")


class MailService:
    def __init__(self, life: LifeService, iris: IrisClient | None = None, mailbox=None, files=None):
        """mailbox / files: () -> adapter or None, replaced in tests and in the demo."""
        self.life = life
        self.iris = iris or IrisClient(sessions=IrisSessions(life.db))
        self.mailbox = mailbox or (lambda: mail.mailbox(life.db, LOCK))
        self.files = files or (lambda: mail.files(life.db, LOCK))
        self.push = self.journal = None
        self.refuse, self.paused = (lambda agent: None), (lambda agent: False)
        self.recall = lambda agent, text, session: text     # the shared memory (core/qg.py), for the chat only
        self.running = False
        with LOCK:
            mail.ensure(life.db)

    @property
    def db(self):
        return self.life.db

    def line(self) -> str:
        with LOCK:
            return mail.line(self.db, self.life.now()) if settings.get(self.db, "mail.provider") != "none" else ""

    async def _logged(self, kind: str, label: str, work):
        """Runs `work()` -> (result, cost) and writes it in the journal of the agents. The label never names a sender."""
        refused = self.refuse("iris")
        if refused:
            raise CoachError(refused)
        run_id = self.journal.start("iris", kind, label, "") if self.journal else None
        ok, error, cost = False, "", None
        try:
            result, cost = await work()
            ok = True
            return result
        except Exception as exc:
            error = str(exc)[:300] if isinstance(exc, (CoachError, ProviderError, mail.MailError)) else exc.__class__.__name__
            raise
        finally:
            if self.journal:
                self.journal.end(run_id, ok, error, 0, cost)

    # ------------------------------------------------------------------ sorting
    async def sort(self, kind: str = "planifié") -> dict:
        """One round: read what is new, sort it, note what was answered since."""
        if self.running:
            raise CoachError("Iris trie déjà tes mails.")
        self.running = True
        result = {"at": self.life.now().isoformat(timespec="minutes"), "ok": False, "new": 0, "noise": 0, "urgent": 0, "error": ""}
        try:
            result.update(await self._logged(kind, "Tri du courrier", self._round))
            result["ok"] = True
        except (CoachError, ProviderError, mail.MailError) as exc:
            result["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - never a detail of a mail in the page's error
            log.exception("mail round failed")
            result["error"] = f"erreur interne ({exc.__class__.__name__})"
        finally:
            self.running = False
        with LOCK:
            self.db.set_state(mail.LAST_KEY, json.dumps(result))
        return result

    async def _round(self):
        box = await asyncio.to_thread(self.mailbox)
        if box is None:
            raise mail.MailError("aucune boîte mail choisie")
        now = self.life.now()
        with LOCK:
            mail.purge(self.db, now)
            last = self.db.get_state("mail_since:" + box.kind)
            seen = mail.known(self.db, box.kind)
            waiting = mail.open_replies(self.db, box.kind)
        # two hours of overlap: a mail that arrived while the last round ran is not lost
        since = datetime.fromisoformat(last) - timedelta(hours=2) if last else now - timedelta(days=mail.FIRST_DAYS)
        new, noise = await asyncio.to_thread(box.recent, since, seen)
        done = await asyncio.to_thread(box.answered, waiting)
        with LOCK:
            mail.close_answered(self.db, box.kind, done)
        cost, trouble, made = 0.0, "", []
        for i in range(0, len(new), BATCH):
            batch, sorting = new[i:i + BATCH], None
            if not trouble:
                try:
                    run = await self.iris.ask(mail.sort_prompt(batch, now.date()), light())
                    cost += run.cost_usd or 0
                    sorting = mail.read_sorting(run.text, batch)
                except (CoachError, mail.MailError) as exc:
                    trouble = str(exc)
            with LOCK:
                made += mail.save_sorted(self.db, box.kind, batch, sorting, now)
        with LOCK:
            # what could not be sorted stays in the window, so the next round takes it again
            left = self.db.conn.execute("SELECT MIN(at) AS at FROM mails WHERE provider = ? AND category = ?",
                                        (box.kind, mail.WAITING)).fetchone()["at"]
            self.db.set_state("mail_since:" + box.kind, min(left, now.isoformat()) if left else now.isoformat())
        if trouble:
            raise CoachError(trouble)
        return {"new": len(new), "noise": noise, "urgent": sum(m["urgent"] and m["category"] == "repondre" for m in made)}, cost

    async def tick(self) -> None:
        now = self.life.now()
        with LOCK:
            if settings.get(self.db, "mail.provider") == "none" or self.paused("iris"):
                return
            rounds = [MORNING] + ([EVENING] if settings.get(self.db, "mail.rounds") == "matin_soir" else [])
        for at in rounds:
            start = datetime.combine(now.date(), at, tzinfo=now.tzinfo)
            key = f"iris_tried:{now.date()}:{at:%H}"
            with LOCK:
                due = start <= now <= start + LATE and self.db.get_state(key) is None
                if due:
                    self.db.set_state(key, now.isoformat(timespec="minutes"))
            if not due:
                continue
            result = await self.sort()
            with LOCK:
                tell = at == EVENING and result["urgent"] and settings.get(self.db, "notify.mail")
            if tell and self.push is not None:         # in the morning the briefing's notification says it
                n = result["urgent"]
                await asyncio.to_thread(self.push.notify, "✉️ Iris", f"{n} mail{'s' * (n > 1)} à traiter vite.", "/#home?mail=1", f"mail-{now.date()}")

    async def loop(self, every: float = 60.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - never stop the loop
                log.exception("mail tick failed")
            await asyncio.sleep(every)

    # ------------------------------------------------------------------ drafts and files
    async def write_draft(self, mail_id: int, how: str) -> dict:
        with LOCK:
            row = mail.get(self.db, mail_id)
        if row["category"] == "suspect":
            raise mail.MailError("ce mail est suspect : Iris n'y répond pas")

        async def work():
            box = await self._box(row)
            source = await asyncio.to_thread(box.get, row["remote_id"])
            run = await self.iris.ask(mail.draft_prompt(source, how, self.life.now().date()), writer())
            with LOCK:
                return mail.add_draft(self.db, mail_id, run.text, self.life.now()), run.cost_usd
        return await self._logged("brouillon", "Brouillon de réponse", work)

    async def _box(self, row: dict):
        box = await asyncio.to_thread(self.mailbox)
        if box is None or box.kind != row["provider"]:
            raise ProviderError("ce mail vient d'une autre boîte que celle choisie dans Réglages")
        return box

    async def keep_draft(self, draft_id: int, body: str) -> dict:
        """The person's click: the text goes to the drafts folder of the mailbox. It is not sent."""
        with LOCK:
            d = mail.set_draft(self.db, draft_id, body=body)
            row = mail.get(self.db, d["mail_id"])
        box = await self._box(row)
        source = await asyncio.to_thread(box.get, row["remote_id"])
        made = await asyncio.to_thread(box.create_draft, (d["to_name"], d["to_addr"]), d["subject"], body, source)
        with LOCK:
            return mail.set_draft(self.db, draft_id, state="kept", url=made["url"])

    async def file(self, mail_id: int, index: int, folder: str) -> dict:
        with LOCK:
            row = mail.get(self.db, mail_id)
            if row["category"] == "suspect":
                raise mail.MailError("ce mail est suspect : sa pièce jointe n'est pas rangée")
        drive = await asyncio.to_thread(self.files)
        if drive is None:
            raise ProviderError("choisis où ranger tes fichiers dans Réglages")
        box = await self._box(row)
        name, mime, data = await asyncio.to_thread(box.attachment, row["remote_id"], index)
        saved = await asyncio.to_thread(drive.save, folder or f"Mails/{self.life.now():%Y}", name, mime, data)
        with LOCK:
            rows = json.loads(mail.get(self.db, mail_id)["attachments"])
            if index < len(rows):
                rows[index] |= {"path": saved["path"], "url": saved["url"]}
                self.db.conn.execute("UPDATE mails SET attachments = ? WHERE id = ?", (json.dumps(rows, ensure_ascii=False), mail_id))
        return saved

    # ------------------------------------------------------------------ the page
    def page(self) -> dict:
        def ready(make) -> tuple[bool, str]:
            try:
                return make() is not None, ""
            except ProviderError as exc:
                return False, str(exc)
        ok, why = ready(self.mailbox)
        drive_ok, drive_why = ready(self.files)
        with LOCK:
            return {**mail.digest(self.db, self.life.now()), "running": self.running, "engine": self.iris.available,
                    "provider": settings.get(self.db, "mail.provider"), "ready": ok, "why": why,
                    "drive": {"provider": settings.get(self.db, "drive.provider"), "ready": drive_ok, "why": drive_why},
                    "today": self.life.now().date().isoformat(),
                    "imap": {k: v for k, v in json.loads(self.db.get_state(mail.IMAP_KEY) or "{}").items() if k != "password"},
                    "rclone": self.db.get_state(mail.RCLONE_KEY) or ""}

    # ------------------------------------------------------------------ the chat
    def _brief(self) -> dict:
        page = self.page()
        rows = [{"id": m["id"], "etat": k, "de": m["from"], "objet": m["subject"], "resume": m["summary"], "echeance": m["due"],
                 "recu": m["at"], "fait": m["done"], "brouillon": bool(m["draft"]), "pieces": [a["name"] for a in m["attachments"]]}
                for k, v in page["groups"].items() for m in v][:60]
        return {"mails": rows, "boite": page["why"] or ("prête" if page["ready"] else "aucune boîte choisie"),
                "drive": page["drive"]["why"] or ("prêt" if page["drive"]["ready"] else "aucun dossier choisi")}

    async def chat(self, text: str) -> AsyncIterator[dict]:
        day = self.life.now().date().isoformat()
        run = await self.iris.ask(f"Date : {day}. Le courrier trié :\n{mail.fence(self._brief())}\n\nMessage de la personne :\n{self.recall('iris', text, day)}",
                                  writer(), day)
        said, actions = split_actions(run.text)
        cost = run.cost_usd or 0
        if said.strip():
            yield {"type": "delta", "text": plain_links(said.strip())}
        for action in actions[:3]:
            yield {"type": "tool", "name": str(action.get("do", ""))}
            try:
                answer, spent = await self.do(action, text)
                cost += spent or 0
            except (ProviderError, CoachError, mail.MailError, agenda.AgendaError) as exc:
                answer = f"⚠️ {exc}"
            except (KeyError, TypeError, ValueError):
                answer = "⚠️ Je n'ai pas réussi : redis-le-moi autrement."
            yield {"type": "delta", "text": f"\n\n{answer}"}
        yield {"type": "usage", "cost_usd": cost}

    async def do(self, action: dict, question: str) -> tuple[str, float | None]:
        """Everything Iris may ask for from the chat. None of it sends, deletes or shares."""
        kind = action.get("do")
        if kind == "draft":
            made = await self.write_draft(int(action["id"]), str(action.get("how") or "")[:1000])
            return f"✍️ Brouillon prêt pour **{_flat(made['to_name'] or made['to_addr'])}**. Relis-le dans Courrier : rien ne part sans toi.", None
        if kind == "done":
            with LOCK:
                mail.set_state(self.db, int(action["id"]), "done")
            return "✅ Marqué comme fait.", None
        if kind == "todo":
            with LOCK:
                agenda.add_task(self.db, self.life.now(), title=str(action["title"])[:200], due_date=action.get("due") or None, actor="iris")
            return f"✅ To-do ajoutée : **{_flat(action['title'])}**", None
        if kind == "file":
            saved = await self.file(int(action["id"]), int(action.get("index") or 0), str(action.get("folder") or ""))
            return f"📁 Rangé dans **{_flat(saved['path'])}**", None
        if kind == "read":
            with LOCK:
                row = mail.get(self.db, int(action["id"]))
            source = await asyncio.to_thread((await self._box(row)).get, row["remote_id"])
            return await self._read(f"mail de {_flat(row['from_name'] or row['from_addr'])}", mail.for_model(source.text, 40_000, source.subject), question)
        if kind in ("search_drive", "read_drive"):
            drive = await asyncio.to_thread(self.files)
            if drive is None:
                raise ProviderError("choisis où sont tes fichiers dans Réglages")
            found = await asyncio.to_thread(drive.search, str(action["q"])[:100], 8)
            if not found:
                return f"Rien trouvé dans {drive.name} pour « {_flat(action['q'])} ».", None
            if kind == "read_drive":
                name, text = await asyncio.to_thread(drive.read, found[0]["id"])
                return await self._read(f"fichier « {_flat(name)} »", text, question)
            return f"Dans {drive.name} :\n" + "\n".join(
                f"- {f'[{_flat(f['name'])}]({f['url']})' if OUR_LINKS.match(f['url']) else _flat(f['name'])} · {f['modified']}" for f in found), None
        raise mail.MailError("je ne sais pas faire ça")

    async def _read(self, title: str, text: str, question: str) -> tuple[str, float | None]:
        run = await self.iris.ask(mail.read_prompt(title, text, question), light())
        return plain_links(split_actions(run.text)[0].strip()), run.cost_usd      # what she read can ask for nothing


def _flat(value) -> str:
    """A name written by a stranger, inside our own Markdown."""
    return re.sub(r"[\[\]()*_`#|<>\n]", " ", str(value))[:120].strip()


# ---------------------------------------------------------------------- API
class HowBody(BaseModel):
    how: str = Field(default="", max_length=1000)


class DraftBody(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class StateBody(BaseModel):
    done: bool


class FileBody(BaseModel):
    index: int = Field(ge=0, le=50)
    folder: str = Field(default="", max_length=120)


class ImapBody(BaseModel):
    host: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9.-]+$")
    port: int = Field(default=993, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class RemoteBody(BaseModel):
    remote: str = Field(min_length=1, max_length=60)


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def mail_router(service: MailService, user, stream_agent) -> APIRouter:
    r = APIRouter(prefix="/api/mail", dependencies=[Depends(user)])

    async def attempt(work):
        try:
            return await work
        except (ProviderError, CoachError, mail.MailError) as exc:
            raise HTTPException(422, str(exc)) from None

    @r.get("")
    def page():
        return service.page()

    @r.post("/sort")
    async def sort():
        result = await service.sort("à la demande") if not service.running else {}
        return {**await asyncio.to_thread(service.page), "result": result}

    @r.post("/{mail_id}/state")
    async def state(mail_id: int, body: StateBody):
        async def work():
            with LOCK:
                mail.set_state(service.db, mail_id, "done" if body.done else "open")
        await attempt(work())
        return service.page()

    @r.post("/{mail_id}/draft")
    async def write(mail_id: int, body: HowBody):
        return {"draft": await attempt(service.write_draft(mail_id, body.how.strip())), "page": service.page()}

    @r.post("/{mail_id}/file")
    async def file(mail_id: int, body: FileBody):
        return {"saved": await attempt(service.file(mail_id, body.index, body.folder)), "page": service.page()}

    @r.post("/drafts/{draft_id}/keep")
    async def keep(draft_id: int, body: DraftBody):
        return {"draft": await attempt(service.keep_draft(draft_id, body.body)), "page": service.page()}

    @r.post("/drafts/{draft_id}/drop")
    async def drop(draft_id: int):
        async def work():
            with LOCK:
                mail.set_draft(service.db, draft_id, state="dropped")
        await attempt(work())
        return service.page()

    @r.put("/imap")
    async def imap(body: ImapBody):
        data = body.model_dump()
        await attempt(asyncio.to_thread(ImapProvider(data, "Ta boîte mail").check))      # proves the login before saving it
        with LOCK:
            service.db.set_state(mail.IMAP_KEY, json.dumps(data))
        return service.page()

    @r.put("/rclone")
    async def rclone(body: RemoteBody):
        from core.providers.files import Rclone

        def check():
            Rclone(body.remote.strip().rstrip(":")).check()
        await attempt(asyncio.to_thread(check))
        with LOCK:
            service.db.set_state(mail.RCLONE_KEY, body.remote.strip().rstrip(":"))
        return service.page()

    @r.post("/chat")
    async def chat(body: AskBody):
        return await stream_agent("iris", lambda: service.chat(body.text), body.text, f"iris-{service.life.now().date()}")

    return r

"""Studio page API: /api/atelier/... for the person, /api/atelier/worker/... for the workshop's worker (its own
token, only what a worker needs). A video leaves for TikTok only from AtelierService.publish, when the person has
turned automatic publishing on: no agent and no worker route can do it.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import time as clock
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core import agents as agents_mod
from core import atelier, pauses, publisher
from core.atelier import AtelierError, AtelierStore

from .coach import CoachError

log = logging.getLogger("eterland.atelier")
PARIS = ZoneInfo("Europe/Paris")
KINDS = {".mp4": "video/mp4", ".mov": "video/quicktime", ".mp3": "audio/mpeg", ".jpg": "image/jpeg", ".png": "image/png",
         ".md": "text/plain; charset=utf-8"}
PICTURES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}
SONG_KINDS = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac"}
PIECE_MAX = 16_000_000
PICKED_UP, SILENCE = 45, 900        # seconds: for the worker to take a message, then between two news of it
DOCS = {"script": "script.md", "factcheck": "factcheck.md", "wording": "wording-review.md", "quality": "quality.md",
        "quality_draft": "quality-draft.md"}


def workshop() -> Path:
    return Path(os.environ.get("ATELIER_HOME", "/srv/atelier"))


OUTSIDE = ("Les vidéos sont faites par Dédale dans un autre projet Claude, « Eterland Social », deux par jour, dans l'ordre de sa file. "
           "Phémé les récupère toutes les 20 minutes et les publie. Toi, tu ne peux ni lancer ni refaire une vidéo, ni changer la "
           "file : dis à la personne de l'écrire dans le chat d'Eterland Social, et propose-lui le message à copier. Un sujet ajouté "
           "ici réserve seulement sa place dans le calendrier. Les réglages de fabrication d'atelier-settings.yaml ne servent plus.")


def block(markdown: str, heading: str) -> str:
    """The copy-ready text under '## Légende…': the first ``` block after that heading."""
    for part in re.split(r"^## ", markdown, flags=re.M)[1:]:
        if part.lower().startswith(heading.lower()):
            m = re.search(r"^```[^\n]*\n(.*?)\n```", part, re.M | re.S)
            return m.group(1).strip() if m else ""
    return ""


class TopicBody(BaseModel):
    title: str = Field(min_length=2, max_length=140)
    angle: str = Field(default="", max_length=2000)
    day: date | None = None
    slot: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    asap: bool = False
    again: bool = False


REVIEW = """BILAN DE LA SEMAINE {week}, sans personne pour répondre. Chiffres relevés par le code, à prendre tels quels
(null = pas encore connu, full = part des spectateurs qui vont au bout, avg_s = secondes regardées) :
{figures}
Compte : {audience}

1. Compare les vidéos entre elles : sujet, série, accroche, longueur, heure. Relis les scripts des deux meilleures et des
   deux moins bonnes. Avec moins de 5 vidéos, dis que c'est une piste, pas une preuve.
2. Écris les chiffres et tes conclusions dans videos/_stats/weekly-{week}.md.
3. Pour chaque conclusion solide (3 au plus), une action feedback sur la vidéo concernée : une consigne précise pour la suite.
4. Si une série a moins de 7 histoires d'avance, ajoute la suite par des actions story (jamais une histoire du répertoire).
Réponds en 120 mots au plus : ce qui a marché, ce qui n'a pas marché, ce que tu changes. Ne pose pas de question."""


class StoryBody(BaseModel):
    title: str = Field(min_length=2, max_length=140)
    series: str = Field(default="", max_length=60)
    angle: str = Field(default="", max_length=2000)
    made: bool = False              # already told elsewhere: only kept in the register
    again: bool = False


class SeriesBody(BaseModel):
    name: str = Field(default="", max_length=60)
    start: str = Field(default="", max_length=5)
    end: str = Field(default="", max_length=5)
    numbered: bool | None = None


class SwitchBody(BaseModel):
    on: bool


class SlugsBody(BaseModel):
    slugs: list[str] = Field(max_length=200)


class PreviewBody(BaseModel):
    ok: bool
    text: str = Field(default="", max_length=2000)


class FeedbackBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    redo: bool = False


class MoveBody(BaseModel):
    day: date | None = None
    slot: str = Field(default="", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")


class PublishedBody(BaseModel):
    url: str = Field(default="", max_length=300)


class PauseBody(BaseModel):
    scope: str = Field(pattern="^(pole|agent|step)$")
    target: str = Field(min_length=1, max_length=60)
    hours: int | None = Field(default=None, ge=1, le=24 * 366)      # None = until resumed
    reason: str = Field(default="", max_length=200)


class BeatBody(BaseModel):
    health: dict = {}
    settings: dict | None = None
    library: list[dict] | None = None
    usage: dict | None = None


class TextsBody(BaseModel):
    caption: str = Field(default="", max_length=4000)
    comment: str = Field(default="", max_length=1000)


class OwnBody(TextsBody):
    upload: str = Field(max_length=40)
    name: str = Field(max_length=300)
    title: str = Field(min_length=2, max_length=140)
    day: date | None = None
    slot: str = Field(default="", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")


class StartBody(BaseModel):
    day: date | None = None         # None = no waiting


class ChatEvent(BaseModel):
    type: str = Field(pattern="^(session|delta|tool|usage|error|end)$")
    text: str = Field(default="", max_length=60000)
    cost_usd: float | None = None


class SongBody(BaseModel):
    id: int
    usable: bool
    text: str = Field(default="", max_length=600)


class IdsBody(BaseModel):
    ids: list[int] = Field(max_length=200)


class NoteBody(BaseModel):
    agent: str = Field(max_length=40)
    level: str = Field(pattern="^(info|important|urgent)$")
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=400)


class CallBody(BaseModel):
    job: int
    agent: str = Field(max_length=40)
    task: str = Field(max_length=40)
    ok: bool
    text: str = Field(default="", max_length=400)
    duration_s: int = Field(default=0, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    model: str = Field(default="", max_length=60)


class ResultBody(BaseModel):
    job: int
    step: str = Field(max_length=40)
    result: str = Field(pattern="^(ok|fix|hold|fail|block|limit|wait)$")
    text: str = Field(default="", max_length=20000)
    score: int | None = None
    retry_at: datetime | None = None
    usage_before: dict | None = None
    usage_after: dict | None = None


def split_actions(text: str) -> tuple[str, list[dict]]:
    """The answer without its ```actions block, and what the block asks for."""
    found: list[dict] = []

    def take(m: re.Match) -> str:
        try:
            data = json.loads(m.group(1))
        except ValueError:
            return ""
        found.extend(a for a in (data if isinstance(data, list) else [data]) if isinstance(a, dict))
        return ""
    return re.sub(r"\n*```actions\s*\n(.*?)\n?```", take, text, flags=re.S), found[:10]


class AtelierService:
    def __init__(self, store: AtelierStore, push=None, runs=None, registry=agents_mod.registry, now=None,
                 outlet=publisher.from_env):
        self.store, self.push, self.runs, self.registry = store, push, runs, registry   # runs: core.system.SystemStore
        self.now = now or (lambda: datetime.now(PARIS))
        self.outlet = outlet                            # the publishing service, None while it has no key
        self.asks: asyncio.Queue = asyncio.Queue()      # messages for Calliope, waiting for the worker
        self.talks: dict[str, asyncio.Queue] = {}       # message id -> what the worker says about it

    def did(self, agent: str, label: str, error: str = "") -> None:
        """One line in the journal of the agents (Système, Monde) for a work done without `claude -p` here."""
        if self.runs is not None and self.store.outside():
            at = int(self.now().timestamp())
            engine = next((a.moteur for a in self.registry() if a.id == agent), "code")
            self.runs.end_run(self.runs.start_run(agent, engine, "atelier", label, "", at), not error, at, error)

    def runs_today(self, agent: str) -> int:
        if self.runs is None:
            return 0
        midnight = self.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return self.runs.run_stats(int(midnight.timestamp())).get(agent, {}).get("n", 0)

    def _agent(self, chat: str):
        return agents_mod.by_chat(self.registry(), chat)

    def paused(self, chat: str) -> bool:
        a = self._agent(chat)
        with self.store.lock:
            # the whole workshop can be paused, Calliope still answers: she is the one who can start it again
            pole = a.pole if a and a.id != atelier.CHIEF else ""
            return pauses.find(self.store.conn, self.now(), pole=pole, agent=a.id if a else chat) is not None

    def refuse(self, chat: str) -> str | None:
        """Why this agent must not answer now: paused, or its max_par_jour is reached. Valid for every agent."""
        a = self._agent(chat)
        name = a.nom if a else chat
        if self.paused(chat):
            return f"{name} est en pause. Tu peux le reprendre dans Système."
        if a and a.max_par_jour and self.runs_today(a.id) >= a.max_par_jour:
            return f"{name} a atteint sa limite de {a.max_par_jour} réponses aujourd'hui."
        return None

    async def tick(self) -> None:
        now = self.now()
        self.store.tick(now)
        notes = self.store.to_send(now)
        if self.push is not None:
            for n in notes:
                await asyncio.to_thread(self.push.notify, n["title"], n["body"], n["url"] or "/#studio", n["key"])

    async def loop(self, every: float = 30.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 - never stop the loop
                log.exception("atelier tick failed")
            await asyncio.sleep(every)

    # ------------------------------------------------------------------ publishing, figures, weekly review
    def publish(self) -> None:
        """One round for the videos that are leaving: send the file, or ask what became of it."""
        out = self.outlet()
        for job in self.store.publishing(self.now()):
            now, video = self.now(), self.folder(job) / f"{job['slug']}{job['ext']}"
            try:
                if out is None:
                    raise publisher.PublishError("la clé du service de publication manque sur le serveur", False)
                if job["remote_id"]:
                    found = out.look(job["remote_id"])
                    if found["state"] == "published":
                        self.store.published(job["id"], now, found["url"] if "tiktok.com/" in found["url"] else "",
                                             "pheme" if self.store.outside() else "code")
                        self.did("pheme", f"Publiée : {job['title']}")
                    elif found["state"] == "failed":
                        self.store.publish_failed(job["id"], now, found["text"], found["again"], refused=True)
                    elif now - datetime.fromisoformat(job["updated_at"]) > timedelta(hours=3):
                        self.store.once(f"slow:{job['id']}:{job['remote_id']}", "important", f"TikTok n'a pas répondu : {job['title']}",
                                        "La vidéo est envoyée mais pas confirmée. Regarde sur ton compte.", now, f"/#studio?v={job['id']}")
                    continue
                text = self.caption(job)
                if not text or len(text) > publisher.CAPTION_MAX:
                    raise publisher.PublishError("légende vide" if not text else "légende de plus de 2 200 caractères", False)
                if not self._readable(video):
                    raise publisher.PublishError("le fichier de la vidéo est introuvable", False)
                key = uuid.uuid5(uuid.NAMESPACE_URL, f"eterland:{job['slug']}:{job['created_at']}:{job['pub_round']}")
                sent = out.publish(video, text, str(key))
                if sent == job["gone_id"]:          # refused as a copy: nothing new went online
                    self.store.publish_failed(job["id"], now, "le service la prend pour la vidéo que tu as supprimée. Change un mot "
                                              "de la légende, puis redonne-lui une heure", False, refused=True)
                    continue
                self.store.sent(job["id"], now, sent)
            except publisher.PublishError as exc:
                self.store.publish_failed(job["id"], self.now(), str(exc), exc.again)
                self.did("pheme", f"Envoi : {job['title']}", str(exc))

    def caption(self, job: dict) -> str:
        d = self.texts(job)
        return publisher.caption_of(d["caption"], d["comment"])

    def read_stats(self) -> None:
        """The figures of every recent video, once every six hours."""
        out, now = self.outlet(), self.now()
        last = self.store.get("stats_read")
        if out is None or last and now - datetime.fromisoformat(last) < timedelta(hours=6):
            return
        self.store.put("stats_read", now.isoformat(timespec="seconds"))
        for job in self.store.measured(now):
            post = job["remote_id"] or (re.search(r"/video/(\d+)", job["url"]) or [""])[-1]
            if not post:
                continue
            try:
                self.store.save_stats(job["id"], now, out.stats(post))
                if not job["url"] and job["remote_id"]:     # TikTok gives the link some time after the publication
                    self.store.keep_url(job["id"], now, out.look(job["remote_id"]).get("url", ""))
            except publisher.PublishError as exc:
                log.warning("stats de %s : %s", job["slug"], exc)
        account = out.account()
        if account:
            self.store.put("audience", {"name": account["name"], "followers": account["followers"], "day": now.date().isoformat()})

    def results(self, days: int = 14) -> list[dict]:
        return [{k: j[k] for k in ("id", "title", "series", "episode", "published_at", "views", "likes", "comments", "shares",
                                   "saves", "follows", "avg_s", "full", "score")} | {"scores": json.loads(j["scores"] or "{}")} for j in self.store.stats(self.now() - timedelta(days=days))]

    async def review(self) -> None:
        """Sunday: Calliope reads the figures, says what to change, and the person is asked what to keep."""
        now, week = self.now(), self.store.get("review_due")
        if not week or now < datetime.fromisoformat(self.store.get("review_after") or "2000-01-01T00:00+01:00"):
            return
        said = []
        try:
            async for event in self.chat(REVIEW.format(week=week, figures=json.dumps(self.results(), ensure_ascii=False),
                                                       audience=json.dumps(self.store.get("audience")))):
                if event["type"] == "delta":
                    said.append(event["text"])
        except CoachError as exc:
            self.store.put("review_after", (now + timedelta(hours=1)).isoformat(timespec="seconds"))
            self.store.once(f"review-late:{week}", "info", "Bilan de la semaine en retard", f"{exc} Je réessaie chaque heure.",
                            now)
            return
        self.store.put("review_due", None)
        self.store.put("review", {"week": week, "at": now.isoformat(timespec="seconds"), "text": "".join(said).strip()})
        n = len(self.store.removable())
        self.store.once(f"review:{week}", "info", "Le bilan de la semaine est prêt",
                        f"{n} vidéo{'s' if n > 1 else ''} publiée{'s' if n > 1 else ''} à garder ou à retirer du serveur." if n
                        else "Ce qui a marché, et ce qui change.", now, "/#studio?review=1")

    async def outside(self, every: float = 60.0) -> None:
        """Everything that waits for another service, away from the clock of the workshop."""
        while True:
            for job in (lambda: asyncio.to_thread(self.publish), lambda: asyncio.to_thread(self.read_stats), self.review):
                try:
                    await job()
                except Exception:  # noqa: BLE001 - never stop the loop
                    log.exception("atelier: outside service failed")
            await asyncio.sleep(every)

    # ------------------------------------------------------------------ the chat with Calliope
    async def chat(self, text: str, images: list[str] | None = None, week: str = ""):
        """Hands the message to the worker (Calliope runs under the workshop's user) and yields what comes back."""
        ask, news, day = secrets.token_hex(8), asyncio.Queue(), self.now().date().isoformat()
        known = self.store.get("chat_session", {}) or {}
        self.talks[ask] = news
        await self.asks.put({"id": ask, "text": text, "images": images or [], "week": week, "state": self.brief(),
                             "session": known.get("id", "") if known.get("day") == day else ""})
        said, wait = False, PICKED_UP
        try:
            while True:
                try:
                    event = await asyncio.wait_for(news.get(), wait)
                except asyncio.TimeoutError:
                    raise CoachError("L'atelier ne répond pas. Son service est peut-être arrêté.") from None
                wait = SILENCE
                if event["type"] == "end":
                    return
                if event["type"] == "error":
                    raise CoachError(event["text"][:300])
                if event["type"] == "session":
                    self.store.put("chat_session", {"day": day, "id": event["text"][:80]})
                elif event["type"] == "usage":
                    yield {"type": "usage", "cost_usd": event["cost_usd"]}
                elif event["type"] == "tool":
                    yield {"type": "tool", "name": event["text"]}
                elif event["type"] == "delta":
                    shown, actions = split_actions(event["text"])
                    done = [await asyncio.to_thread(self.do, a) for a in actions]
                    shown = "\n".join([shown.strip(), *(["", *done] if done else [])]).strip()
                    if shown:
                        yield {"type": "delta", "text": ("\n\n" if said else "") + shown}
                        said = True
        finally:
            self.talks.pop(ask, None)

    def brief(self) -> dict:
        """What Calliope must know to answer, without having to look for it."""
        now, first = self.now(), self.store.auto_from()
        making = {"fabrication": OUTSIDE} if self.store.outside() else {}
        return {**making, "maintenant": f"{now:%Y-%m-%d %H:%M}", "production_automatique_depuis": first.isoformat() if first else "en marche",
                "reglages": self.store.settings(), "limite_claude": self.store.usage_view(now),
                "serveur": self.store.get("health", {}),
                "series": [{**s, "a_venir": [{"id": t["id"], "titre": t["title"]} for t in self.store.to_tell(s["id"])]}
                           for s in self.store.series()],
                "repertoire_deja_raconte": [r["title"] for r in self.store.register()][:200],
                "publication_automatique": self.store.auto_publish(), "chiffres": self.results(), "compte": self.store.get("audience"),
                "videos": [{"id": j["id"], "titre": j["title"], "jour": j["planned_date"], "heure": self.store.hour_of(j), "essai": bool(j["asap"]),
                            "etat": j["state"], "etape": j["running_step"], "note": j["score"], "bloque": j["blocker"],
                            "attend": self.store.waiting(j, now), "ajoutee_par_la_personne": bool(j["own"]), "lien": j["url"]}
                           for j in self.store.jobs()],
                "pauses": pauses.active(self.store.conn, now)}

    def do(self, a: dict) -> str:
        """One action Calliope asks for. Only these; none turns publishing on, and only `repost` sends a
        video out again, one the person says they deleted. Returns the line shown in the chat."""
        now, store = self.now(), self.store
        day = lambda: date.fromisoformat(str(a["day"])) if a.get("day") else None  # noqa: E731
        try:
            kind = a.get("do")
            if store.outside() and (kind == "start" or kind == "add" and a.get("now") or a.get("who") == "dedale"):
                raise AtelierError("la fabrication se commande dans le projet Eterland Social")
            if kind == "add":
                body = TopicBody(title=a.get("title", ""), angle=a.get("angle") or "", day=day(), asap=bool(a.get("now")))
                job = store.add(body.title, now, body.angle, body.day, "", body.asap, again=bool(a.get("again")))
                return f"✓ Sujet ajouté : **{job['title']}**, {date.fromisoformat(job['planned_date']):%d/%m}"
            if kind == "story":
                body = StoryBody(title=a.get("title", ""), series=a.get("series") or "", angle=a.get("angle") or "",
                                 again=bool(a.get("again")))
                return f"✓ Dans la série : **{store.add_story(body.title, now, body.series, body.angle, False, body.again)['title']}**"
            if kind == "unstory":
                store.drop_story(int(a["id"]))
                return "✓ Histoire retirée de la série"
            if kind == "series":
                s = store.set_series(str(a.get("id") or ""), str(a.get("name") or ""), str(a.get("from") or ""), str(a.get("to") or ""),
                                     a["numbered"] if isinstance(a.get("numbered"), bool) else None)
                return f"✓ Série **{s['name']}**, entre {s['from']} et {s['to']}"
            if kind == "move":
                body = MoveBody(day=day(), slot=a.get("slot") or "")
                job = store.move(int(a["id"]), now, body.day, slot=body.slot)
                return f"✓ **{job['title']}** sort le {date.fromisoformat(job['planned_date']):%d/%m} à {store.hour_of(job)}"
            if kind == "repost":
                body = MoveBody(day=day(), slot=a.get("slot") or "")
                job = self.repost(int(a["id"]), body.day, body.slot)
                return f"✓ **{job['title']}** ressort le {date.fromisoformat(job['planned_date']):%d/%m} à {job['slot']}"
            if kind == "cancel":
                return f"✓ Annulée : **{self.cancel(int(a['id']))['title']}**"
            if kind == "feedback":
                store.feedback(int(a["id"]), now, str(a.get("text") or ""))
                return "✓ Retour gardé pour les prochaines vidéos"
            if kind == "start":
                store.put("auto_from", str(day()) if a.get("day") else None)
                return f"✓ Production automatique à partir de la vidéo du {day():%d/%m}" if a.get("day") else "✓ Production automatique en marche"
            if kind in ("pause", "resume"):
                who = str(a.get("who") or "")
                scope, target = ("pole", atelier.POLE) if who == "tout" else ("agent", who)
                if scope == "agent" and target not in {*atelier.MAKERS, *(w for _, w in atelier.STEPS.values())}:
                    raise AtelierError("agent inconnu")
                with store.lock:
                    if kind == "resume":
                        pauses.resume(store.conn, scope, target)
                        return f"✓ Reprise : {who}"
                    hours = int(a["hours"]) if a.get("hours") else None
                    pauses.pause(store.conn, scope, target, now, now + timedelta(hours=hours) if hours else None, "")
                return f"✓ En pause : {who}" + (f", {hours} h" if hours else ", sans limite")
            raise AtelierError("action inconnue")
        except (AtelierError, pauses.PauseError) as exc:
            return f"✗ Pas fait : {exc}"
        except (KeyError, TypeError, ValueError, OverflowError):
            return "✗ Pas fait : demande incomplète"

    # ------------------------------------------------------------------ videos made elsewhere
    def keep_video(self, part: Path, title: str, name: str, day: date | None, slot: str, source: str = "") -> dict:
        """Checks the received file, takes its first picture as the cover, and puts it in the calendar."""
        ext = Path(name).suffix.lower()
        if ext not in atelier.VIDEOS:
            raise AtelierError("envoie une vidéo mp4 ou mov")
        with part.open("rb") as f:
            if f.read(12)[4:8] not in (b"ftyp", b"moov", b"wide", b"mdat", b"free"):
                raise AtelierError("ce fichier n'est pas une vidéo")
        job = self.store.add(title, self.now(), day=day, slot=slot, own=True, ext=ext, source=source)
        folder = self.folder(job)
        folder.mkdir(parents=True, exist_ok=True)
        video = folder / f"{job['slug']}{ext}"
        part.replace(video)
        if shutil.which("ffmpeg"):
            try:
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-2",
                                str(folder / "couverture.jpg")], check=False, timeout=60, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                log.warning("couverture trop longue à extraire")
        return job

    def cancel(self, job_id: int) -> dict:
        job = self.store.cancel(job_id, self.now())
        if job["own"]:
            shutil.rmtree(self.folder(job), ignore_errors=True)
        return job

    # ------------------------------------------------------------------ what the page shows
    def folder(self, job: dict) -> Path:
        return (self.store.own_videos if job["own"] else workshop() / "videos") / job["slug"]

    def _readable(self, path: Path) -> bool:
        try:
            return path.is_file() and os.access(path, os.R_OK)
        except OSError:
            return False

    def _text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")[:200_000] if self._readable(path) else ""

    def view(self, job: dict) -> dict:
        now, step = self.now(), job["running_step"]
        return {k: job[k] for k in ("id", "slug", "title", "angle", "planned_date", "state", "blocker", "note", "score",
                                    "running_step", "running_since", "preview_until", "preview_ok", "url",
                                    "published_at", "early", "stopped", "own", "source", "follow")} | {
            "scores": json.loads(job["scores"] or "{}"), "asap": bool(job["asap"]), "slot": self.store.hour_of(job), "series": job["series"], "episode": job["episode"],
            "auto": bool(job["remote_id"]), "cleaned": bool(job["cleaned"]),
            "agent": atelier.STEPS[step][1] if step else None, "waiting": self.store.waiting(job, now),
            "cover": next((n for n in ("couverture.jpg", "character-sheet.jpg")
                           if self._readable(self.folder(job) / n)), None)}

    def texts(self, job: dict) -> dict:
        pub = self._text(self.folder(job) / "publication.md")
        return {"caption": job["caption"] or block(pub, "Légende"), "comment": job["comment"] or block(pub, "Commentaire")}

    def storage(self) -> list[dict]:
        """Published videos still on the server, with what they weigh."""
        out = []
        for job in self.store.removable():
            video = self.folder(job) / f"{job['slug']}{job['ext']}"
            if self._readable(video):
                out.append({"id": job["id"], "title": job["title"], "published_at": job["published_at"], "file": video.name,
                            "size": sum(f.stat().st_size for f in self.folder(job).glob("*.mp4")) or video.stat().st_size})
        return out

    def repost(self, job_id: int, day: date | None, slot: str) -> dict:
        job = self.store.job(job_id)
        if not self._readable(self.folder(job) / f"{job['slug']}{job['ext']}"):
            raise AtelierError("son fichier n'est plus sur le serveur")
        return self.store.repost(job_id, self.now(), day, slot)

    def clean_up(self, ids: list[int]) -> None:
        for job in self.store.clean_up(ids, self.now()):
            if job["own"]:
                (self.folder(job) / f"{job['slug']}{job['ext']}").unlink(missing_ok=True)

    def detail(self, job: dict) -> dict:
        folder = self.folder(job)
        media = {"video": f"{job['slug']}{job['ext']}", "plain": f"{job['slug']}-sans-musique.mp4", "draft": "draft.mp4",
                 "voice": "hook-10s.mp3", "characters": "character-sheet.jpg", "sheet": "contact-sheet.jpg",
                 "cover": "couverture.jpg"}
        return {**self.view(job), "events": self.store.events(job["id"]),
                "files": {k: n for k, n in media.items() if self._readable(folder / n)},
                "docs": {k: t for k, n in DOCS.items() if (t := self._text(folder / n))},
                "usage": self.store.usage_of(job["id"]), "usage_five": self.store.usage_five(job["id"]), **self.texts(job),
                "stats": next((r for r in self.results(3650) if r["id"] == job["id"]), None)}


def router(service: AtelierService, user) -> APIRouter:
    r = APIRouter(prefix="/api/atelier")
    store, me = service.store, [Depends(user)]

    def do(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (AtelierError, pauses.PauseError) as exc:
            raise HTTPException(422, str(exc)) from None

    # ------------------------------------------------------------------ the person
    @r.get("", dependencies=me)
    def page():
        now = service.now()
        week = now - timedelta(days=7)
        health = store.get("health", {}) or {}
        seen = health.get("at")
        limit = store.get("limit_until")
        crew = {a.id: a for a in service.registry()}
        outside = store.outside()
        roles = {a: list(steps) for a, steps in atelier.MAKERS.items()} if outside else {agent: [s for s, (_, who) in atelier.STEPS.items() if who == agent] for _, agent in atelier.STEPS.values()}
        roles = {atelier.CHIEF: [], **roles}
        first = store.auto_from()
        return {"outside": outside, "inbox": store.get("inbox") if outside else None, "jobs": [service.view(j) for j in store.jobs()], "notes": store.open_notes(),
                "pauses": pauses.active(store.conn, now), "pole": atelier.POLE,
                "settings": store.settings(), "health": health, "songs": store.songs(),
                "library": store.get("library"), "usage": store.usage_view(now),
                "auto_from": first.isoformat() if first and first > now.date() else None,
                "worker_ok": bool(seen) and now - datetime.fromisoformat(seen) < timedelta(minutes=15),
                "limit_until": limit if limit and datetime.fromisoformat(limit) > now else None,
                "series": [{**s, "stories": store.to_tell(s["id"])} for s in store.series()], "register": store.register(),
                "publish": {"on": store.auto_publish(), "ready": service.outlet() is not None},
                "storage": service.storage(), "review": store.get("review"), "results": service.results(),
                "audience": store.get("audience"),
                "cost_week": store.cost(week), "today": now.date().isoformat(), "steps": atelier.STEP_LABEL,
                "agents": [{"id": a, "name": crew[a].nom if a in crew else a.capitalize(),
                            "color": crew[a].couleur if a in crew else "#7f8a9c", "steps": roles[a],
                            "role": crew[a].role if a in crew else ""} for a in roles]}

    @r.get("/jobs/{job_id}", dependencies=me)
    def job(job_id: int):
        return service.detail(do(store.job, job_id))

    @r.get("/jobs/{job_id}/files/{name}", dependencies=me)
    def file(job_id: int, name: str, download: bool = False):
        folder = service.folder(do(store.job, job_id)).resolve()
        path = (folder / name).resolve()
        if path.parent != folder or path.suffix not in KINDS or not service._readable(path):
            raise HTTPException(404)
        return FileResponse(path, media_type=KINDS[path.suffix], filename=path.name,
                            content_disposition_type="attachment" if download else "inline")

    @r.post("/jobs", dependencies=me)
    def add(body: TopicBody):
        return service.view(do(store.add, body.title, service.now(), body.angle, body.day, body.slot, body.asap,
                               again=body.again))

    @r.post("/stories", dependencies=me)
    def story(body: StoryBody):
        return do(store.add_story, body.title, service.now(), body.series, body.angle, body.made, body.again)

    @r.delete("/stories/{story_id}", dependencies=me)
    def drop_story(story_id: int):
        do(store.drop_story, story_id)
        return {"ok": True}

    @r.put("/series/{series_id}", dependencies=me)
    def series(series_id: str, body: SeriesBody):
        return do(store.set_series, series_id, body.name, body.start, body.end, body.numbered)

    @r.put("/publish", dependencies=me)
    def auto_publish(body: SwitchBody):
        """The person's agreement to post in their name, until they turn it off."""
        if body.on:
            out = service.outlet()
            if out is None:
                raise HTTPException(422, "la clé du service de publication manque sur le serveur")
            try:
                account = out.account()
            except publisher.PublishError as exc:
                raise HTTPException(502, str(exc)) from None
            if not account:
                raise HTTPException(422, "aucun compte TikTok n'est relié au service")
        store.put("auto_publish", body.on)
        return {"on": body.on}

    @r.post("/clean", dependencies=me)
    def clean(body: IdsBody):
        service.clean_up(body.ids)
        return {"storage": service.storage()}

    @r.post("/jobs/{job_id}/preview", dependencies=me)
    def preview(job_id: int, body: PreviewBody):
        return service.detail(do(store.preview_answer, job_id, service.now(), body.ok, body.text))

    @r.post("/jobs/{job_id}/feedback", dependencies=me)
    def feedback(job_id: int, body: FeedbackBody):
        return service.detail(do(store.feedback, job_id, service.now(), body.text, body.redo))

    @r.post("/jobs/{job_id}/move", dependencies=me)
    def move(job_id: int, body: MoveBody):
        return service.detail(do(store.move, job_id, service.now(), body.day, slot=body.slot))

    @r.post("/jobs/{job_id}/repost", dependencies=me)
    def repost(job_id: int, body: MoveBody):
        return service.detail(do(service.repost, job_id, body.day, body.slot))

    @r.post("/jobs/{job_id}/texts", dependencies=me)
    def texts(job_id: int, body: TextsBody):
        return service.detail(do(store.texts, job_id, service.now(), body.caption, body.comment))

    def part_of(token: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{16,40}", token):
            raise HTTPException(422, "envoi inconnu")
        return store.own_videos / f".{token}.part"

    @r.post("/upload/{token}", dependencies=me)
    async def upload(token: str, request: Request, at: int = 0):
        """One piece of a video, in order (the web server in front refuses big requests). Answers the size so far,
        so that a phone that lost the network knows where to go on."""
        part = part_of(token)
        store.own_videos.mkdir(parents=True, exist_ok=True)
        if at == 0:
            for old in store.own_videos.glob(".*.part"):
                if old.stat().st_mtime < service.now().timestamp() - 86400:
                    old.unlink(missing_ok=True)
            if shutil.disk_usage(store.own_videos).free < store.settings()["disk_min_gb"] * 1e9 + atelier.VIDEO_MAX:
                raise HTTPException(507, "il n'y a plus assez de place sur le serveur")
            part.write_bytes(b"")
        size = part.stat().st_size if part.exists() else 0
        if at != size:
            return {"size": size}
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > PIECE_MAX or size + len(data) > atelier.VIDEO_MAX:
                raise HTTPException(413, "vidéo de plus de 600 Mo")
        with part.open("ab") as out:
            await asyncio.to_thread(out.write, data)
        return {"size": size + len(data)}

    @r.post("/own", dependencies=me)
    def own(body: OwnBody):
        """A finished video from the person's device, already received by /upload."""
        part = part_of(body.upload)
        if not part.is_file() or part.stat().st_size < 1000:
            raise HTTPException(422, "la vidéo n'est pas arrivée")
        job = do(service.keep_video, part, body.title, body.name, body.day, body.slot)
        do(store.texts, job["id"], service.now(), body.caption, body.comment)
        return service.detail(store.job(job["id"]))

    @r.put("/start", dependencies=me)
    def start(body: StartBody):
        store.put("auto_from", body.day.isoformat() if body.day else None)
        return {"ok": True}

    @r.get("/library/{name}", dependencies=me)
    def library(name: str):
        folder = (workshop() / "pipeline/music-library").resolve()
        path = (folder / name).resolve()
        if path.parent != folder or path.suffix.lower() not in SONG_KINDS or not service._readable(path):
            raise HTTPException(404)
        return FileResponse(path, media_type=SONG_KINDS[path.suffix.lower()])

    @r.post("/stats", dependencies=me)
    async def capture(request: Request):
        """One screenshot of the week's figures. The page then sends them all to Calliope in one message."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > 12_000_000:
                raise HTTPException(413, "image de plus de 12 Mo")
        ext = next((e for magic, e in PICTURES.items() if data.startswith(magic)), None)
        if ext is None:
            raise HTTPException(422, "envoie une capture en png, jpg ou webp")
        week = f"{service.now():%G-%V}"
        folder = store.captures / week
        folder.mkdir(parents=True, exist_ok=True)
        if len(list(folder.iterdir())) >= 40:
            raise HTTPException(422, "40 captures cette semaine, c'est le maximum")
        name = f"{service.now():%m%d-%H%M%S}-{secrets.token_hex(3)}{ext}"
        (folder / name).write_bytes(data)
        return {"name": name}

    @r.post("/jobs/{job_id}/published", dependencies=me)
    def published(job_id: int, body: PublishedBody):
        return service.detail(do(store.published, job_id, service.now(), body.url.strip()))

    @r.post("/jobs/{job_id}/{action}", dependencies=me)
    def act(job_id: int, action: str):
        if action == "cancel":
            return service.detail(do(service.cancel, job_id))
        fn = {"accept": store.accept, "retry": store.retry, "launch": store.launch, "pause": store.hold, "resume": store.resume}.get(action)
        if fn is None:
            raise HTTPException(404)
        return service.detail(do(fn, job_id, service.now()))

    @r.post("/music", dependencies=me)
    async def song(request: Request, name: str, title: str = "", note: str = ""):
        """The file itself is the body: no form, so nothing is read beyond the size limit."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > atelier.SONG_MAX:
                raise HTTPException(413, "fichier de plus de 40 Mo")
        return await asyncio.to_thread(do, store.add_song, service.now(), name[:200], bytes(data), title[:200], note[:400])

    @r.post("/notes/{note_id}/seen", dependencies=me)
    def seen(note_id: int):
        store.seen(note_id)
        return {"ok": True}

    # ------------------------------------------------------------------ the worker
    def worker(request: Request) -> None:
        token = os.environ.get("ATELIER_WORKER_TOKEN", "")
        sent = request.headers.get("authorization", "").removeprefix("Bearer ")
        if len(token) < 24:
            raise HTTPException(503, "worker non configuré")
        # behind Caddy every outside request carries X-Forwarded-For: the worker is always local
        if request.headers.get("x-forwarded-for") or not hmac.compare_digest(sent.encode(), token.encode()):
            raise HTTPException(401)

    w = [Depends(worker)]

    @r.post("/worker/next", dependencies=w)
    def next_step():
        caps = {a.id: a.max_par_jour for a in service.registry() if a.max_par_jour}
        job = store.claim(service.now(), service.runs_today, caps)
        return {"job": job and {**job, "follow_every": store.settings()["follow_every"],
                                "series_brief": store.series_brief(job)}}

    @r.post("/worker/pulse", dependencies=w)
    def pulse():
        return {"stop": store.must_stop(service.now())}

    @r.post("/worker/call", dependencies=w)
    def call(body: CallBody):
        job = do(store.job, body.job)
        do(store.call, body.job, body.agent, body.task, service.now(), body.ok, body.text,
           duration_s=body.duration_s, cost_usd=body.cost_usd, model=body.model)
        if service.runs is not None:
            end = int(clock.time())
            run = service.runs.start_run(body.agent, "claude", "planifié", f"{job['title']} · {body.task}", job["slug"],
                                         end - body.duration_s)
            service.runs.end_run(run, body.ok, end, atelier.clean(body.text, 300), 0, body.cost_usd)
        return {"ok": True}

    @r.post("/worker/result", dependencies=w)
    def result(body: ResultBody):
        retry = body.retry_at.astimezone(PARIS) if body.retry_at and body.retry_at.tzinfo else None
        store.usage(service.now(), body.usage_before, body.usage_after, body.job)
        job = do(store.finish, body.job, body.step, body.result, service.now(), body.text, body.score, retry)
        return {"state": job["state"]}

    @r.post("/worker/note", dependencies=w)
    def note(body: NoteBody):
        known = {who for _, who in atelier.STEPS.values()}
        sent = body.agent in known and store.agent_note(body.agent, body.level, body.title, body.body, "", service.now(),
                                                        "/#studio")
        return {"queued": bool(sent)}

    @r.post("/worker/heartbeat", dependencies=w)
    def heartbeat(body: BeatBody):
        now = service.now()
        store.usage(now, None, body.usage)
        return {"feedback": store.heartbeat(now, body.health, body.settings, body.library), "old": store.old_slugs(now),
                "remove": store.to_remove()}

    @r.post("/worker/removed", dependencies=w)
    def removed(body: SlugsBody):
        store.removed(body.slugs)
        return {"ok": True}

    @r.post("/worker/chat", dependencies=w)
    async def next_message():
        """Kept open until the person writes, or 20 seconds."""
        try:
            while True:
                ask = await asyncio.wait_for(service.asks.get(), 20)
                if ask["id"] in service.talks:          # else the page gave up meanwhile
                    return {"ask": ask}
        except asyncio.TimeoutError:
            return {"ask": None}

    @r.post("/worker/chat/{ask}", dependencies=w)
    async def news(ask: str, body: ChatEvent):
        if ask in service.talks:
            await service.talks[ask].put(body.model_dump())
        return {"ok": True}

    @r.get("/worker/stats/{week}/{name}", dependencies=w)
    def stats_file(week: str, name: str):
        path = (store.captures / week / name).resolve()
        if path.parent.parent != store.captures.resolve() or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="application/octet-stream")

    @r.post("/worker/music", dependencies=w)
    def music():
        return {"songs": store.songs(waiting=True)}

    @r.get("/worker/music/{song_id}", dependencies=w)
    def music_file(song_id: int):
        path = store.song_path(do(store.song, song_id))
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="application/octet-stream")

    @r.post("/worker/music-filed", dependencies=w)
    def music_filed(body: SongBody):
        do(store.song_filed, body.id, service.now(), body.usable, body.text)
        return {"ok": True}

    @r.post("/worker/feedback", dependencies=w)
    def written(body: IdsBody):
        store.feedback_written(body.ids)
        return {"ok": True}

    return r


def pauses_router(service: AtelierService, user) -> APIRouter:
    """Pauses for every agent of Eterland, not only the workshop's."""
    r = APIRouter(prefix="/api/pauses", dependencies=[Depends(user)])
    conn, lock = service.store.conn, service.store.lock

    @r.get("")
    def show():
        with lock:
            return {"pauses": pauses.active(conn, service.now())}

    @r.post("")
    def pause(body: PauseBody):
        now = service.now()
        until = now + timedelta(hours=body.hours) if body.hours else None
        with lock:
            pauses.pause(conn, body.scope, body.target, now, until, body.reason)
            return {"pauses": pauses.active(conn, now)}

    @r.delete("/{scope}/{target}")
    def resume(scope: str, target: str):
        with lock:
            pauses.resume(conn, scope, target)
            return {"pauses": pauses.active(conn, service.now())}

    return r

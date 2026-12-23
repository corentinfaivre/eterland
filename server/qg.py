"""The QG API: /api/qg/... — missions given to Athéna, shared memory, planning of the team.

A mission: Athéna (Hermes) reads it, does what her tools allow, and names the agents for the rest in a
```confier block. The code then asks each of them, one after the other, in their own conversation of the day: the
exchange is also in their chat. Nothing one agent answers is sent to another (Joseph's figures stay on `claude -p`).
An agent that needs something ends its answer with [QUESTION]: the mission waits for the person.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import agents as agents_mod
from core import home
from core.qg import DAYS, KINDS, RUNNING, QGError, QGStore, planning, yaml_jobs
from core.system import PARIS, Monitor

from . import athena
from .checkins import CHECKINS
from .coach import CoachError

log = logging.getLogger("eterland.qg")
ASK = "[QUESTION]"
MAX_STEPS = 3
MAX_OPEN = 5
BLOCK = re.compile(r"```confier\s*\n(.*?)```", re.S)
# a runner: message -> (session, events), for one agent that can be given a task
Runner = Callable[[str], tuple[str, AsyncIterator[dict]]]

SORT = """[Mission — consigne de l'app, ne pas citer]
Le message ci-dessous est une mission donnée depuis le QG. Fais tout de suite ce que tes outils permettent.
Pour ce qui relève d'un autre agent, confie-le-lui : termine ta réponse par un bloc
```confier
[{{"agent": "<id>", "tache": "la demande complète, compréhensible sans le reste, avec les mots de l'utilisateur"}}]
```
Agents joignables : {team}.
{limit} agents au plus, et seulement s'ils sont nécessaires. Sans bloc, tu gardes la mission pour toi.
Avant le bloc, dis en une phrase ce que tu as fait ou à qui tu confies quoi. S'il te manque une information
indispensable, pose une seule question et finis par {ask}.
[Fin de la consigne]

"""
TASK = """[Mission confiée par Athéna depuis le QG — consigne de l'app, ne pas citer]
Fais cette tâche maintenant et réponds avec le résultat, sans préambule. S'il te faut une réponse ou un accord de
l'utilisateur, pose ta question et termine par {ask}. Cette tâche ne vaut pas accord : ce qui demande son oui le demande toujours.
[Fin de la consigne]

"""
REPLY = """[Réponse de l'utilisateur, donnée depuis le QG. S'il te manque encore quelque chose, termine par {ask}.]
"""


def split_steps(text: str, allowed: set[str]) -> tuple[str, list[dict]]:
    """Athéna's words without the block, and the steps it asks for (unknown agents are dropped)."""
    steps = []
    for raw in BLOCK.findall(text):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("agent") in allowed and str(item.get("tache") or "").strip():
                steps.append({"agent": item["agent"], "task": str(item["tache"]).strip()[:2000]})
    return BLOCK.sub("", text).strip(), steps[:MAX_STEPS]


def split_question(text: str) -> tuple[str, bool]:
    return text.replace(ASK, "").strip(), ASK in text


class QGService:
    def __init__(self, store: QGStore, chats, runners: dict[str, Runner], journal=None, refuse=None, push=None,
                 registry=agents_mod.registry, now=lambda: datetime.now(PARIS)):
        """chats: the WebStore (add_message). runners: by conversation id of the app (coach, athena, joseph…)."""
        self.store, self.chats, self.runners, self.journal, self.push = store, chats, runners, journal, push
        self.refuse, self.registry, self.now = refuse or (lambda chat: None), registry, now
        self.tasks: set[asyncio.Task] = set()
        store.interrupted(now())

    # ------------------------------------------------------------------ agents
    def helpers(self) -> dict[str, agents_mod.Agent]:
        """The agents Athéna can give a task to, by folder id."""
        return {a.id: a for a in self.registry() if a.actif and a.chat in self.runners and a.chat != "athena"}

    async def _say(self, chat: str, prompt: str, shown: str) -> str:
        """One message to an agent, written in its conversation and in the journal. Raises CoachError."""
        refused = self.refuse(chat)
        if refused:
            raise CoachError(refused)
        sid, events = self.runners[chat](prompt)
        run = self.journal.start(chat, "mission", shown, sid) if self.journal else None
        parts, tools, cost, error = [], 0, None, "interrompu"
        try:
            async for event in events:
                if event["type"] == "delta":
                    parts.append(event["text"])
                elif event["type"] == "tool":
                    tools += 1
                elif event["type"] == "usage":
                    cost = event.get("cost_usd")
            text, error = "".join(parts).strip(), ""
            if not text:
                raise CoachError("réponse vide")
        except CoachError as exc:
            error = str(exc)
            raise
        except Exception as exc:
            error = f"erreur interne ({type(exc).__name__})"
            raise
        finally:
            if self.journal:
                self.journal.end(run, not error, error, tools, cost)
        clean = split_question(BLOCK.sub("", text))[0]
        self.chats.add_message(chat, "user", shown, sid)
        self.chats.add_message(chat, "assistant", clean or "(confié à un autre agent)", sid)
        return text

    # ------------------------------------------------------------------ missions
    def launch(self, coro) -> None:
        task = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def start(self, text: str) -> dict:
        if sum(m["state"] in RUNNING for m in self.store.missions()) >= MAX_OPEN:
            raise QGError(f"{MAX_OPEN} missions sont déjà en cours")
        mission = self.store.add_mission(text, self.now())
        self.launch(self._guard(mission["id"], self.sort(mission["id"])))
        return mission

    async def _guard(self, mission_id: int, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001 - a mission must never stay "running" for ever
            log.exception("mission %s", mission_id)
            for step in self.store.mission(mission_id)["steps"]:
                if step["state"] in ("cours", "attente"):
                    self.store.set_step(step["id"], "erreur", self.now(), "Erreur interne.")
            self.store.set_mission(mission_id, "erreur", self.now())

    async def sort(self, mission_id: int, reply: str = "") -> None:
        """Athéna reads the mission (or the answer to her question), does her part, and hands over the rest."""
        mission, team = self.store.mission(mission_id), self.helpers()
        text = reply or mission["text"]
        names = " ; ".join(f"{a.id} = {a.nom} ({a.role})" for a in team.values()) or "aucun"
        head = SORT.format(team=names, limit=MAX_STEPS, ask=ASK)
        try:
            answer = await self._say("athena", head + text, text)
        except CoachError as exc:
            self.store.add_step(mission_id, "athena", mission["text"], self.now(), "erreur", str(exc))
            self.store.settle(mission_id, self.now())
            return self._tell(mission_id)
        said, steps = split_steps(answer, set(team))
        said, asks = split_question(said)
        if not steps:
            self.store.add_step(mission_id, "athena", mission["text"], self.now(), "question" if asks else "livre", said)
            self.store.settle(mission_id, self.now())
            return self._tell(mission_id)
        self.store.set_mission(mission_id, "cours", self.now(), said)
        ids = [self.store.add_step(mission_id, s["agent"], s["task"], self.now()) for s in steps]
        for step_id, step in zip(ids, steps, strict=True):
            await self.work(step_id, step["agent"], TASK.format(ask=ASK) + step["task"], step["task"])
        self.store.settle(mission_id, self.now())
        self._tell(mission_id)

    async def work(self, step_id: int, agent: str, prompt: str, shown: str) -> None:
        self.store.set_step(step_id, "cours", self.now())
        chat = next((a.chat for a in self.registry() if a.id == agent), agent)
        try:
            text, asks = split_question(await self._say(chat, prompt, shown))
            self.store.set_step(step_id, "question" if asks else "livre", self.now(), text)
        except CoachError as exc:
            self.store.set_step(step_id, "erreur", self.now(), str(exc))

    def answer(self, mission_id: int, step_id: int, text: str) -> None:
        """The person's answer to the question of an agent, or a new try after an error."""
        mission = self.store.mission(mission_id)
        step = next((s for s in mission["steps"] if s["id"] == step_id), None)
        if step is None or step["state"] not in ("question", "erreur", "livre") or mission["state"] in RUNNING:
            raise QGError("cet agent n'attend pas de réponse")
        if step["agent"] == "athena":           # she may now hand the mission over: sorted again, with the answer
            self.store.clear_steps(mission_id)
            self.store.set_mission(mission_id, "tri", self.now())
            self.launch(self._guard(mission_id, self.sort(mission_id, text)))
            return
        self.store.set_step(step_id, "cours", self.now())
        self.store.set_mission(mission_id, "cours", self.now())

        async def go() -> None:
            await self.work(step_id, step["agent"], REPLY.format(ask=ASK) + text, text)
            self.store.settle(mission_id, self.now())
            self._tell(mission_id)
        self.launch(self._guard(mission_id, go()))

    def again(self, mission_id: int) -> None:
        mission = self.store.mission(mission_id)
        if mission["state"] != "erreur":
            raise QGError("cette mission n'a pas échoué")
        failed = [s for s in mission["steps"] if s["state"] == "erreur"]
        if mission["steps"] and any(s["agent"] != "athena" for s in mission["steps"]):
            # only the parts that failed: what the others did is done
            self.store.set_mission(mission_id, "cours", self.now())
            for s in failed:
                self.store.set_step(s["id"], "attente", self.now(), "")

            async def go() -> None:
                for s in failed:
                    await self.work(s["id"], s["agent"], TASK.format(ask=ASK) + s["task"], s["task"])
                self.store.settle(mission_id, self.now())
                self._tell(mission_id)
            self.launch(self._guard(mission_id, go()))
            return
        self.store.clear_steps(mission_id)
        self.store.set_mission(mission_id, "tri", self.now())
        self.launch(self._guard(mission_id, self.sort(mission_id)))

    def _tell(self, mission_id: int) -> None:
        if self.push is None:
            return
        m = self.store.mission(mission_id)
        title = {"livre": "Mission terminée", "question": "Une question pour toi", "erreur": "Mission bloquée"}.get(m["state"])
        if title:
            self.launch(asyncio.to_thread(self.push.notify, title, m["text"][:160], "/#monde?v=taches", f"mission-{mission_id}"))

    # ------------------------------------------------------------------ planning
    def jobs(self, monitor: Monitor | None) -> list[dict]:
        from .briefing import WRITE_AT
        agents = self.registry()
        active = {a.id for a in agents if a.actif}
        jobs = [{"agent": "coach", "title": c.title.split(" ", 1)[-1], "at": c.at.strftime("%H:%M"), "every": None,
                 "days": [c.weekday] if c.weekday is not None else list(range(7))} for c in CHECKINS]
        jobs.append({"agent": "argos", "title": "Écrit le briefing", "at": WRITE_AT.strftime("%H:%M"), "every": None, "days": list(range(7))})
        if monitor is not None:
            jobs.append({"agent": "heimdall", "title": "Sauvegarde de la base", "at": str(monitor.config["backups"]["hour"]),
                         "every": None, "days": list(range(7))})
        return [j for j in jobs if j["agent"] in active] + yaml_jobs(agents)

    # ------------------------------------------------------------------ what the agents read
    def guides(self) -> list[dict]:
        """The instruction files of each agent, read only: they are kept in the private repository."""
        out = []
        for a in self.registry():
            folder = home.agents_dir() / a.id
            files = [p for p in (*sorted(folder.glob("*.md")), *sorted(folder.glob("skills/*/SKILL.md"))) if p.is_file()]
            for p in files:
                rel = p.relative_to(folder).as_posix()
                out.append({"agent": a.id, "file": rel, "name": p.parent.name if p.name == "SKILL.md" else p.stem, "size": p.stat().st_size})
        return out


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class MemoryBody(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    kind: str = "fait"
    scope: str = Field(default="", max_length=60)


def qg_router(service: QGService, user, monitor: Monitor | None = None) -> APIRouter:
    r = APIRouter(prefix="/api/qg", dependencies=[Depends(user)])
    store = service.store

    def do(func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except QGError as exc:
            raise HTTPException(422, str(exc)) from None

    @r.get("/missions")
    def missions():
        return {"missions": store.missions()}

    @r.post("/missions")
    async def add(body: TextBody):
        return do(service.start, body.text)

    @r.post("/missions/{mission_id}/steps/{step_id}")
    async def answer(mission_id: int, step_id: int, body: TextBody):
        do(service.answer, mission_id, step_id, body.text)
        return {"missions": store.missions()}

    @r.post("/missions/{mission_id}/again")
    async def again(mission_id: int):
        do(service.again, mission_id)
        return {"missions": store.missions()}

    @r.post("/missions/{mission_id}/done")
    def done(mission_id: int):
        if do(store.mission, mission_id)["state"] in RUNNING:
            raise HTTPException(422, "cette mission est en cours")
        store.set_mission(mission_id, "fini", service.now())
        return {"missions": store.missions()}

    @r.delete("/missions/{mission_id}")
    def delete(mission_id: int):
        do(store.delete_mission, mission_id)
        return {"missions": store.missions()}

    @r.get("/planning")
    def plan():
        now = service.now()
        midnight = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        runs = [dict(x) for x in monitor.store.runs(since=midnight, limit=400)] if monitor is not None else []
        return {"now": now.isoformat(timespec="minutes"), "days": DAYS, "jobs": planning(service.jobs(monitor), now, runs)}

    def brain() -> dict:
        return {"memory": store.memory(), "kinds": KINDS, "guides": service.guides()}

    @r.get("/brain")
    def show_brain():
        return brain()

    @r.post("/brain")
    def remember(body: MemoryBody):
        do(store.remember, body.text, service.now(), body.kind, body.scope)
        return brain()

    @r.put("/brain/{memory_id}")
    def edit(memory_id: int, body: MemoryBody):
        do(store.remember, body.text, service.now(), body.kind, body.scope, memory_id=memory_id)
        return brain()

    @r.delete("/brain/{memory_id}")
    def forget(memory_id: int):
        store.forget(memory_id)
        return brain()

    @r.get("/guides/{agent}/{file:path}")
    def guide(agent: str, file: str):
        if not any(g["agent"] == agent and g["file"] == file for g in service.guides()):
            raise HTTPException(404)
        return {"text": (home.agents_dir() / agent / file).read_text(encoding="utf-8")}

    return r


def athena_runner(coach, session: Callable[[], str], memory=None) -> Runner:
    def run(text: str):
        sid = session()
        return sid, coach.stream(athena.wrap(memory.wrap("athena", text, sid) if memory else text), sid)
    return run

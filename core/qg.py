"""The QG (page Monde): the missions given to Athéna, the memory the agents share, and the team's planning.

- qg_missions / qg_steps: a mission is what the person typed; a step is the part handed to one agent. The code
  keeps the state, so a mission survives a closed page. One that was running when the server stopped is marked
  as interrupted and never started again by itself: it may already have written something.
- qg_memory: short sentences every agent reads (facts, preferences, rules, lessons). An agent can only propose
  one; it counts once the person has kept it.
- planning(): who works by itself and when. The hours the code knows come from the code, the others from the
  `planning` list of agent.yaml.
"""
from __future__ import annotations

import functools
import re
import sqlite3
import threading
from datetime import datetime, time, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS qg_missions (
    id          INTEGER PRIMARY KEY,
    text        TEXT NOT NULL,
    state       TEXT NOT NULL,             -- tri | cours | question | livre | erreur | fini
    note        TEXT NOT NULL DEFAULT '',  -- what Athéna said when she sorted it
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS qg_steps (
    id          INTEGER PRIMARY KEY,
    mission     INTEGER NOT NULL REFERENCES qg_missions(id) ON DELETE CASCADE,
    agent       TEXT NOT NULL,             -- folder id in ETERLAND_HOME/agents
    task        TEXT NOT NULL,
    state       TEXT NOT NULL,             -- attente | cours | question | livre | erreur
    result      TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_qg_steps ON qg_steps (mission);
CREATE TABLE IF NOT EXISTS qg_memory (
    id          INTEGER PRIMARY KEY,
    text        TEXT NOT NULL,
    kind        TEXT NOT NULL,             -- fait | preference | regle | lecon
    scope       TEXT NOT NULL DEFAULT '',  -- '' = everyone, else one agent id
    source      TEXT NOT NULL DEFAULT '',  -- '' = the person, else the agent that proposed it
    state       TEXT NOT NULL,             -- actif | propose
    updated_at  TEXT NOT NULL
);
"""
KINDS = {"fait": "Faits", "preference": "Préférences", "regle": "Règles", "lecon": "Leçons"}
RUNNING = ("tri", "cours")
MAX_MEMORY = 120
MAX_TEXT = 400
DAYS = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")


class QGError(ValueError):
    pass


def _locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapper


class QGStore:
    def __init__(self, path: Path):
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    # ------------------------------------------------------------------ missions
    @_locked
    def add_mission(self, text: str, now: datetime) -> dict:
        text = text.strip()
        if not text:
            raise QGError("mission vide")
        stamp = now.isoformat(timespec="seconds")
        cur = self.conn.execute("INSERT INTO qg_missions (text, state, created_at, updated_at) VALUES (?, 'tri', ?, ?)",
                                (text, stamp, stamp))
        return self.mission(cur.lastrowid)

    @_locked
    def mission(self, mission_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM qg_missions WHERE id = ?", (mission_id,)).fetchone()
        if row is None:
            raise QGError("mission introuvable")
        steps = self.conn.execute("SELECT * FROM qg_steps WHERE mission = ? ORDER BY id", (mission_id,)).fetchall()
        return {**dict(row), "steps": [dict(s) for s in steps]}

    @_locked
    def missions(self, limit: int = 40) -> list[dict]:
        """The open ones first, then the most recent."""
        rows = self.conn.execute("SELECT id FROM qg_missions ORDER BY state = 'fini', id DESC LIMIT ?", (limit,)).fetchall()
        return [self.mission(r["id"]) for r in rows]

    @_locked
    def set_mission(self, mission_id: int, state: str, now: datetime, note: str | None = None) -> None:
        self.conn.execute("UPDATE qg_missions SET state = ?, note = COALESCE(?, note), updated_at = ? WHERE id = ?",
                          (state, note, now.isoformat(timespec="seconds"), mission_id))

    @_locked
    def add_step(self, mission_id: int, agent: str, task: str, now: datetime, state: str = "attente", result: str = "") -> int:
        return self.conn.execute("INSERT INTO qg_steps (mission, agent, task, state, result, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                                 (mission_id, agent, task, state, result, now.isoformat(timespec="seconds"))).lastrowid

    @_locked
    def set_step(self, step_id: int, state: str, now: datetime, result: str | None = None) -> None:
        self.conn.execute("UPDATE qg_steps SET state = ?, result = COALESCE(?, result), updated_at = ? WHERE id = ?",
                          (state, result, now.isoformat(timespec="seconds"), step_id))

    @_locked
    def clear_steps(self, mission_id: int) -> None:
        self.conn.execute("DELETE FROM qg_steps WHERE mission = ?", (mission_id,))

    @_locked
    def settle(self, mission_id: int, now: datetime) -> str:
        """The state of the mission, from its steps: a question first, then an error, else delivered."""
        states = [s["state"] for s in self.mission(mission_id)["steps"]]
        state = next((s for s in ("cours", "question", "erreur") if s in states), "livre")
        self.set_mission(mission_id, state, now)
        return state

    @_locked
    def delete_mission(self, mission_id: int) -> None:
        if self.mission(mission_id)["state"] in RUNNING:
            raise QGError("cette mission est en cours")
        self.conn.execute("DELETE FROM qg_missions WHERE id = ?", (mission_id,))

    @_locked
    def interrupted(self, now: datetime) -> int:
        """At start: what was running when the server stopped. Not started again: the person decides."""
        stamp = now.isoformat(timespec="seconds")
        self.conn.execute("UPDATE qg_steps SET state = 'erreur', updated_at = ?, result = 'Interrompu par un redémarrage du serveur.' "
                          "WHERE state IN ('cours', 'attente')", (stamp,))
        return self.conn.execute("UPDATE qg_missions SET state = 'erreur', updated_at = ? WHERE state IN ('tri', 'cours')",
                                 (stamp,)).rowcount

    # ------------------------------------------------------------------ memory
    @_locked
    def memory(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM qg_memory ORDER BY state = 'actif', id DESC")]

    @_locked
    def remember(self, text: str, now: datetime, kind: str = "fait", scope: str = "", source: str = "",
                 memory_id: int | None = None) -> int:
        text = re.sub(r"\s+", " ", text).strip()
        if not text or len(text) > MAX_TEXT:
            raise QGError(f"un souvenir fait entre 1 et {MAX_TEXT} caractères")
        if kind not in KINDS:
            raise QGError("type de souvenir inconnu")
        stamp = now.isoformat(timespec="seconds")
        if memory_id is not None:
            if not self.conn.execute("UPDATE qg_memory SET text = ?, kind = ?, scope = ?, state = 'actif', updated_at = ? WHERE id = ?",
                                     (text, kind, scope, stamp, memory_id)).rowcount:
                raise QGError("souvenir introuvable")
            return memory_id
        same = self.conn.execute("SELECT id FROM qg_memory WHERE lower(text) = lower(?) AND scope = ?", (text, scope)).fetchone()
        if same:
            return same["id"]
        if self.conn.execute("SELECT COUNT(*) FROM qg_memory").fetchone()[0] >= MAX_MEMORY:
            raise QGError(f"la mémoire est pleine ({MAX_MEMORY} souvenirs) : supprimes-en d'abord")
        return self.conn.execute("INSERT INTO qg_memory (text, kind, scope, source, state, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                                 (text, kind, scope, source, "propose" if source else "actif", stamp)).lastrowid

    @_locked
    def forget(self, memory_id: int) -> None:
        self.conn.execute("DELETE FROM qg_memory WHERE id = ?", (memory_id,))

    @_locked
    def known(self, agent: str) -> list[str]:
        """What this agent must know: the kept sentences for everyone and for it."""
        rows = self.conn.execute("SELECT text, kind FROM qg_memory WHERE state = 'actif' AND scope IN ('', ?) ORDER BY kind, id", (agent,))
        return [f"{KINDS[r['kind']][:-1]} : {r['text']}" for r in rows]


class Memory:
    """Puts the shared memory in front of a message, once per conversation and again when it changes."""

    def __init__(self, store: QGStore):
        self.store, self.told = store, {}

    def wrap(self, agent: str, text: str, session: str) -> str:
        known = self.store.known(agent)
        key = (agent, session)
        if self.told.get(key, []) == known:
            return text
        if len(self.told) > 200:
            self.told.clear()
        self.told[key] = known
        lines = "\n".join(f"- {k}" for k in known) or "- (vide : oublie ce qui y était)"
        return f"[Mémoire partagée d'Eterland, écrite par l'utilisateur, ne pas citer]\n{lines}\n[Fin de la mémoire]\n\n{text}"


# ---------------------------------------------------------------------- planning
def _days(value) -> list[int]:
    if not value:
        return list(range(7))
    names = value if isinstance(value, (list, tuple)) else [value]
    return [DAYS.index(str(d).strip().lower()[:3]) for d in names if str(d).strip().lower()[:3] in DAYS]


def yaml_jobs(agents) -> list[dict]:
    """The `planning` of each agent.yaml: {quoi, heure: "HH:MM", jours: [lun…]} or {quoi, toutes_les: minutes}."""
    out = []
    for a in agents:
        for p in a.planning if a.actif else ():
            job = {"agent": a.id, "title": str(p.get("quoi") or a.role), "days": _days(p.get("jours")), "at": None, "every": None}
            try:
                if p.get("toutes_les"):
                    job["every"] = max(1, int(p["toutes_les"]))
                else:
                    job["at"] = time.fromisoformat(str(p["heure"])).strftime("%H:%M")
            except (KeyError, TypeError, ValueError):
                continue
            out.append(job)
    return out


def planning(jobs: list[dict], now: datetime, runs=()) -> list[dict]:
    """Each job with its next passage and, for today, how it went according to the journal of runs."""
    out = []
    for job in jobs:
        item = {**job, "next": None, "today": None}
        if job["at"]:
            at = time.fromisoformat(job["at"])
            for k in range(8):
                when = datetime.combine(now.date() + timedelta(days=k), at, tzinfo=now.tzinfo)
                if when > now and when.weekday() in job["days"]:
                    item["next"] = when.isoformat(timespec="minutes")
                    break
            start = datetime.combine(now.date(), at, tzinfo=now.tzinfo).timestamp()
            if now.weekday() in job["days"] and start <= now.timestamp():
                run = next((r for r in runs if r["agent"] == job["agent"] and r["kind"] == "planifié"
                            and -300 <= r["started_at"] - start <= 3 * 3600), None)
                item["today"] = None if run is None else "cours" if run["ok"] is None else "ok" if run["ok"] else "erreur"
        out.append(item)
    return sorted(out, key=lambda j: (j["at"] is None, j["at"] or "", j["agent"]))

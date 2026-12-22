"""Pauses: anything that runs by itself can be stopped, for good or for a while.

Three scopes: a whole pole ("Atelier des Muses"), one agent (its folder id) or one step of a pipeline
("render"). `until` is a Paris timestamp; empty = until someone resumes it. The code checks them before it
starts anything, so a pause holds whatever a model decides.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS pauses (
    scope      TEXT NOT NULL,       -- pole | agent | step
    target     TEXT NOT NULL,
    until      TEXT,                -- ISO timestamp, NULL = until resumed
    reason     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (scope, target)
);
"""
SCOPES = ("pole", "agent", "step")


class PauseError(ValueError):
    pass


def ensure(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def _key(target: str) -> str:
    return " ".join(target.lower().split())


def pause(conn, scope: str, target: str, now: datetime, until: datetime | None = None, reason: str = "") -> dict:
    if scope not in SCOPES or not _key(target):
        raise PauseError("pause inconnue")
    if until is not None and until <= now:
        raise PauseError("la fin de la pause est déjà passée")
    conn.execute("INSERT INTO pauses (scope, target, until, reason, created_at) VALUES (?, ?, ?, ?, ?) "
                 "ON CONFLICT(scope, target) DO UPDATE SET until = excluded.until, reason = excluded.reason",
                 (scope, _key(target), until.isoformat(timespec="minutes") if until else None, reason[:200],
                  now.isoformat(timespec="minutes")))
    return find(conn, now, **{scope: target})


def resume(conn, scope: str, target: str) -> bool:
    return conn.execute("DELETE FROM pauses WHERE scope = ? AND target = ?", (scope, _key(target))).rowcount > 0


def _open(row, now: datetime) -> bool:
    return row["until"] is None or datetime.fromisoformat(row["until"]) > now


def active(conn, now: datetime) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM pauses ORDER BY scope, target") if _open(r, now)]


def find(conn, now: datetime, pole: str = "", agent: str = "", step: str = "") -> dict | None:
    """The pause that stops this pole, agent or step, widest first."""
    wanted = {"pole": _key(pole), "agent": _key(agent), "step": _key(step)}
    rows = {(p["scope"], p["target"]): p for p in active(conn, now)}
    return next((rows[(s, t)] for s, t in wanted.items() if t and (s, t) in rows), None)


def pop_ended(conn, now: datetime) -> list[dict]:
    """Removes the pauses whose time is over and returns them (to say that work starts again)."""
    done = [dict(r) for r in conn.execute("SELECT * FROM pauses") if not _open(r, now)]
    for p in done:
        resume(conn, p["scope"], p["target"])
    return done

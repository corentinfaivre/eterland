"""Web tables (sessions, chat history) in the shared SQLite database."""
from __future__ import annotations

import hashlib
import secrets
import functools
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS web_sessions (
    token_hash  TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    user_agent  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY,
    agent       TEXT NOT NULL,              -- coach | reglages | rappels
    role        TEXT NOT NULL,              -- user | assistant | card
    content     TEXT NOT NULL,              -- plain text (user, assistant) or HTML (card)
    session_id  TEXT NOT NULL DEFAULT '',   -- agent-side conversation id
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_agent ON chat_messages (agent, id);
"""

SESSION_DAYS = 90


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _locked(method):
    """One query at a time on the shared connection: requests run in a thread pool, and two threads reading
    through one sqlite3 connection at once can get each other's rows."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapper


class WebStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.executescript(SCHEMA)

    # ------------------------------------------------------------------ sessions
    @_locked
    def create_session(self, user_agent: str = "") -> str:
        """Returns the raw token (only its hash is stored)."""
        token = secrets.token_urlsafe(32)
        now = utcnow()
        self.conn.execute("DELETE FROM web_sessions WHERE expires_at < ?", (now.isoformat(),))
        self.conn.execute("INSERT INTO web_sessions (token_hash, created_at, expires_at, user_agent) "
                          "VALUES (?, ?, ?, ?)",
                          (_hash(token), now.isoformat(), (now + timedelta(days=SESSION_DAYS)).isoformat(),
                           user_agent[:200]))
        return token

    @_locked
    def session_valid(self, token: str | None) -> bool:
        if not token:
            return False
        row = self.conn.execute("SELECT expires_at FROM web_sessions WHERE token_hash = ?",
                                (_hash(token),)).fetchone()
        return bool(row) and datetime.fromisoformat(row["expires_at"]) > utcnow()

    @_locked
    def delete_session(self, token: str | None) -> None:
        if token:
            self.conn.execute("DELETE FROM web_sessions WHERE token_hash = ?", (_hash(token),))

    @_locked
    def delete_all_sessions(self) -> None:
        self.conn.execute("DELETE FROM web_sessions")

    # ------------------------------------------------------------------ chat
    @_locked
    def add_message(self, agent: str, role: str, content: str, session_id: str = "") -> dict:
        created = utcnow().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO chat_messages (agent, role, content, session_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (agent, role, content, session_id, created))
        return {"id": int(cursor.lastrowid), "role": role, "content": content, "created_at": created}

    @_locked
    def messages(self, agent: str, before: int | None = None, limit: int = 50) -> list[dict]:
        """Newest `limit` messages (older than `before`), returned oldest first."""
        sql = "SELECT id, role, content, session_id, created_at FROM chat_messages WHERE agent = ?"
        args: list = [agent]
        if before:
            sql += " AND id < ?"
            args.append(before)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        rows = self.conn.execute(sql, args).fetchall()
        return [dict(row) for row in reversed(rows)]

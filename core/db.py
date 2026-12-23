"""SQLite storage: the single source of truth for what happened during the day."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .calendar_source import Event

SCHEMA = """
CREATE TABLE IF NOT EXISTS day_items (
    id              INTEGER PRIMARY KEY,
    date            TEXT NOT NULL,
    reminder_id     TEXT NOT NULL,
    module          TEXT NOT NULL,
    label           TEXT NOT NULL,
    text            TEXT NOT NULL,
    channel         TEXT NOT NULL,
    expects         TEXT NOT NULL,
    retry           TEXT NOT NULL,
    due_at          TEXT NOT NULL,
    next_at         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    sends           INTEGER NOT NULL DEFAULT 0,
    snoozed         INTEGER NOT NULL DEFAULT 0,
    sent_at         TEXT,
    resolved_at     TEXT,
    tg_message_id   INTEGER,
    pushover_receipt TEXT,
    UNIQUE (date, reminder_id)
);
CREATE INDEX IF NOT EXISTS idx_day_items_status ON day_items (status, next_at);

CREATE TABLE IF NOT EXISTS weights (
    date      TEXT PRIMARY KEY,
    kg        REAL NOT NULL,
    logged_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS module_overrides (
    module  TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS state (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY,
    date     TEXT NOT NULL,
    uid      TEXT NOT NULL,
    calendar TEXT NOT NULL,
    title    TEXT NOT NULL,
    start    TEXT NOT NULL,
    end      TEXT NOT NULL,
    location TEXT NOT NULL,
    all_day  INTEGER NOT NULL,
    source   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_date ON events (date);

CREATE TABLE IF NOT EXISTS day_overrides (
    date  TEXT NOT NULL,
    key   TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (date, key)
);

CREATE TABLE IF NOT EXISTS meals (
    id          INTEGER PRIMARY KEY,
    date        TEXT NOT NULL,
    slot        TEXT NOT NULL,
    description TEXT NOT NULL,
    kcal_low    INTEGER NOT NULL,
    kcal_high   INTEGER NOT NULL,
    protein_g   REAL NOT NULL,
    topup       TEXT,
    source      TEXT NOT NULL,   -- standard | photo | text
    logged_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meals_date ON meals (date);

-- Nutrition page (core.nutrition): foods per 100 g, how often each is used, the lines of a meal
CREATE TABLE IF NOT EXISTS foods (
    id         INTEGER PRIMARY KEY,
    source     TEXT NOT NULL,          -- off (Open Food Facts, by barcode) | custom
    barcode    TEXT,
    name       TEXT NOT NULL,
    brand      TEXT NOT NULL DEFAULT '',
    kcal       REAL NOT NULL,          -- per 100 g (or 100 ml)
    protein    REAL, carbs REAL, fat REAL, fiber REAL, sugars REAL, salt REAL,
    serving_g  REAL,                   -- one portion, when known
    unit       TEXT NOT NULL DEFAULT 'g',
    image      TEXT,
    nutriscore TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (barcode)
);
CREATE TABLE IF NOT EXISTS food_stats (
    key        TEXT PRIMARY KEY,       -- ciqual:<code> | food:<id>
    uses       INTEGER NOT NULL DEFAULT 0,
    last_at    TEXT,
    last_grams REAL,
    favorite   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meal_items (
    id       INTEGER PRIMARY KEY,
    meal_id  INTEGER NOT NULL REFERENCES meals (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    food_key TEXT,                     -- NULL: estimated by Coach from the photo, not from a table
    name     TEXT NOT NULL,
    grams    REAL NOT NULL,
    kcal     REAL NOT NULL, protein REAL NOT NULL, carbs REAL NOT NULL, fat REAL NOT NULL,
    per100   TEXT NOT NULL             -- JSON {kcal, protein, carbs, fat}: a new weight is recomputed from it
);
CREATE INDEX IF NOT EXISTS idx_meal_items_meal ON meal_items (meal_id);

CREATE TABLE IF NOT EXISTS workouts (
    id         TEXT PRIMARY KEY,   -- Hevy id, csv:<start>, or photo:<day>:<n>
    date       TEXT NOT NULL,
    title      TEXT NOT NULL,
    session    TEXT,               -- Upper A … (NULL = outside the program)
    start      TEXT NOT NULL,
    end        TEXT,
    routine_id TEXT,
    source     TEXT NOT NULL,      -- hevy | csv | photo | manual
    updated_at TEXT,
    logged_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_workouts_date ON workouts (date);

CREATE TABLE IF NOT EXISTS workout_sets (
    id            INTEGER PRIMARY KEY,
    workout_id    TEXT NOT NULL REFERENCES workouts (id) ON DELETE CASCADE,
    exercise_idx  INTEGER NOT NULL,
    exercise      TEXT NOT NULL,   -- title as logged
    exercise_key  TEXT,            -- program exercise id when recognised
    set_idx       INTEGER NOT NULL,
    set_type      TEXT,
    weight_kg     REAL,
    reps          INTEGER,
    distance_m    REAL,
    duration_s    INTEGER,
    rpe           REAL
);
CREATE INDEX IF NOT EXISTS idx_workout_sets_key ON workout_sets (exercise_key);

CREATE TABLE IF NOT EXISTS habits (
    date      TEXT NOT NULL,
    habit     TEXT NOT NULL,      -- posture | neck (config/program.yaml habits)
    done      INTEGER NOT NULL,   -- 1 done, 0 not done (said so at the review)
    logged_at TEXT NOT NULL,
    PRIMARY KEY (date, habit)
);

-- Settings changed from the Réglages bot, on top of config/*.yaml (core/overrides.py)
CREATE TABLE IF NOT EXISTS config_overrides (
    file      TEXT NOT NULL,      -- program | settings
    path      TEXT NOT NULL,      -- JSON list of keys, e.g. ["habits", "posture"]
    value     TEXT,               -- JSON; NULL = the key is removed
    change_id INTEGER NOT NULL,
    PRIMARY KEY (file, path)
);

CREATE TABLE IF NOT EXISTS config_changes (
    id          INTEGER PRIMARY KEY,
    created_at  TEXT NOT NULL,
    status      TEXT NOT NULL,    -- proposed | applied | reverted | discarded
    summary     TEXT NOT NULL,
    ops         TEXT NOT NULL,    -- JSON list of {file, path, value | delete}
    before      TEXT,             -- JSON: previous override of each path (to undo)
    applied_at  TEXT,
    reverted_at TEXT
);

-- Life page (core/life.py): what was ticked or set on the page that has no table of its own
-- (water glasses, mood, energy, a schedule line unticked, the gym marked done without a log).
CREATE TABLE IF NOT EXISTS life_marks (
    date       TEXT NOT NULL,
    key        TEXT NOT NULL,     -- water | mood | energy | check:<entry id>
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (date, key)
);

-- Life page reminders: small things to do, not tied to a time ("rappeler le dentiste")
CREATE TABLE IF NOT EXISTS life_reminders (
    id         INTEGER PRIMARY KEY,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    done_at    TEXT
);

-- Calendrier page (core/agenda.py). Calendars seen in iCloud/ENT get a row for their colour and visibility;
-- "local" calendars are Eterland's own (created and deleted from the page), with their events below.
CREATE TABLE IF NOT EXISTS agenda_calendars (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    color      TEXT NOT NULL,
    source     TEXT NOT NULL,     -- local | icloud | ent
    hidden     INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agenda_events (
    id          INTEGER PRIMARY KEY,
    calendar_id INTEGER NOT NULL REFERENCES agenda_calendars(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    start       TEXT NOT NULL,    -- ISO datetime (all-day: midnight)
    end         TEXT NOT NULL,
    all_day     INTEGER NOT NULL DEFAULT 0,
    location    TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',
    repeat      TEXT NOT NULL DEFAULT 'never',
    skips       TEXT NOT NULL DEFAULT '[]',   -- dates of a repeating event deleted one by one
    alert_min   INTEGER,                      -- minutes before the start, NULL = no alert
    notified_at TEXT,                         -- start of the last occurrence notified
    created_at  TEXT NOT NULL
);

-- To-do lists (the to-dos themselves are life_reminders rows, so the Life page shows them too)
CREATE TABLE IF NOT EXISTS agenda_lists (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    color      TEXT NOT NULL,
    position   INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

-- Réglages page (core/settings.py): linked accounts (iCloud, Google, CalDAV, iCal link…). `data` holds what the
-- provider needs (login, tokens); the database stays on the server, never in a repository.
CREATE TABLE IF NOT EXISTS accounts (
    id         TEXT PRIMARY KEY,   -- icloud | google | caldav-<n> | ics-<n>
    provider   TEXT NOT NULL,
    label      TEXT NOT NULL,
    data       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

-- Two-way calendars (core/sync.py): each Eterland event of a two-way calendar and its copy in iCloud/Google.
-- event_id becomes NULL when the event is deleted in Eterland: the next sync deletes the copy, then the row.
CREATE TABLE IF NOT EXISTS agenda_links (
    id          INTEGER PRIMARY KEY,
    calendar_id INTEGER NOT NULL REFERENCES agenda_calendars(id) ON DELETE CASCADE,
    event_id    INTEGER REFERENCES agenda_events(id) ON DELETE SET NULL,
    uid         TEXT NOT NULL,
    href        TEXT NOT NULL DEFAULT '',
    etag        TEXT NOT NULL DEFAULT '',
    local_hash  TEXT NOT NULL DEFAULT '',
    synced_at   TEXT NOT NULL,
    UNIQUE (calendar_id, uid)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    actor  TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);
"""

OPEN_STATUSES = ("pending", "sent")


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")  # core and the MCP server share the database
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Columns added after a database was created (SQLite has no ADD COLUMN IF NOT EXISTS)."""
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(meals)")}
        for name in ("fat_g", "carbs_g"):   # macros of a meal, NULL when the estimate did not give them
            if name not in columns:
                self.conn.execute(f"ALTER TABLE meals ADD COLUMN {name} REAL")
        if "photo" not in columns:          # Nutrition page: file name of the meal's photo (<data>/photos/meals)
            self.conn.execute("ALTER TABLE meals ADD COLUMN photo TEXT")
        # Salle page: the workout note, and per exercise its catalog id, superset group and note
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(workouts)")}
        if "note" not in columns:
            self.conn.execute("ALTER TABLE workouts ADD COLUMN note TEXT")
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(workout_sets)")}
        for name, kind in (("exercise_ref", "TEXT"), ("superset", "INTEGER"), ("exercise_note", "TEXT")):
            if name not in columns:
                self.conn.execute(f"ALTER TABLE workout_sets ADD COLUMN {name} {kind}")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workout_sets_ref ON workout_sets (exercise_ref)")
        # Calendrier page: a Life reminder became a full to-do (list, due date and time, repeat, urgent)
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(life_reminders)")}
        for name, kind in (("list_id", "INTEGER"), ("notes", "TEXT NOT NULL DEFAULT ''"), ("due_date", "TEXT"),
                           ("due_time", "TEXT"), ("urgent", "INTEGER NOT NULL DEFAULT 0"),
                           ("repeat", "TEXT NOT NULL DEFAULT 'never'"), ("notified_at", "TEXT"),
                           ("position", "INTEGER NOT NULL DEFAULT 0"),
                           ("priority", "TEXT NOT NULL DEFAULT 'normal'"), ("notify", "INTEGER NOT NULL DEFAULT 1")):
            if name not in columns:
                self.conn.execute(f"ALTER TABLE life_reminders ADD COLUMN {name} {kind}")
        # Réglages page: which account a calendar comes from, its id there, and how it syncs
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(agenda_calendars)")}
        for name, kind in (("account", "TEXT"), ("remote_id", "TEXT"), ("sync_mode", "TEXT NOT NULL DEFAULT 'read'")):
            if name not in columns:
                self.conn.execute(f"ALTER TABLE agenda_calendars ADD COLUMN {name} {kind}")
        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(agenda_events)")}
        if "updated_at" not in columns:
            self.conn.execute("ALTER TABLE agenda_events ADD COLUMN updated_at TEXT")

    # ------------------------------------------------------------------ config overrides
    def config_overrides(self, file: str) -> list[sqlite3.Row]:
        """Overrides of one config file, oldest change first (later changes win)."""
        return self.conn.execute("SELECT path, value, change_id FROM config_overrides WHERE file = ? "
                                 "ORDER BY change_id, path", (file,)).fetchall()

    def config_override(self, file: str, path: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT value, change_id FROM config_overrides WHERE file = ? AND path = ?",
                                 (file, path)).fetchone()

    def set_config_override(self, file: str, path: str, value: str | None, change_id: int) -> None:
        self.conn.execute(
            "INSERT INTO config_overrides (file, path, value, change_id) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(file, path) DO UPDATE SET value = excluded.value, change_id = excluded.change_id",
            (file, path, value, change_id))

    def drop_config_override(self, file: str, path: str) -> None:
        self.conn.execute("DELETE FROM config_overrides WHERE file = ? AND path = ?", (file, path))

    def add_config_change(self, now: datetime, summary: str, ops: str) -> int:
        cursor = self.conn.execute(
            "INSERT INTO config_changes (created_at, status, summary, ops) VALUES (?, 'proposed', ?, ?)",
            (now.isoformat(timespec="seconds"), summary, ops))
        return cursor.lastrowid

    def config_change(self, change_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM config_changes WHERE id = ?", (change_id,)).fetchone()

    def config_changes(self, limit: int = 20) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM config_changes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def update_config_change(self, change_id: int, **fields) -> None:
        cols = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(f"UPDATE config_changes SET {cols} WHERE id = ?", (*fields.values(), change_id))

    # ------------------------------------------------------------------ audit
    def audit(self, now: datetime, actor: str, action: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO audit_log (ts, actor, action, detail) VALUES (?, ?, ?, ?)",
            (now.isoformat(), actor, action, detail),
        )

    # ------------------------------------------------------------------ state
    def get_state(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_state(self, key: str, value: str | None) -> None:
        self.conn.execute(
            "INSERT INTO state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # ------------------------------------------------------------------ modules
    def module_overrides(self) -> dict[str, bool]:
        rows = self.conn.execute("SELECT module, enabled FROM module_overrides").fetchall()
        return {row["module"]: bool(row["enabled"]) for row in rows}

    def set_module_override(self, module: str, enabled: bool) -> None:
        self.conn.execute(
            "INSERT INTO module_overrides (module, enabled) VALUES (?, ?) "
            "ON CONFLICT(module) DO UPDATE SET enabled = excluded.enabled",
            (module, int(enabled)),
        )

    # ------------------------------------------------------------------ day items
    def insert_item(self, item: dict) -> bool:
        cursor = self.conn.execute(
            """INSERT OR IGNORE INTO day_items
               (date, reminder_id, module, label, text, channel, expects, retry,
                due_at, next_at, status)
               VALUES (:date, :reminder_id, :module, :label, :text, :channel, :expects,
                       :retry, :due_at, :next_at, :status)""",
            item,
        )
        return cursor.rowcount == 1

    def open_items(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM day_items WHERE status IN (?, ?) ORDER BY next_at, id", OPEN_STATUSES
        ).fetchall()

    def items_for_date(self, date: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM day_items WHERE date = ? ORDER BY due_at, id", (date,)
        ).fetchall()

    def items_for_message(self, message_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM day_items WHERE tg_message_id = ? ORDER BY id", (message_id,)
        ).fetchall()

    def item(self, item_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM day_items WHERE id = ?", (item_id,)).fetchone()

    def update_item(self, item_id: int, **fields) -> None:
        if not fields:
            return
        columns = ", ".join(f"{name} = :{name}" for name in fields)
        self.conn.execute(f"UPDATE day_items SET {columns} WHERE id = :id", {**fields, "id": item_id})

    def resolve(self, item_id: int, status: str, now: datetime) -> None:
        self.update_item(item_id, status=status, resolved_at=now.isoformat())

    def open_weight_item(self, date: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM day_items WHERE date = ? AND expects = 'weight' AND status IN (?, ?) "
            "ORDER BY due_at LIMIT 1",
            (date, *OPEN_STATUSES),
        ).fetchone()

    # ------------------------------------------------------------------ calendar snapshot
    def replace_events(self, first: date, last: date, events: list[Event]) -> None:
        """Replace the snapshot for [first, last] in one transaction."""
        with self.conn:
            self.conn.execute("BEGIN")
            self.conn.execute("DELETE FROM events WHERE date BETWEEN ? AND ?",
                              (first.isoformat(), last.isoformat()))
            self.conn.executemany(
                "INSERT INTO events (date, uid, calendar, title, start, end, location, all_day, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(e.start.date().isoformat(), e.uid, e.calendar, e.title, e.start.isoformat(),
                  e.end.isoformat(), e.location, int(e.all_day), e.source)
                 for e in events if first <= e.start.date() <= last],
            )

    def events_for_date(self, day: date) -> list[Event]:
        rows = self.conn.execute("SELECT * FROM events WHERE date = ? ORDER BY start", (day.isoformat(),)).fetchall()
        return [Event(uid=r["uid"], calendar=r["calendar"], title=r["title"],
                      start=datetime.fromisoformat(r["start"]), end=datetime.fromisoformat(r["end"]),
                      location=r["location"], all_day=bool(r["all_day"]), source=r["source"]) for r in rows]

    def events_between(self, first: date, last: date, calendar: str) -> list[Event]:
        rows = self.conn.execute(
            "SELECT * FROM events WHERE date BETWEEN ? AND ? AND calendar = ? ORDER BY start",
            (first.isoformat(), last.isoformat(), calendar)).fetchall()
        return [Event(uid=r["uid"], calendar=r["calendar"], title=r["title"],
                      start=datetime.fromisoformat(r["start"]), end=datetime.fromisoformat(r["end"]),
                      location=r["location"], all_day=bool(r["all_day"]), source=r["source"]) for r in rows]

    def day_overrides(self, day: date) -> dict[str, str]:
        rows = self.conn.execute("SELECT key, value FROM day_overrides WHERE date = ?", (day.isoformat(),)).fetchall()
        return {r["key"]: r["value"] for r in rows}

    def set_day_override(self, day: date, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO day_overrides (date, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(date, key) DO UPDATE SET value = excluded.value",
            (day.isoformat(), key, value),
        )

    def delete_day_override(self, day: date, key: str) -> None:
        self.conn.execute("DELETE FROM day_overrides WHERE date = ? AND key = ?", (day.isoformat(), key))

    def add_event(self, event: Event) -> None:
        """Make an event created by Eterland visible right away (the next sync rewrites the snapshot)."""
        self.conn.execute(
            "INSERT INTO events (date, uid, calendar, title, start, end, location, all_day, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event.start.date().isoformat(), event.uid, event.calendar, event.title, event.start.isoformat(),
             event.end.isoformat(), event.location, int(event.all_day), event.source))

    def remove_event(self, uid: str) -> None:
        self.conn.execute("DELETE FROM events WHERE uid = ?", (uid,))

    # ------------------------------------------------------------------ weights
    def log_weight(self, date: str, kg: float, now: datetime) -> None:
        self.conn.execute(
            "INSERT INTO weights (date, kg, logged_at) VALUES (?, ?, ?) "
            "ON CONFLICT(date) DO UPDATE SET kg = excluded.kg, logged_at = excluded.logged_at",
            (date, kg, now.isoformat()),
        )

    # ------------------------------------------------------------------ meals
    def log_meal(self, day: str, slot: str, description: str, kcal_low: int, kcal_high: int,
                 protein_g: float, source: str, now: datetime, topup: str | None = None,
                 fat_g: float | None = None, carbs_g: float | None = None) -> int:
        cursor = self.conn.execute(
            "INSERT INTO meals (date, slot, description, kcal_low, kcal_high, protein_g, topup, source, logged_at, "
            "fat_g, carbs_g) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (day, slot, description, kcal_low, kcal_high, protein_g, topup, source, now.isoformat(), fat_g, carbs_g),
        )
        return cursor.lastrowid

    def meals_for_date(self, day: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM meals WHERE date = ? ORDER BY logged_at", (day,)).fetchall()

    def meals_between(self, first: str, last: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM meals WHERE date BETWEEN ? AND ? ORDER BY date, logged_at",
                                 (first, last)).fetchall()

    def set_habit(self, day: str, habit: str, done: bool, now: datetime) -> None:
        self.conn.execute(
            "INSERT INTO habits (date, habit, done, logged_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(date, habit) DO UPDATE SET done = excluded.done, logged_at = excluded.logged_at",
            (day, habit, int(done), now.isoformat()),
        )

    def habits_between(self, first: str, last: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM habits WHERE date BETWEEN ? AND ? ORDER BY date, habit",
                                 (first, last)).fetchall()

    def weights_between(self, first: str, last: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM weights WHERE date BETWEEN ? AND ? ORDER BY date",
                                 (first, last)).fetchall()

    def items_between(self, first: str, last: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM day_items WHERE date BETWEEN ? AND ? ORDER BY due_at",
                                 (first, last)).fetchall()

    def meal(self, meal_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM meals WHERE id = ?", (meal_id,)).fetchone()

    def delete_meal(self, meal_id: int) -> None:
        self.conn.execute("DELETE FROM meals WHERE id = ?", (meal_id,))

    def update_meal(self, meal_id: int, **fields) -> None:
        columns = ", ".join(f"{name} = :{name}" for name in fields)
        self.conn.execute(f"UPDATE meals SET {columns} WHERE id = :id", {**fields, "id": meal_id})

    # ------------------------------------------------------------------ Life page
    def life_marks(self, first: str, last: str | None = None) -> dict[tuple[str, str], str]:
        rows = self.conn.execute("SELECT date, key, value FROM life_marks WHERE date BETWEEN ? AND ?",
                                 (first, last or first)).fetchall()
        return {(r["date"], r["key"]): r["value"] for r in rows}

    def set_life_mark(self, day: str, key: str, value: str | None, now: datetime) -> None:
        if value is None:
            self.conn.execute("DELETE FROM life_marks WHERE date = ? AND key = ?", (day, key))
            return
        self.conn.execute(
            "INSERT INTO life_marks (date, key, value, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(date, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (day, key, value, now.isoformat()))

    def life_reminders(self, done_since: str | None = None) -> list[sqlite3.Row]:
        """Open reminders, plus the ones done since `done_since` (so a tick stays visible that day)."""
        return self.conn.execute(
            "SELECT * FROM life_reminders WHERE done_at IS NULL OR done_at >= ? ORDER BY done_at IS NOT NULL, id",
            (done_since or "9999",)).fetchall()

    def add_life_reminder(self, text: str, now: datetime) -> int:
        return self.conn.execute("INSERT INTO life_reminders (text, created_at) VALUES (?, ?)",
                                 (text, now.isoformat())).lastrowid

    def set_life_reminder_done(self, reminder_id: int, done: bool, now: datetime) -> bool:
        cursor = self.conn.execute("UPDATE life_reminders SET done_at = ? WHERE id = ?",
                                   (now.isoformat() if done else None, reminder_id))
        return cursor.rowcount > 0

    def delete_life_reminder(self, reminder_id: int) -> bool:
        return self.conn.execute("DELETE FROM life_reminders WHERE id = ?", (reminder_id,)).rowcount > 0

    def events_from(self, first: date, last: date) -> list[Event]:
        rows = self.conn.execute("SELECT * FROM events WHERE date BETWEEN ? AND ? ORDER BY start",
                                 (first.isoformat(), last.isoformat())).fetchall()
        return [Event(uid=r["uid"], calendar=r["calendar"], title=r["title"],
                      start=datetime.fromisoformat(r["start"]), end=datetime.fromisoformat(r["end"]),
                      location=r["location"], all_day=bool(r["all_day"]), source=r["source"]) for r in rows]

    # ------------------------------------------------------------------ workouts
    def upsert_workout(self, workout: dict, now: datetime) -> bool:
        """Insert or refresh a workout and its sets. Returns True if it was not known before.
        A workout logged from CSV or a photo is replaced by the Hevy one starting within 2 minutes."""
        start = workout["start"]
        known = self.conn.execute("SELECT id, updated_at FROM workouts WHERE id = ?", (workout["id"],)).fetchone()
        if known and known["updated_at"] and known["updated_at"] == workout.get("updated_at"):
            return False
        # Same session logged twice (CSV/photo first, Hevy later): the Hevy version wins
        twin = self.conn.execute(
            "SELECT id FROM workouts WHERE id != ? AND date = ? AND ("
            " abs(strftime('%s', start) - strftime('%s', ?)) <= 120"
            " OR (? = 'hevy' AND source != 'hevy' AND session IS NOT NULL AND session = ?))",
            (workout["id"], start.date().isoformat(), start.isoformat(), workout["source"],
             workout.get("session"))).fetchone()
        new = known is None and twin is None
        with self.conn:
            self.conn.execute("BEGIN")
            if twin:
                self.conn.execute("DELETE FROM workouts WHERE id = ?", (twin["id"],))
            self.conn.execute(
                "INSERT INTO workouts (id, date, title, session, start, end, routine_id, source, updated_at, logged_at, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET date = excluded.date, "
                "title = excluded.title, session = excluded.session, start = excluded.start, end = excluded.end, "
                "routine_id = excluded.routine_id, updated_at = excluded.updated_at, note = excluded.note",
                (workout["id"], start.date().isoformat(), workout.get("title") or "Séance", workout.get("session"),
                 start.isoformat(), workout["end"].isoformat() if workout.get("end") else None,
                 workout.get("routine_id"), workout["source"], workout.get("updated_at"), now.isoformat(),
                 workout.get("note") or None))
            self.conn.execute("DELETE FROM workout_sets WHERE workout_id = ?", (workout["id"],))
            for e_idx, exercise in enumerate(workout["exercises"]):
                for s_idx, st in enumerate(exercise["sets"]):
                    self.conn.execute(
                        "INSERT INTO workout_sets (workout_id, exercise_idx, exercise, exercise_key, set_idx, set_type, "
                        "weight_kg, reps, distance_m, duration_s, rpe, exercise_ref, superset, exercise_note) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (workout["id"], e_idx, exercise["title"], exercise.get("key"), s_idx, st.get("type") or "normal",
                         st.get("weight_kg"), st.get("reps"), st.get("distance_m"), st.get("duration_s"), st.get("rpe"),
                         exercise.get("ref"), exercise.get("superset"), exercise.get("note") or None))
        return new

    def delete_workout(self, workout_id: str) -> bool:
        return self.conn.execute("DELETE FROM workouts WHERE id = ?", (workout_id,)).rowcount > 0

    def workout(self, workout_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM workouts WHERE id = ?", (workout_id,)).fetchone()

    def workouts_between(self, first: str, last: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM workouts WHERE date BETWEEN ? AND ? ORDER BY start", (first, last)).fetchall()

    def workout_sets(self, workout_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM workout_sets WHERE workout_id = ? ORDER BY exercise_idx, set_idx", (workout_id,)).fetchall()

    def sets_for(self, workout_id: str, key: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM workout_sets WHERE workout_id = ? AND exercise_key = ? ORDER BY exercise_idx, set_idx",
            (workout_id, key)).fetchall()

    def last_sets(self, key: str, before: str | None = None) -> tuple[str | None, list[sqlite3.Row]]:
        """Sets of the most recent workout containing this exercise (strictly before `before`, a date)."""
        row = self.conn.execute(
            "SELECT w.id, w.date FROM workouts w JOIN workout_sets s ON s.workout_id = w.id "
            "WHERE s.exercise_key = ? AND (? IS NULL OR w.date < ?) ORDER BY w.start DESC LIMIT 1",
            (key, before, before)).fetchone()
        if row is None:
            return self.start_sets(key, before)
        return row["date"], self.sets_for(row["id"], key)

    def start_loads(self) -> dict:
        """Last session of each exercise before the tracking started over (scripts/reset_tracking.py)."""
        return json.loads(self.get_state("start_loads") or "{}")

    def start_sets(self, key: str, before: str | None = None) -> tuple[str | None, list[dict]]:
        """The start loads of an exercise, shaped like the rows of workout_sets."""
        entry = self.start_loads().get(key)
        if not entry or (before and entry["date"] >= before[:10]):
            return None, []
        return entry["date"], [{"set_type": "normal", "weight_kg": s["kg"], "reps": s["reps"], "distance_m": None,
                                "duration_s": s.get("s"), "rpe": None} for s in entry["sets"]]

    def workouts_with_exercise(self, key: str, first: str, last: str) -> list[tuple[str, str]]:
        rows = self.conn.execute(
            "SELECT DISTINCT w.id, w.date, w.start FROM workouts w JOIN workout_sets s ON s.workout_id = w.id "
            "WHERE s.exercise_key = ? AND w.date BETWEEN ? AND ? ORDER BY w.start", (key, first, last)).fetchall()
        return [(r["id"], r["date"]) for r in rows]

    # ------------------------------------------------------------------ backups
    def backup(self, folder: Path, keep: int = 14, stamp: str | None = None) -> Path:
        """Consistent copy of the live database (SQLite online backup), keeping the last `keep` copies."""
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"eterland-{stamp or datetime.now().strftime('%Y%m%d-%H%M')}.db"
        with sqlite3.connect(target) as copy:
            self.conn.backup(copy)
        copies = sorted(folder.glob("eterland-*.db"))
        for old in copies[:-keep]:
            old.unlink()
        return target

"""The video workshop (Atelier des Muses): the queue of videos and the rules that move each one forward.

One row of video_jobs = one video. A worker on the same server (atelier/worker.py, its own Linux user) asks
for the next step, runs the agent, and reports what happened. This module decides everything else: which step
is due, when, how many times it may be tried, and what the result changes. The models never set a state.

    planned -> script -> scripted -> factcheck -> checked -> script_review -> approved -> preview -> voiced
    -> render (draft) -> produced -> critique -> accepted -> final -> ready -> (at the hour) notified -> published

A refused step goes back once or twice (needs_fix: the script, needs_rework: the pictures), then the job is
blocked (script) or held (finished video under the bar: the person decides). When the person turned automatic publishing
on, a ready video goes through "publishing" instead of "notified" (core/atelier_series.py, core/publisher.py).
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import atelier_series, pauses
from .system import _locked

POLE = "Atelier des Muses"
CHIEF = "calliope"         # the agent the person talks to
SCHEMA = """
CREATE TABLE IF NOT EXISTS video_jobs (
    id              INTEGER PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    angle           TEXT NOT NULL DEFAULT '',
    planned_date    TEXT NOT NULL,
    slot            TEXT NOT NULL DEFAULT '',       -- HH:MM, empty = the usual hour
    asap            INTEGER NOT NULL DEFAULT 0,     -- a trial: ignores the hours, not the pauses
    state           TEXT NOT NULL DEFAULT 'planned',
    blocker         TEXT NOT NULL DEFAULT '',
    note            TEXT NOT NULL DEFAULT '',       -- what the next agent must correct
    script_rounds   INTEGER NOT NULL DEFAULT 0,
    rework_rounds   INTEGER NOT NULL DEFAULT 0,
    tries           INTEGER NOT NULL DEFAULT 0,     -- technical failures of the current step
    retry_at        TEXT,
    preview_until   TEXT,
    preview_ok      INTEGER NOT NULL DEFAULT 0,
    forced          INTEGER NOT NULL DEFAULT 0,     -- the person said: publish it all the same
    running_step    TEXT,
    running_since   TEXT,
    score           INTEGER,
    url             TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    published_at    TEXT
);
CREATE TABLE IF NOT EXISTS job_events (
    id         INTEGER PRIMARY KEY,
    job_id     INTEGER NOT NULL REFERENCES video_jobs(id) ON DELETE CASCADE,
    at         TEXT NOT NULL,
    who        TEXT NOT NULL,           -- agent id, "code" or "moi"
    step       TEXT NOT NULL,
    result     TEXT NOT NULL,           -- start | call | ok | fix | hold | fail | block | limit | wait | feedback | info
    text       TEXT NOT NULL DEFAULT '',
    duration_s INTEGER,
    cost_usd   REAL,
    model      TEXT NOT NULL DEFAULT '',
    delivered  INTEGER NOT NULL DEFAULT 1   -- 0 = feedback the worker still has to write in the rules log
);
CREATE INDEX IF NOT EXISTS idx_job_events ON job_events (job_id, id);
CREATE TABLE IF NOT EXISTS agent_notes (
    id      INTEGER PRIMARY KEY,
    at      TEXT NOT NULL,
    agent   TEXT NOT NULL,
    level   TEXT NOT NULL,              -- info | important | urgent
    title   TEXT NOT NULL,
    body    TEXT NOT NULL DEFAULT '',
    key     TEXT NOT NULL DEFAULT '',
    url     TEXT NOT NULL DEFAULT '',
    sent_at TEXT,
    seen    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS music_files (    -- songs sent from the page, until the worker has filed them
    id     INTEGER PRIMARY KEY,
    at     TEXT NOT NULL,
    title  TEXT NOT NULL,
    note   TEXT NOT NULL DEFAULT '',    -- the person's own words: "commence à 2 min 06"
    ext    TEXT NOT NULL,
    state  TEXT NOT NULL DEFAULT 'waiting',     -- waiting | ok | refused
    text   TEXT NOT NULL DEFAULT ''     -- what the workshop measured, or why it refused
);
CREATE TABLE IF NOT EXISTS usage_log (      -- share of the weekly Claude limit read before and after a step
    id      INTEGER PRIMARY KEY,
    at      TEXT NOT NULL,
    job_id  INTEGER REFERENCES video_jobs(id) ON DELETE CASCADE,
    before  REAL NOT NULL,
    after   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS atelier_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# Columns added after the first version (an existing database gets them when Eterland starts).
ADDED = {
    "stopped": "INTEGER NOT NULL DEFAULT 0",    # this video alone is paused, the others go on
    "early": "INTEGER NOT NULL DEFAULT 0",      # made at once, but published on its day like the others
    "own": "INTEGER NOT NULL DEFAULT 0",        # a video made elsewhere and sent from the page
    "source": "TEXT NOT NULL DEFAULT ''",       # own = 1 only: "social" = delivered by the project that makes the videos
    "ext": "TEXT NOT NULL DEFAULT '.mp4'",
    "caption": "TEXT NOT NULL DEFAULT ''",      # the person's text, instead of the agents' publication.md
    "comment": "TEXT NOT NULL DEFAULT ''",
    "follow": "INTEGER NOT NULL DEFAULT 0",     # this one asks the viewers to follow
    "series": "TEXT NOT NULL DEFAULT ''",
    "episode": "INTEGER",
    "remote_id": "TEXT NOT NULL DEFAULT ''",    # its id at the publishing service
    "gone_id": "TEXT NOT NULL DEFAULT ''",      # the id of a post the person deleted from TikTok, before this one
    "pub_tries": "INTEGER NOT NULL DEFAULT 0",
    "pub_round": "INTEGER NOT NULL DEFAULT 0",  # a new number = a new post, not the same one sent again
    "scores": "TEXT NOT NULL DEFAULT ''",       # its marks out of 100, one per part (JSON, see SCORES); the overall one is `score`
    "cleaned": "INTEGER NOT NULL DEFAULT 0",    # 1 = its video must leave the server, 2 = done
}

SCORES = ("script", "hook", "animation", "drawings")

USAGE_ADDED = {"five": "REAL"}      # share of the 5-hour limit taken by this step

# step -> (states it starts from, agent)
STEPS = {
    "script": (("planned", "needs_fix"), "sheherazade"),
    "factcheck": (("scripted",), "clio"),
    "script_review": (("checked",), "momos"),
    "preview": (("approved",), "dedale"),
    "render": (("voiced", "needs_rework"), "dedale"),
    "critique": (("produced",), "momos"),
    "final": (("accepted",), "dedale"),
}
AFTER = {"script": "scripted", "factcheck": "checked", "script_review": "approved", "preview": "voiced",
         "render": "produced", "critique": "accepted", "final": "ready"}
STEP_LABEL = {"script": "Script", "factcheck": "Vérification des faits", "script_review": "Relecture du script",
              "preview": "Voix et personnages", "render": "Animation", "critique": "Critique", "final": "Rendu final",
              "publish_notify": "Heure de publier"}
DONE = ("published", "cancelled")
FINISHED = ("ready", "publishing", "notified", "held", *DONE)     # the video exists: a late hour no longer moves it
LEVELS = ("info", "important", "urgent")

# Who makes the videos (state "maker"). "social": another Claude project makes each one and leaves it in a private
# repository, server/inbox.py brings it here. "": the workshop of this server, with the steps above.
SOCIAL = "social"
MAKERS = {"dedale": (), "pheme": ("publish_notify",)}       # agent -> the steps a pause can stop
LATE_AT = time(20, 0)       # the evening before, a video still missing is announced

# Used until the worker sends the values of atelier-settings.yaml (the one place where they are changed).
DEFAULTS = {
    "slot": "19:30", "script_at": "21:00", "render_at": "00:30", "preview": True, "max_per_day": 1,
    "fix_rounds": 2, "rework_rounds": 2, "music_min": 3, "credits_warn": 5000, "credits_stop": 2500,
    "disk_min_gb": 3, "pin_after_min": 10, "late_after_min": 120, "follow_every": 5, "stats_at": "17:00",
    "ahead_days": 1,
}
MAX_TRIES = 3
SONGS = (".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac")
SONG_MAX = 40_000_000       # bytes
VIDEOS = (".mp4", ".mov")
VIDEO_MAX = 600_000_000
NOTES_PER_DAY = 3
SAME_KEY = timedelta(hours=12)
QUIET = (time(0, 0), time(7, 0))        # only "urgent" rings at night
SECRETS = re.compile(r"(sk_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,}|act\.[\w!.~*-]{8,}|rft\.[\w!.~*-]{8,}"
                     r"|(?i:bearer)\s+\S{8,}|(?i:api[_-]?key|secret|token|password)\s*[=:]\s*\S+)")


class AtelierError(ValueError):
    pass


def slugify(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.lower().replace("œ", "oe").replace("æ", "ae")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-")


def clean(text: str, size: int = 2000) -> str:
    """Never a key in the journal or in a notification, whatever an agent wrote."""
    return SECRETS.sub("[masqué]", str(text or ""))[:size]


class AtelierStore(atelier_series.SeriesMixin):
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA + atelier_series.SCHEMA)
        pauses.ensure(self.conn)
        for table, columns in (("video_jobs", ADDED), ("usage_log", USAGE_ADDED), ("video_stats", atelier_series.STATS_ADDED)):
            have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns.items():
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        self._keep_register()
        self.inbox = path.parent / "atelier-music"
        self.own_videos = path.parent / "atelier-videos"
        self.captures = path.parent / "atelier-stats"

    # ------------------------------------------------------------------ small state
    @_locked
    def get(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM atelier_state WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    @_locked
    def put(self, key: str, value) -> None:
        self.conn.execute("INSERT INTO atelier_state (key, value) VALUES (?, ?) "
                          "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))

    def settings(self) -> dict:
        sent = self.get("settings", {}) or {}
        out = dict(DEFAULTS)
        for key, default in DEFAULTS.items():
            value = sent.get(key)
            if type(value) is type(default):
                out[key] = value
        return out

    # ------------------------------------------------------------------ jobs
    @_locked
    def job(self, job_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise AtelierError("vidéo inconnue")
        return dict(row)

    @_locked
    def jobs(self, done: int = 12) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM video_jobs WHERE state NOT IN ('published', 'cancelled') "
                                 "ORDER BY asap DESC, planned_date, id").fetchall()
        old = self.conn.execute("SELECT * FROM video_jobs WHERE state = 'published' ORDER BY published_at DESC "
                                "LIMIT ?", (done,)).fetchall()
        return [dict(r) for r in (*rows, *old)]

    @_locked
    def events(self, job_id: int) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM job_events WHERE job_id = ? ORDER BY id", (job_id,))]

    @_locked
    def log(self, job_id: int, now: datetime, who: str, step: str, result: str, text: str = "", **extra) -> None:
        self.conn.execute(
            "INSERT INTO job_events (job_id, at, who, step, result, text, duration_s, cost_usd, model, delivered) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, now.isoformat(timespec="seconds"), who, step, result, clean(text), extra.get("duration_s"),
             extra.get("cost_usd"), extra.get("model") or "", int(extra.get("delivered", 1))))

    def _set(self, job_id: int, now: datetime, **values) -> None:
        values["updated_at"] = now.isoformat(timespec="seconds")
        cols = ", ".join(f"{k} = ?" for k in values)
        self.conn.execute(f"UPDATE video_jobs SET {cols} WHERE id = ?", (*values.values(), job_id))

    def _taken(self, day: str, but: int = 0) -> bool:
        """The day already has its videos (trials do not count)."""
        n = self.conn.execute("SELECT COUNT(*) FROM video_jobs WHERE planned_date = ? AND asap = 0 AND id != ? "
                              "AND state != 'cancelled'", (day, but)).fetchone()[0]
        return n >= max(1, self.settings()["max_per_day"])

    def _free_day(self, day: date, but: int = 0) -> date:
        while self._taken(day.isoformat(), but):
            day += timedelta(days=1)
        return day

    @_locked
    def add(self, title: str, now: datetime, angle: str = "", day: date | None = None, slot: str = "",
            asap: bool = False, own: bool = False, ext: str = ".mp4", series: str = "", story: int = 0,
            again: bool = False, source: str = "") -> dict:
        """asap alone: a trial, outside the calendar. asap with a day: made at once, published that day.
        story: the line of the register it comes from. again: the person wants a story already told."""
        title = " ".join(title.split())
        slug = slugify(title)
        if not slug:
            raise AtelierError("donne un sujet")
        if slot:
            time.fromisoformat(slot)
        if day is not None and day < now.date():
            raise AtelierError("cette date est passée")
        twin = None if story or own or again else self.told(title)
        if twin:
            raise AtelierError(f"déjà racontée : « {twin} »")
        base, n = slug, 2
        while self.conn.execute("SELECT 1 FROM video_jobs WHERE slug = ?", (slug,)).fetchone():
            slug, n = f"{base}-{n}", n + 1
        early, asap = bool(asap and day), bool(asap and not day)
        if asap:
            day = now.date()
        elif day is None:
            first = now.date() + timedelta(days=1)
            day = self._free_day(first if own else max(first, self.auto_from() or first))
        elif self._taken(day.isoformat()):
            # a day asked by the person comes first: a story of a series that has not started makes room
            room = self.conn.execute("SELECT id FROM video_jobs WHERE planned_date = ? AND series != '' AND state = 'planned' "
                                     "AND running_step IS NULL ORDER BY id DESC LIMIT 1", (day.isoformat(),)).fetchone()
            if room is None or series:
                raise AtelierError("ce jour a déjà ses vidéos")
            self.move(room["id"], now, day + timedelta(days=1), "code")
        at = now.isoformat(timespec="seconds")
        cur = self.conn.execute(
            "INSERT INTO video_jobs (slug, title, angle, planned_date, slot, asap, early, own, ext, series, source, state, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, title[:140], angle.strip()[:2000], day.isoformat(), slot, int(asap), int(early), int(own), ext, series, source,
             "ready" if own else "planned", at, at))
        self.log(cur.lastrowid, now, "pheme" if source else "moi", "planned", "info",
                 "Reçue et vérifiée" if source else "Vidéo ajoutée" if own else "Sujet validé")
        if story:
            self.conn.execute("UPDATE stories SET job_id = ? WHERE id = ?", (cur.lastrowid, story))
        self._keep_register()
        return self.job(cur.lastrowid)

    def outside(self) -> bool:
        """The videos are made in another project, not by the workshop of this server."""
        return self.get("maker") == SOCIAL

    def auto_from(self) -> date | None:
        """Videos planned before this day are not started by the clock (None: no such day)."""
        if self.outside():
            return None
        value = self.get("auto_from")
        return date.fromisoformat(value) if value else None

    @_locked
    def texts(self, job_id: int, now: datetime, caption: str, comment: str) -> dict:
        self.job(job_id)
        self._set(job_id, now, caption=caption.strip()[:4000], comment=comment.strip()[:1000])
        return self.job(job_id)

    @_locked
    def rate(self, job_id: int, now: datetime, given: object) -> None:
        """Marks given while the video was made. One that is missing or not a number from 0 to 100 stays unknown."""
        given = given if isinstance(given, dict) else {}
        marks = {k: round(v) for k in ("overall", *SCORES)
                 if isinstance(v := given.get(k), (int, float)) and not isinstance(v, bool) and 0 <= v <= 100}
        if marks:
            overall = marks.pop("overall", None)
            self._set(job_id, now, score=overall, scores=json.dumps(marks) if marks else "")

    def _asks_to_follow(self, job: dict) -> bool:
        """One video in N, counted on the videos the agents wrote."""
        every = self.settings()["follow_every"]
        numbered = [s["id"] for s in self.series() if s.get("numbered", True)]
        if every < 1 or job["series"] in numbered:          # an episode already invites to follow for the next one
            return False
        rows = self.conn.execute("SELECT follow FROM video_jobs WHERE own = 0 AND id != ? AND state != 'cancelled' "
                                 f"AND series NOT IN ({', '.join('?' * len(numbered))}) AND EXISTS "
                                 "(SELECT 1 FROM job_events e WHERE e.job_id = video_jobs.id AND e.step = 'script') "
                                 "ORDER BY id DESC LIMIT ?", (job["id"], *numbered, every - 1)).fetchall()
        return len(rows) == every - 1 and not any(r["follow"] for r in rows)

    def hour_of(self, job: dict) -> str:
        return job["slot"] or self._window(job) or self.settings()["slot"]

    def slot_at(self, job: dict, tz) -> datetime:
        return datetime.combine(date.fromisoformat(job["planned_date"]),
                                time.fromisoformat(self.hour_of(job)), tzinfo=tz)

    # ------------------------------------------------------------------ what is due
    def _early(self, job: dict, step: str, now: datetime) -> str:
        """Why this step must still wait for its hour ('' = it can start)."""
        s, day, at_once = self.settings(), date.fromisoformat(job["planned_date"]), job["asap"] or job["early"]
        if job["stopped"]:
            return "en pause"
        if job["retry_at"] and now < datetime.fromisoformat(job["retry_at"]):
            return "nouvel essai plus tard"
        ahead = timedelta(days=max(1, s["ahead_days"]))
        if step == "render" and job["state"] == "voiced":
            if job["preview_until"] and not job["preview_ok"] and now < datetime.fromisoformat(job["preview_until"]):
                return "aperçu en attente de ta réponse"
            night = datetime.combine(day - ahead + timedelta(days=1), time.fromisoformat(s["render_at"]), tzinfo=now.tzinfo)
            if not at_once and not job["preview_ok"] and now < night:
                return "rendu cette nuit"
        first = self.auto_from()
        if not at_once and first and day < first:
            return f"production automatique à partir du {first:%d/%m}"
        if not at_once and now < datetime.combine(day - ahead, time.fromisoformat(s["script_at"]),
                                                      tzinfo=now.tzinfo):
            return "commence la veille" if ahead.days == 1 else f"commence le {day - ahead:%d/%m}"
        return ""

    def _missing(self, job: dict, step: str) -> tuple[str, str, str, str] | None:
        """Something outside is short: (key, level, title, body)."""
        s, health = self.settings(), self.get("health", {}) or {}
        music, credits, disk = health.get("music"), health.get("credits_left"), health.get("disk_free_gb")
        if step == "script" and not (job["asap"] or job["early"]) and music is not None and music < s["music_min"]:
            return ("music", "important", "Il manque des musiques",
                    f"{music} morceau(x) utilisable(s) sur {s['music_min']} : aucune nouvelle vidéo ne démarre.")
        if step == "preview" and credits is not None and credits < s["credits_stop"]:
            return ("credits", "urgent", "Crédits ElevenLabs épuisés",
                    f"Il reste {credits} crédits : la voix n'est pas lancée.")
        if step in ("preview", "render") and disk is not None and disk < s["disk_min_gb"]:
            return ("disk", "urgent", "Disque plein", f"Il reste {disk} Go : le rendu n'est pas lancé.")
        return None

    @_locked
    def waiting(self, job: dict, now: datetime) -> str:
        """One sentence for the page: what this video is waiting for."""
        step = next((k for k, (states, _) in STEPS.items() if job["state"] in states), None)
        if job["running_step"] or step is None:
            return ""
        stop = pauses.find(self.conn, now, pole=POLE, agent=STEPS[step][1], step=step)
        if stop:
            return "en pause"
        if self._limited(now):
            return "limite d'usage de Claude atteinte"
        if step == "script" and self.outside():
            return "sa fabrication dans Eterland Social"
        short = self._missing(job, step)
        return self._early(job, step, now) or (short[2] if short else "")

    def _limited(self, now: datetime) -> bool:
        until = self.get("limit_until")
        return bool(until) and now < datetime.fromisoformat(until)

    @_locked
    def claim(self, now: datetime, runs_today=None, caps: dict | None = None) -> dict | None:
        """The next step to run, marked as running; None when there is nothing to do now.
        One step at a time: the server has little memory. A step left running by a stopped worker starts again."""
        left = self.conn.execute("SELECT * FROM video_jobs WHERE running_step IS NOT NULL").fetchone()
        if left:
            self.log(left["id"], now, "code", left["running_step"], "info", "Repris après un arrêt")
            self._set(left["id"], now, running_step=None, running_since=None)
        if self._limited(now):
            return None
        for job in self.jobs(0):
            step = next((k for k, (states, _) in STEPS.items() if job["state"] in states), None)
            if step is None or step == "script" and self.outside() or self._early(job, step, now):
                continue
            agent = STEPS[step][1]
            if pauses.find(self.conn, now, pole=POLE, agent=agent, step=step):
                continue
            short = self._missing(job, step)
            if short:
                self.note("code", short[1], short[2], short[3], short[0], now, planned=True)
                continue
            cap = (caps or {}).get(agent)
            if cap and runs_today and runs_today(agent) >= cap:
                self.note("code", "important", "Limite du jour atteinte",
                          f"{agent} a déjà travaillé {cap} fois aujourd'hui.", f"cap:{agent}", now, planned=True)
                continue
            if job["state"] == "planned" and self._asks_to_follow(job):
                self._set(job["id"], now, follow=1)
            self._set(job["id"], now, running_step=step, running_since=now.isoformat(timespec="seconds"))
            self.log(job["id"], now, agent, step, "start")
            return {**self.job(job["id"]), "step": step, "agent": agent}
        return None

    # ------------------------------------------------------------------ results
    @_locked
    def finish(self, job_id: int, step: str, result: str, now: datetime, text: str = "", score: int | None = None,
               retry_at: datetime | None = None, **extra) -> dict:
        """ok: next state. fix: send back with `text` as the corrections. hold: not good enough, the person decides.
        fail: a technical error, tried again. block: the agent says it cannot go on. limit: the Claude plan is used up until retry_at. wait: stopped halfway
        by a pause, goes on later from where it was."""
        job = self.job(job_id)
        if job["running_step"] != step:
            raise AtelierError("cette étape n'est plus en cours")
        s, text, agent = self.settings(), clean(text), STEPS[step][1]
        self.log(job_id, now, agent, step, result, text, **extra)
        new = {"running_step": None, "running_since": None, "retry_at": None}
        if score is not None:
            new["score"] = max(0, min(100, int(score)))
        if result == "wait":
            pass
        elif result == "limit":
            until = retry_at or now + timedelta(hours=1)
            self.put("limit_until", until.isoformat(timespec="minutes"))
            self.note("code", "urgent", "Limite Claude atteinte",
                      f"« {job['title']} » reprendra vers {until:%H:%M}.", "limit", now, planned=True)
        elif result == "fail":
            new["tries"] = job["tries"] + 1
            if new["tries"] >= MAX_TRIES:
                new |= {"state": "blocked", "blocker": f"{STEP_LABEL[step]} : {text[:200] or 'échec'}"}
            else:
                new["retry_at"] = (now + timedelta(minutes=10 * new["tries"])).isoformat(timespec="seconds")
        elif result == "block":
            new |= {"state": "blocked", "blocker": f"{STEP_LABEL[step]} : {text[:300] or 'bloqué'}"}
        elif result == "fix" and step in ("factcheck", "script_review"):
            new |= {"tries": 0, "note": text, "script_rounds": job["script_rounds"] + 1, "state": "needs_fix"}
            if new["script_rounds"] > s["fix_rounds"]:
                new |= {"state": "blocked", "blocker": f"{STEP_LABEL[step]} : encore refusé après {s['fix_rounds']} corrections"}
        elif result == "hold" and step == "final":
            new |= {"tries": 0, "note": text, "state": "held"}
        elif result in ("fix", "hold") and step == "critique":
            new |= {"tries": 0, "note": text, "rework_rounds": job["rework_rounds"] + 1, "state": "needs_rework"}
            if result == "hold" or new["rework_rounds"] > s["rework_rounds"]:
                new["state"] = "held"
        elif result == "ok":
            new |= {"tries": 0, "note": "", "blocker": "", "state": AFTER[step]}
            if step == "preview":
                night = datetime.combine(date.fromisoformat(job["planned_date"]) - timedelta(days=max(1, s["ahead_days"]) - 1),
                                         time.fromisoformat(s["render_at"]), tzinfo=now.tzinfo)
                until = now + timedelta(hours=2) if job["asap"] or job["early"] else max(night, now + timedelta(minutes=30))
                new |= {"preview_ok": 0, "preview_until": until.isoformat(timespec="minutes") if s["preview"] else None}
        else:
            raise AtelierError(f"résultat inattendu : {result} pour {step}")
        self._set(job_id, now, **new)
        self._tell(self.job(job_id), step, now)
        return self.job(job_id)

    def _tell(self, job: dict, step: str, now: datetime) -> None:
        url, title = f"/#studio?v={job['id']}", job["title"]
        if job["state"] == "voiced" and step == "preview" and job["preview_until"]:
            until = datetime.fromisoformat(job["preview_until"])
            self.note("dedale", "info", f"Aperçu : {title}", f"Écoute la voix et regarde les personnages. Sans réponse "
                      f"avant {until:%H:%M}, je continue.", f"preview:{job['id']}:{now:%d%H%M}", now, url, planned=True)
        elif job["state"] == "blocked":
            self.note("code", "important", f"Vidéo bloquée : {title}", job["blocker"], f"blocked:{job['id']}", now, url, planned=True)
        elif job["state"] == "held":
            self.note("momos", "important", f"À toi de décider : {title}",
                      f"Note {job['score'] if job['score'] is not None else '?'}/100. Publier quand même ou refaire ?",
                      f"held:{job['id']}:{now:%d%H}", now, url, planned=True)

    @_locked
    def call(self, job_id: int, agent: str, task: str, now: datetime, ok: bool, text: str = "", **extra) -> None:
        """One run of one agent inside a step (a step may take several), for the timeline and the real cost."""
        job = self.job(job_id)
        if agent not in {a for _, a in STEPS.values()} or not job["running_step"]:
            raise AtelierError("appel inattendu")
        self.log(job_id, now, agent, job["running_step"], "call", f"{task}{'' if ok else ' : ' + (text or 'échec')}", **extra)

    @_locked
    def must_stop(self, now: datetime) -> bool:
        """Asked between two runs of a step: has a pause been set since it started?"""
        row = self.conn.execute("SELECT running_step, stopped FROM video_jobs WHERE running_step IS NOT NULL").fetchone()
        return bool(row) and bool(row[1]) or bool(row) and pauses.find(self.conn, now, pole=POLE, agent=STEPS[row[0]][1], step=row[0]) is not None

    # ------------------------------------------------------------------ the person's answers
    @_locked
    def preview_answer(self, job_id: int, now: datetime, ok: bool, text: str = "") -> dict:
        job = self.job(job_id)
        if job["state"] != "voiced" or job["running_step"]:
            raise AtelierError("l'animation a déjà commencé" if job["running_step"] else "pas d'aperçu en attente")
        if ok:
            self._set(job_id, now, preview_ok=1)
            self.log(job_id, now, "moi", "preview", "info", "Aperçu validé")
        else:
            if not text.strip():
                raise AtelierError("dis ce qu'il faut corriger")
            self._set(job_id, now, state="approved", note=clean(text), preview_until=None)
            self.log(job_id, now, "moi", "preview", "feedback", text, delivered=0)
        return self.job(job_id)

    @_locked
    def feedback(self, job_id: int, now: datetime, text: str, redo: bool = False) -> dict:
        job = self.job(job_id)
        if not text.strip():
            raise AtelierError("écris ton retour")
        if redo:
            if job["own"]:
                raise AtelierError("cette vidéo vient de toi, les agents ne peuvent pas la refaire")
            if job["state"] not in ("ready", "held", "notified"):
                raise AtelierError("cette vidéo n'est pas finie, elle ne peut pas être refaite")
            self._set(job_id, now, state="needs_rework", note=clean(text), rework_rounds=0, tries=0, forced=0)
        self.log(job_id, now, "moi", "critique", "feedback", text, delivered=0)
        return self.job(job_id)

    @_locked
    def launch(self, job_id: int, now: datetime) -> dict:
        """Lancer maintenant: made at once, still published on its day."""
        job = self.job(job_id)
        if job["state"] != "planned" or job["running_step"]:
            raise AtelierError("cette vidéo est déjà commencée")
        if self.outside():
            raise AtelierError("les vidéos se font dans Eterland Social : demande-la là-bas")
        self._set(job_id, now, early=1)
        self.log(job_id, now, "moi", "planned", "info", "Lancée tout de suite")
        return self.job(job_id)

    @_locked
    def hold(self, job_id: int, now: datetime) -> dict:
        """Pauses this video alone: it keeps what is done and lets the others go on."""
        job = self.job(job_id)
        if job["own"] or not any(job["state"] in states for states, _ in STEPS.values()):
            raise AtelierError("cette vidéo n'est pas en fabrication")
        if not job["stopped"]:
            self._set(job_id, now, stopped=1)
            self.log(job_id, now, "moi", job["state"], "info", "Mise en pause")
        return self.job(job_id)

    @_locked
    def resume(self, job_id: int, now: datetime) -> dict:
        if self.job(job_id)["stopped"]:
            self._set(job_id, now, stopped=0)
            self.log(job_id, now, "moi", self.job(job_id)["state"], "info", "Reprise")
        return self.job(job_id)

    @_locked
    def accept(self, job_id: int, now: datetime) -> dict:
        """Publier quand même: a held video goes to its final render, whatever the measures say."""
        if self.job(job_id)["state"] != "held":
            raise AtelierError("cette vidéo n'attend pas de décision")
        self._set(job_id, now, state="accepted", forced=1, tries=0)
        self.log(job_id, now, "moi", "critique", "info", "Accepté malgré les réserves")
        return self.job(job_id)

    @_locked
    def retry(self, job_id: int, now: datetime) -> dict:
        """A blocked video starts again from the last good step."""
        job = self.job(job_id)
        if job["state"] != "blocked":
            raise AtelierError("cette vidéo n'est pas bloquée")
        last = self.conn.execute("SELECT step, result FROM job_events WHERE job_id = ? AND result IN ('fix', 'fail', 'block') "
                                 "ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
        step = last["step"] if last else "script"
        state = "needs_fix" if last and last["result"] == "fix" else STEPS[step][0][0]
        if step == "render" and job["rework_rounds"]:
            state = "needs_rework"
        self._set(job_id, now, state=state, blocker="", tries=0, retry_at=None, script_rounds=0)
        self.log(job_id, now, "moi", step, "info", "Relancé")
        return self.job(job_id)

    @_locked
    def move(self, job_id: int, now: datetime, day: date | None = None, who: str = "moi", why: str = "", slot: str = "") -> dict:
        """Décaler: this video to `day` (default: the day after); the next ones move on only if they collide.
        slot: the hour asked by the person; alone, the day stays the same."""
        job = self.job(job_id)
        if job["state"] in (*DONE, "publishing"):
            raise AtelierError("cette vidéo part ou est déjà partie")
        if slot:
            same_day = day is None or day.isoformat() == job["planned_date"]
            self._ahead(day or date.fromisoformat(job["planned_date"]), slot, now)
            self._set(job_id, now, slot=slot)
            if same_day and not job["asap"]:
                self._set(job_id, now, state="ready" if job["state"] == "notified" else job["state"])
                self.log(job_id, now, who, "planned", "info", why or f"Sortie à {slot.replace(':', ' h ')}")
                return self.job(job_id)
            day = day or date.fromisoformat(job["planned_date"])
            why = why or f"Décalée au {day:%d/%m} à {slot.replace(':', ' h ')}"
        given = day is not None
        day = day or max(date.fromisoformat(job["planned_date"]), now.date()) + timedelta(days=1)
        if day < now.date():
            raise AtelierError("cette date est passée")
        if job["asap"] and given:               # a trial that gets a day: it is published like the others
            self._set(job_id, now, asap=0, early=1)
            job = self.job(job_id)
        while True:
            self._set(job["id"], now, planned_date=day.isoformat())
            self.log(job["id"], now, who, "planned", "info", why or f"Décalée au {day:%d/%m}")
            same = job["series"] and self.conn.execute(
                "SELECT 1 FROM video_jobs WHERE planned_date = ? AND id != ? AND series = ? AND state NOT IN ('published', 'cancelled')",
                (day.isoformat(), job["id"], job["series"])).fetchone()
            other = self.conn.execute(
                "SELECT * FROM video_jobs WHERE planned_date = ? AND id != ? AND asap = 0 "
                "AND state NOT IN ('published', 'cancelled') ORDER BY series != ?, id LIMIT 1",
                (day.isoformat(), job["id"], job["series"])).fetchone()
            if other is None or job["asap"] or not (same or self._taken(day.isoformat(), job["id"])):
                break
            job, day, who, why = dict(other), day + timedelta(days=1), "code", ""
        if self.job(job_id)["state"] == "notified":
            self._set(job_id, now, state="ready")
        for s in self.series():
            self._number(s["id"])
        return self.job(job_id)

    @staticmethod
    def _ahead(day: date, slot: str, now: datetime) -> None:
        if datetime.combine(day, time.fromisoformat(slot), tzinfo=now.tzinfo) <= now:
            raise AtelierError("cette heure est déjà passée")

    @_locked
    def repost(self, job_id: int, now: datetime, day: date | None, slot: str) -> dict:
        """The person deleted this video from TikTok: it goes out again, as a new post, with new figures."""
        job, day = self.job(job_id), day or now.date()
        if job["state"] != "published":
            raise AtelierError("cette vidéo n'est pas publiée")
        if job["cleaned"]:
            raise AtelierError("son fichier n'est plus sur le serveur")
        if not slot:
            raise AtelierError("donne une heure")
        self._ahead(day, slot, now)
        if self._taken(day.isoformat(), job_id):
            raise AtelierError("ce jour a déjà ses vidéos")
        self.conn.execute("DELETE FROM video_stats WHERE job_id = ?", (job_id,))
        self._set(job_id, now, state="ready", planned_date=day.isoformat(), slot=slot, asap=0, stopped=0, url="", published_at=None,
                  gone_id=job["remote_id"] or job["gone_id"], remote_id="", retry_at=None, pub_tries=0, pub_round=job["pub_round"] + 1)
        self.log(job_id, now, "moi", "planned", "info", f"Supprimée de TikTok, republiée le {day:%d/%m} à {slot.replace(':', ' h ')}")
        return self.job(job_id)

    @_locked
    def cancel(self, job_id: int, now: datetime) -> dict:
        job = self.job(job_id)
        if job["state"] in (*DONE, "publishing"):
            raise AtelierError("cette vidéo part ou est déjà partie")
        if job["running_step"]:
            raise AtelierError("une étape est en cours : mets l'agent en pause ou attends sa fin")
        self._set(job_id, now, state="cancelled")
        self.log(job_id, now, "moi", "planned", "info", "Annulée")
        return self.job(job_id)

    @_locked
    def published(self, job_id: int, now: datetime, url: str = "", who: str = "moi") -> dict:
        """Online: the person says so (they published it themselves), or the publishing service does ("code")."""
        if self.job(job_id)["state"] not in ("ready", "notified", "publishing"):
            raise AtelierError("cette vidéo n'est pas prête")
        if url and not re.match(r"https://([a-z]+\.)?tiktok\.com/", url):
            raise AtelierError("lien TikTok attendu")
        self._set(job_id, now, state="published", published_at=now.isoformat(timespec="seconds"), url=url[:300])
        self.log(job_id, now, who, "publish_notify", "ok", "Publiée")
        return self.job(job_id)

    @_locked
    def keep_url(self, job_id: int, now: datetime, url: str) -> None:
        """The link of a video already online, when it came late."""
        if re.match(r"https://([a-z]+\.)?tiktok\.com/", url or ""):
            self._set(job_id, now, url=url[:300])

    # ------------------------------------------------------------------ the clock (once a minute)
    @_locked
    def tick(self, now: datetime) -> None:
        s = self.settings()
        for p in pauses.pop_ended(self.conn, now):
            self.note("code", "info", "Pause terminée", f"{p['target'].capitalize()} reprend.", f"resume:{p['target']}",
                      now, planned=True)
        stopped = pauses.find(self.conn, now, pole=POLE, agent="pheme", step="publish_notify")
        week = f"{now:%G-%V}"
        # videos made elsewhere are reviewed over there, on Sunday night (server/weekly.py)
        if not self.outside() and now.weekday() == 6 and now.time() >= time.fromisoformat(s["stats_at"]) \
                and self.get("stats_week") != week and self.conn.execute("SELECT 1 FROM video_jobs WHERE state = 'published' LIMIT 1").fetchone():
            if self.stats(now - timedelta(days=7)):         # read by the code: Calliope draws the conclusions alone
                self.put("review_due", week)
                self.put("stats_week", week)
            else:
                self.once(f"stats:{week}", "info", "Tes stats de la semaine", "Envoie tes captures de TikTok Studio : Calliope "
                          "en tire ce qui marche pour les prochaines vidéos.", now, "/#studio?stats=1")
        self.fill(now)
        auto = self.auto_publish()
        for job in self.jobs(5):
            url, at = f"/#studio?v={job['id']}", self.slot_at(job, now.tzinfo)
            if job["state"] == "published":
                since = now - datetime.fromisoformat(job["published_at"])
                if not job["remote_id"] and timedelta(minutes=s["pin_after_min"]) <= since < timedelta(hours=6):
                    self.once(f"pin:{job['id']}", "info", "Épingle le commentaire des sources",
                              f"Le texte de « {job['title']} » est prêt à copier.", now, url)
            elif stopped or job["asap"] and job["state"] != "ready":
                continue
            elif job["state"] == "ready" and auto and not job["asap"]:
                if now >= at:
                    self.publish_due(job, now, at)
            elif job["state"] == "ready" and (job["asap"] or now >= at):
                self._set(job["id"], now, state="notified")
                self.log(job["id"], now, "code", "publish_notify", "info", "Notification envoyée")
                self.once(f"slot:{job['id']}:{job['planned_date']}", "info",
                          f"C'est l'heure de publier « {job['title']} »" if not job["asap"] else f"Vidéo prête : {job['title']}",
                          "La vidéo, la légende et les réglages à vérifier sont dans le Studio.", now, url)
            elif job["state"] == "notified" and not job["asap"] and at + timedelta(minutes=s["late_after_min"]) <= now < at + timedelta(hours=6):
                self.once(f"late:{job['id']}:{job['planned_date']}", "info", f"Pas encore publiée : {job['title']}",
                          "Appuie sur Publié si c'est fait, ou décale-la.", now, url)
            elif job["state"] not in FINISHED and now >= at:
                paused = job["stopped"] or pauses.find(self.conn, now, pole=POLE)
                self.move(job["id"], now, who="code", why="Pas prête à l'heure, décalée d'un jour")
                first = self.auto_from()
                idle = job["state"] == "planned" and not job["early"] and first and date.fromisoformat(job["planned_date"]) < first
                if not paused and not idle:         # nobody was supposed to make it yet: nothing to say
                    self.note("code", "important", f"Vidéo décalée : {job['title']}",
                              job["blocker"] or "Elle n'était pas prête à l'heure. Les suivantes gardent leur ordre.",
                              f"late:{job['id']}", now, url, planned=True)

    # ------------------------------------------------------------------ notifications of the agents
    @_locked
    def once(self, key: str, level: str, title: str, body: str, now: datetime, url: str = "") -> None:
        if not self.conn.execute("SELECT 1 FROM agent_notes WHERE key = ?", (key,)).fetchone():
            self.note("code", level, title, body, key, now, url, planned=True)

    @_locked
    def note(self, agent: str, level: str, title: str, body: str, key: str, now: datetime, url: str = "/#studio",
             planned: bool = False) -> bool:
        """Queues a notification. planned: decided by the code, so not counted in the agent's three a day.
        The same key is never sent twice in 12 hours."""
        if level not in LEVELS or not title.strip():
            return False
        key = key or slugify(title)
        since = (now - SAME_KEY).isoformat(timespec="seconds")
        if self.conn.execute("SELECT 1 FROM agent_notes WHERE key = ? AND at > ?", (key, since)).fetchone():
            return False
        if not planned:
            n = self.conn.execute("SELECT COUNT(*) FROM agent_notes WHERE agent = ? AND at >= ? AND key LIKE 'agent:%'",
                                  (agent, now.date().isoformat())).fetchone()[0]
            if n >= NOTES_PER_DAY:
                return False
        self.conn.execute("INSERT INTO agent_notes (at, agent, level, title, body, key, url) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (now.isoformat(timespec="seconds"), agent, level, clean(title, 120), clean(body, 240), key, url))
        return True

    def agent_note(self, agent: str, level: str, title: str, body: str, key: str, now: datetime, url: str) -> bool:
        return self.note(agent, level, title, body, f"agent:{agent}:{slugify(key or title)}", now, url)

    @_locked
    def to_send(self, now: datetime) -> list[dict]:
        """Notes to push now, marked as sent. At night the others wait for the morning, except planned previews."""
        quiet = QUIET[0] <= now.time() < QUIET[1]
        rows = [dict(r) for r in self.conn.execute("SELECT * FROM agent_notes WHERE sent_at IS NULL ORDER BY id")
                if not quiet or r["level"] == "urgent" or r["key"].startswith("preview:")]
        for r in rows:
            self.conn.execute("UPDATE agent_notes SET sent_at = ? WHERE id = ?", (now.isoformat(timespec="seconds"), r["id"]))
        return rows

    @_locked
    def open_notes(self) -> list[dict]:
        """What needs the person, for the top of the page."""
        return [dict(r) for r in self.conn.execute("SELECT * FROM agent_notes WHERE seen = 0 AND level != 'info' "
                                                   "ORDER BY id DESC LIMIT 6")]

    @_locked
    def seen(self, note_id: int) -> None:
        self.conn.execute("UPDATE agent_notes SET seen = 1 WHERE id = ?", (note_id,))

    # ------------------------------------------------------------------ the weekly limit of the Claude plan
    @_locked
    def usage(self, now: datetime, before: dict | None, after: dict | None, job_id: int | None = None) -> None:
        """Readings {"week": %, "five": %, "resets": text} around a step. The difference is this step's share:
        the plan only gives whole percents and counts everything the person does meanwhile, so it is an estimate."""
        if after and isinstance(after.get("week"), (int, float)):
            keep = {k: after[k] for k in ("week", "five", "resets", "five_resets") if isinstance(after.get(k), (int, float, str))}
            self.put("usage", {**keep, "at": now.isoformat(timespec="seconds")})
            if job_id and before and isinstance(before.get("week"), (int, float)) and before.get("resets") == after.get("resets") \
                    and after["week"] >= before["week"]:
                was, left = before.get("five"), after.get("five")
                five = None
                if isinstance(was, (int, float)) and isinstance(left, (int, float)):
                    # a new 5-hour window during the step starts from zero: at least what it already holds
                    five = left - was if left >= was else left
                self.conn.execute("INSERT INTO usage_log (at, job_id, before, after, five) VALUES (?, ?, ?, ?, ?)",
                                  (now.isoformat(timespec="seconds"), job_id, before["week"], after["week"], five))

    @_locked
    def usage_view(self, now: datetime) -> dict:
        since = (now - timedelta(days=7)).isoformat(timespec="seconds")
        week = self.conn.execute("SELECT SUM(after - before) FROM usage_log WHERE at >= ?", (since,)).fetchone()[0]
        rows = self.conn.execute("SELECT SUM(u.after - u.before) AS n FROM usage_log u JOIN video_jobs j ON j.id = u.job_id "
                                 "WHERE j.state IN ('ready', 'notified', 'published') GROUP BY j.id").fetchall()
        return {**(self.get("usage", {}) or {}), "studio_7d": None if week is None else round(week, 1),
                "per_video": round(sum(r["n"] for r in rows) / len(rows), 1) if rows else None, "videos": len(rows)}

    @_locked
    def usage_five(self, job_id: int) -> float | None:
        n = self.conn.execute("SELECT SUM(five) FROM usage_log WHERE job_id = ?", (job_id,)).fetchone()[0]
        return None if n is None else round(n, 1)

    @_locked
    def usage_of(self, job_id: int) -> float | None:
        n = self.conn.execute("SELECT SUM(after - before) FROM usage_log WHERE job_id = ?", (job_id,)).fetchone()[0]
        return None if n is None else round(n, 1)

    # ------------------------------------------------------------------ songs sent by the person
    def song_path(self, song: dict) -> Path:
        return self.inbox / f"{song['id']}{song['ext']}"

    @_locked
    def add_song(self, now: datetime, name: str, data: bytes, title: str = "", note: str = "") -> dict:
        stem, ext = Path(name).stem, Path(name).suffix.lower()
        if ext not in SONGS:
            raise AtelierError("envoie un fichier audio (mp3, m4a, wav, ogg ou flac)")
        if not 10_000 < len(data) <= SONG_MAX:
            raise AtelierError("fichier vide ou de plus de 40 Mo")
        title = " ".join((title or stem.replace("_", " ")).split())[:140]
        if not slugify(title):
            raise AtelierError("donne un titre")
        if self.conn.execute("SELECT COUNT(*) FROM music_files WHERE state = 'waiting'").fetchone()[0] >= 10:
            raise AtelierError("10 morceaux attendent déjà d'être analysés")
        cur = self.conn.execute("INSERT INTO music_files (at, title, note, ext) VALUES (?, ?, ?, ?)",
                                (now.isoformat(timespec="seconds"), title, " ".join(note.split())[:200], ext))
        song = self.song(cur.lastrowid)
        try:
            self.inbox.mkdir(parents=True, exist_ok=True)
            self.song_path(song).write_bytes(data)
        except OSError:
            self.conn.execute("DELETE FROM music_files WHERE id = ?", (song["id"],))
            raise
        return song

    @_locked
    def song(self, song_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM music_files WHERE id = ?", (song_id,)).fetchone()
        if row is None:
            raise AtelierError("morceau inconnu")
        return dict(row)

    @_locked
    def songs(self, waiting: bool = False) -> list[dict]:
        where = "WHERE state = 'waiting' ORDER BY id" if waiting else "ORDER BY id DESC LIMIT 12"
        return [dict(r) for r in self.conn.execute(f"SELECT * FROM music_files {where}")]

    @_locked
    def song_filed(self, song_id: int, now: datetime, usable: bool, text: str) -> None:
        song = self.song(song_id)
        self.conn.execute("UPDATE music_files SET state = ?, text = ? WHERE id = ?",
                          ("ok" if usable else "refused", clean(text, 300), song_id))
        self.song_path(song).unlink(missing_ok=True)
        if not usable:
            self.note("code", "info", f"Morceau refusé : {song['title']}", text, f"song:{song_id}", now, planned=True)

    # ------------------------------------------------------------------ the worker's news
    @_locked
    def heartbeat(self, now: datetime, health: dict, settings: dict | None = None, library: list | None = None) -> list[dict]:
        """Keeps the worker's measures and settings; returns the feedback it must write in the rules log."""
        keep = {k: health.get(k) for k in ("credits_left", "credits_limit", "credits_reset", "music", "disk_free_gb")
                if isinstance(health.get(k), (int, float, str))}
        self.put("health", {**(self.get("health", {}) or {}), **keep, "at": now.isoformat(timespec="seconds")})
        if settings is not None:
            self.put("settings", {k: v for k, v in settings.items() if k in DEFAULTS})
        if library is not None:
            self.put("library", library[:200])
        s, left = self.settings(), keep.get("credits_left")
        if left is not None and left < s["credits_warn"]:
            self.note("code", "important" if left >= s["credits_stop"] else "urgent", "Crédits ElevenLabs bas",
                      f"Il reste {left} crédits.", "credits", now, planned=True)
        if keep.get("music") is not None and keep["music"] < s["music_min"]:
            self.once(f"music:{keep['music']}", "important", "Il manque des musiques",
                      f"{keep['music']} morceau(x) utilisable(s) sur {s['music_min']}.", now, "/#studio")
        rows = self.conn.execute("SELECT e.id, e.at, e.text, j.slug, j.title FROM job_events e JOIN video_jobs j "
                                 "ON j.id = e.job_id WHERE e.delivered = 0 ORDER BY e.id").fetchall()
        return [dict(r) for r in rows]

    @_locked
    def old_slugs(self, now: datetime) -> list[str]:
        """Published more than a week ago: the worker may delete their working files."""
        edge = (now - timedelta(days=7)).isoformat(timespec="seconds")
        return [r["slug"] for r in self.conn.execute("SELECT slug FROM video_jobs WHERE state = 'published' AND own = 0 "
                                                     "AND published_at < ? ORDER BY published_at DESC LIMIT 60", (edge,))]

    @_locked
    def feedback_written(self, ids: list[int]) -> None:
        self.conn.executemany("UPDATE job_events SET delivered = 1 WHERE id = ?", [(int(i),) for i in ids])

    @_locked
    def cost(self, since: datetime) -> float:
        row = self.conn.execute("SELECT SUM(cost_usd) FROM job_events WHERE at >= ?", (since.isoformat(timespec="seconds"),))
        return round(row.fetchone()[0] or 0, 2)

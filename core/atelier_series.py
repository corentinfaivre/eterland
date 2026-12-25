"""Series, the register of stories already told, publishing states, figures and housekeeping of the video workshop.

A series is an ordered list of stories with its own place in the day (a window: the minute changes every day). It is
numbered (episodes that announce the next one) or a plain reserve of independent stories.
The queue always holds the next days; this module takes the following story by itself. The same table is the
register: a story told once, here or elsewhere, is refused the second time.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, time, timedelta

from .system import _locked

SCHEMA = """
CREATE TABLE IF NOT EXISTS stories (
    id      INTEGER PRIMARY KEY,
    series  TEXT NOT NULL DEFAULT '',
    title   TEXT NOT NULL,
    angle   TEXT NOT NULL DEFAULT '',
    job_id  INTEGER REFERENCES video_jobs(id) ON DELETE SET NULL,
    made    INTEGER NOT NULL DEFAULT 0,     -- told before Eterland, or outside it
    at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS video_stats (    -- one reading a day; the figures are totals since the publication
    job_id   INTEGER NOT NULL REFERENCES video_jobs(id) ON DELETE CASCADE,
    day      TEXT NOT NULL,
    views    INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saves INTEGER, follows INTEGER,
    avg_s    REAL,                          -- seconds watched on average
    full     REAL,                          -- share of viewers who saw the end, 0 to 1
    PRIMARY KEY (job_id, day)
);
"""
STATS_ADDED = {"at": "TEXT"}           # hour of the last reading of the day (null before this column existed)
FIGURES = ("views", "likes", "comments", "shares", "saves", "follows", "avg_s", "full")
AHEAD = 7                               # days of the queue filled from the series
PUBLISH_TRIES = 4
TOO_LATE = timedelta(hours=5)           # after its hour, a video waits for the next day rather than the night
EMPTY_WORDS = frozenset(
    "les des une aux que qui quoi sur par son ses est pas ont fut car mais dans avec pour sans sous vers chez entre contre "
    "comme quand cette leur elle elles ils nous vous tout tous toute toutes plus moins roi reine dieu dieux homme femme fils "
    "fille histoire legende mythe recit mort vie naissance premier premiere dernier derniere grand grande vrai vraie "
    "the".split())
SAME = {"hercule": "heracles", "ulysse": "odysseus", "jupiter": "zeus", "neptune": "poseidon", "venus": "aphrodite",
        "minerve": "athena", "pluton": "hades", "proserpine": "persephone"}


class SeriesMixin:
    """Methods of AtelierStore (core/atelier.py)."""

    # ------------------------------------------------------------------ the register
    def _words(self, title: str) -> frozenset:
        from .atelier import slugify
        return frozenset(SAME.get(w, w) for w in slugify(title).split("-") if (len(w) > 2 or w.isdigit()) and w not in EMPTY_WORDS)

    @_locked
    def told(self, title: str, but_story: int = 0) -> str | None:
        """The story already told (or planned) that this title repeats, if any."""
        words = self._words(title)
        if not words:
            return None
        for r in self.conn.execute("SELECT s.id, s.title FROM stories s LEFT JOIN video_jobs j ON j.id = s.job_id "
                                   "WHERE j.id IS NULL OR j.state != 'cancelled'"):
            other = self._words(r["title"])
            if r["id"] != but_story and other and (words <= other or other <= words):
                return r["title"]
        return None

    @_locked
    def register(self) -> list[dict]:
        """Every story already told or in the making, the latest first."""
        return [dict(r) for r in self.conn.execute(
            "SELECT s.id, s.title, s.series, s.made, j.id AS job_id, j.state, j.episode, j.url, "
            "COALESCE(j.published_at, j.planned_date, s.at) AS day FROM stories s LEFT JOIN video_jobs j ON j.id = s.job_id "
            "WHERE s.made = 1 OR (j.id IS NOT NULL AND j.state != 'cancelled') ORDER BY day DESC, s.id DESC")]

    @_locked
    def add_story(self, title: str, now: datetime, series: str = "", angle: str = "", made: bool = False,
                  again: bool = False) -> dict:
        from .atelier import AtelierError
        title = " ".join(title.split())[:140]
        if not self._words(title) and not again:
            raise AtelierError("donne un titre plus précis")
        if series and series not in {s["id"] for s in self.series()}:
            raise AtelierError("série inconnue")
        if not series and not made:
            raise AtelierError("choisis une série")
        twin = None if again else self.told(title)
        if twin:
            raise AtelierError(f"déjà racontée : « {twin} »")
        cur = self.conn.execute("INSERT INTO stories (series, title, angle, made, at) VALUES (?, ?, ?, ?, ?)",
                                (series, title, angle.strip()[:2000], int(made), now.isoformat(timespec="seconds")))
        return {"id": cur.lastrowid, "title": title}

    @_locked
    def drop_story(self, story_id: int) -> None:
        from .atelier import AtelierError
        if not self.conn.execute("DELETE FROM stories WHERE id = ? AND job_id IS NULL", (story_id,)).rowcount:
            raise AtelierError("cette histoire est déjà dans le calendrier")

    def _keep_register(self) -> None:
        """Videos added before the register existed."""
        self.conn.execute("INSERT INTO stories (title, angle, job_id, at) SELECT title, angle, id, created_at FROM video_jobs "
                          "WHERE id NOT IN (SELECT job_id FROM stories WHERE job_id IS NOT NULL)")

    # ------------------------------------------------------------------ the series
    def series(self) -> list[dict]:
        """[{"id", "name", "from": "12:00", "to": "13:30", "numbered": True}], in the order of the day."""
        return sorted(self.get("series", []) or [], key=lambda s: s["from"])

    @_locked
    def set_series(self, series_id: str, name: str = "", start: str = "", end: str = "",
                   numbered: bool | None = None) -> dict:
        from .atelier import AtelierError, slugify
        every = {s["id"]: s for s in self.series()}
        key = slugify(series_id)
        one = dict(every.get(key) or {"id": key, "name": "", "from": "", "to": "", "numbered": True})
        one["numbered"] = one.get("numbered", True) if numbered is None else numbered
        one |= {k: v for k, v in (("name", " ".join(name.split())[:60]), ("from", start), ("to", end)) if v}
        if not key or not one["name"]:
            raise AtelierError("donne un nom à la série")
        for hour in (one["from"], one["to"]):
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour):
                raise AtelierError("heures attendues, par exemple 12:00 et 13:30")
        if one["from"] >= one["to"]:
            raise AtelierError("la fin de la tranche doit venir après son début")
        self.put("series", list((every | {key: one}).values()))
        return one

    def _window(self, job: dict) -> str:
        """The minute of this video: anywhere in the window of its series, always the same for the same day."""
        one = next((s for s in self.series() if s["id"] == job["series"]), None)
        if one is None:
            return ""
        first, last = (int(t[:2]) * 60 + int(t[3:]) for t in (one["from"], one["to"]))
        pick = int(hashlib.sha256(f"{one['id']}:{job['planned_date']}".encode()).hexdigest(), 16)
        minute = first + pick % (last - first + 1)
        return f"{minute // 60:02d}:{minute % 60:02d}"

    @_locked
    def to_tell(self, series_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT id, title, angle FROM stories WHERE series = ? AND job_id IS NULL "
                                                   "AND made = 0 ORDER BY id", (series_id,))]

    @_locked
    def fill(self, now: datetime) -> None:
        """Puts the next stories of every series in the calendar, one a day each, never before one already planned."""
        first = max(now.date() + timedelta(days=1), self.auto_from() or date.min)
        for s in self.series():
            last = self.conn.execute("SELECT MAX(planned_date) FROM video_jobs WHERE series = ? AND state != 'cancelled'",
                                     (s["id"],)).fetchone()[0]
            day = max(first, date.fromisoformat(last) + timedelta(days=1)) if last else first
            waiting = self.to_tell(s["id"])
            while waiting and day <= now.date() + timedelta(days=AHEAD):
                if not self._taken(day.isoformat()):
                    self.add(waiting[0]["title"], now, waiting[0]["angle"], day, series=s["id"], story=waiting.pop(0)["id"])
                day += timedelta(days=1)
            if last and len(waiting) < 3:
                self.once(f"series:{s['id']}:{last[:7]}", "info", f"Série bientôt finie : {s['name']}",
                          "Calliope peut te proposer la suite.", now, "/#studio?chat=1")
            self._number(s["id"])

    @_locked
    def follow_up(self, job_id: int, before: dict | None) -> None:
        """A video made elsewhere takes the place of the one that was planned, in its series and in the register. Made for an
        earlier day, it leaves a hole: the next stories of the series move up by one place."""
        if before is None:
            job = self.job(job_id)
            story = self.conn.execute("SELECT id, series FROM stories WHERE title = ? AND series != '' AND job_id IS NULL AND made = 0",
                                      (job["title"],)).fetchone()
            if story:
                self.conn.execute("UPDATE video_jobs SET series = ? WHERE id = ?", (story["series"], job_id))
                self.conn.execute("DELETE FROM stories WHERE job_id = ?", (job_id,))
                self.conn.execute("UPDATE stories SET job_id = ? WHERE id = ?", (job_id, story["id"]))
            return
        self.conn.execute("UPDATE video_jobs SET series = ?, episode = ? WHERE id = ?", (before["series"], before["episode"], job_id))
        if self.conn.execute("SELECT 1 FROM stories WHERE job_id = ?", (before["id"],)).fetchone():
            self.conn.execute("DELETE FROM stories WHERE job_id = ?", (job_id,))
            self.conn.execute("UPDATE stories SET job_id = ? WHERE job_id = ?", (job_id, before["id"]))
        hole = before["planned_date"]
        if not before["series"] or before["state"] != "planned" or self.job(job_id)["planned_date"] >= hole:
            return
        for j in self.conn.execute("SELECT id, planned_date FROM video_jobs WHERE series = ? AND state = 'planned' AND running_step IS NULL "
                                   "AND stopped = 0 AND planned_date > ? ORDER BY planned_date, id", (before["series"], hole)).fetchall():
            self.conn.execute("UPDATE video_jobs SET planned_date = ? WHERE id = ?", (hole, j["id"]))
            hole = j["planned_date"]

    def _number(self, series_id: str) -> None:
        """Episodes follow the calendar. A number already said in a script no longer changes."""
        if not next((s.get("numbered", True) for s in self.series() if s["id"] == series_id), False):
            return
        n = 0
        for r in self.conn.execute("SELECT id, episode, state, running_step FROM video_jobs WHERE series = ? AND state != "
                                   "'cancelled' ORDER BY planned_date, id", (series_id,)).fetchall():
            fixed = r["episode"] and (r["state"] != "planned" or r["running_step"])
            n = r["episode"] if fixed else n + 1
            if n != r["episode"]:
                self.conn.execute("UPDATE video_jobs SET episode = ? WHERE id = ?", (n, r["id"]))

    @_locked
    def series_brief(self, job: dict) -> dict | None:
        """What the agents must know to link this video to the others of its series."""
        one = next((s for s in self.series() if s["id"] == job["series"]), None)
        if one is None or not one.get("numbered", True):
            return None
        rows = self.conn.execute("SELECT title, episode, planned_date FROM video_jobs WHERE series = ? AND state != 'cancelled' "
                                 "ORDER BY planned_date, id", (one["id"],)).fetchall()
        after = [r["title"] for r in rows if r["planned_date"] > job["planned_date"]] + [t["title"] for t in self.to_tell(one["id"])]
        return {"name": one["name"], "episode": job["episode"], "before": [r["title"] for r in rows
                if r["planned_date"] < job["planned_date"]][-5:], "next": after[0] if after else None}

    # ------------------------------------------------------------------ publishing
    def auto_publish(self) -> bool:
        return bool(self.get("auto_publish", False))

    @_locked
    def publish_due(self, job: dict, now: datetime, at: datetime) -> None:
        """The hour of a ready video, when publishing is automatic. The service does the sending (server/atelier.py)."""
        if now > at + TOO_LATE:
            self.move(job["id"], now, who="code", why="Heure passée, publiée le lendemain")
            return
        sent = self.conn.execute("SELECT COUNT(*) FROM video_jobs WHERE state = 'publishing' OR (state = 'published' AND "
                                 "published_at >= ?)", (now.date().isoformat(),)).fetchone()[0]
        if sent < max(1, self.settings()["max_per_day"]):       # a mistake in the calendar must not flood the account
            self._set(job["id"], now, state="publishing", pub_tries=0, retry_at=None)
            self.log(job["id"], now, "code", "publish_notify", "info", "Publication automatique lancée")

    @_locked
    def publishing(self, now: datetime) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM video_jobs WHERE state = 'publishing' ORDER BY id").fetchall()
        return [dict(r) for r in rows if not r["retry_at"] or now >= datetime.fromisoformat(r["retry_at"])]

    @_locked
    def sent(self, job_id: int, now: datetime, remote_id: str) -> None:
        self._set(job_id, now, remote_id=remote_id[:80], retry_at=None)
        self.log(job_id, now, "code", "publish_notify", "info", "Envoyée à TikTok, en attente de sa réponse")

    @_locked
    def publish_failed(self, job_id: int, now: datetime, why: str, again: bool, refused: bool = False) -> None:
        """again: worth another try. refused: the service is sure that nothing went online, so the next try is a new
        post; otherwise the same key is sent again and the service recognises it."""
        from .atelier import clean
        job, why = self.job(job_id), clean(why, 200)
        tries = job["pub_tries"] + 1
        self.log(job_id, now, "code", "publish_notify", "fail", why)
        new = {"pub_tries": tries}
        if refused:
            new |= {"remote_id": "", "pub_round": job["pub_round"] + 1}
        if again and tries < PUBLISH_TRIES:
            self._set(job_id, now, **new, retry_at=(now + timedelta(minutes=10 * tries)).isoformat(timespec="seconds"))
            return
        self._set(job_id, now, **new, state="notified", retry_at=None)
        self.note("code", "urgent", f"Publication impossible : {job['title']}",
                  f"{why}. Regarde d'abord si elle est sur TikTok, sinon publie-la depuis le Studio.",
                  f"publish:{job_id}:{now:%d%H}", now, f"/#studio?v={job_id}", planned=True)

    # ------------------------------------------------------------------ figures
    @_locked
    def measured(self, now: datetime, days: int = 30) -> list[dict]:
        """Published videos whose figures can still be read."""
        since = (now - timedelta(days=days)).isoformat(timespec="seconds")
        return [dict(r) for r in self.conn.execute("SELECT * FROM video_jobs WHERE state = 'published' AND published_at >= ? "
                                                   "AND (remote_id != '' OR url != '') ORDER BY published_at", (since,))]

    @_locked
    def save_stats(self, job_id: int, now: datetime, figures: dict) -> None:
        got = [figures.get(k) if isinstance(figures.get(k), (int, float)) else None for k in FIGURES]
        if any(v is not None for v in got):     # a figure missing today keeps the value read earlier the same day
            sets = ", ".join(f"{k} = COALESCE(excluded.{k}, {k})" for k in FIGURES)
            self.conn.execute(f"INSERT INTO video_stats (job_id, day, at, {', '.join(FIGURES)}) VALUES (?, ?, ?{', ?' * len(FIGURES)}) "
                              f"ON CONFLICT(job_id, day) DO UPDATE SET at = excluded.at, {sets}",
                              (job_id, now.date().isoformat(), now.isoformat(timespec="seconds"), *got))

    @_locked
    def stats(self, since: datetime | None = None) -> list[dict]:
        """The latest figure known of each kind, for each video."""
        out = []
        for j in self.conn.execute("SELECT id, title, series, episode, follow, score, scores, published_at FROM video_jobs WHERE "
                                   "state = 'published' AND published_at >= ? ORDER BY published_at DESC",
                                   (since.isoformat(timespec="seconds") if since else "",)).fetchall():
            rows = self.conn.execute("SELECT * FROM video_stats WHERE job_id = ? ORDER BY day DESC", (j["id"],)).fetchall()
            if rows:
                out.append(dict(j) | {k: next((r[k] for r in rows if r[k] is not None), None) for k in FIGURES})
        return out

    @_locked
    def daily(self, job_id: int) -> list[dict]:
        """Every reading of a video, oldest first: to compare two videos at the same age."""
        return [{k: r[k] for k in ("day", "at", *FIGURES)} for r in
                self.conn.execute("SELECT * FROM video_stats WHERE job_id = ? ORDER BY day", (job_id,))]

    # ------------------------------------------------------------------ files that can leave the server
    @_locked
    def removable(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM video_jobs WHERE state = 'published' AND cleaned = 0 "
                                                   "ORDER BY published_at")]

    @_locked
    def clean_up(self, ids: list[int], now: datetime) -> list[dict]:
        """The person chose to remove these videos from the server. The agents' files are removed by the worker."""
        jobs = [j for j in self.removable() if j["id"] in set(ids)]
        for j in jobs:
            self._set(j["id"], now, cleaned=2 if j["own"] else 1)
            self.log(j["id"], now, "moi", "publish_notify", "info", "Retirée du serveur")
        return jobs

    @_locked
    def to_remove(self) -> list[str]:
        return [r["slug"] for r in self.conn.execute("SELECT slug FROM video_jobs WHERE cleaned = 1")]

    @_locked
    def removed(self, slugs: list[str]) -> None:
        self.conn.executemany("UPDATE video_jobs SET cleaned = 2 WHERE cleaned = 1 AND slug = ?", [(s,) for s in slugs])

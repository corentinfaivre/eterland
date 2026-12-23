"""The Calendrier page: calendars, events, to-dos (reminders), habits and the journal.

Where things live:
- iCloud and the ENT timetable are read into the `events` snapshot (core/calendar_source.py), the same one the
  reminders and the planner use. The page reads a wider window (a month back, six ahead) than the core sync,
  refreshed by `sync_window` when the page is opened. Read-only: nothing is written to iCloud from here.
- Eterland's own calendars ("local") and their events: tables agenda_calendars / agenda_events.
- To-dos are the Life page reminders (life_reminders), grown a list, a due date and time, a repeat and "urgent".
- Habits stay in program.yaml `habits` (the 21:30 review and Coach read them there); the page adds, edits and
  removes them as configuration changes (core/overrides.py), like the Réglages bot does.
- The journal of a day is the Life "note du jour" plus mood, energy, three good things and a highlight
  (life_marks), so the evening review reads what was written.
Pure reads/writes on the database, except `sync_window` (network).
"""
from __future__ import annotations

import json
import logging
import re
import threading
from calendar import monthrange
from datetime import date, datetime, time, timedelta

from . import overrides, review, tracking
from . import settings
from .config import Config
from .db import Database
from .program import Program
from .review import DAY_ABBR, current_day

log = logging.getLogger(__name__)

REPEATS = ("never", "daily", "weekdays", "weekly", "biweekly", "monthly", "yearly")
REPEAT_LABELS = {"never": "Jamais", "daily": "Chaque jour", "weekdays": "En semaine", "weekly": "Chaque semaine",
                 "biweekly": "Toutes les 2 semaines", "monthly": "Chaque mois", "yearly": "Chaque année"}
# Calendar colours: soft enough for Papier light, readable in dark. The page draws them as tints.
COLORS = ("#e8590c", "#5b6ee1", "#15846e", "#c2410c", "#9b5de5", "#d6336c", "#0b7285", "#b08900", "#5c7cfa",
          "#2b8a3e")
DEFAULT_CALENDAR = "Eterland"
DEFAULT_LIST = "Boîte de réception"
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
SLUG = re.compile(r"[^a-z0-9]+")
MAX_OCCURRENCES = 1000
SYNC_KEY = "agenda_synced_at"
SYNC_RANGE_KEY = "agenda_synced_range"
SYNC_EVERY = timedelta(minutes=20)
JOURNAL_KEYS = ("note", "mood", "energy", "gratitude", "highlight")

PROMPTS = (
    "Qu'est-ce qui t'a fait sourire aujourd'hui ?",
    "Un moment où tu t'es senti vraiment concentré ?",
    "Qu'est-ce que tu ferais différemment si tu revivais cette journée ?",
    "Qu'as-tu appris aujourd'hui, même un petit truc ?",
    "Qu'est-ce qui t'a pris de l'énergie ? Et qu'est-ce qui t'en a donné ?",
    "Une chose dont tu es fier cette semaine ?",
    "À qui as-tu pensé aujourd'hui, et pourquoi ?",
    "Qu'est-ce qui te préoccupe en ce moment ? Écris-le pour le poser.",
    "Le meilleur moment de la journée, en une phrase.",
    "Qu'est-ce que tu attends avec impatience ?",
    "Une décision que tu repousses : qu'est-ce qui te bloque ?",
    "Comment ton corps s'est-il senti aujourd'hui ?",
    "Une conversation qui t'a marqué ?",
    "Qu'est-ce que tu veux absolument faire demain ?",
    "Si demain était parfait, à quoi ressemblerait-il ?",
    "Qu'est-ce qui a été plus facile que prévu ?",
    "Un truc que tu as remarqué et que tu ne vois pas d'habitude ?",
    "Ce que tu te dirais il y a un an, en lisant cette page ?",
    "Où en es-tu de tes objectifs du mois ?",
    "Qu'est-ce qui t'a fait perdre du temps ? Ça valait le coup ?",
    "Trois mots pour ta journée.",
)


class AgendaError(ValueError):
    pass


def _clean(text: str | None, limit: int, field: str, required: bool = False) -> str:
    text = (text or "").strip()
    if required and not text:
        raise AgendaError(f"{field} obligatoire")
    if len(text) > limit:
        raise AgendaError(f"{field} trop long ({limit} caractères au plus)")
    return text


def _repeat(value: str | None) -> str:
    value = value or "never"
    if value not in REPEATS:
        raise AgendaError(f"répétition inconnue : {value}")
    return value


def _date(value: str | date | None, field: str = "date") -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise AgendaError(f"{field} invalide (AAAA-MM-JJ)") from None


def _time(value: str | None) -> str | None:
    if not value:
        return None
    if not TIME.match(value):
        raise AgendaError("heure invalide (HH:MM)")
    return value


# ---------------------------------------------------------------------- calendars
def _color_for(name: str, taken: set[str]) -> str:
    free = [c for c in COLORS if c not in taken] or list(COLORS)
    return free[sum(map(ord, name)) % len(free)]


def ensure_calendars(db: Database, config: Config, now: datetime) -> None:
    """A row for every calendar seen in the snapshot, and Eterland's default calendar."""
    known = {r["name"] for r in db.conn.execute("SELECT name FROM agenda_calendars")}
    taken = {r["color"] for r in db.conn.execute("SELECT color FROM agenda_calendars")}
    school = config.settings.calendars.school_calendar
    seen = db.conn.execute("SELECT DISTINCT calendar, source FROM events").fetchall()
    rows = [(r["calendar"], "ent" if r["calendar"] == school else "icloud") for r in seen if r["calendar"]]
    if DEFAULT_CALENDAR not in known:
        rows.insert(0, (DEFAULT_CALENDAR, "local"))
    for name, source in rows:
        if name in known:
            continue
        color = "#5b6ee1" if source == "ent" else "#e8590c" if name == DEFAULT_CALENDAR else _color_for(name, taken)
        taken.add(color)
        known.add(name)
        db.conn.execute("INSERT OR IGNORE INTO agenda_calendars (name, color, source, created_at) VALUES (?, ?, ?, ?)",
                        (name, color, source, now.isoformat()))


def calendars(db: Database) -> list[dict]:
    counts = {r["calendar"]: r["n"] for r in db.conn.execute("SELECT calendar, COUNT(*) AS n FROM events GROUP BY calendar")}
    local = {r["calendar_id"]: r["n"] for r in db.conn.execute(
        "SELECT calendar_id, COUNT(*) AS n FROM agenda_events GROUP BY calendar_id")}
    out = []
    for r in db.conn.execute("SELECT * FROM agenda_calendars ORDER BY source = 'local' DESC, source = 'ent', name"):
        own = _writable(r)
        out.append({"id": r["id"], "name": r["name"], "color": r["color"], "source": r["source"],
                    "hidden": bool(r["hidden"]), "editable": own, "sync_mode": r["sync_mode"], "account": r["account"],
                    "count": local.get(r["id"], 0) if own else counts.get(r["name"], 0)})
    return out


def _writable(row) -> bool:
    """Eterland's own calendars, and iCloud/Google calendars synced both ways (core/sync.py)."""
    return row["source"] == "local" or row["sync_mode"] == "two_way"


READ_ONLY = "ce calendrier est en lecture seule : passe-le en « deux sens » dans Réglages pour l'éditer ici"


def add_calendar(db: Database, name: str, color: str | None, now: datetime) -> dict:
    name = _clean(name, 60, "nom", required=True)
    if db.conn.execute("SELECT 1 FROM agenda_calendars WHERE name = ?", (name,)).fetchone():
        raise AgendaError(f"un calendrier « {name} » existe déjà")
    taken = {r["color"] for r in db.conn.execute("SELECT color FROM agenda_calendars")}
    color = color if color and COLOR.match(color) else _color_for(name, taken)
    cid = db.conn.execute("INSERT INTO agenda_calendars (name, color, source, created_at) VALUES (?, ?, 'local', ?)",
                          (name, color, now.isoformat())).lastrowid
    db.audit(now, "web", "agenda_add_calendar", name)
    return {"id": cid}


def update_calendar(db: Database, cid: int, now: datetime, name: str | None = None, color: str | None = None,
                    hidden: bool | None = None) -> None:
    row = _calendar(db, cid)
    if name is not None:
        if row["source"] != "local":
            raise AgendaError("on ne renomme pas un calendrier iCloud ici")
        name = _clean(name, 60, "nom", required=True)
        other = db.conn.execute("SELECT id FROM agenda_calendars WHERE name = ?", (name,)).fetchone()
        if other and other["id"] != cid:
            raise AgendaError(f"un calendrier « {name} » existe déjà")
        db.conn.execute("UPDATE agenda_calendars SET name = ? WHERE id = ?", (name, cid))
    if color is not None:
        if not COLOR.match(color):
            raise AgendaError("couleur invalide")
        db.conn.execute("UPDATE agenda_calendars SET color = ? WHERE id = ?", (color, cid))
    if hidden is not None:
        db.conn.execute("UPDATE agenda_calendars SET hidden = ? WHERE id = ?", (int(hidden), cid))


def delete_calendar(db: Database, cid: int, now: datetime) -> None:
    row = _calendar(db, cid)
    if row["source"] != "local":
        raise AgendaError("un calendrier iCloud ou de l'ENT ne se supprime pas d'ici : masque-le")
    if db.conn.execute("SELECT COUNT(*) FROM agenda_calendars WHERE source = 'local'").fetchone()[0] <= 1:
        raise AgendaError("garde au moins un calendrier Eterland")
    db.conn.execute("DELETE FROM agenda_events WHERE calendar_id = ?", (cid,))
    db.conn.execute("DELETE FROM agenda_calendars WHERE id = ?", (cid,))
    db.audit(now, "web", "agenda_delete_calendar", row["name"])


def _calendar(db: Database, cid: int):
    row = db.conn.execute("SELECT * FROM agenda_calendars WHERE id = ?", (cid,)).fetchone()
    if row is None:
        raise AgendaError("calendrier inconnu")
    return row


def local_calendar(db: Database, name: str | None) -> int:
    """Id of a local calendar by name (default: the first one), for Coach."""
    if name:
        row = db.conn.execute("SELECT id, source FROM agenda_calendars WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise AgendaError(f"calendrier inconnu : {name}")
        if not _writable(db.conn.execute("SELECT * FROM agenda_calendars WHERE id = ?", (row["id"],)).fetchone()):
            raise AgendaError(f"{name} : {READ_ONLY}")
        return row["id"]
    chosen = settings.get(db, "agenda.default_calendar")
    if chosen:
        row = db.conn.execute("SELECT * FROM agenda_calendars WHERE id = ?", (chosen,)).fetchone()
        if row is not None and _writable(row):
            return row["id"]
    row = db.conn.execute("SELECT id FROM agenda_calendars WHERE source = 'local' ORDER BY id LIMIT 1").fetchone()
    if row is None:
        raise AgendaError("aucun calendrier Eterland")
    return row["id"]


# ---------------------------------------------------------------------- events
def _step(day: date, repeat: str, n: int, first: date) -> date:
    """The n-th occurrence date of a repeat rule starting on `first` (n >= 0)."""
    if repeat == "daily":
        return first + timedelta(days=n)
    if repeat in ("weekly", "biweekly"):
        return first + timedelta(weeks=n * (2 if repeat == "biweekly" else 1))
    if repeat == "monthly":
        m = first.month - 1 + n
        y = first.year + m // 12
        return date(y, m % 12 + 1, min(first.day, monthrange(y, m % 12 + 1)[1]))
    if repeat == "yearly":
        y = first.year + n
        return date(y, first.month, min(first.day, monthrange(y, first.month)[1]))
    raise ValueError(repeat)


def occurrences(start: date, repeat: str, first: date, last: date) -> list[date]:
    """Dates in [first, last] of an event starting on `start` with `repeat`."""
    if repeat == "never":
        return [start] if first <= start <= last else []
    out = []
    if repeat == "weekdays":
        d = max(start, first)
        while d <= last and len(out) < MAX_OCCURRENCES:
            if d.weekday() < 5:
                out.append(d)
            d += timedelta(days=1)
        return out
    # jump close to `first` instead of walking from a start years ago
    n = 0
    if repeat == "daily" and first > start:
        n = (first - start).days
    elif repeat in ("weekly", "biweekly") and first > start:
        n = (first - start).days // (14 if repeat == "biweekly" else 7)
    elif repeat == "monthly" and first > start:
        n = max(0, (first.year - start.year) * 12 + first.month - start.month - 1)
    elif repeat == "yearly" and first > start:
        n = max(0, first.year - start.year - 1)
    while len(out) < MAX_OCCURRENCES:
        d = _step(start, repeat, n, start)
        if d > last:
            break
        if d >= first:
            out.append(d)
        n += 1
    return out


def _local_rows(db: Database):
    return db.conn.execute(
        "SELECT e.*, c.name AS calendar, c.color, c.hidden FROM agenda_events e "
        "JOIN agenda_calendars c ON c.id = e.calendar_id").fetchall()


def _external_meta(db: Database) -> dict[str, dict]:
    return {r["name"]: {"id": r["id"], "color": r["color"], "hidden": bool(r["hidden"]), "source": r["source"]}
            for r in db.conn.execute("SELECT * FROM agenda_calendars")}


def events(db: Database, first: date, last: date, include_hidden: bool = False) -> list[dict]:
    """Every event touching [first, last]: the iCloud/ENT snapshot plus Eterland's own (repeats expanded),
    sorted by start. Hidden calendars are left out unless asked."""
    meta = _external_meta(db)
    mirrored = {(r["name"], r["uid"]) for r in db.conn.execute(
        "SELECT c.name, l.uid FROM agenda_links l JOIN agenda_calendars c ON c.id = l.calendar_id")}
    out = []
    for e in db.events_from(first - timedelta(days=1), last):
        m = meta.get(e.calendar, {"id": None, "color": "#8a8f98", "hidden": False, "source": e.source})
        if m["hidden"] and not include_hidden:
            continue
        if (e.calendar, e.uid) in mirrored:   # two-way calendar: its Eterland copy is listed below
            continue
        if e.end.date() < first and not (e.all_day and e.start.date() >= first):
            continue
        out.append({"id": f"x:{e.uid}:{e.start.date().isoformat()}", "uid": e.uid, "calendar": e.calendar,
                    "calendar_id": m["id"], "color": m["color"], "title": e.title or "(sans titre)",
                    "date": e.start.date().isoformat(), "start": e.start.isoformat(), "end": e.end.isoformat(),
                    "all_day": e.all_day, "location": e.location, "notes": "", "url": "", "repeat": "never",
                    "alert_min": None, "editable": False, "source": m["source"]})
    for r in _local_rows(db):
        if r["hidden"] and not include_hidden:
            continue
        start = datetime.fromisoformat(r["start"])
        end = datetime.fromisoformat(r["end"])
        length = end - start
        skips = set(json.loads(r["skips"] or "[]"))
        for d in occurrences(start.date(), r["repeat"], first - timedelta(days=max(length.days, 0)), last):
            if d.isoformat() in skips:
                continue
            s = datetime.combine(d, start.timetz())
            out.append({"id": f"l:{r['id']}:{d.isoformat()}", "event_id": r["id"], "calendar": r["calendar"],
                        "calendar_id": r["calendar_id"], "color": r["color"], "title": r["title"],
                        "date": d.isoformat(), "start": s.isoformat(), "end": (s + length).isoformat(),
                        "all_day": bool(r["all_day"]), "location": r["location"], "notes": r["notes"],
                        "url": r["url"], "repeat": r["repeat"], "alert_min": r["alert_min"], "editable": True,
                        "source": "local"})
    out.sort(key=lambda e: (e["date"], not e["all_day"], e["start"], e["title"]))
    return out


def _event_times(day: date, start: str | None, end: str | None, all_day: bool, end_day: date | None,
                 tz) -> tuple[datetime, datetime]:
    if all_day:
        begin = datetime.combine(day, time(0, 0), tzinfo=tz)
        finish = datetime.combine((end_day or day) + timedelta(days=1), time(0, 0), tzinfo=tz)
    else:
        begin = datetime.combine(day, time.fromisoformat(_time(start) or "09:00"), tzinfo=tz)
        finish = datetime.combine(end_day or day, time.fromisoformat(_time(end) or "10:00"), tzinfo=tz)
        if finish <= begin:
            if end_day is None or end_day == day:
                finish = begin + timedelta(hours=1)
            else:
                raise AgendaError("la fin est avant le début")
    if finish - begin > timedelta(days=366):
        raise AgendaError("événement trop long")
    return begin, finish


def add_event(db: Database, config: Config, now: datetime, *, title: str, day: str, start: str | None = None,
              end: str | None = None, end_day: str | None = None, all_day: bool = False,
              calendar_id: int | None = None, location: str = "", notes: str = "", url: str = "",
              repeat: str = "never", alert_min: int | None = None, actor: str = "web") -> dict:
    title = _clean(title, 200, "titre", required=True)
    target = _date(day)
    if target is None:
        raise AgendaError("date obligatoire")
    tz = config.settings.timezone
    begin, finish = _event_times(target, start, end, all_day, _date(end_day, "fin"), tz)
    cid = calendar_id or local_calendar(db, None)
    if not _writable(_calendar(db, cid)):
        raise AgendaError(READ_ONLY)
    if alert_min is not None and not 0 <= int(alert_min) <= 7 * 24 * 60:
        raise AgendaError("alerte invalide")
    eid = db.conn.execute(
        "INSERT INTO agenda_events (calendar_id, title, start, end, all_day, location, notes, url, repeat, alert_min, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (cid, title, begin.isoformat(), finish.isoformat(), int(all_day), _clean(location, 200, "lieu"),
         _clean(notes, 4000, "notes"), _clean(url, 500, "lien"), _repeat(repeat), alert_min, now.isoformat(), now.isoformat())).lastrowid
    db.audit(now, actor, "agenda_add_event", f"{title} {begin.isoformat()}")
    return {"id": eid}


def update_event(db: Database, config: Config, now: datetime, event_id: int, **fields) -> None:
    row = db.conn.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise AgendaError("événement inconnu")
    start = datetime.fromisoformat(row["start"])
    end = datetime.fromisoformat(row["end"])
    all_day = fields.get("all_day")
    all_day = bool(row["all_day"]) if all_day is None else bool(all_day)
    day = _date(fields.get("day")) or start.date()
    end_day = _date(fields.get("end_day"), "fin") or ((end - timedelta(days=1)).date() if row["all_day"] else end.date())
    if end_day < day:
        end_day = day
    begin, finish = _event_times(day, fields.get("start") or f"{start:%H:%M}", fields.get("end") or f"{end:%H:%M}",
                                 all_day, end_day, config.settings.timezone)
    values = {"start": begin.isoformat(), "end": finish.isoformat(), "all_day": int(all_day), "notified_at": None,
              "updated_at": now.isoformat()}
    if fields.get("title") is not None:
        values["title"] = _clean(fields["title"], 200, "titre", required=True)
    for key, limit in (("location", 200), ("notes", 4000), ("url", 500)):
        if fields.get(key) is not None:
            values[key] = _clean(fields[key], limit, key)
    if fields.get("repeat") is not None:
        values["repeat"] = _repeat(fields["repeat"])
    if "alert_min" in fields:
        values["alert_min"] = fields["alert_min"]
    if fields.get("calendar_id") is not None:
        if not _writable(_calendar(db, fields["calendar_id"])):
            raise AgendaError(READ_ONLY)
        values["calendar_id"] = fields["calendar_id"]
    columns = ", ".join(f"{k} = :{k}" for k in values)
    db.conn.execute(f"UPDATE agenda_events SET {columns} WHERE id = :id", {**values, "id": event_id})


def delete_event(db: Database, now: datetime, event_id: int, only: str | None = None, actor: str = "web") -> None:
    """Delete an Eterland event; `only` = one date of a repeating event (the others stay)."""
    row = db.conn.execute("SELECT * FROM agenda_events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise AgendaError("événement inconnu")
    if only and row["repeat"] != "never":
        skips = set(json.loads(row["skips"] or "[]")) | {_date(only).isoformat()}
        db.conn.execute("UPDATE agenda_events SET skips = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(sorted(skips)), now.isoformat(), event_id))
    else:
        db.conn.execute("DELETE FROM agenda_events WHERE id = ?", (event_id,))
    db.audit(now, actor, "agenda_delete_event", f"{row['title']} {only or ''}".strip())


# ---------------------------------------------------------------------- iCloud / ENT window for the page
_sync_lock = threading.Lock()


def sync_due(db: Database, now: datetime, first: date, last: date) -> bool:
    at = db.get_state(SYNC_KEY)
    span = db.get_state(SYNC_RANGE_KEY)
    if not at or not span:
        return True
    a, b = span.split("/")
    if first < date.fromisoformat(a) or last > date.fromisoformat(b):
        return True
    return now - datetime.fromisoformat(at) > SYNC_EVERY


def sync_window(db: Database, config: Config, now: datetime, icloud: tuple[str, str] | None = None,
                ent_url: str = "", first: date | None = None, last: date | None = None, lock=None) -> dict:
    """Reads every linked account (Réglages, or iCloud / ENT_ICAL_URL in .env) for a wide window (default: a
    month back, six months ahead) into the events snapshot, and syncs the two-way calendars (core/sync.py).
    The ENT link wins over the iCloud copy of the timetable; an account that fails keeps its last snapshot.
    `icloud` and `ent_url` are kept for old callers: the accounts are read from the database and .env."""
    from . import sync
    first = first or (now.date().replace(day=1) - timedelta(days=31))
    last = last or (now.date() + timedelta(days=190))
    result = sync.sync(db, now, config.settings.timezone, config.settings.calendars.school_calendar, first, last,
                       lock=lock)
    if result.get("at"):
        import contextlib
        with lock or contextlib.nullcontext():
            db.set_state(SYNC_KEY, now.isoformat())
            db.set_state(SYNC_RANGE_KEY, f"{first.isoformat()}/{last.isoformat()}")
            ensure_calendars(db, config, now)
    return result


# ---------------------------------------------------------------------- to-dos (reminders)
def ensure_lists(db: Database, now: datetime) -> None:
    if db.conn.execute("SELECT 1 FROM agenda_lists LIMIT 1").fetchone() is None:
        for i, (name, color) in enumerate(((DEFAULT_LIST, "#5b6ee1"), ("Perso", "#e8590c"), ("IUT", "#15846e"))):
            db.conn.execute("INSERT OR IGNORE INTO agenda_lists (name, color, position, created_at) VALUES (?, ?, ?, ?)",
                            (name, color, i, now.isoformat()))


def lists(db: Database) -> list[dict]:
    first = db.conn.execute("SELECT id FROM agenda_lists ORDER BY position, id LIMIT 1").fetchone()
    inbox = first["id"] if first else None
    counts = {}
    for r in db.conn.execute("SELECT list_id, COUNT(*) AS n FROM life_reminders WHERE done_at IS NULL GROUP BY list_id"):
        key = r["list_id"] or inbox
        counts[key] = counts.get(key, 0) + r["n"]
    return [{"id": r["id"], "name": r["name"], "color": r["color"], "open": counts.get(r["id"], 0),
             "inbox": r["id"] == inbox}
            for r in db.conn.execute("SELECT * FROM agenda_lists ORDER BY position, id")]


def add_list(db: Database, name: str, color: str | None, now: datetime) -> dict:
    name = _clean(name, 60, "nom", required=True)
    if db.conn.execute("SELECT 1 FROM agenda_lists WHERE name = ?", (name,)).fetchone():
        raise AgendaError(f"une liste « {name} » existe déjà")
    taken = {r["color"] for r in db.conn.execute("SELECT color FROM agenda_lists")}
    position = db.conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_lists").fetchone()[0]
    lid = db.conn.execute("INSERT INTO agenda_lists (name, color, position, created_at) VALUES (?, ?, ?, ?)",
                          (name, color if color and COLOR.match(color) else _color_for(name, taken), position,
                           now.isoformat())).lastrowid
    return {"id": lid}


def update_list(db: Database, lid: int, name: str | None = None, color: str | None = None) -> None:
    if db.conn.execute("SELECT 1 FROM agenda_lists WHERE id = ?", (lid,)).fetchone() is None:
        raise AgendaError("liste inconnue")
    if name is not None:
        db.conn.execute("UPDATE agenda_lists SET name = ? WHERE id = ?", (_clean(name, 60, "nom", required=True), lid))
    if color is not None:
        if not COLOR.match(color):
            raise AgendaError("couleur invalide")
        db.conn.execute("UPDATE agenda_lists SET color = ? WHERE id = ?", (color, lid))


def delete_list(db: Database, lid: int, now: datetime) -> None:
    all_lists = lists(db)
    target = next((l for l in all_lists if l["id"] == lid), None)
    if target is None:
        raise AgendaError("liste inconnue")
    if target["inbox"]:
        raise AgendaError("la boîte de réception reste (renomme-la si tu veux)")
    inbox = next(l["id"] for l in all_lists if l["inbox"])
    db.conn.execute("UPDATE life_reminders SET list_id = ? WHERE list_id = ? AND done_at IS NULL", (inbox, lid))
    db.conn.execute("DELETE FROM life_reminders WHERE list_id = ?", (lid,))
    db.conn.execute("DELETE FROM agenda_lists WHERE id = ?", (lid,))
    db.audit(now, "web", "agenda_delete_list", target["name"])


PRIORITIES = ("high", "normal", "low")


def _priority(value: str | None, urgent: bool = False) -> str:
    if value is None:
        return "high" if urgent else "normal"
    if value not in PRIORITIES:
        raise AgendaError("priorité : high, normal ou low")
    return value


def _task(r, inbox: int | None, today: date, colors: dict[int, str]) -> dict:
    due = r["due_date"]
    keys = r.keys()
    priority = r["priority"] if "priority" in keys else ("high" if r["urgent"] else "normal")
    lid = r["list_id"] or inbox
    return {"id": r["id"], "title": r["text"], "notes": r["notes"] or "", "list_id": lid, "color": colors.get(lid, "#5b6ee1"),
            "due_date": due, "due_time": r["due_time"], "urgent": priority == "high", "priority": priority,
            "notify": bool(r["notify"]) if "notify" in keys else True, "repeat": r["repeat"] or "never",
            "done": r["done_at"] is not None, "done_at": r["done_at"], "created_at": r["created_at"],
            "overdue": bool(due and r["done_at"] is None and date.fromisoformat(due) < today)}


def tasks(db: Database, now: datetime, done_days: int = 2, first: date | None = None,
          last: date | None = None) -> list[dict]:
    """Open to-dos, plus those done in the last `done_days` days (so a tick stays visible); with first/last,
    only the ones due in that window (done or not)."""
    today = current_day(now)
    all_lists = lists(db)
    inbox = next((l["id"] for l in all_lists if l["inbox"]), None)
    colors = {l["id"]: l["color"] for l in all_lists}
    if first and last:
        rows = db.conn.execute("SELECT * FROM life_reminders WHERE due_date BETWEEN ? AND ? ORDER BY due_date, "
                               "due_time IS NULL, due_time, id", (first.isoformat(), last.isoformat())).fetchall()
    else:
        since = (today - timedelta(days=done_days)).isoformat()
        rows = db.conn.execute(
            "SELECT * FROM life_reminders WHERE done_at IS NULL OR done_at >= ? "
            "ORDER BY done_at IS NOT NULL, due_date IS NULL, due_date, due_time IS NULL, due_time, position, id",
            (since,)).fetchall()
    return [_task(r, inbox, today, colors) for r in rows]


def add_task(db: Database, now: datetime, *, title: str, notes: str = "", list_id: int | None = None,
             due_date: str | None = None, due_time: str | None = None, urgent: bool = False,
             repeat: str = "never", actor: str = "web", priority: str | None = None, notify: bool = True) -> dict:
    title = _clean(title, 300, "titre", required=True)
    due = _date(due_date, "échéance")
    if due_time and not due:
        due = current_day(now)
    if list_id is not None and db.conn.execute("SELECT 1 FROM agenda_lists WHERE id = ?", (list_id,)).fetchone() is None:
        raise AgendaError("liste inconnue")
    tid = db.conn.execute(
        "INSERT INTO life_reminders (text, created_at, list_id, notes, due_date, due_time, urgent, repeat, priority, notify) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (title, now.isoformat(), list_id, _clean(notes, 4000, "notes"), due.isoformat() if due else None,
         _time(due_time), int(_priority(priority, urgent) == "high"), _repeat(repeat), _priority(priority, urgent),
         int(bool(notify)))).lastrowid
    db.audit(now, actor, "agenda_add_task", title)
    return {"id": tid}


def update_task(db: Database, now: datetime, task_id: int, **fields) -> None:
    row = db.conn.execute("SELECT * FROM life_reminders WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise AgendaError("to-do inconnu")
    values = {}
    if fields.get("title") is not None:
        values["text"] = _clean(fields["title"], 300, "titre", required=True)
    if fields.get("notes") is not None:
        values["notes"] = _clean(fields["notes"], 4000, "notes")
    if "due_date" in fields:
        values["due_date"] = d.isoformat() if (d := _date(fields["due_date"], "échéance")) else None
        values["notified_at"] = None
    if "due_time" in fields:
        values["due_time"] = _time(fields["due_time"])
        values["notified_at"] = None
    if fields.get("priority") is not None:
        values["priority"] = _priority(fields["priority"])
        values["urgent"] = int(values["priority"] == "high")
    elif fields.get("urgent") is not None:
        values["urgent"] = int(bool(fields["urgent"]))
        values["priority"] = "high" if fields["urgent"] else "normal"
    if fields.get("notify") is not None:
        values["notify"] = int(bool(fields["notify"]))
    if fields.get("repeat") is not None:
        values["repeat"] = _repeat(fields["repeat"])
    if fields.get("list_id") is not None:
        if db.conn.execute("SELECT 1 FROM agenda_lists WHERE id = ?", (fields["list_id"],)).fetchone() is None:
            raise AgendaError("liste inconnue")
        values["list_id"] = fields["list_id"]
    if values:
        columns = ", ".join(f"{k} = :{k}" for k in values)
        db.conn.execute(f"UPDATE life_reminders SET {columns} WHERE id = :id", {**values, "id": task_id})


def set_task_done(db: Database, now: datetime, task_id: int, done: bool, actor: str = "web") -> dict:
    """Tick or untick. A repeating to-do ticked done spawns its next occurrence (like Apple Reminders)."""
    row = db.conn.execute("SELECT * FROM life_reminders WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise AgendaError("to-do inconnu")
    db.set_life_reminder_done(task_id, done, now)
    spawned = None
    repeat = row["repeat"] or "never"
    if done and row["done_at"] is None and repeat != "never":
        base = date.fromisoformat(row["due_date"]) if row["due_date"] else current_day(now)
        nxt = _next_after(base, repeat, current_day(now))
        spawned = db.conn.execute(
            "INSERT INTO life_reminders (text, created_at, list_id, notes, due_date, due_time, urgent, repeat, "
            "priority, notify) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (row["text"], now.isoformat(), row["list_id"], row["notes"] or "", nxt.isoformat(), row["due_time"],
             row["urgent"], repeat, row["priority"], row["notify"])).lastrowid
    if done:
        db.audit(now, actor, "agenda_task_done", row["text"])
    return {"ok": True, "next_id": spawned}


def _next_after(base: date, repeat: str, today: date) -> date:
    if repeat == "weekdays":
        d = max(base, today - timedelta(days=1)) + timedelta(days=1)
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d
    n = 1
    while True:
        d = _step(base, repeat, n, base)
        if d > today or n > 2000:
            return d
        n += 1


def delete_task(db: Database, now: datetime, task_id: int, actor: str = "web") -> None:
    row = db.conn.execute("SELECT text FROM life_reminders WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise AgendaError("to-do inconnu")
    db.delete_life_reminder(task_id)
    db.audit(now, actor, "agenda_delete_task", row["text"])


def task_stats(db: Database, now: datetime, weeks: int = 12) -> dict:
    """How steady the to-dos are: done per week, on time, a streak of days with at least one done."""
    today = current_day(now)
    monday = today - timedelta(days=today.weekday())
    first = monday - timedelta(weeks=weeks - 1)
    rows = db.conn.execute("SELECT * FROM life_reminders WHERE done_at IS NOT NULL AND done_at >= ?",
                           (first.isoformat(),)).fetchall()
    per_week = [0] * weeks
    days: dict[str, int] = {}
    on_time = with_due = 0
    for r in rows:
        d = datetime.fromisoformat(r["done_at"]).date()
        k = (d - first).days // 7
        if 0 <= k < weeks:
            per_week[k] += 1
        days[d.isoformat()] = days.get(d.isoformat(), 0) + 1
        if r["due_date"]:
            with_due += 1
            on_time += d <= date.fromisoformat(r["due_date"])
    streak, d = 0, today if days.get(today.isoformat()) else today - timedelta(days=1)
    while days.get(d.isoformat()):
        streak += 1
        d -= timedelta(days=1)
    open_rows = db.conn.execute("SELECT due_date FROM life_reminders WHERE done_at IS NULL").fetchall()
    return {
        "weeks": [{"label": f"{(first + timedelta(weeks=i)).day}/{(first + timedelta(weeks=i)).month}", "value": v}
                  for i, v in enumerate(per_week)],
        "days": days,
        "done_week": per_week[-1],
        "done_total": len(rows),
        "on_time": round(on_time / with_due * 100) if with_due else None,
        "streak": streak,
        "open": len(open_rows),
        "overdue": sum(1 for r in open_rows if r["due_date"] and date.fromisoformat(r["due_date"]) < today),
    }


# ---------------------------------------------------------------------- habits
def _slug(label: str, taken: set[str]) -> str:
    import unicodedata
    base = SLUG.sub("_", unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()).strip("_")
    base = (base if base[:1].isalpha() else f"h_{base}")[:30] or "habitude"
    if len(base) < 2:
        base = f"{base}_h"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def _habit_ops(key: str, value: dict | None) -> list[dict]:
    if value is None:
        return [{"file": "program", "path": ["habits", key], "delete": True}]
    return [{"file": "program", "path": ["habits", key], "value": value}]


def _change(db: Database, yaml_docs: dict, summary: str, ops: list[dict], now: datetime) -> None:
    try:
        proposal = overrides.propose(db, yaml_docs, summary, ops, now)
    except overrides.ChangeError as exc:
        raise AgendaError(str(exc)) from None
    if not proposal.get("ok"):
        raise AgendaError(" ; ".join(proposal.get("errors") or ["changement refusé"]))
    result = overrides.apply(db, yaml_docs, proposal["change_id"], now)
    if not result.get("ok"):
        raise AgendaError(" ; ".join(result.get("errors") or [result.get("error", "changement refusé")]))


def _habit_value(label: str, detail: str, weekdays: list[str] | None, per_week: int | None, color: str | None,
                 since: str | None, priority: str | None = None, notify_at: str | None = None) -> dict:
    label = _clean(label, 60, "nom", required=True)
    days = [d for d in DAY_ABBR if d in (weekdays or DAY_ABBR)]
    if not days:
        raise AgendaError("choisis au moins un jour")
    value = {"label": label, "weekdays": days, "per_week": max(1, min(7, int(per_week or len(days))))}
    if detail:
        value["detail"] = _clean(detail, 200, "détail")
    if color:
        if not COLOR.match(color):
            raise AgendaError("couleur invalide")
        value["color"] = color
    if since:
        value["since"] = since
    if priority and priority != "normal":
        value["priority"] = _priority(priority)
    if notify_at:
        value["notify_at"] = _time(notify_at)
    return value


def add_habit(db: Database, yaml_docs: dict, program: Program, now: datetime, *, label: str, detail: str = "",
              weekdays: list[str] | None = None, per_week: int | None = None, color: str | None = None,
              priority: str | None = None, notify_at: str | None = None) -> dict:
    key = _slug(label, set(review.habits_config(program)))
    taken = {h.get("color") for h in review.habits_config(program).values()}
    value = _habit_value(label, detail, weekdays, per_week, color or _color_for(label, taken),
                         current_day(now).isoformat(), priority, notify_at)
    _change(db, yaml_docs, f"Habitude ajoutée : {value['label']}", _habit_ops(key, value), now)
    return {"id": key}


def update_habit(db: Database, yaml_docs: dict, program: Program, now: datetime, key: str, **fields) -> None:
    current = review.habits_config(program).get(key)
    if current is None:
        raise AgendaError("habitude inconnue")
    value = _habit_value(fields.get("label") or current["label"],
                         fields["detail"] if fields.get("detail") is not None else current.get("detail", ""),
                         fields.get("weekdays") or current.get("weekdays"),
                         fields.get("per_week") or (None if fields.get("weekdays") else current.get("per_week")),
                         fields.get("color") or current.get("color"), current.get("since"),
                         fields["priority"] if fields.get("priority") is not None else current.get("priority"),
                         (fields["notify_at"] or None) if "notify_at" in fields else current.get("notify_at"))
    _change(db, yaml_docs, f"Habitude modifiée : {value['label']}", _habit_ops(key, value), now)


def delete_habit(db: Database, yaml_docs: dict, program: Program, now: datetime, key: str) -> None:
    current = review.habits_config(program).get(key)
    if current is None:
        raise AgendaError("habitude inconnue")
    _change(db, yaml_docs, f"Habitude retirée : {current['label']}", _habit_ops(key, None), now)


def _habit_log(db: Database, key: str) -> dict[str, bool]:
    return {r["date"]: bool(r["done"]) for r in db.conn.execute(
        "SELECT date, done FROM habits WHERE habit = ? ORDER BY date", (key,))}


def _planned(h: dict, d: date) -> bool:
    return DAY_ABBR[d.weekday()] in h.get("weekdays", DAY_ABBR)


def _streaks(h: dict, log_: dict[str, bool], today: date, first: date) -> tuple[int, int]:
    """(current, best) runs of planned days done; a day off (not planned) does not break a run, and today
    does not break it before it is said."""
    best = run = 0
    d = first
    while d <= today:
        if _planned(h, d):
            done = log_.get(d.isoformat())
            if done:
                run += 1
            elif not (d == today and done is None):
                run = 0
        elif log_.get(d.isoformat()):
            run += 1
        best = max(best, run)
        d += timedelta(days=1)
    return run, best


def _judged_from(db: Database, first: date) -> date:
    """A habit is never judged on the days before the tracking (re)started."""
    begun = tracking.start(db)
    return max(first, begun) if begun else first


def habits(db: Database, program: Program, now: datetime, day: date | None = None) -> list[dict]:
    """Each habit with the day's state, the week (Mon→Sun), its streaks and 30-day rate."""
    today = current_day(now)
    day = day or today
    monday = day - timedelta(days=day.weekday())
    out = []
    for i, (key, h) in enumerate(review.habits_config(program).items()):
        log_ = _habit_log(db, key)
        first_logged = min((date.fromisoformat(k) for k in log_), default=today)
        since = date.fromisoformat(h["since"]) if h.get("since") else first_logged
        start = _judged_from(db, min(since, first_logged))
        current, best = _streaks(h, log_, today, start)
        planned = [today - timedelta(days=k) for k in range(30) if _planned(h, today - timedelta(days=k))
                   and today - timedelta(days=k) >= start]
        said = [d for d in planned if not (d == today and log_.get(d.isoformat()) is None)]
        rate = round(sum(1 for d in said if log_.get(d.isoformat())) / len(said) * 100) if said else None
        week = []
        for k in range(7):
            d = monday + timedelta(days=k)
            week.append({"date": d.isoformat(), "planned": _planned(h, d), "done": log_.get(d.isoformat()),
                         "future": d > today})
        out.append({"id": key, "label": h["label"], "detail": h.get("detail", ""),
                    "color": h.get("color") or COLORS[i % len(COLORS)], "weekdays": h.get("weekdays", list(DAY_ABBR)),
                    "per_week": h.get("per_week", len(h.get("weekdays", DAY_ABBR))),
                    "planned": _planned(h, day), "done": log_.get(day.isoformat()),
                    "week": week, "week_done": sum(1 for w in week if w["done"]),
                    "streak": current, "best": best, "rate30": rate, "since": since.isoformat(),
                    "priority": h.get("priority", "normal"), "notify_at": h.get("notify_at")})
    return out


def habit_stats(db: Database, program: Program, now: datetime, key: str) -> dict:
    h = review.habits_config(program).get(key)
    if h is None:
        raise AgendaError("habitude inconnue")
    today = current_day(now)
    log_ = _habit_log(db, key)
    first_logged = min((date.fromisoformat(k) for k in log_), default=today)
    since = date.fromisoformat(h["since"]) if h.get("since") else first_logged
    start = _judged_from(db, min(since, first_logged))
    current, best = _streaks(h, log_, today, start)
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for k in range(15, -1, -1):
        m = monday - timedelta(weeks=k)
        weeks.append({"label": f"{m.day}/{m.month}",
                      "value": sum(1 for j in range(7) if log_.get((m + timedelta(days=j)).isoformat()))})
    by_weekday = []
    for wd in range(7):
        planned = done = 0
        d = start + timedelta(days=(wd - start.weekday()) % 7)
        while d <= today:
            said = log_.get(d.isoformat())
            if _planned(h, d) and not (d == today and said is None):
                planned += 1
                done += bool(said)
            d += timedelta(days=7)
        by_weekday.append({"label": ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")[wd],
                           "value": round(done / planned * 100) if planned else 0})
    rates = {}
    for span in (7, 30, 90, 365):
        days = [today - timedelta(days=k) for k in range(span)]
        days = [d for d in days if d >= start and _planned(h, d) and not (d == today and log_.get(d.isoformat()) is None)]
        rates[str(span)] = round(sum(1 for d in days if log_.get(d.isoformat())) / len(days) * 100) if days else None
    return {"id": key, "label": h["label"], "detail": h.get("detail", ""), "color": h.get("color"),
            "since": since.isoformat(), "streak": current, "best": best, "rates": rates,
            "weekdays": h.get("weekdays", list(DAY_ABBR)),
            "priority": h.get("priority", "normal"), "notify_at": h.get("notify_at"),
            "total": sum(1 for v in log_.values() if v), "weeks": weeks, "per_week": h.get("per_week", 7),
            "by_weekday": by_weekday, "log": log_,
            "months": sorted({f"{(today.replace(day=1) - timedelta(days=31 * k)).strftime('%Y-%m')}" for k in range(4)})}


def log_habit(db: Database, program: Program, now: datetime, key: str, day: date, done: bool | None) -> None:
    if key not in review.habits_config(program):
        raise AgendaError("habitude inconnue")
    if day > current_day(now):
        raise AgendaError("pas encore ce jour-là")
    if done is None:
        db.conn.execute("DELETE FROM habits WHERE date = ? AND habit = ?", (day.isoformat(), key))
    else:
        db.set_habit(day.isoformat(), key, done, now)


# ---------------------------------------------------------------------- journal
def prompt_for(day: date) -> str:
    return PROMPTS[day.toordinal() % len(PROMPTS)]


def _entry(day: date, marks: dict[str, str]) -> dict:
    note = marks.get("note", "")
    try:
        gratitude = json.loads(marks.get("gratitude") or "[]")
    except ValueError:
        gratitude = []
    return {"date": day.isoformat(), "text": note, "words": len(note.split()),
            "mood": int(marks["mood"]) if marks.get("mood") else None,
            "energy": int(marks["energy"]) if marks.get("energy") else None,
            "gratitude": (gratitude + ["", "", ""])[:3], "highlight": marks.get("highlight", "")}


def _written(e: dict) -> bool:
    return bool(e["text"] or any(e["gratitude"]) or e["highlight"])


def journal_month(db: Database, month: str) -> list[dict]:
    try:
        y, m = map(int, month.split("-"))
        first = date(y, m, 1)
    except ValueError:
        raise AgendaError("mois invalide (AAAA-MM)") from None
    last = date(y, m, monthrange(y, m)[1])
    marks = db.life_marks(first.isoformat(), last.isoformat())
    out = []
    d = first
    while d <= last:
        e = _entry(d, {k: v for (dd, k), v in marks.items() if dd == d.isoformat()})
        if _written(e) or e["mood"]:
            out.append({"date": e["date"], "words": e["words"], "mood": e["mood"], "written": _written(e),
                        "preview": (e["highlight"] or e["text"])[:120]})
        d += timedelta(days=1)
    return out


def journal_stats(db: Database, now: datetime) -> dict:
    today = current_day(now)
    rows = db.conn.execute("SELECT date, key, value FROM life_marks WHERE key IN ('note', 'gratitude', 'highlight')").fetchall()
    written: dict[str, int] = {}
    for r in rows:
        if r["value"] and r["value"] not in ("[]", '["", "", ""]'):
            written[r["date"]] = written.get(r["date"], 0) + (len(r["value"].split()) if r["key"] == "note" else 0)
    streak, d = 0, today if today.isoformat() in written else today - timedelta(days=1)
    while d.isoformat() in written:
        streak += 1
        d -= timedelta(days=1)
    best = run = 0
    prev = None
    for key in sorted(written):
        cur = date.fromisoformat(key)
        run = run + 1 if prev and (cur - prev).days == 1 else 1
        best = max(best, run)
        prev = cur
    month = today.replace(day=1)
    return {"streak": streak, "best": best, "entries": len(written), "words": sum(written.values()),
            "this_month": sum(1 for k in written if date.fromisoformat(k) >= month),
            "days": sorted(written)[-400:]}


def journal_day(db: Database, now: datetime, day: date) -> dict:
    marks = {k: v for (_, k), v in db.life_marks(day.isoformat()).items()}
    entry = _entry(day, marks)
    memories = []
    for label, back in (("Il y a une semaine", timedelta(days=7)), ("Il y a un mois", None), ("Il y a un an", None)):
        if back is not None:
            then = day - back
        elif label.endswith("mois"):
            then = (day.replace(day=1) - timedelta(days=1)).replace(day=min(day.day, monthrange(
                (day.replace(day=1) - timedelta(days=1)).year, (day.replace(day=1) - timedelta(days=1)).month)[1]))
        else:
            try:
                then = day.replace(year=day.year - 1)
            except ValueError:
                then = day.replace(year=day.year - 1, day=28)
        old = _entry(then, {k: v for (_, k), v in db.life_marks(then.isoformat()).items()})
        if _written(old):
            memories.append({"label": label, "date": then.isoformat(), "text": (old["highlight"] or old["text"])[:280],
                             "mood": old["mood"]})
    return {**entry, "prompt": prompt_for(day), "memories": memories, "day_label": review.date_fr(day),
            "today": current_day(now).isoformat(), "moods": ["Lourd", "Bas", "Correct", "Bien", "Au top"]}


def save_journal(db: Database, now: datetime, day: date, text: str | None = None, gratitude: list[str] | None = None,
                 highlight: str | None = None, mood: int | None = None, energy: int | None = None,
                 clear: tuple[str, ...] = ()) -> None:
    d = day.isoformat()
    if text is not None:
        db.set_life_mark(d, "note", _clean(text, 20000, "texte") or None, now)
    if gratitude is not None:
        items = [_clean(g, 200, "gratitude") for g in gratitude[:3]]
        db.set_life_mark(d, "gratitude", json.dumps(items, ensure_ascii=False) if any(items) else None, now)
    if highlight is not None:
        db.set_life_mark(d, "highlight", _clean(highlight, 300, "moment fort") or None, now)
    for key, value, top in (("mood", mood, 5), ("energy", energy, 5)):
        if key in clear:
            db.set_life_mark(d, key, None, now)
        elif value is not None:
            if not 1 <= int(value) <= top:
                raise AgendaError(f"{key} : de 1 à {top}")
            db.set_life_mark(d, key, str(int(value)), now)


# ---------------------------------------------------------------------- one day, the overview
def day_detail(db: Database, config: Config, program: Program, now: datetime, day: date) -> dict:
    return {"date": day.isoformat(), "day_label": review.date_fr(day), "day_is": review.relative_day(day, now),
            "events": events(db, day, day), "tasks": tasks(db, now, first=day, last=day),
            "habits": [h for h in habits(db, program, now, day)],
            "journal": _entry(day, {k: v for (_, k), v in db.life_marks(day.isoformat()).items()})}


def month_range(month: str) -> tuple[date, date]:
    y, m = map(int, month.split("-"))
    return date(y, m, 1), date(y, m, monthrange(y, m)[1])


def overview(db: Database, config: Config, program: Program, now: datetime) -> dict:
    today = current_day(now)
    monday = today - timedelta(days=today.weekday())
    week_events = events(db, monday, monday + timedelta(days=6))
    upcoming = [e for e in events(db, today, today + timedelta(days=14))
                if e["all_day"] or datetime.fromisoformat(e["end"]).replace(tzinfo=None) > now.replace(tzinfo=None)]
    school = config.settings.calendars.school_calendar
    all_tasks = tasks(db, now)
    first, last = month_range(today.strftime("%Y-%m"))
    month_events = events(db, first, last)
    per_day: dict[str, int] = {}
    for e in month_events:
        per_day[e["date"]] = per_day.get(e["date"], 0) + 1
    hs = habits(db, program, now)
    planned_today = [h for h in hs if h["planned"]]
    rates = [h["rate30"] for h in hs if h["rate30"] is not None]
    busy = []
    for k in range(7):
        d = monday + timedelta(days=k)
        minutes = sum(
            (datetime.fromisoformat(e["end"]) - datetime.fromisoformat(e["start"])).total_seconds() / 60
            for e in week_events if e["date"] == d.isoformat() and not e["all_day"])
        busy.append({"date": d.isoformat(), "label": ("L", "M", "M", "J", "V", "S", "D")[k],
                     "hours": round(minutes / 60, 1), "today": d == today})
    return {
        "today": today.isoformat(), "now": f"{now:%H:%M}", "day_label": review.date_fr(today),
        "today_events": events(db, today, today),
        "next": [e for e in upcoming if e["date"] != today.isoformat() and e["calendar"] != school][:6],
        "exams": [e for e in upcoming if e["calendar"] == school and re.search(
            r"\b(partiel|examen|exam|DS|contr[ôo]le|soutenance|oral)\b", e["title"], re.IGNORECASE)][:3],
        "tasks": {"today": [t for t in all_tasks if not t["done"] and (t["due_date"] == today.isoformat() or t["overdue"])],
                  "open": sum(1 for t in all_tasks if not t["done"]),
                  "overdue": sum(1 for t in all_tasks if t["overdue"]),
                  "done_today": sum(1 for t in all_tasks if t["done"] and (t["done_at"] or "")[:10] == today.isoformat())},
        "task_stats": task_stats(db, now),
        "habits": hs,
        "habits_today": {"done": sum(1 for h in planned_today if h["done"]), "planned": len(planned_today)},
        "habit_rate": round(sum(rates) / len(rates)) if rates else None,
        "journal": {**journal_stats(db, now), "today": _written(_entry(today, {k: v for (_, k), v in db.life_marks(today.isoformat()).items()})),
                    "prompt": prompt_for(today)},
        "month": {"first": first.isoformat(), "per_day": per_day},
        "week_busy": busy,
        "week_events": len([e for e in week_events if e["calendar"] != school]),
        "classes_week": len([e for e in week_events if e["calendar"] == school]),
        "synced_at": db.get_state(SYNC_KEY) or db.get_state("calendar_synced_at"),
    }


# ---------------------------------------------------------------------- alerts (push notifications)
def due_alerts(db: Database, now: datetime) -> list[dict]:
    """Reminders whose time has come and events whose alert is due, not notified yet. Marks them notified."""
    out = []
    today = now.date()
    for r in db.conn.execute(
            "SELECT * FROM life_reminders WHERE done_at IS NULL AND due_date IS NOT NULL AND due_time IS NOT NULL "
            "AND notified_at IS NULL AND notify = 1 AND due_date <= ?", (today.isoformat(),)):
        at = datetime.combine(date.fromisoformat(r["due_date"]), time.fromisoformat(r["due_time"]), tzinfo=now.tzinfo)
        if at <= now <= at + timedelta(hours=6):
            out.append({"kind": "task", "id": r["id"], "title": "Rappel" + (" urgent" if r["urgent"] else ""),
                        "body": r["text"], "tag": f"task-{r['id']}"})
        if at <= now:
            db.conn.execute("UPDATE life_reminders SET notified_at = ? WHERE id = ?", (now.isoformat(), r["id"]))
    for e in events(db, today, today + timedelta(days=7), include_hidden=True):
        if e["source"] != "local" or e["alert_min"] is None:
            continue
        start = datetime.fromisoformat(e["start"])
        at = start - timedelta(minutes=e["alert_min"])
        if not at <= now < start + timedelta(minutes=5):
            continue
        row = db.conn.execute("SELECT notified_at FROM agenda_events WHERE id = ?", (e["event_id"],)).fetchone()
        if row and row["notified_at"] == e["start"]:
            continue
        db.conn.execute("UPDATE agenda_events SET notified_at = ? WHERE id = ?", (e["start"], e["event_id"]))
        when = "maintenant" if e["alert_min"] == 0 else f"à {start:%H:%M}"
        out.append({"kind": "event", "id": e["id"], "title": e["title"], "body": f"{when}" + (f" · {e['location']}" if e["location"] else ""),
                    "tag": f"event-{e['id']}"})
    return out


# ---------------------------------------------------------------------- module layouts saved by name
def presets(db: Database, page: str) -> list[dict]:
    raw = db.get_state(f"layout_presets:{page}")
    return json.loads(raw) if raw else []


def save_preset(db: Database, page: str, name: str, modules: list[dict]) -> list[dict]:
    from .life import LAYOUT_PAGES
    if page not in LAYOUT_PAGES:
        raise AgendaError(f"page inconnue : {page}")
    name = _clean(name, 40, "nom", required=True)
    clean = [{"id": str(m["id"])[:40], "hidden": bool(m.get("hidden"))} for m in modules[:40]]
    items = [p for p in presets(db, page) if p["name"] != name] + [{"name": name, "modules": clean}]
    db.set_state(f"layout_presets:{page}", json.dumps(items[-12:], ensure_ascii=False))
    return items[-12:]


def delete_preset(db: Database, page: str, name: str) -> list[dict]:
    items = [p for p in presets(db, page) if p["name"] != name]
    db.set_state(f"layout_presets:{page}", json.dumps(items, ensure_ascii=False))
    return items

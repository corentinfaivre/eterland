"""Calendar sync with the linked accounts (iCloud, Google, CalDAV, iCal links).

Two levels, chosen per calendar in Réglages (`agenda_calendars.sync_mode`):
- "read": the calendar is read into the `events` snapshot (repeats expanded), shown read-only. As before.
- "two_way": also mirrored into Eterland's own events (`agenda_events`), so it is edited like any Eterland
  calendar; `agenda_links` remembers each event's remote copy and the state both sides had at the last sync
  (like vdirsyncer's status file). At each sync:
    changed on one side only -> copied to the other; changed on both -> the last modified wins;
    deleted on one side -> deleted on the other, unless the other side changed it since (then it is kept);
    new on one side -> created on the other.
  Rules Eterland cannot edit (BYSETPOS, COUNT…) stay read-only, from the snapshot.
- "off": not read at all.

Nothing is sent to iCloud/Google while the option `agenda.write` is off (the default): changes made in
Eterland wait, and the page shows how many. Only the person turns it on, from Réglages.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import threading
from dataclasses import replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import settings
from .calendar_source import Event
from .db import Database
from .providers import ProviderError, RemoteCalendar, RemoteEvent, build

log = logging.getLogger(__name__)
_lock = threading.Lock()
RESULT_KEY = "agenda_sync_result"
KNOWN_KEY = "calendar_synced_through"
KNOWN_DAYS = 21
COLORS = ("#e8590c", "#5b6ee1", "#15846e", "#c2410c", "#9b5de5", "#d6336c", "#0b7285", "#b08900", "#5c7cfa",
          "#2b8a3e")


def provider_for(db: Database, acc: dict):
    def save(data: dict) -> None:   # refreshed Google token
        if not acc["from_env"]:
            settings.update_account_data(db, acc["id"], data)
    return build(acc["provider"], acc["data"], save=save)


# ---------------------------------------------------------------------- calendars of an account
def _upsert_calendar(db: Database, acc: dict, cal: RemoteCalendar, now: datetime, school: str) -> dict:
    """Row of a remote calendar. Rows made before Réglages existed (name only) are adopted."""
    row = db.conn.execute("SELECT * FROM agenda_calendars WHERE account = ? AND remote_id = ?",
                          (acc["id"], cal.remote_id)).fetchone()
    if row is None:
        row = db.conn.execute("SELECT * FROM agenda_calendars WHERE name = ? AND account IS NULL AND source != 'local'",
                              (cal.name,)).fetchone()
        if row is not None:
            db.conn.execute("UPDATE agenda_calendars SET account = ?, remote_id = ? WHERE id = ?",
                            (acc["id"], cal.remote_id, row["id"]))
    if row is None:
        name = cal.name
        if db.conn.execute("SELECT 1 FROM agenda_calendars WHERE name = ?", (name,)).fetchone():
            name = f"{cal.name} · {acc['label'] if acc['provider'] == 'caldav' else _provider_name(acc)}"[:60]
        taken = {r["color"] for r in db.conn.execute("SELECT color FROM agenda_calendars")}
        color = "#5b6ee1" if name == school else _color(cal.color, name, taken)
        source = "ent" if acc["provider"] == "ics" else acc["provider"]
        db.conn.execute("INSERT OR IGNORE INTO agenda_calendars (name, color, source, created_at, account, remote_id, "
                        "sync_mode) VALUES (?, ?, ?, ?, ?, ?, 'read')",
                        (name, color, source, now.isoformat(), acc["id"], cal.remote_id))
    row = db.conn.execute("SELECT * FROM agenda_calendars WHERE account = ? AND remote_id = ?",
                          (acc["id"], cal.remote_id)).fetchone()
    return dict(row)


def _provider_name(acc: dict) -> str:
    return {"icloud": "iCloud", "google": "Google", "ics": "lien"}.get(acc["provider"], acc["provider"])


def _color(hint: str | None, name: str, taken: set[str]) -> str:
    if hint and len(hint) == 7 and hint.startswith("#"):
        return hint.lower()
    free = [c for c in COLORS if c not in taken] or list(COLORS)
    return free[sum(map(ord, name)) % len(free)]


# ---------------------------------------------------------------------- full sync
def sync(db: Database, now: datetime, tz: ZoneInfo, school: str, first: date | None = None, last: date | None = None,
         lock=None, only_snapshot: bool = False) -> dict:
    """Reads every linked account into the snapshot, then mirrors the two-way calendars. Network outside
    `lock` (the web server's database lock), database writes inside."""
    lock = lock or contextlib.nullcontext()
    if not _lock.acquire(blocking=False):
        return {"ok": False, "error": "synchro déjà en cours"}
    try:
        today = now.date()
        first = first or (today.replace(day=1) - timedelta(days=31))
        last = last or (today + timedelta(days=190))
        with lock:
            accs = settings.accounts(db, school)
            write = bool(settings.get(db, "agenda.write"))
        if not accs:
            return {"ok": False, "error": "aucun agenda lié (Réglages > Comptes)"}
        found: list[Event] = []
        kept: list[str] = []          # calendars whose account failed: their last snapshot stays
        report: dict[str, dict] = {}
        ent_ok = False
        mirrors = []
        for acc in accs:
            try:
                provider = provider_for(db, acc)
                cals = provider.calendars()
                with lock:
                    rows = [(_upsert_calendar(db, acc, c, now, school), c) for c in cals]
                for row, cal in rows:
                    if row["sync_mode"] == "off":
                        continue
                    found += [replace(e, calendar=row["name"], source="ent" if acc["provider"] == "ics" else e.source)
                              for e in provider.occurrences(cal, first, last + timedelta(days=1), tz)]
                    if acc["provider"] == "ics" and row["name"] == school:
                        ent_ok = True
                    if row["sync_mode"] == "two_way" and not provider.read_only:
                        mirrors.append((provider, row, cal))
                report[acc["id"]] = {"ok": True, "calendars": len(cals)}
            except Exception as exc:  # noqa: BLE001 - one account down must not empty the others
                log.warning("sync of account %s failed: %s", acc["id"], exc)
                report[acc["id"]] = {"ok": False, "error": str(exc) if isinstance(exc, ProviderError)
                                     else f"lecture en échec ({exc.__class__.__name__})"}
                with lock:
                    kept += [r["name"] for r in db.conn.execute(
                        "SELECT name FROM agenda_calendars WHERE account = ?", (acc["id"],))]
                    if acc["provider"] == "ics":
                        kept.append(school)
        if ent_ok:     # the ENT link wins over the iCloud copy of the timetable
            found = [e for e in found if e.calendar != school or e.source == "ent"]
        with lock:
            for name in set(kept):
                if not any(e.calendar == name for e in found):
                    found += db.events_between(first, last, calendar=name)
            db.replace_events(first, last, found)
            _mark_known(db, found, today, last, school, school_ok=school not in kept, read=any(
                r["ok"] for r in report.values()))
        two_way = {}
        if not only_snapshot:
            for provider, row, cal in mirrors:
                two_way[row["name"]] = mirror(db, provider, row, cal, first, last, tz, now, write, lock)
        result = {"ok": all(r["ok"] for r in report.values()), "at": now.isoformat(), "events": len(found),
                  "accounts": report, "two_way": two_way, "write": write}
        errors = [f"{a} : {r['error']}" for a, r in report.items() if not r["ok"]]
        if errors:
            result["error"] = " ; ".join(errors)
        with lock:
            db.set_state(RESULT_KEY, json.dumps(result))
        return result
    finally:
        _lock.release()


def _mark_known(db: Database, found: list[Event], today: date, last: date, school: str, school_ok: bool,
                read: bool) -> None:
    """How far the agenda is known (`calendar_synced_through`): past that day the planner assumes a default school
    day. The timetable is known up to its last class, and at least KNOWN_DAYS ahead when it was just read (none
    in there = holidays). The school server down: the last classes read still count, nothing further."""
    if not read:
        return
    classes = [e.start.date() for e in found if e.calendar == school]
    through = max(classes, default=today - timedelta(days=1))
    if school_ok:
        through = max(through, today + timedelta(days=KNOWN_DAYS))
    through = min(through, last).isoformat()
    if through > (db.get_state(KNOWN_KEY) or ""):
        db.set_state(KNOWN_KEY, through)


# ---------------------------------------------------------------------- two-way mirror
def local_hash(row) -> str:
    keys = ("title", "start", "end", "all_day", "location", "notes", "repeat", "skips")
    return hashlib.sha1(json.dumps([row[k] for k in keys], default=str).encode()).hexdigest()[:16]


def _to_remote(row, uid: str = "", href: str = "") -> RemoteEvent:
    return RemoteEvent(uid=uid, href=href, title=row["title"], start=datetime.fromisoformat(row["start"]),
                       end=datetime.fromisoformat(row["end"]), all_day=bool(row["all_day"]), location=row["location"],
                       notes=row["notes"], repeat=row["repeat"], skips=json.loads(row["skips"] or "[]"))


def _overlaps(row, first: date, last: date) -> bool:
    start, end = datetime.fromisoformat(row["start"]).date(), datetime.fromisoformat(row["end"]).date()
    if row["repeat"] != "never":
        return start <= last
    return end >= first and start <= last


def mirror(db: Database, provider, row: dict, cal: RemoteCalendar, first: date, last: date, tz: ZoneInfo,
           now: datetime, write: bool, lock=None) -> dict:
    lock = lock or contextlib.nullcontext()
    stats = {"pulled": 0, "pushed": 0, "deleted": 0, "pending": 0, "errors": []}
    try:
        remote = {e.uid: e for e in provider.events(cal, first, last + timedelta(days=1), tz)}
    except Exception as exc:  # noqa: BLE001
        stats["errors"].append(str(exc) if isinstance(exc, ProviderError) else exc.__class__.__name__)
        return stats
    cid = row["id"]
    stamp = now.isoformat()

    def push(fn, *args):
        """A write to iCloud/Google, or one more pending change when writing is off."""
        if not write:
            stats["pending"] += 1
            return None
        try:
            out = fn(*args)
            stats["pushed"] += 1
            return out if out is not None else True
        except Exception as exc:  # noqa: BLE001 - next sync tries again
            log.warning("push to %s failed: %s", row["name"], exc)
            stats["errors"].append(str(exc) if isinstance(exc, ProviderError) else exc.__class__.__name__)
            return None

    with lock:
        links = [dict(r) for r in db.conn.execute("SELECT * FROM agenda_links WHERE calendar_id = ?", (cid,))]
        locals_ = {r["id"]: r for r in db.conn.execute("SELECT * FROM agenda_events WHERE calendar_id = ?", (cid,))}
    linked_uids = {link["uid"] for link in links}

    for link in links:
        r = remote.get(link["uid"])
        if link["event_id"] is None:                         # deleted in Eterland
            if r is None:
                with lock:
                    db.conn.execute("DELETE FROM agenda_links WHERE id = ?", (link["id"],))
            elif push(provider.delete, cal, r):
                with lock:
                    db.conn.execute("DELETE FROM agenda_links WHERE id = ?", (link["id"],))
            continue
        local = locals_.get(link["event_id"])
        if local is None:
            continue
        lc = local_hash(local) != link["local_hash"]
        if r is None:
            if not _overlaps(local, first, last):
                continue
            if not lc:                                       # deleted in iCloud/Google
                with lock:
                    db.conn.execute("DELETE FROM agenda_links WHERE id = ?", (link["id"],))
                    db.conn.execute("DELETE FROM agenda_events WHERE id = ?", (local["id"],))
                stats["deleted"] += 1
            else:                                            # changed here meanwhile: kept, sent again
                made = push(provider.create, cal, _to_remote(local, uid=link["uid"]), tz)
                if made:
                    _relink(db, lock, link["id"], made, local, stamp)
            continue
        if r.complex_rule:                                   # became a rule we cannot edit: read-only again
            with lock:
                db.conn.execute("DELETE FROM agenda_links WHERE id = ?", (link["id"],))
                db.conn.execute("DELETE FROM agenda_events WHERE id = ?", (local["id"],))
            continue
        rc = r.etag != link["etag"]
        if rc and lc:
            mine = datetime.fromisoformat(local["updated_at"] or local["created_at"])
            theirs = r.modified or now
            if mine.tzinfo is None:
                mine = mine.replace(tzinfo=tz)
            rc, lc = (theirs > mine), not (theirs > mine)
        if rc:
            with lock:
                _apply(db, local["id"], r, stamp)
                fresh = db.conn.execute("SELECT * FROM agenda_events WHERE id = ?", (local["id"],)).fetchone()
                db.conn.execute("UPDATE agenda_links SET etag = ?, local_hash = ?, synced_at = ? WHERE id = ?",
                                (r.etag, local_hash(fresh), stamp, link["id"]))
            stats["pulled"] += 1
        elif lc:
            made = push(provider.update, cal, _to_remote(local, uid=r.uid, href=r.href or link["href"]), tz)
            if made:
                _relink(db, lock, link["id"], made, local, stamp)

    for uid, r in remote.items():                            # new in iCloud/Google
        if uid in linked_uids or r.complex_rule:
            continue
        with lock:
            eid = db.conn.execute(
                "INSERT INTO agenda_events (calendar_id, title, start, end, all_day, location, notes, repeat, skips, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (cid, r.title or "(sans titre)", r.start.isoformat(), r.end.isoformat(), int(r.all_day), r.location,
                 r.notes, r.repeat, json.dumps(r.skips), stamp, stamp)).lastrowid
            fresh = db.conn.execute("SELECT * FROM agenda_events WHERE id = ?", (eid,)).fetchone()
            db.conn.execute("INSERT INTO agenda_links (calendar_id, event_id, uid, href, etag, local_hash, synced_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?)", (cid, eid, uid, r.href, r.etag, local_hash(fresh), stamp))
        stats["pulled"] += 1

    linked_events = {link["event_id"] for link in links}
    for eid, local in locals_.items():                       # new in Eterland
        if eid in linked_events:
            continue
        made = push(provider.create, cal, _to_remote(local), tz)
        if made:
            with lock:
                db.conn.execute("INSERT INTO agenda_links (calendar_id, event_id, uid, href, etag, local_hash, synced_at) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (cid, eid, made.uid, made.href, made.etag, local_hash(local), stamp))
    return stats


def _relink(db: Database, lock, link_id: int, made: RemoteEvent, local, stamp: str) -> None:
    with lock:
        db.conn.execute("UPDATE agenda_links SET uid = ?, href = ?, etag = ?, local_hash = ?, synced_at = ? WHERE id = ?",
                        (made.uid, made.href, made.etag, local_hash(local), stamp, link_id))


def _apply(db: Database, event_id: int, r: RemoteEvent, stamp: str) -> None:
    db.conn.execute("UPDATE agenda_events SET title = ?, start = ?, end = ?, all_day = ?, location = ?, notes = ?, "
                    "repeat = ?, skips = ?, updated_at = ?, notified_at = NULL WHERE id = ?",
                    (r.title or "(sans titre)", r.start.isoformat(), r.end.isoformat(), int(r.all_day), r.location,
                     r.notes, r.repeat, json.dumps(r.skips), stamp, event_id))


# ---------------------------------------------------------------------- mode of a calendar
def set_mode(db: Database, calendar_id: int, mode: str, now: datetime) -> None:
    """read | two_way | off. Leaving two-way removes the mirror (Eterland copies) — never the remote events."""
    if mode not in ("read", "two_way", "off"):
        raise settings.SettingsError("mode inconnu")
    row = db.conn.execute("SELECT * FROM agenda_calendars WHERE id = ?", (calendar_id,)).fetchone()
    if row is None or row["source"] == "local":
        raise settings.SettingsError("calendrier inconnu")
    if mode == "two_way" and row["source"] in ("ent", "ics"):
        raise settings.SettingsError("un lien iCal est en lecture seule")
    if row["sync_mode"] == "two_way" and mode != "two_way":
        with db.conn:
            db.conn.execute("BEGIN")
            db.conn.execute("DELETE FROM agenda_links WHERE calendar_id = ?", (calendar_id,))
            db.conn.execute("DELETE FROM agenda_events WHERE calendar_id = ?", (calendar_id,))
    db.conn.execute("UPDATE agenda_calendars SET sync_mode = ?, hidden = ? WHERE id = ?",
                    (mode, int(mode == "off"), calendar_id))
    if mode == "off":
        db.conn.execute("DELETE FROM events WHERE calendar = ?", (row["name"],))
    db.audit(now, "web", "calendar_mode", f"{row['name']}={mode}")


def pending(db: Database) -> dict[int, int]:
    """Changes made in Eterland not sent yet, per two-way calendar (for the page)."""
    out: dict[int, int] = {}
    rows = db.conn.execute("SELECT id FROM agenda_calendars WHERE sync_mode = 'two_way'").fetchall()
    for r in rows:
        cid = r["id"]
        links = db.conn.execute("SELECT event_id, local_hash FROM agenda_links WHERE calendar_id = ?", (cid,)).fetchall()
        by_event = {l["event_id"]: l["local_hash"] for l in links if l["event_id"] is not None}
        n = sum(1 for l in links if l["event_id"] is None)
        for e in db.conn.execute("SELECT * FROM agenda_events WHERE calendar_id = ?", (cid,)):
            if e["id"] not in by_event or by_event[e["id"]] != local_hash(e):
                n += 1
        out[cid] = n
    return out


def last_result(db: Database) -> dict | None:
    raw = db.get_state(RESULT_KEY)
    return json.loads(raw) if raw else None

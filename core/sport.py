"""Page Sport: every activity besides the gym (run, walk, ride, swim, football...), whatever brought it: the
Garmin, Apple Santé or the hand. Gym sessions stay in the Salle tables; they are read here to count in the week.

One row of `sport_activities` per activity. A watch activity found again is updated, one deleted by hand stays
hidden, and the same outing seen by two sources is kept once. A new sport = one line in SPORTS (or added from the
page: state `sport:custom`), nothing else.

Effort: 1 to 10, given by hand or estimated from the pulse. Load = effort × minutes (Foster's session-RPE), one
scale for the gym and for every sport.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import date, datetime, timedelta

from .db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS sport_activities (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,              -- garmin | apple | manual
    ext_id     TEXT,                       -- id at the source
    sport      TEXT NOT NULL,              -- key of SPORTS or of a custom sport
    name       TEXT NOT NULL DEFAULT '',
    date       TEXT NOT NULL,
    start      TEXT NOT NULL,              -- local time, YYYY-MM-DDTHH:MM
    duration_s INTEGER NOT NULL,
    distance_m REAL,
    elev_m     INTEGER,
    kcal       INTEGER,
    avg_hr     INTEGER,
    max_hr     INTEGER,
    zones      TEXT,                       -- JSON: seconds in the 5 pulse zones
    track      TEXT,                       -- JSON: {t, d, hr, alt, lat, lon, km} (thinned samples, km splits)
    effort     INTEGER,                    -- 1..10, by hand
    note       TEXT NOT NULL DEFAULT '',
    hidden     INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    UNIQUE (source, ext_id)
);
CREATE INDEX IF NOT EXISTS idx_sport_date ON sport_activities (date);
"""

# key: label, measure (how speed reads: pace min/km, speed km/h, swim min/100 m, None), usual effort
SPORTS = {
    "run": ("Course", "pace", 6), "walk": ("Marche", "pace", 3), "hike": ("Randonnée", "pace", 5),
    "ride": ("Vélo", "speed", 5), "swim": ("Natation", "swim", 6), "football": ("Football", None, 7),
    "basket": ("Basket", None, 7), "racket": ("Raquette", None, 6), "climb": ("Escalade", None, 6),
    "combat": ("Combat", None, 8), "row": ("Rameur", "speed", 6), "ski": ("Ski", "speed", 5),
    "yoga": ("Yoga", None, 2), "hiit": ("Cardio", None, 7), "other": ("Autre", None, 5),
    "gym": ("Salle", None, 6),
}
# Words found in the type or name a watch gives (Garmin typeKey, Apple name in French or English), first match wins.
WORDS = [
    ("", ("motorcycl", "meditat", "breath", "respiration", "mindful")),       # not a sport here
    ("walk", ("walk", "marche")),
    ("hike", ("hik", "randonn", "mountaineer")),
    ("ski", ("ski", "snowboard", "snowshoe")),
    ("ride", ("cycl", "bik", "velo", "vtt", "ride")),
    ("swim", ("swim", "natation", "nage")),
    ("gym", ("strength", "musculation", "renforcement")),
    ("football", ("soccer", "football")),
    ("basket", ("basket",)),
    ("racket", ("tennis", "padel", "badminton", "squash", "racket", "pickleball", "raquette")),
    ("climb", ("climb", "boulder", "escalade", "grimpe")),
    ("combat", ("box", "martial", "judo", "karate", "mma", "wrestl", "lutte", "combat")),
    ("row", ("rowing", "rower", "rameur", "aviron")),
    ("yoga", ("yoga", "pilates", "stretch", "etirement", "flexib", "souplesse")),
    ("run", ("run", "course", "treadmill", "tapis", "trail", "jog")),
    ("hiit", ("hiit", "interval", "cardio", "elliptic", "stair", "jump", "corde", "fitness_equipment")),
]
DEFAULT_GOALS = {"minutes": 150, "steps": 8000, "sports": {}}      # 150 min a week: the WHO's minimum
MAX_SAMPLES = 240
MANUAL_SAME_S = 0.5            # two activities of one sport sharing half their time are the same outing


class SportError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c)).lower()


def recognise(*names: str) -> str | None:
    """The sport behind the names a watch gives; "other" when unknown, None when it is not a sport."""
    text = " ".join(fold(n) for n in names if n)
    for key, words in WORDS:
        if any(w in text for w in words):
            return key or None
    return "other"


# ---------------------------------------------------------------------- sports and goals
def custom(db: Database) -> list[dict]:
    return json.loads(db.get_state("sport:custom") or "[]")


def catalog(db: Database) -> list[dict]:
    out = [{"id": k, "label": label, "measure": measure, "custom": False}
           for k, (label, measure, _) in SPORTS.items()]
    return out + [{"id": c["id"], "label": c["label"], "measure": "pace" if c.get("distance") else None, "custom": True}
                  for c in custom(db)]


def add_sport(db: Database, label: str, distance: bool = False) -> str:
    label = " ".join(str(label or "").split())[:30]
    if not label:
        raise SportError("donne un nom à ce sport")
    for s in catalog(db):
        if fold(s["label"]) == fold(label):
            return s["id"]
    key = "x_" + (re.sub(r"[^a-z0-9]+", "_", fold(label)).strip("_") or "sport")
    taken = {s["id"] for s in catalog(db)}
    while key in taken:
        key += "_2"
    db.set_state("sport:custom", json.dumps([*custom(db), {"id": key, "label": label, "distance": bool(distance)}]))
    return key


def goals(db: Database) -> dict:
    return {**DEFAULT_GOALS, **json.loads(db.get_state("sport:goals") or "{}")}


def set_goals(db: Database, minutes: int | None = None, steps: int | None = None, sports: dict | None = None) -> dict:
    now = goals(db)
    if minutes is not None:
        if not 10 <= minutes <= 3000:
            raise SportError("objectif de 10 à 3000 minutes par semaine")
        now["minutes"] = int(minutes)
    if steps is not None:
        if not 500 <= steps <= 60000:
            raise SportError("objectif de 500 à 60000 pas par jour")
        now["steps"] = int(steps)
    if sports is not None:
        known = {s["id"] for s in catalog(db)}
        now["sports"] = {k: int(v) for k, v in sports.items() if k in known and k != "gym" and 1 <= int(v or 0) <= 14}
    db.set_state("sport:goals", json.dumps(now))
    return now


# ---------------------------------------------------------------------- tracks
def haversine(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b_lon - a_lon) / 2) ** 2)
    return 2 * 6371000 * math.asin(min(1.0, math.sqrt(h)))


def build_track(samples: list[dict]) -> dict | None:
    """Samples in time order {t: seconds, d: metres, hr, alt, lat, lon} → thinned columns plus the split of each
    full kilometre (computed before thinning)."""
    rows = [s for s in samples if s.get("t") is not None]
    if len(rows) < 2:
        return None
    km, mark, prev, beats = [], 0.0, None, []
    for s in rows:
        if s.get("d") is None:
            continue
        if s.get("hr"):
            beats.append(s["hr"])
        while prev and s["d"] >= (len(km) + 1) * 1000 and s["d"] > prev["d"]:
            edge = (len(km) + 1) * 1000
            t = prev["t"] + (s["t"] - prev["t"]) * (edge - prev["d"]) / (s["d"] - prev["d"])
            km.append({"s": round(t - mark), "hr": round(sum(beats) / len(beats)) if beats else None})
            mark, beats = t, []
        prev = s
    step = max(1, math.ceil(len(rows) / MAX_SAMPLES))
    thin = rows[::step]
    if thin[-1] is not rows[-1]:
        thin.append(rows[-1])
    out: dict = {"km": km}
    for key, digits in (("t", 0), ("d", 0), ("hr", 0), ("alt", 1), ("lat", 5), ("lon", 5)):
        col = [None if s.get(key) is None else round(s[key], digits) if digits else round(s[key]) for s in thin]
        if any(v is not None for v in col):
            out[key] = col
    return out


# ---------------------------------------------------------------------- write
def _span(start: str, seconds: int) -> tuple[datetime, datetime]:
    a = datetime.fromisoformat(start)
    return a, a + timedelta(seconds=seconds)


def _same(a_start: str, a_s: int, b_start: str, b_s: int) -> bool:
    a0, a1 = _span(a_start, a_s)
    b0, b1 = _span(b_start, b_s)
    shared = (min(a1, b1) - max(a0, b0)).total_seconds()
    return shared > MANUAL_SAME_S * max(60, min(a_s, b_s))


MEASURED = ("sport", "name", "date", "start", "duration_s", "distance_m", "elev_m", "kcal", "avg_hr", "max_hr", "zones",
            "track")


def store(db: Database, source: str, items: list[dict], now: datetime) -> int:
    """Activities read by an adapter. Returns how many are new. Fields given by hand (effort, note) are kept."""
    ensure(db)
    added = 0
    with db.conn:
        for it in items:
            if not it.get("sport") or (it.get("duration_s") or 0) < 60:
                continue
            row = {k: it.get(k) for k in MEASURED}
            row["name"] = str(row["name"] or "")[:80]
            row["date"] = row["start"][:10]
            for k in ("zones", "track"):
                row[k] = json.dumps(row[k], separators=(",", ":")) if row[k] else None
            stamp = now.isoformat(timespec="minutes")
            known = db.conn.execute("SELECT id FROM sport_activities WHERE source = ? AND ext_id = ?",
                                    (source, str(it["ext_id"]))).fetchone()
            if known:
                # a later read without the track (list only) must not erase it
                sets = ", ".join(f"{k} = COALESCE(:{k}, {k})" for k in MEASURED)
                db.conn.execute(f"UPDATE sport_activities SET {sets}, updated_at = :stamp WHERE id = :id",
                                {**row, "stamp": stamp, "id": known["id"]})
                continue
            twin = None
            for r in db.conn.execute("SELECT * FROM sport_activities WHERE source != ? AND sport = ? AND date BETWEEN ? AND ?",
                                     (source, row["sport"], _shift(row["date"], -1), _shift(row["date"], 1))):
                if _same(r["start"], r["duration_s"], row["start"], row["duration_s"]):
                    twin = r
                    break
            if twin is not None and twin["source"] != "manual":
                continue                           # the other watch already has this outing
            if twin is not None:                   # typed by hand first: the watch fills it in
                sets = ", ".join(f"{k} = COALESCE(:{k}, {k})" for k in MEASURED if k != "name")
                db.conn.execute(f"UPDATE sport_activities SET {sets}, source = :source, ext_id = :ext, updated_at = :stamp "
                                "WHERE id = :id", {**row, "source": source, "ext": str(it["ext_id"]), "stamp": stamp,
                                                   "id": twin["id"]})
                continue
            cols = ", ".join(MEASURED)
            db.conn.execute(f"INSERT INTO sport_activities (source, ext_id, {cols}, updated_at) VALUES "
                            f"(:source, :ext, {', '.join(':' + k for k in MEASURED)}, :stamp)",
                            {**row, "source": source, "ext": str(it["ext_id"]), "stamp": stamp})
            added += 1
    return added


def _shift(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def tracked_ids(db: Database, source: str) -> set[str]:
    """Activities already read in full: only the others need their detail."""
    ensure(db)
    return {r["ext_id"] for r in db.conn.execute(
        "SELECT ext_id FROM sport_activities WHERE source = ? AND (track IS NOT NULL OR hidden = 1)", (source,))}


def _check(db: Database, fields: dict, now: datetime) -> dict:
    out = {}
    if "sport" in fields:
        if fields["sport"] == "gym":
            raise SportError("les séances de salle se notent dans la page Salle")
        if fields["sport"] not in {s["id"] for s in catalog(db)}:
            raise SportError("sport inconnu")
        out["sport"] = fields["sport"]
    if "start" in fields:
        try:
            start = datetime.fromisoformat(str(fields["start"])[:16])
        except ValueError:
            raise SportError("date ou heure invalide") from None
        if start.date() > now.date() or start.year < 2000:
            raise SportError("cette date n'est pas encore passée" if start.year >= 2000 else "date invalide")
        out["start"], out["date"] = start.strftime("%Y-%m-%dT%H:%M"), start.date().isoformat()
    if "minutes" in fields:
        minutes = fields["minutes"]
        if minutes is None or not 1 <= minutes <= 24 * 60:
            raise SportError("durée de 1 minute à 24 heures")
        out["duration_s"] = round(minutes * 60)
    if "km" in fields:
        km = fields["km"]
        if km is not None and not 0 < km <= 1000:
            raise SportError("distance de 0 à 1000 km")
        out["distance_m"] = None if km is None else round(km * 1000)
    if "effort" in fields:
        effort = fields["effort"]
        if effort is not None and effort not in range(1, 11):
            raise SportError("effort de 1 à 10")
        out["effort"] = effort
    if "name" in fields:
        out["name"] = " ".join(str(fields["name"] or "").split())[:80]
    if "note" in fields:
        out["note"] = str(fields["note"] or "").strip()[:1000]
    return out


def add(db: Database, now: datetime, *, sport: str, start: str, minutes: float, km: float | None = None,
        effort: int | None = None, name: str = "", note: str = "") -> int:
    ensure(db)
    row = _check(db, {"sport": sport, "start": start, "minutes": minutes, "km": km, "effort": effort, "name": name,
                      "note": note}, now)
    row["updated_at"] = now.isoformat(timespec="minutes")
    with db.conn:
        return db.conn.execute(f"INSERT INTO sport_activities (source, {', '.join(row)}) VALUES ('manual', "
                               f"{', '.join(':' + k for k in row)})", row).lastrowid


def edit(db: Database, activity_id: int, now: datetime, fields: dict) -> None:
    ensure(db)
    row = db.conn.execute("SELECT source FROM sport_activities WHERE id = ? AND hidden = 0", (activity_id,)).fetchone()
    if not row:
        raise SportError("activité introuvable")
    if row["source"] != "manual":                  # what the watch measured stays as measured
        fields = {k: v for k, v in fields.items() if k in ("effort", "note")}
    out = _check(db, fields, now)
    if out:
        with db.conn:
            db.conn.execute(f"UPDATE sport_activities SET {', '.join(f'{k} = :{k}' for k in out)} WHERE id = :id",
                            {**out, "id": activity_id})


def delete(db: Database, activity_id: int) -> None:
    """A watch activity is hidden, else the next sync would bring it back."""
    ensure(db)
    with db.conn:
        db.conn.execute("DELETE FROM sport_activities WHERE id = ? AND source = 'manual'", (activity_id,))
        db.conn.execute("UPDATE sport_activities SET hidden = 1 WHERE id = ?", (activity_id,))


# ---------------------------------------------------------------------- read
def max_pulse(db: Database) -> int:
    row = db.conn.execute("SELECT MAX(max_hr) AS m FROM sport_activities WHERE hidden = 0").fetchone()
    return max(185, row["m"] or 0)


def estimate_effort(sport: str, avg_hr: int | None, top: int) -> int:
    if avg_hr:
        share = avg_hr / top
        for limit, effort in ((0.55, 2), (0.62, 3), (0.68, 4), (0.74, 5), (0.79, 6), (0.84, 7), (0.89, 8), (0.94, 9)):
            if share < limit:
                return effort
        return 10
    return SPORTS.get(sport, SPORTS["other"])[2]


def _light(db: Database, r, top: int) -> dict:
    effort = r["effort"] or estimate_effort(r["sport"], r["avg_hr"], top)
    minutes = round(r["duration_s"] / 60)
    return {"id": r["id"], "sport": r["sport"], "name": r["name"], "date": r["date"], "start": r["start"],
            "duration_s": r["duration_s"], "minutes": minutes, "distance_m": r["distance_m"], "elev_m": r["elev_m"],
            "kcal": r["kcal"], "avg_hr": r["avg_hr"], "max_hr": r["max_hr"], "effort": effort,
            "effort_given": r["effort"] is not None, "load": effort * minutes, "source": r["source"],
            "workout": None, "note": r["note"]}


def activities(db: Database, first: str, last: str) -> list[dict]:
    """Every activity between two days, gym sessions included, oldest first. A gym session also seen by the watch is
    one activity: the session, with the watch's pulse and calories."""
    ensure(db)
    top = max_pulse(db)
    seen = [_light(db, r, top) for r in db.conn.execute(
        "SELECT * FROM sport_activities WHERE hidden = 0 AND date BETWEEN ? AND ? ORDER BY start", (first, last))]
    out = [a for a in seen if a["sport"] != "gym"]
    lifts = [a for a in seen if a["sport"] == "gym"]
    for w in db.workouts_between(first, last):
        start = datetime.fromisoformat(w["start"]).replace(tzinfo=None)
        end = datetime.fromisoformat(w["end"]).replace(tzinfo=None) if w["end"] else None
        seconds = max(0, round((end - start).total_seconds())) if end else 0
        clock = start.strftime("%Y-%m-%dT%H:%M")
        watch = next((a for a in lifts if a["date"] == w["date"]
                      and (not seconds or _same(a["start"], a["duration_s"], clock, seconds))), None)
        if watch:
            lifts.remove(watch)
        seconds = seconds or (watch["duration_s"] if watch else 60 * 60)
        effort = estimate_effort("gym", None, top)
        out.append({"id": None, "sport": "gym", "name": w["session"] or w["title"], "date": w["date"], "start": clock,
                    "duration_s": seconds, "minutes": round(seconds / 60), "distance_m": None, "elev_m": None,
                    "kcal": watch["kcal"] if watch else None, "avg_hr": watch["avg_hr"] if watch else None,
                    "max_hr": watch["max_hr"] if watch else None, "effort": effort, "effort_given": False,
                    "load": effort * round(seconds / 60), "source": "salle", "workout": w["id"], "note": ""})
    return sorted(out + lifts, key=lambda a: a["start"])


def detail(db: Database, activity_id: int) -> dict:
    ensure(db)
    r = db.conn.execute("SELECT * FROM sport_activities WHERE id = ? AND hidden = 0", (activity_id,)).fetchone()
    if not r:
        raise SportError("activité introuvable")
    return {**_light(db, r, max_pulse(db)), "zones": json.loads(r["zones"]) if r["zones"] else None,
            "track": json.loads(r["track"]) if r["track"] else None}


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _steps(db: Database, first: date, today: date) -> list[dict]:
    from . import watches
    watches.ensure(db)
    got = {r["date"]: r["s"] for r in db.conn.execute(
        "SELECT date, MAX(steps) AS s FROM watch_daily WHERE date BETWEEN ? AND ? GROUP BY date",
        (first.isoformat(), today.isoformat()))}
    days = [first + timedelta(days=i) for i in range((today - first).days + 1)]
    return [{"date": d.isoformat(), "steps": got.get(d.isoformat())} for d in days]


def load_state(acts: list[dict], today: date) -> dict | None:
    """The last 7 days against the usual week (mean of the 4 weeks before). None without 3 weeks of history."""
    week_start = (today - timedelta(days=6)).isoformat()
    before = (today - timedelta(days=34)).isoformat()
    past = [a for a in acts if before <= a["date"] < week_start]
    if not past or (today - date.fromisoformat(past[0]["date"])).days < 21:
        return None
    usual = sum(a["load"] for a in past) / 4
    now = sum(a["load"] for a in acts if week_start <= a["date"] <= today.isoformat())
    if not usual:
        return None
    ratio = now / usual
    level = "low" if ratio < 0.7 else "ok" if ratio <= 1.3 else "high" if ratio <= 1.6 else "peak"
    return {"now": round(now), "usual": round(usual), "ratio": round(ratio, 2), "level": level}


def records(db: Database, sport: str) -> list[dict]:
    """Best values of one sport, each with its activity. Best kilometres come from the splits (full kilometres)."""
    ensure(db)
    rows = db.conn.execute("SELECT id, date, duration_s, distance_m, elev_m, track FROM sport_activities "
                           "WHERE hidden = 0 AND sport = ? ORDER BY date", (sport,)).fetchall()
    measure = next((s["measure"] for s in catalog(db) if s["id"] == sport), None)
    best: dict[str, dict] = {}

    def keep(key: str, label: str, value: float | None, unit: str, r, low: bool = False) -> None:
        if value and (key not in best or (value < best[key]["value"] if low else value > best[key]["value"])):
            best[key] = {"key": key, "label": label, "value": value, "unit": unit, "id": r["id"], "date": r["date"]}

    for r in rows:
        keep("distance", "Plus longue distance", r["distance_m"], "m", r)
        keep("time", "Plus longue durée", r["duration_s"], "s", r)
        keep("elev", "Plus gros dénivelé", r["elev_m"], "up", r)
        if measure == "speed" and (r["distance_m"] or 0) >= 5000:
            keep("speed", "Meilleure moyenne", r["distance_m"] / r["duration_s"] * 3.6, "kmh", r)
        if sport == "run" and r["track"]:
            splits = [k["s"] for k in json.loads(r["track"]).get("km") or []]
            for n in (1, 5, 10):
                if len(splits) >= n:
                    keep(f"km{n}", f"{n} km le plus rapide" if n > 1 else "Kilomètre le plus rapide",
                         min(sum(splits[i:i + n]) for i in range(len(splits) - n + 1)), "s", r, low=True)
    return [best[k] for k in ("distance", "km1", "km5", "km10", "speed", "time", "elev") if k in best]


def _group(acts: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for a in acts:
        g = out.setdefault(a["sport"], {"count": 0, "minutes": 0, "distance_m": 0})
        g["count"] += 1
        g["minutes"] += a["minutes"]
        g["distance_m"] += a["distance_m"] or 0
    return out


def overview(db: Database, today: date, weeks: int = 12) -> dict:
    start = monday(today)
    first = start - timedelta(weeks=weeks - 1)
    acts = activities(db, first.isoformat(), today.isoformat())
    aim = goals(db)
    week = [a for a in acts if a["date"] >= start.isoformat()]
    series = []
    for i in range(weeks):
        a, b = first + timedelta(weeks=i), first + timedelta(weeks=i, days=6)
        mine = [x for x in acts if a.isoformat() <= x["date"] <= b.isoformat()]
        series.append({"start": a.isoformat(), "minutes": sum(x["minutes"] for x in mine), "count": len(mine),
                       "load": sum(x["load"] for x in mine), "sports": {k: v["minutes"] for k, v in _group(mine).items()}})
    held = 0
    for w in reversed(series[:-1]):
        if w["minutes"] < aim["minutes"]:
            break
        held += 1
    held += series[-1]["minutes"] >= aim["minutes"]
    steps = _steps(db, today - timedelta(days=13), today)
    known = [s["steps"] for s in steps[-7:] if s["steps"] is not None]
    last = db.conn.execute("SELECT id FROM sport_activities WHERE hidden = 0 AND sport != 'gym' ORDER BY start DESC "
                           "LIMIT 1").fetchone()
    return {
        "today": today.isoformat(), "goals": aim, "sports": catalog(db), "streak": held,
        "week": {"start": start.isoformat(), "minutes": sum(a["minutes"] for a in week), "count": len(week),
                 "distance_m": sum(a["distance_m"] or 0 for a in week), "kcal": sum(a["kcal"] or 0 for a in week),
                 "sports": _group(week),
                 "days": [{"date": (start + timedelta(days=i)).isoformat(),
                           "items": [a for a in week if a["date"] == (start + timedelta(days=i)).isoformat()]}
                          for i in range(7)]},
        "weeks": series,
        "steps": {"days": steps, "today": steps[-1]["steps"], "avg": round(sum(known) / len(known)) if known else None},
        "load": load_state(acts, today),
        "last": detail(db, last["id"]) if last else None,
        "recent": list(reversed(acts))[:6],
    }


def history(db: Database, today: date, before: str | None = None, sport: str | None = None, limit: int = 40) -> dict:
    """The list, newest first. `before` is the start of the last one shown."""
    ensure(db)
    first = min((r["d"] for r in (
        db.conn.execute("SELECT MIN(date) AS d FROM sport_activities WHERE hidden = 0").fetchone(),
        db.conn.execute("SELECT MIN(date) AS d FROM workouts").fetchone()) if r["d"]), default=today.isoformat())
    every = activities(db, first, (before or today.isoformat())[:10])
    counts: dict[str, int] = {}
    if before is None:
        for a in every:
            counts[a["sport"]] = counts.get(a["sport"], 0) + 1
    got = [a for a in reversed(every) if (not sport or a["sport"] == sport) and (not before or a["start"] < before)]
    return {"items": got[:limit], "more": len(got) > limit, "counts": counts}


def progress(db: Database, today: date, sport: str, days: int = 180) -> dict:
    """One sport over a period: its weeks, each outing (pace, pulse) and its records."""
    if sport not in {s["id"] for s in catalog(db)}:
        raise SportError("sport inconnu")
    first = monday(today - timedelta(days=days - 1))
    acts = [a for a in activities(db, first.isoformat(), today.isoformat()) if a["sport"] == sport]
    weeks, d = [], first
    while d <= today:
        end = d + timedelta(days=6)
        mine = [a for a in acts if d.isoformat() <= a["date"] <= end.isoformat()]
        weeks.append({"start": d.isoformat(), "count": len(mine), "minutes": sum(a["minutes"] for a in mine),
                      "distance_m": sum(a["distance_m"] or 0 for a in mine)})
        d += timedelta(days=7)
    return {"sport": sport, "weeks": weeks, "points": acts, "records": records(db, sport),
            "totals": {"count": len(acts), "minutes": sum(a["minutes"] for a in acts),
                       "distance_m": sum(a["distance_m"] or 0 for a in acts), "elev_m": sum(a["elev_m"] or 0 for a in acts)}}


def day_lines(db: Database, first: str, last: str) -> list[dict]:
    """Activities besides the gym, short, for Milon's reviews."""
    labels = {s["id"]: s["label"] for s in catalog(db)}
    return [{"date": a["date"], "sport": labels.get(a["sport"], a["sport"]), "name": a["name"], "minutes": a["minutes"],
             "km": round(a["distance_m"] / 1000, 2) if a["distance_m"] else None, "avg_hr": a["avg_hr"],
             "effort_10": a["effort"] if a["effort_given"] else None, "note": a["note"]}
            for a in activities(db, first, last) if a["sport"] != "gym"]

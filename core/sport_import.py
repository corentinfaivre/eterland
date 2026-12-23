"""Adapters that fill the Sport page (core/sport.py) and the days of a watch (core/watches.py).

- Garmin: the activity list, then the detail (GPS, pulse) of the ones not read yet.
- Apple Santé: what the iPhone sends to POST /api/apple. Two shapes: the JSON of the app Health Auto Export
  (versions 1 and 2, https://help.healthyapps.dev/en/health-auto-export/export-format/) and a flat dictionary, easy
  to build in a Raccourci: {"steps": 8123, "rhr": 52, "hrv": 61, "bed": "23:40", "wake": "07:10"}.
  Numbers may come as text ("8 123,4").
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from . import sport, watches
from .db import Database

GARMIN_FIRST_DAYS = 90
GARMIN_DAYS = 7
GARMIN_DETAILS = 25            # details read per sync, the rest at the next ones
MAX_WORKOUTS = 2000


class ImportProblem(ValueError):
    pass


# ---------------------------------------------------------------------- Garmin
def garmin_activity(a: dict, samples: list[dict] | None = None) -> dict | None:
    """One activity of Garmin's list (and its detail samples) → a row for sport.store."""
    kind = (a.get("activityType") or {}).get("typeKey") or ""
    key = sport.recognise(kind)
    if key == "other":
        key = sport.recognise(a.get("activityName") or "")
    if not key or not a.get("startTimeLocal") or not a.get("activityId"):
        return None
    r = lambda v: None if v is None else round(v)  # noqa: E731
    zones = [a.get(f"hrTimeInZone_{i}") for i in range(1, 6)]
    return {"ext_id": a["activityId"], "sport": key, "name": a.get("activityName") or "",
            "start": str(a["startTimeLocal"]).replace(" ", "T")[:16],
            "duration_s": r(a.get("movingDuration") or a.get("duration") or 0) if key in ("ride", "hike", "walk")
            else r(a.get("duration") or 0),
            "distance_m": r(a.get("distance")) or None, "elev_m": r(a.get("elevationGain")), "kcal": r(a.get("calories")),
            "avg_hr": r(a.get("averageHR")), "max_hr": r(a.get("maxHR")),
            "zones": [round(z or 0) for z in zones] if any(zones) else None,
            "track": sport.build_track(samples) if samples else None}


def garmin_samples(details: dict) -> list[dict]:
    """The detail answer holds one list of values per sample, named by metricDescriptors."""
    names = {d["metricsIndex"]: d["key"] for d in details.get("metricDescriptors") or []
             if isinstance(d.get("metricsIndex"), int) and d.get("key")}
    wanted = {"sumDistance": "d", "directHeartRate": "hr", "directElevation": "alt", "directLatitude": "lat",
              "directLongitude": "lon"}
    out, zero = [], None
    for s in details.get("activityDetailMetrics") or []:
        values = {names[i]: v for i, v in enumerate(s.get("metrics") or []) if i in names}
        t = values.get("sumElapsedDuration", values.get("sumDuration"))
        if t is None and values.get("directTimestamp") is not None:
            zero = values["directTimestamp"] if zero is None else zero
            t = (values["directTimestamp"] - zero) / 1000
        if t is not None:
            out.append({"t": t, **{to: values.get(key) for key, to in wanted.items()}})
    return sorted(out, key=lambda s: s["t"])


def garmin_fetch(tokens: str, first: date, last: date, known: set[str]) -> tuple[list[dict], str]:
    """The activities of the period and the refreshed tokens. No db access here (network calls)."""
    client = watches.CLIENT()
    try:
        client.login(tokenstore=tokens)
        listed = client.get_activities_by_date(first.isoformat(), last.isoformat())
    except Exception as exc:  # noqa: BLE001 - the library raises several kinds
        raise watches.WatchError(watches._message(exc)) from None
    out, read = [], 0
    for a in listed or []:
        samples = None
        if str(a.get("activityId")) not in known and read < GARMIN_DETAILS:
            read += 1
            try:
                samples = garmin_samples(client.get_activity_details(str(a["activityId"]), 1000, 0))
            except Exception:  # noqa: BLE001 - the activity still counts without its detail
                samples = None
        row = garmin_activity(a, samples)
        if row:
            out.append(row)
    return out, client.client.dumps()


def garmin_period(db: Database, today: date) -> tuple[date, date, set[str]]:
    known = sport.tracked_ids(db, "garmin")
    done = db.get_state("sport:garmin_since")
    return today - timedelta(days=(GARMIN_DAYS if done else GARMIN_FIRST_DAYS) - 1), today, known


# ---------------------------------------------------------------------- Apple Santé
def number(value) -> float | None:
    """8123, "8 123,4", "52 count/min", {"qty": 52} → float."""
    if isinstance(value, dict):
        value = value.get("qty", value.get("Avg", value.get("avg")))
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value == value and abs(value) < 1e9 else None
    text = re.sub(r"[\s\u00a0\u202f]", "", str(value))
    m = re.match(r"-?\d+(?:[.,]\d+)*", text)
    if not m:
        return None
    text = m.group()
    if "," in text and "." in text:
        text = text.replace(",", "") if text.rfind(".") > text.rfind(",") else text.replace(".", "").replace(",", ".")
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def when(value) -> datetime | None:
    """"2026-12-23 08:10:00 +0100" or ISO 8601, as the local time written in it."""
    text = str(value or "").strip().replace("\u202f", " ")
    m = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2})?)(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?", text)
    if m:
        hms = m.group(2) if len(m.group(2)) == 8 else m.group(2) + ":00"
        try:
            got = datetime.fromisoformat(f"{m.group(1)}T{hms}")
        except ValueError:
            return None
        if m.group(3) == "Z":                      # sent in UTC: back to the server's time
            return got.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        return got
    try:
        return datetime.fromisoformat(text[:10]) if text else None
    except ValueError:
        return None


def _clock(value) -> datetime | None:
    """"7:10", "07h10" or a full date, for the hours of a night."""
    m = re.match(r"(\d{1,2})[:h](\d{2})", str(value or "").strip())
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return datetime(2000, 1, 1, int(m.group(1)), int(m.group(2)))
    return None if m or not value or ":" not in str(value) else when(value)


def _in(value, table: dict[str, float]) -> float | None:
    """A {"qty", "units"} measure in the base unit of `table` (factor by unit)."""
    n = number(value)
    if n is None:
        return None
    unit = sport.fold(value.get("units", "")) if isinstance(value, dict) else ""
    return n * table.get(unit, 1)


KM = {"km": 1000, "mi": 1609.344, "m": 1, "": 1000}
KCAL = {"kj": 0.239006}
METRES = {"ft": 0.3048}


def apple_workout(w: dict) -> dict | None:
    """A workout of Health Auto Export (v1 or v2), or the short one: {name, start, minutes, km, kcal, hr}."""
    name = str(w.get("name") or w.get("sport") or w.get("workoutActivityType") or "")
    start = when(w.get("start") or w.get("startDate"))
    key = sport.recognise(name)
    if not start or not key:
        return None
    end = when(w.get("end") or w.get("endDate"))
    seconds = (end - start).total_seconds() if end else (number(w.get("minutes")) or 0) * 60 or number(w.get("duration")) or 0
    beats = []
    for h in w.get("heartRateData") or []:
        at, bpm = when(h.get("date")), number(h.get("Avg", h.get("qty")))
        if at and bpm:
            beats.append(((at - start).total_seconds(), bpm))
    beats.sort()
    samples, d, prev, j = [], 0.0, None, 0
    for p in w.get("route") or []:
        lat, lon = number(p.get("latitude", p.get("lat"))), number(p.get("longitude", p.get("lon")))
        at = when(p.get("timestamp"))
        if lat is None or lon is None or not at:
            continue
        if prev:
            d += sport.haversine(*prev, lat, lon)
        prev = (lat, lon)
        t = (at - start).total_seconds()
        while j + 1 < len(beats) and beats[j + 1][0] <= t:
            j += 1
        samples.append({"t": t, "d": d, "lat": lat, "lon": lon, "alt": number(p.get("altitude")),
                        "hr": beats[j][1] if beats else None})
    if not samples and beats:
        samples = [{"t": t, "hr": bpm} for t, bpm in beats]
    hr = w.get("heartRate") if isinstance(w.get("heartRate"), dict) else {}
    avg = number(w.get("avgHeartRate")) or number(hr.get("avg")) or number(w.get("hr")) \
        or (sum(b for _, b in beats) / len(beats) if beats else None)
    top = number(w.get("maxHeartRate")) or number(hr.get("max")) or (max(b for _, b in beats) if beats else None)
    energy = w.get("activeEnergyBurned", w.get("activeEnergy", w.get("kcal")))
    energy = None if isinstance(energy, list) else _in(energy, KCAL)
    distance = _in(w.get("distance", w.get("km")), KM) or (d if d > 50 else None)
    up = _in(w.get("elevationUp") or (w.get("elevation") or {}).get("ascent"), METRES)
    r = lambda v: None if v is None else round(v)  # noqa: E731
    return {"ext_id": str(w.get("id") or start.isoformat()), "sport": key, "name": name,
            "start": start.strftime("%Y-%m-%dT%H:%M"), "duration_s": round(seconds), "distance_m": r(distance) or None,
            "elev_m": r(up), "kcal": r(energy), "avg_hr": r(avg), "max_hr": r(top), "zones": None,
            "track": sport.build_track(samples) if samples else None}


STAGES = {"deep": "deep_min", "core": "light_min", "rem": "rem_min", "awake": "awake_min"}


def _nights(data: list[dict]) -> dict[str, dict]:
    """sleep_analysis: one entry per night (summarised) or one per segment. Rows by day of the wake-up."""
    out: dict[str, dict] = {}
    segments = []
    for e in data:
        end = when(e.get("sleepEnd"))
        if end:
            start = when(e.get("sleepStart"))
            total = number(e.get("totalSleep")) or number(e.get("asleep"))
            row = {f: round(number(e[k]) * 60) for k, f in STAGES.items() if number(e.get(k)) is not None}
            out[end.date().isoformat()] = {**row, "sleep_min": round(total * 60) if total else None,
                                           "bed": f"{start:%H:%M}" if start else None, "wake": f"{end:%H:%M}"}
        elif e.get("value") and e.get("startDate", e.get("start")):
            a, b = when(e.get("startDate") or e.get("start")), when(e.get("endDate") or e.get("end"))
            if a and b and b > a:
                segments.append((a, b, sport.fold(e["value"])))
    segments.sort()
    night: list = []
    for seg in [*segments, None]:
        if night and (seg is None or seg[0] - max(s[1] for s in night) > timedelta(hours=3)):
            asleep = [s for s in night if s[2] not in ("awake", "in bed", "inbed")]
            if asleep:
                row: dict = {}
                for a, b, kind in night:
                    if kind in STAGES:
                        row[STAGES[kind]] = row.get(STAGES[kind], 0) + (b - a).total_seconds() / 60
                a, b = min(s[0] for s in asleep), max(s[1] for s in asleep)
                slept = sum((s[1] - s[0]).total_seconds() for s in asleep) / 60
                if slept >= 120:                   # a nap is not the night
                    out[b.date().isoformat()] = {**{k: round(v) for k, v in row.items()}, "sleep_min": round(slept),
                                                 "bed": f"{a:%H:%M}", "wake": f"{b:%H:%M}"}
            night = []
        if seg:
            night.append(seg)
    return out


def apple_days(metrics: list[dict]) -> dict[str, dict]:
    """watch_daily rows from the metrics of Health Auto Export. Unknown metrics are left out."""
    rows: dict[str, dict] = {}
    for m in metrics:
        if not isinstance(m, dict):
            continue
        name, data = str(m.get("name") or ""), [e for e in m.get("data") or [] if isinstance(e, dict)]
        if name == "sleep_analysis":
            for day, row in _nights(data).items():
                rows.setdefault(day, {}).update(row)
            continue
        by_day: dict[str, list[dict]] = {}
        for e in data:
            at = when(e.get("date"))
            if at:
                by_day.setdefault(at.date().isoformat(), []).append(e)
        for day, entries in by_day.items():
            values = [v for v in (number(e) for e in entries) if v is not None]
            row = rows.setdefault(day, {})
            if name == "step_count" and values:
                row["steps"] = round(sum(values))
            elif name == "resting_heart_rate" and values:
                row["rhr"] = round(values[-1])
            elif name == "heart_rate_variability" and values:
                row["hrv"] = round(sum(values) / len(values))
            elif name == "vo2_max" and values:
                row["vo2max"] = round(values[-1], 1)
            elif name == "heart_rate":
                tops = [v for v in (number(e.get("Max")) for e in entries) if v]
                if tops:
                    row["max_hr"] = round(max(tops))
    return {d: r for d, r in rows.items() if r}


FLAT = {"steps": ("steps", "pas"), "rhr": ("rhr", "pouls"), "hrv": ("hrv", "vfc"), "vo2max": ("vo2max", "vo2"),
        "max_hr": ("max_hr", "pouls_max")}
LIMITS = {"steps": (0, 200000), "rhr": (25, 150), "hrv": (1, 400), "vo2max": (10, 100), "max_hr": (40, 250)}


def read_apple(payload, today: date) -> tuple[dict[str, dict], list[dict]]:
    """(watch_daily rows, activities) from either shape."""
    if not isinstance(payload, dict):
        raise ImportProblem("un dictionnaire JSON est attendu")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    days = apple_days(data.get("metrics") or []) if isinstance(data.get("metrics"), list) else {}
    flat = {}
    for field, names in FLAT.items():
        value = next((number(data[n]) for n in names if n in data), None)
        if value is not None:
            flat[field] = round(value, 1) if field == "vo2max" else round(value)
    clocks = [_clock(data.get(k)) for k in ("bed", "wake")]
    if all(clocks):
        bed, wake = clocks
        flat.update(bed=f"{bed:%H:%M}", wake=f"{wake:%H:%M}",
                    sleep_min=((wake.hour - bed.hour) * 60 + wake.minute - bed.minute) % (24 * 60))
    if flat:
        at = when(data.get("date"))
        days.setdefault((at.date() if at else today).isoformat(), {}).update(flat)
    for row in days.values():
        for field, (low, high) in LIMITS.items():
            if row.get(field) is not None and not low <= row[field] <= high:
                row.pop(field)
    raw = data.get("workouts")
    found = [apple_workout(w) for w in raw[:MAX_WORKOUTS] if isinstance(w, dict)] if isinstance(raw, list) else []
    last = (today + timedelta(days=1)).isoformat()
    return {d: r for d, r in days.items() if r and d <= last}, [w for w in found if w and w["start"][:10] <= last]


def store_apple(db: Database, days: dict[str, dict], workouts: list[dict], now: datetime) -> dict:
    """An upload may hold only part of a day (steps since the last sync): known values are completed, never erased,
    and the steps of a day only go up."""
    watches.ensure(db)
    merged = {}
    for day, row in days.items():
        old = db.conn.execute("SELECT * FROM watch_daily WHERE date = ? AND provider = 'apple'", (day,)).fetchone()
        old = {f: old[f] for f in watches.FIELDS} if old else {}
        full = {**old, **{k: v for k, v in row.items() if v is not None}}
        for field in ("steps", "max_hr"):
            if old.get(field) and full.get(field):
                full[field] = max(old[field], full[field])
        merged[day] = full
    return {"days": watches.store(db, "apple", merged, now), "activities": sport.store(db, "apple", workouts, now)}

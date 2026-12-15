"""Hevy: public API client (needs Hevy Pro + API key) and CSV export parser (works with the free plan).

API: https://api.hevyapp.com/v1, header `api-key`. Workouts are normalised to:
{id, source, title, start, end, routine_id, updated_at, exercises: [{title, template_id, sets: [...]}]}
"""
from __future__ import annotations

import csv
import io
import logging
import time as clock
from collections.abc import Iterator
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger(__name__)
BASE_URL = "https://api.hevyapp.com/v1"
RETRY_STATUSES = {408, 429, 500, 502, 503, 504}


class HevyError(RuntimeError):
    pass


class HevyClient:
    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None, timeout: float = 30):
        self.client = httpx.Client(base_url=BASE_URL, headers={"api-key": api_key, "accept": "application/json"},
                                   timeout=timeout, transport=transport)

    def request(self, method: str, path: str, **kwargs) -> dict:
        for attempt in range(1, 5):
            response = self.client.request(method, path, **kwargs)
            if response.status_code in RETRY_STATUSES and attempt < 4:
                clock.sleep(2 * attempt)
                continue
            if response.status_code == 401:
                raise HevyError("clé API Hevy refusée (401) : vérifie HEVY_API_KEY et l'abonnement Pro")
            if response.status_code >= 400:
                raise HevyError(f"Hevy {method} {path} -> {response.status_code}: {response.text[:200]}")
            return response.json() if response.content else {}
        raise HevyError(f"Hevy {method} {path}: trop de tentatives")

    def _pages(self, path: str, key: str, page_size: int, **params) -> Iterator[dict]:
        page = 1
        while True:
            try:
                data = self.request("GET", path, params={"page": page, "pageSize": page_size, **params})
            except HevyError as exc:
                if "-> 404" in str(exc) and page > 1:
                    return  # past the last page
                raise
            yield from data.get(key) or []
            if page >= int(data.get("page_count") or 1):
                return
            page += 1

    # ------------------------------------------------------------------ reads
    def workout_events(self, since: str) -> Iterator[dict]:
        """Updated/deleted workouts since an ISO UTC timestamp, newest first."""
        return self._pages("/workouts/events", "events", 10, since=since)

    def exercise_templates(self) -> list[dict]:
        return list(self._pages("/exercise_templates", "exercise_templates", 100))

    def routines(self) -> list[dict]:
        return list(self._pages("/routines", "routines", 10))

    def routine_folders(self) -> list[dict]:
        return list(self._pages("/routine_folders", "routine_folders", 10))

    # ------------------------------------------------------------------ writes (scripts/hevy_routines.py)
    def create_exercise_template(self, title: str, exercise_type: str, equipment: str, muscle: str) -> str:
        data = self.request("POST", "/exercise_templates", json={"exercise": {
            "title": title, "exercise_type": exercise_type, "equipment_category": equipment,
            "muscle_group": muscle, "other_muscles": []}})
        return str(data.get("id") or data.get("exercise_template", {}).get("id") or data)

    def create_folder(self, title: str) -> int:
        data = self.request("POST", "/routine_folders", json={"routine_folder": {"title": title}})
        folder = data.get("routine_folder") or data
        return int(folder["id"])

    def create_routine(self, payload: dict) -> str:
        data = self.request("POST", "/routines", json={"routine": payload})
        routine = data.get("routine")
        routine = routine[0] if isinstance(routine, list) else routine
        return str(routine["id"])

    def update_routine(self, routine_id: str, payload: dict) -> None:
        payload = {k: v for k, v in payload.items() if k != "folder_id"}
        self.request("PUT", f"/routines/{routine_id}", json={"routine": payload})


# ---------------------------------------------------------------------- normalisation
def _parse_iso(value: str, tz: ZoneInfo) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(tz)


def workout_from_api(data: dict, tz: ZoneInfo) -> dict:
    return {
        "id": data["id"], "source": "hevy", "title": data.get("title") or "Séance",
        "start": _parse_iso(data["start_time"], tz),
        "end": _parse_iso(data["end_time"], tz) if data.get("end_time") else None,
        "routine_id": data.get("routine_id"), "updated_at": data.get("updated_at"),
        "note": (data.get("description") or "").strip() or None,
        "exercises": [{
            "title": e.get("title") or "?", "template_id": e.get("exercise_template_id"),
            "superset": e.get("superset_id"), "note": (e.get("notes") or "").strip() or None,
            "sets": [{"type": s.get("type") or "normal", "weight_kg": s.get("weight_kg"), "reps": s.get("reps"),
                      "distance_m": s.get("distance_meters"), "duration_s": s.get("duration_seconds"),
                      "rpe": s.get("rpe")} for s in e.get("sets") or []],
        } for e in sorted(data.get("exercises") or [], key=lambda e: e.get("index", 0))],
    }


CSV_DATE_FORMATS = ("%b %d, %Y, %I:%M %p", "%d %b %Y, %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")


def _parse_csv_date(value: str, tz: ZoneInfo) -> datetime:
    value = value.strip().replace(" ", " ")
    for fmt in CSV_DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=tz)  # the export uses local time
        except ValueError:
            continue
    raise ValueError(f"date Hevy non reconnue : {value!r} (mets Hevy en anglais pour l'export)")


def _num(value: str) -> float | None:
    value = (value or "").strip()
    return float(value) if value else None


def parse_csv(text: str, tz: ZoneInfo) -> list[dict]:
    """Hevy 'Export workouts' CSV (all workouts, one row per set) -> normalised workouts."""
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    needed = {"title", "start_time", "exercise_title", "set_index", "weight_kg", "reps"}
    if not rows or not needed <= set(rows[0]):
        raise ValueError("ce fichier ne ressemble pas à un export CSV de Hevy")
    workouts: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["title"], row["start_time"])
        if key not in workouts:
            start = _parse_csv_date(row["start_time"], tz)
            end = _parse_csv_date(row["end_time"], tz) if row.get("end_time") else None
            workouts[key] = {"id": f"csv:{start:%Y-%m-%dT%H:%M}", "source": "csv", "title": row["title"],
                             "start": start, "end": end, "routine_id": None, "updated_at": None, "exercises": [],
                             "note": (row.get("description") or "").strip() or None}
        exercises = workouts[key]["exercises"]
        if not exercises or exercises[-1]["title"] != row["exercise_title"] or row["set_index"] == "0":
            superset = (row.get("superset_id") or "").strip()
            exercises.append({"title": row["exercise_title"], "template_id": None, "sets": [],
                              "superset": int(superset) if superset.isdigit() else None,
                              "note": (row.get("exercise_notes") or "").strip() or None})
        reps = _num(row.get("reps"))
        duration = _num(row.get("duration_seconds"))
        distance = _num(row.get("distance_km"))
        exercises[-1]["sets"].append({
            "type": row.get("set_type") or "normal", "weight_kg": _num(row.get("weight_kg")),
            "reps": int(reps) if reps is not None else None,
            "distance_m": distance * 1000 if distance is not None else None,
            "duration_s": int(duration) if duration is not None else None, "rpe": _num(row.get("rpe"))})
    return list(workouts.values())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sync(client: HevyClient, db, training, tz: ZoneInfo, now: datetime) -> list[dict]:
    """Pull workout changes since the last sync. Returns the workouts that are new."""
    from .training import ingest  # local import: training does not depend on the network layer

    since = db.get_state("hevy_synced_at") or "1970-01-01T00:00:00Z"
    started = utc_now_iso()
    updated = []
    for event in client.workout_events(since):
        if event.get("type") == "deleted" and event.get("id"):
            if db.delete_workout(event["id"]):
                db.audit(now, "system", "workout_deleted", event["id"])
        elif event.get("workout"):
            updated.append(workout_from_api(event["workout"], tz))
    added = ingest(db, training, updated, now)
    db.set_state("hevy_synced_at", started)
    return added

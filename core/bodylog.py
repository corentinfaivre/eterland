"""Cœur et corps: body measurements (tour de taille, bras… in cm, one value per part and day), progress photos
(kept in the database, never sent anywhere), and the weight already logged for the Salle (table weights).
The heart values (resting pulse, HRV, VO2max) will come from the watch."""
from __future__ import annotations

import base64
import re
from datetime import date, datetime, timedelta

from .db import Database

PARTS = {
    "waist": "Taille", "chest": "Poitrine", "arm": "Bras", "thigh": "Cuisse", "hips": "Hanches",
    "neck": "Cou", "calf": "Mollet", "forearm": "Avant-bras",
}
POSES = {"front": "Face", "side": "Profil", "back": "Dos"}
MAX_PHOTO_BYTES = 2_500_000
DATA_URL = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS body_measures (
    date      TEXT NOT NULL,
    part      TEXT NOT NULL,
    cm        REAL NOT NULL,
    logged_at TEXT NOT NULL,
    PRIMARY KEY (date, part)
);
CREATE TABLE IF NOT EXISTS body_photos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    date       TEXT NOT NULL,
    pose       TEXT NOT NULL,
    mime       TEXT NOT NULL,
    data       BLOB NOT NULL,
    created_at TEXT NOT NULL
);
"""


class BodyError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def save_measures(db: Database, day: str, values: dict[str, float | None], now: datetime) -> None:
    """Measures of a day in cm; None removes one. Unknown parts and odd values are refused."""
    ensure(db)
    date.fromisoformat(day)
    for part, cm in values.items():
        if part not in PARTS:
            raise BodyError(f"mesure inconnue : {part}")
        if cm is None:
            db.conn.execute("DELETE FROM body_measures WHERE date = ? AND part = ?", (day, part))
            continue
        if not 10 <= float(cm) <= 250:
            raise BodyError(f"{PARTS[part]} : entre 10 et 250 cm")
        db.conn.execute("INSERT INTO body_measures (date, part, cm, logged_at) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(date, part) DO UPDATE SET cm = excluded.cm, logged_at = excluded.logged_at",
                        (day, part, round(float(cm), 1), now.isoformat(timespec="minutes")))
    db.conn.commit()


def save_photo(db: Database, day: str, pose: str, data_url: str, now: datetime) -> int:
    ensure(db)
    date.fromisoformat(day)
    if pose not in POSES:
        raise BodyError("pose : face, profil ou dos")
    m = DATA_URL.match(data_url or "")
    if not m:
        raise BodyError("photo illisible (JPEG, PNG ou WebP)")
    raw = base64.b64decode(m.group(2))
    if len(raw) > MAX_PHOTO_BYTES:
        raise BodyError("photo trop lourde (2,5 Mo max)")
    cur = db.conn.execute("INSERT INTO body_photos (date, pose, mime, data, created_at) VALUES (?, ?, ?, ?, ?)",
                          (day, pose, f"image/{m.group(1)}", raw, now.isoformat(timespec="minutes")))
    db.conn.commit()
    return int(cur.lastrowid)


def photo(db: Database, photo_id: int) -> tuple[str, bytes] | None:
    ensure(db)
    row = db.conn.execute("SELECT mime, data FROM body_photos WHERE id = ?", (photo_id,)).fetchone()
    return (row["mime"], bytes(row["data"])) if row else None


def delete_photo(db: Database, photo_id: int) -> None:
    ensure(db)
    db.conn.execute("DELETE FROM body_photos WHERE id = ?", (photo_id,))
    db.conn.commit()


def overview(db: Database, today: date, height_cm: float | None = None) -> dict:
    """Weight (180 days), the latest and first value of each measure with its history, the photos (newest first)."""
    ensure(db)
    first = (today - timedelta(days=179)).isoformat()
    weights = [{"date": r["date"], "kg": r["kg"]} for r in db.weights_between(first, today.isoformat())]
    last = weights[-1] if weights else None
    month_ago = next((w for w in reversed(weights) if w["date"] <= (today - timedelta(days=28)).isoformat()), None)
    rows = db.conn.execute("SELECT date, part, cm FROM body_measures ORDER BY date").fetchall()
    measures = []
    for key, label in PARTS.items():
        hist = [{"date": r["date"], "cm": r["cm"]} for r in rows if r["part"] == key]
        measures.append({"key": key, "label": label, "history": hist[-24:],
                         "last": hist[-1] if hist else None, "first": hist[0] if hist else None})
    photos = [{"id": r["id"], "date": r["date"], "pose": r["pose"], "pose_label": POSES[r["pose"]]}
              for r in db.conn.execute("SELECT id, date, pose FROM body_photos ORDER BY date DESC, id DESC")]
    bmi = round(last["kg"] / (height_cm / 100) ** 2, 1) if last and height_cm else None
    return {
        "weights": weights, "weight": last,
        "weight_month_delta": round(last["kg"] - month_ago["kg"], 1) if last and month_ago else None,
        "height_cm": height_cm, "bmi": bmi, "measures": measures, "photos": photos,
        "parts": PARTS, "poses": POSES,
    }


HEIGHT_KEY = "health_height_cm"


def height(db: Database) -> float | None:
    v = db.get_state(HEIGHT_KEY)
    return float(v) if v else None


def set_height(db: Database, cm: float | None) -> None:
    if cm is not None and not 120 <= float(cm) <= 230:
        raise BodyError("taille entre 120 et 230 cm")
    db.set_state(HEIGHT_KEY, "" if cm is None else str(round(float(cm))))

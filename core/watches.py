"""Montres connectées: one row per day and per watch (sleep and its phases, resting pulse, HRV, Body Battery,
stress, steps, VO2max), filled by a provider adapter. Garmin first (python-garminconnect, unofficial: it logs
in like the Garmin Connect app, then keeps only the tokens). Apple Santé is pushed by the iPhone instead
(core/sport_import.py, server/sport.py); other watches come later as other adapters writing the same row.

The connection lives in the db state `watch:<provider>`: the e-mail, the tokens (never shown to the page), the
last sync and the last error. The password is never stored. Network calls happen outside the db lock: `fetch`
talks to the watch and returns rows, `store` writes them."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from . import sleep
from .db import Database

PROVIDERS = {"garmin": "Garmin", "apple": "Apple Santé"}      # first = the one trusted when both have a day
PULLED = {"garmin"}                                          # asked by the server; the others send their data
FIELDS = ["sleep_min", "deep_min", "light_min", "rem_min", "awake_min", "sleep_score", "bed", "wake",
          "rhr", "hrv", "hrv_status", "bb_high", "bb_low", "stress", "steps", "vo2max", "max_hr"]
FIRST_DAYS = 30        # the first sync takes a month back
SYNC_DAYS = 3          # then the last 3 days (a night or a late upload can change)

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_daily (
    date        TEXT NOT NULL,
    provider    TEXT NOT NULL,
    sleep_min   INTEGER, deep_min INTEGER, light_min INTEGER, rem_min INTEGER, awake_min INTEGER,
    sleep_score INTEGER, bed TEXT, wake TEXT,
    rhr         INTEGER, hrv INTEGER, hrv_status TEXT,
    bb_high     INTEGER, bb_low INTEGER, stress INTEGER, steps INTEGER, vo2max REAL, max_hr INTEGER,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (date, provider)
);
"""


class WatchError(RuntimeError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


# ---------------------------------------------------------------------- connection
def connection(db: Database, provider: str = "garmin") -> dict | None:
    raw = db.get_state(f"watch:{provider}")
    return json.loads(raw) if raw else None


def save_connection(db: Database, provider: str, data: dict | None) -> None:
    db.set_state(f"watch:{provider}", json.dumps(data) if data else "")


def status(db: Database) -> dict:
    """What Réglages shows: connected or not, the account, the last sync, the last error, never the tokens."""
    ensure(db)
    out = {}
    for p, name in PROVIDERS.items():
        c = connection(db, p)
        days = db.conn.execute("SELECT COUNT(*) AS n, MAX(date) AS last FROM watch_daily WHERE provider = ?", (p,)).fetchone()
        out[p] = {"name": name, "connected": bool(c and (c.get("tokens") or c.get("key_hash"))), "email": (c or {}).get("email"),
                  "connected_at": (c or {}).get("connected_at"), "last_sync": (c or {}).get("last_sync"),
                  "error": (c or {}).get("error"), "days": days["n"], "last_day": days["last"]}
    return out


# ---------------------------------------------------------------------- Garmin adapter
def _garmin(email: str | None = None, password: str | None = None):
    try:
        from garminconnect import Garmin
    except ImportError:  # pragma: no cover - depends on the server
        raise WatchError("le paquet garminconnect n'est pas installé sur le serveur (pip install -r requirements.txt)") from None
    return Garmin(email, password, return_on_mfa=True) if email else Garmin()


CLIENT = _garmin       # tests swap it for a fake


def _message(exc: Exception) -> str:
    text = str(exc)
    low = text.lower()
    if "too many" in low or "429" in low or "427" in low:
        return "Garmin bloque les connexions trop rapprochées : réessaie dans quelques minutes."
    if "401" in low or "unauthorized" in low or "authentication" in low or "password" in low:
        return "E-mail ou mot de passe refusé par Garmin."
    return f"Garmin : {text[:160]}"


def garmin_login(email: str, password: str) -> dict:
    """Log in. Returns {"tokens": ...} or {"mfa": client_state} when Garmin sends a code."""
    client = CLIENT(email, password)
    try:
        status_, state = client.login()
    except WatchError:
        raise
    except Exception as exc:  # noqa: BLE001 - the library raises several kinds
        raise WatchError(_message(exc)) from None
    if status_ == "needs_mfa":
        return {"mfa": state}
    return {"tokens": client.client.dumps()}


def garmin_resume(email: str, state, code: str) -> dict:
    client = CLIENT(email, "-")
    try:
        client.resume_login(state, code.strip())
    except Exception as exc:  # noqa: BLE001
        raise WatchError("Code refusé ou expiré : recommence la connexion." if "code" in str(exc).lower()
                         else _message(exc)) from None
    return {"tokens": client.client.dumps()}


def _num(v):
    return None if v is None else round(v)


def _clock(v) -> str | None:
    """A Garmin local timestamp (ms since 1970, already in local time) or ISO text → HH:MM."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).strftime("%H:%M")
    try:
        return datetime.fromisoformat(str(v).replace("Z", "")).strftime("%H:%M")
    except ValueError:
        return None


def parse_day(sleep_data: dict | None, summary: dict | None, hrv: dict | None, metrics) -> dict:
    """One watch_daily row from the Garmin answers of a day (missing parts stay None)."""
    dto = (sleep_data or {}).get("dailySleepDTO") or {}
    secs = lambda k: _num(dto[k] / 60) if dto.get(k) is not None else None  # noqa: E731
    score = ((dto.get("sleepScores") or {}).get("overall") or {}).get("value")
    hs = (hrv or {}).get("hrvSummary") or {}
    s = summary or {}
    if isinstance(metrics, list):
        metrics = metrics[0] if metrics else {}
    generic = (metrics or {}).get("generic") or {}
    vo2 = generic.get("vo2MaxPreciseValue") or generic.get("vo2MaxValue")
    return {
        "sleep_min": secs("sleepTimeSeconds"), "deep_min": secs("deepSleepSeconds"), "light_min": secs("lightSleepSeconds"),
        "rem_min": secs("remSleepSeconds"), "awake_min": secs("awakeSleepSeconds"), "sleep_score": _num(score),
        "bed": _clock(dto.get("sleepStartTimestampLocal")), "wake": _clock(dto.get("sleepEndTimestampLocal")),
        "rhr": _num(s.get("restingHeartRate") or (sleep_data or {}).get("restingHeartRate")),
        "hrv": _num(hs.get("lastNightAvg") or dto.get("avgSleepHRV")), "hrv_status": hs.get("status"),
        "bb_high": _num(s.get("bodyBatteryHighestValue")), "bb_low": _num(s.get("bodyBatteryLowestValue")),
        "stress": _num(s.get("averageStressLevel")) if (s.get("averageStressLevel") or -1) >= 0 else None,
        "steps": _num(s.get("totalSteps")), "vo2max": round(vo2, 1) if vo2 else None, "max_hr": _num(s.get("maxHeartRate")),
    }


def garmin_fetch(tokens: str, days: list[date]) -> tuple[dict[str, dict], str]:
    """The rows of these days and the tokens after (Garmin refreshes them)."""
    client = CLIENT()
    try:
        client.login(tokenstore=tokens)
    except Exception as exc:  # noqa: BLE001
        raise WatchError("La connexion Garmin a expiré : reconnecte la montre dans Réglages." if "401" in str(exc) or
                         "auth" in str(exc).lower() else _message(exc)) from None
    out = {}
    for d in days:
        iso = d.isoformat()

        def ask(name, *args):
            try:
                return getattr(client, name)(*args)
            except Exception:  # noqa: BLE001 - one missing metric never stops the day
                return None
        out[iso] = parse_day(ask("get_sleep_data", iso), ask("get_user_summary", iso), ask("get_hrv_data", iso),
                             ask("get_max_metrics", iso))
    return out, client.client.dumps()


# ---------------------------------------------------------------------- store and read
def _quality(score: int | None) -> int | None:
    if score is None:
        return None
    return 5 if score >= 90 else 4 if score >= 80 else 3 if score >= 60 else 2 if score >= 40 else 1


def store(db: Database, provider: str, rows: dict[str, dict], now: datetime) -> int:
    """Write the rows; a night from the watch fills the Sommeil page unless one was typed by hand that day."""
    ensure(db)
    # a night from a watch carries its name as note: a night typed by hand wins, then the first provider
    order = list(PROVIDERS)
    weaker = {PROVIDERS[p] for p in order[order.index(provider):]}
    n = 0
    for day, row in rows.items():
        if not any(row.get(f) is not None for f in FIELDS):
            continue
        cols = ", ".join(FIELDS)
        db.conn.execute(
            f"INSERT INTO watch_daily (date, provider, {cols}, updated_at) VALUES (?, ?, {', '.join('?' * len(FIELDS))}, ?) "
            f"ON CONFLICT(date, provider) DO UPDATE SET {', '.join(f'{f} = excluded.{f}' for f in FIELDS)}, updated_at = excluded.updated_at",
            (day, provider, *[row.get(f) for f in FIELDS], now.isoformat(timespec="minutes")))
        n += 1
        if row.get("bed") and row.get("wake") and (row.get("sleep_min") or 0) >= 60:
            typed = sleep.get(db, day)
            if typed is None or typed.get("note") in weaker:
                try:
                    sleep.save(db, day, row["bed"], row["wake"], now, _quality(row.get("sleep_score")), PROVIDERS[provider])
                except sleep.SleepError:
                    pass
    db.conn.commit()
    return n


def days_to_sync(db: Database, provider: str, today: date) -> list[date]:
    ensure(db)
    has = db.conn.execute("SELECT 1 FROM watch_daily WHERE provider = ? LIMIT 1", (provider,)).fetchone()
    back = SYNC_DAYS if has else FIRST_DAYS
    return [today - timedelta(days=i) for i in range(back - 1, -1, -1)]


def _by_day(rows: list[dict]) -> list[dict]:
    """One row per day: the first provider's values, completed by the next ones."""
    out: dict[str, dict] = {}
    for p in PROVIDERS:
        for r in rows:
            if r["provider"] != p:
                continue
            day = out.setdefault(r["date"], {**r, "hrv_from": p})
            if day["hrv"] is None and r["hrv"] is not None:
                day["hrv_from"] = p
            for f in FIELDS:
                if day[f] is None:
                    day[f] = r[f]
    return [out[d] for d in sorted(out)]


def overview(db: Database, today: date, days: int = 14) -> dict:
    """The last value of each metric (with its day) and the series of the last `days` days, all watches."""
    ensure(db)
    first = (today - timedelta(days=days - 1)).isoformat()
    rows = _by_day([dict(r) for r in db.conn.execute(
        "SELECT * FROM watch_daily WHERE date BETWEEN ? AND ? ORDER BY date", (first, today.isoformat()))])
    linked = status(db)
    connected = any(v["connected"] and (p in PULLED or v["days"]) for p, v in linked.items())
    latest = {}
    for f in FIELDS:
        for r in reversed(rows):
            if r.get(f) is not None:
                latest[f] = {"value": r[f], "date": r["date"]}
                break
    # Garmin gives the HRV as RMSSD, Apple as SDNN: the average only mixes nights of the latest one's kind
    kind = next((r["hrv_from"] for r in reversed(rows) if r.get("hrv")), None)
    hrvs = [r["hrv"] for r in rows if r.get("hrv") and r["hrv_from"] == kind]
    rhrs = [r["rhr"] for r in rows if r.get("rhr")]
    return {"connected": connected, "latest": latest, "days": rows,
            "hrv_avg": round(sum(hrvs) / len(hrvs)) if hrvs else None,
            "source": next((PROVIDERS[p] for p in PROVIDERS if any(r["provider"] == p for r in rows)), None),
            "rhr_avg": round(sum(rhrs) / len(rhrs)) if rhrs else None,
            "today": next((r for r in rows if r["date"] == today.isoformat()), None)}


def phases(db: Database, day: str) -> dict | None:
    """The sleep phases (minutes) and the score of one night, from any watch."""
    ensure(db)
    r = db.conn.execute("SELECT deep_min, light_min, rem_min, awake_min, sleep_score, provider FROM watch_daily "
                        "WHERE date = ? AND deep_min IS NOT NULL ORDER BY provider = 'garmin' DESC LIMIT 1", (day,)).fetchone()
    if not r:
        return None
    return {"deep": r["deep_min"], "light": r["light_min"] or 0, "rem": r["rem_min"] or 0, "awake": r["awake_min"] or 0,
            "score": r["sleep_score"], "source": PROVIDERS.get(r["provider"], r["provider"])}

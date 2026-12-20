"""Records au poids du corps : tests ponctuels, à part des séances (pompes max d'affilée, pompes en 1 min,
tractions max, gainage tenu...). Chaque essai est gardé ; la page Salle montre le meilleur et la courbe.

Mesures : reps (max d'affilée), reps_1min (max en 1 minute), hold (secondes tenues).
"""
from __future__ import annotations

from datetime import date, datetime

from .db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS feats (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise   TEXT NOT NULL,
    kind       TEXT NOT NULL,
    value      REAL NOT NULL,
    date       TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feats_ex ON feats (exercise, kind, date);
"""
KINDS = {"reps": "max d'affilée", "reps_1min": "max en 1 min", "hold": "max tenu"}
# What the page proposes first; any other name is accepted.
SUGGESTED = [("Pompes", "reps"), ("Pompes", "reps_1min"), ("Tractions", "reps"), ("Dips", "reps"),
             ("Gainage", "hold")]


class FeatError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


def _clean(exercise: str, kind: str, value) -> tuple[str, str, float]:
    name = " ".join(str(exercise or "").split())[:40]
    if not name:
        raise FeatError("exercice manquant")
    name = name[0].upper() + name[1:]
    if kind not in KINDS:
        raise FeatError(f"mesure inconnue ({', '.join(KINDS)})")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise FeatError("valeur invalide") from None
    if not 0 < value <= 10000:
        raise FeatError("valeur hors limites")
    return name, kind, value


def add(db: Database, exercise: str, kind: str, value, day: str | None, now: datetime, note: str = "") -> dict:
    ensure(db)
    name, kind, value = _clean(exercise, kind, value)
    try:
        day = date.fromisoformat(day).isoformat() if day else now.date().isoformat()
    except ValueError:
        raise FeatError("date invalide (AAAA-MM-JJ)") from None
    before = best(db, name, kind)
    with db.conn:
        cur = db.conn.execute(
            "INSERT INTO feats (exercise, kind, value, date, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (name, kind, value, day, str(note or "").strip()[:200], now.isoformat(timespec="seconds")))
    return {"id": cur.lastrowid, "exercise": name, "kind": kind, "value": value, "date": day,
            "record": before is None or value > before, "previous_best": before}


def delete(db: Database, feat_id: int) -> None:
    ensure(db)
    with db.conn:
        db.conn.execute("DELETE FROM feats WHERE id = ?", (feat_id,))


def best(db: Database, exercise: str, kind: str) -> float | None:
    row = db.conn.execute("SELECT MAX(value) AS v FROM feats WHERE exercise = ? COLLATE NOCASE AND kind = ?",
                          (exercise, kind)).fetchone()
    return row["v"] if row and row["v"] is not None else None


def overview(db: Database) -> dict:
    """One entry per (exercise, measure): best, last try, every try (oldest first)."""
    ensure(db)
    rows = db.conn.execute("SELECT * FROM feats ORDER BY date, id").fetchall()
    groups: dict[tuple[str, str], list] = {}
    for r in rows:
        groups.setdefault((r["exercise"], r["kind"]), []).append(
            {"id": r["id"], "value": r["value"], "date": r["date"], "note": r["note"]})
    items = []
    for (name, kind), tries in groups.items():
        top = max(tries, key=lambda t: (t["value"], t["date"]))
        items.append({"exercise": name, "kind": kind, "label": KINDS[kind], "best": top["value"],
                      "best_date": top["date"], "last": tries[-1], "tries": tries})
    items.sort(key=lambda i: (i["exercise"], list(KINDS).index(i["kind"])))
    return {"items": items, "kinds": KINDS, "suggested": [{"exercise": e, "kind": k} for e, k in SUGGESTED]}

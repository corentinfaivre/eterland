"""Settings changed from the Réglages bot, stored in the database on top of config/*.yaml.

The YAML files stay the reference (in git). A change is a list of operations, each setting (or
removing) one key of program.yaml or settings.yaml (modules stay on /modules and /on /off). Only the keys of
ALLOWED can be touched. A change is first *proposed* (validated, with a before/after preview), then
*applied* (written, config_version bumped: the Rappels bot restarts itself and Coach reloads within a
minute), and can be *reverted* (the previous values come back). Everything is kept in config_changes."""
from __future__ import annotations

import copy
import fnmatch
import json
import re
from datetime import datetime, timedelta
from typing import Any

from .db import Database

VERSION_KEY = "config_version"
PROPOSAL_TTL = timedelta(hours=2)
FILES = ("program", "settings")
DELETE = object()

# Keys that may change (glob on the dotted path). Anything else is refused.
ALLOWED = {
    "program": [
        "habits.*",
        "daily.kcal", "daily.protein_g", "daily.fat_g", "daily.carbs_g", "daily.kcal_success_ratio", "goal_weight_kg",
        "meals.*.kcal", "meals.*.protein_g", "meals.*.content",
        "training.sessions_per_week", "training.weekly_success", "training.saturday_fixed",
        "training.earliest_start", "training.slot_minutes", "training.avoid_window", "training.rotation",
        "training.key_lifts", "training.increment_kg",
        "training.sessions.*.exercises", "training.sessions.*.duration_min",
        "shopping.per_meal.*", "shopping.morning_gym", "shopping.items.*",
    ],
    "settings": [
        "week.*", "day_types.*.*", "commute.*", "commute.*.*",
    ],
}
WEEKDAY_ABBR = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
SLUG = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


class ChangeError(ValueError):
    pass


# ---------------------------------------------------------------------- reading
def version(db: Database) -> str:
    return db.get_state(VERSION_KEY) or "0"


def apply_to(raw: dict, db: Database | None, file: str) -> dict:
    """The YAML document of `file` with its overrides from the database applied (a copy)."""
    if db is None:
        return raw
    out = copy.deepcopy(raw)
    for row in db.config_overrides(file):
        _set(out, json.loads(row["path"]), DELETE if row["value"] is None else json.loads(row["value"]))
    return out


def _set(doc: dict, path: list[str], value: Any) -> None:
    node = doc
    for key in path[:-1]:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    if value is DELETE:
        node.pop(path[-1], None)
    else:
        node[path[-1]] = copy.deepcopy(value)


def _get(doc: dict, path: list[str]) -> Any:
    node: Any = doc
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


# ---------------------------------------------------------------------- operations
def normalise(ops: list[dict]) -> list[dict]:
    """[{file, path: "a.b.c" | [..], value} | {file, path, delete: true}] -> checked, path as a list."""
    if not isinstance(ops, list) or not ops:
        raise ChangeError("ops doit être une liste non vide d'opérations")
    out = []
    for op in ops:
        if not isinstance(op, dict):
            raise ChangeError(f"opération invalide : {op!r}")
        file = op.get("file")
        if file not in FILES:
            raise ChangeError(f"file doit être program ou settings (reçu {file!r})")
        path = op.get("path")
        if isinstance(path, str):
            path = path.split(".")
        if not isinstance(path, list) or not path or not all(isinstance(p, str) and p for p in path):
            raise ChangeError(f"path invalide : {op.get('path')!r}")
        dotted = ".".join(path)
        if not any(fnmatch.fnmatchcase(dotted, pattern) and dotted.count(".") == pattern.count(".")
                   for pattern in ALLOWED[file]):
            raise ChangeError(f"{file}:{dotted} ne fait pas partie des réglages modifiables")
        delete = bool(op.get("delete"))
        if not delete and "value" not in op:
            raise ChangeError(f"{file}:{dotted} : il manque value (ou delete: true)")
        out.append({"file": file, "path": path, **({"delete": True} if delete else {"value": op["value"]})})
    return out


def effective(db: Database, yaml_docs: dict[str, dict], ops: list[dict] | None = None) -> dict[str, dict]:
    """program/settings documents as they are now (YAML + overrides), plus `ops` if given."""
    docs = {f: apply_to(yaml_docs[f], db, f) for f in FILES}
    for op in ops or []:
        _set(docs[op["file"]], op["path"], DELETE if op.get("delete") else op["value"])
    return docs


def validate(docs: dict[str, dict]) -> list[str]:
    """Errors in French, empty when the documents can be loaded and make sense."""
    from .config import ConfigError, load_settings_data
    from .program import program_from_raw
    from .training import load_training
    errors: list[str] = []
    program, settings = docs["program"], docs["settings"]
    try:
        load_settings_data(settings, "settings")
    except ConfigError as exc:
        errors.append(f"settings : {exc}")
    for day_type, anchors in (settings.get("day_types") or {}).items():
        for anchor, value in (anchors or {}).items():
            if not isinstance(value, str) or not CLOCK.match(value):
                errors.append(f"day_types.{day_type}.{anchor} : heure HH:MM attendue (reçu {value!r})")
    try:
        prog = program_from_raw(program, [])
        training = load_training(prog)
    except (KeyError, TypeError, ValueError) as exc:
        return errors + [f"program : {exc!r}"]

    for key, habit in (program.get("habits") or {}).items():
        if not SLUG.match(key):
            errors.append(f"habitude {key!r} : identifiant en minuscules sans espace (ex. lecture)")
        if not isinstance(habit, dict) or not habit.get("label"):
            errors.append(f"habitude {key} : label obligatoire")
            continue
        days = habit.get("weekdays", list(WEEKDAY_ABBR))
        if not days or not set(days) <= WEEKDAY_ABBR:
            errors.append(f"habitude {key} : weekdays parmi mon, tue, wed, thu, fri, sat, sun")
        per_week = habit.get("per_week", len(days))
        if not isinstance(per_week, int) or not 1 <= per_week <= 7:
            errors.append(f"habitude {key} : per_week entre 1 et 7")

    daily = program.get("daily") or {}
    for name, bounds in (("kcal", (1500, 6000)), ("protein_g", (40, 300)), ("fat_g", (20, 250))):
        value = daily.get(name)
        if value is not None and not (isinstance(value, list) and len(value) == 2
                                      and bounds[0] <= value[0] <= value[1] <= bounds[1]):
            errors.append(f"daily.{name} : [min, max] entre {bounds[0]} et {bounds[1]}")
    ratio = daily.get("kcal_success_ratio", 0.9)
    if not isinstance(ratio, (int, float)) or not 0.5 <= ratio <= 1.2:
        errors.append("daily.kcal_success_ratio entre 0.5 et 1.2")

    raw_training = program.get("training") or {}
    per_week = raw_training.get("sessions_per_week")
    if not isinstance(per_week, int) or not 1 <= per_week <= 7:
        errors.append("training.sessions_per_week entre 1 et 7")
    success = raw_training.get("weekly_success", per_week)
    if not isinstance(success, int) or not 1 <= success <= (per_week or 7):
        errors.append("training.weekly_success entre 1 et sessions_per_week")
    for session in training.rotation:
        if session not in training.sessions:
            errors.append(f"rotation : séance inconnue {session!r}")
    for key in training.key_lifts:
        if key not in training.by_id:
            errors.append(f"key_lifts : exercice inconnu {key!r}")
    if raw_training.get("earliest_start") and not CLOCK.match(str(raw_training["earliest_start"])):
        errors.append("training.earliest_start : heure HH:MM")
    for name, exercises in training.sessions.items():
        ids = [e.id for e in exercises]
        if len(ids) != len(set(ids)):
            errors.append(f"{name} : deux exercices ont le même id")
        for e in exercises:
            if not SLUG.match(e.id):
                errors.append(f"{name} : id {e.id!r} en minuscules_avec_underscores")
            if not 1 <= e.sets <= 10:
                errors.append(f"{name} / {e.name} : sets entre 1 et 10")
            if e.reps and not (1 <= e.reps[0] <= e.reps[1] <= 50):
                errors.append(f"{name} / {e.name} : reps [min, max] avec min ≤ max")
            if not e.reps and not e.target:
                errors.append(f"{name} / {e.name} : reps [min, max] ou target obligatoire")
            if not 0 <= e.rest <= 600:
                errors.append(f"{name} / {e.name} : rest en secondes (0–600)")
            if e.start_kg is not None and not 0 <= e.start_kg <= 400:
                errors.append(f"{name} / {e.name} : start_kg entre 0 et 400")
    return errors


# ---------------------------------------------------------------------- propose / apply / revert
def preview(db: Database, yaml_docs: dict[str, dict], ops: list[dict]) -> list[dict]:
    now_docs = effective(db, yaml_docs)
    out = []
    for op in ops:
        before = _get(now_docs[op["file"]], op["path"])
        out.append({"file": op["file"], "path": ".".join(op["path"]), "before": before,
                    "after": None if op.get("delete") else op["value"], "removed": bool(op.get("delete"))})
    return out


def propose(db: Database, yaml_docs: dict[str, dict], summary: str, ops: list[dict],
            now: datetime) -> dict:
    ops = normalise(ops)
    errors = validate(effective(db, yaml_docs, ops))
    if errors:
        return {"ok": False, "errors": errors}
    with db.conn:   # one pending proposal at a time: a new one replaces the ones still waiting
        db.conn.execute("UPDATE config_changes SET status = 'replaced' WHERE status = 'proposed'")
    change_id = db.add_config_change(now, summary.strip() or "changement", json.dumps(ops, ensure_ascii=False))
    result = {"ok": True, "change_id": change_id, "summary": summary, "diff": preview(db, yaml_docs, ops)}
    if any(op["path"][:2] == ["training", "sessions"] for op in ops):
        result["hevy_note"] = "Pas de clé API Hevy : il faudra mettre la routine à jour à la main dans l'app."
    return result


def apply(db: Database, yaml_docs: dict[str, dict], change_id: int, now: datetime) -> dict:
    change = db.config_change(change_id)
    if change is None:
        return {"ok": False, "error": "changement inconnu"}
    if change["status"] != "proposed":
        return {"ok": False, "error": f"changement déjà {change['status']}"}
    if now - datetime.fromisoformat(change["created_at"]) > PROPOSAL_TTL:
        db.update_config_change(change_id, status="discarded")
        return {"ok": False, "error": "proposition trop ancienne (2 h) : propose-la de nouveau"}
    ops = json.loads(change["ops"])
    errors = validate(effective(db, yaml_docs, ops))   # the config may have moved since
    if errors:
        return {"ok": False, "errors": errors}
    before = {}
    with db.conn:
        db.conn.execute("BEGIN")
        for op in ops:
            key = json.dumps(op["path"], ensure_ascii=False)
            if (op["file"], key) not in before:
                row = db.config_override(op["file"], key)
                before[(op["file"], key)] = None if row is None else {"value": row["value"], "change_id": row["change_id"]}
            db.set_config_override(op["file"], key, None if op.get("delete") else json.dumps(op["value"], ensure_ascii=False),
                                   change_id)
        db.update_config_change(change_id, status="applied", applied_at=now.isoformat(timespec="seconds"),
                                before=json.dumps([[f, k, v] for (f, k), v in before.items()], ensure_ascii=False))
        bump(db)
    db.audit(now, "reglages", "config_apply", f"#{change_id} {change['summary']}")
    return {"ok": True, "change_id": change_id, "applied": change["summary"]}


def revert(db: Database, yaml_docs: dict[str, dict], change_id: int, now: datetime) -> dict:
    change = db.config_change(change_id)
    if change is None or change["status"] != "applied":
        return {"ok": False, "error": "seul un changement appliqué peut être annulé"}
    entries = json.loads(change["before"] or "[]")
    later = [f"{f}:{'.'.join(json.loads(k))}" for f, k, _ in entries
             if (row := db.config_override(f, k)) is not None and row["change_id"] != change_id]
    if later:
        return {"ok": False, "error": "un changement plus récent touche les mêmes réglages : annule-le d'abord",
                "paths": later}
    restored_ops = []
    for f, k, previous in entries:
        if previous is None:
            restored_ops.append(("drop", f, k, None, None))
        else:
            restored_ops.append(("set", f, k, previous["value"], previous["change_id"]))
    with db.conn:
        db.conn.execute("BEGIN")
        for action, f, k, value, cid in restored_ops:
            if action == "drop":
                db.drop_config_override(f, k)
            else:
                db.set_config_override(f, k, value, cid)
        db.update_config_change(change_id, status="reverted", reverted_at=now.isoformat(timespec="seconds"))
        bump(db)
    db.audit(now, "reglages", "config_revert", f"#{change_id} {change['summary']}")
    return {"ok": True, "change_id": change_id, "reverted": change["summary"]}


def bump(db: Database) -> None:
    db.set_state(VERSION_KEY, str(int(version(db)) + 1))


def history(db: Database, limit: int = 10) -> list[dict]:
    return [{"change_id": r["id"], "status": r["status"], "summary": r["summary"], "created_at": r["created_at"],
             "applied_at": r["applied_at"], "reverted_at": r["reverted_at"],
             "ops": json.loads(r["ops"])} for r in db.config_changes(limit)]

"""MCP server of the Réglages bot (Claude Code + Telegram channel): read and change Eterland settings.

Run by Claude Code over stdio (reglages/.mcp.json):  .venv/bin/python -m mcp_config.server
Never reads .env (it needs no secret). Changes go to the database on top of config/*.yaml
(core/overrides.py): propose_change validates and previews, apply_change writes once the user said
yes in the chat, revert_change undoes. Rappels and Coach reload by
themselves within a minute."""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from mcp.server.mcpserver import MCPServer

from core import home, overrides
from core.db import Database
from core.program import load_program
from core.training import load_training, rekey_sets

ROOT = Path(__file__).resolve().parent.parent
home.load_paths(ROOT / ".env")   # paths only, never a secret
CONFIG_DIR = home.config_dir()
DB = Database(home.db_path())
TZ = ZoneInfo("Europe/Paris")

server = MCPServer(
    name="eterland-config",
    instructions=(
        "Réglages d'Eterland (programme, habitudes, séances, cibles, journées types). "
        "Lis toujours get_config avant de proposer. Un changement = propose_change (validé, avec "
        "l'avant/après), tu montres le diff à l'utilisateur, et apply_change seulement après son oui. "
        "revert_change annule."
    ),
)


def now() -> datetime:
    return datetime.now(TZ)


def yaml_docs() -> dict[str, dict]:
    return {name: yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
            for name in overrides.FILES}


SECTIONS = {
    "habits": ("program", ["habits"]),
    "targets": ("program", ["daily"]),
    "meals": ("program", ["meals"]),
    "shopping": ("program", ["shopping"]),
    "week": ("settings", ["week"]),
    "day_types": ("settings", ["day_types"]),
    "commute": ("settings", ["commute"]),
}


@server.tool()
def get_config(section: str = "overview") -> dict:
    """La configuration actuelle (YAML + changements déjà appliqués). section =
    overview (résumé de tout) | habits | targets | meals | shopping | training (règles de la salle et
    liste des séances) | session:<nom> (exercices d'une séance, ex. session:Upper A) | week (type de
    chaque jour) | day_types (heures types : réveil, repas, coucher… par type de journée) | commute
    | changes (historique) | logged_exercises (titres d'exercices notés dans Hevy ces 60 derniers jours,
    à reprendre tels quels dans `hevy`). Les chemins à utiliser dans propose_change sont ceux de ces documents
    (ex. program habits.neck, program training.sessions.Upper A.exercises, settings day_types.school.wake)."""
    docs = overrides.effective(DB, yaml_docs())
    program, settings = docs["program"], docs["settings"]
    training = program["training"]
    if section == "overview":
        return {
            "habits": {k: {"label": h.get("label"), "weekdays": h.get("weekdays"), "per_week": h.get("per_week")}
                       for k, h in (program.get("habits") or {}).items()},
            "targets": program.get("daily"),
            "training": {k: training.get(k) for k in ("sessions_per_week", "weekly_success", "saturday_fixed",
                                                       "rotation", "earliest_start", "key_lifts")},
            "sessions": {name: [e["name"] for e in s["exercises"]] for name, s in training["sessions"].items()},
            "wake": {t: a.get("wake") for t, a in settings["day_types"].items()},
            "week": settings["week"],
            "recent_changes": overrides.history(DB, 5),
        }
    if section == "training":
        return {"file": "program", "path": "training",
                "value": {k: v for k, v in training.items() if k != "sessions"},
                "sessions": {name: {"duration_min": s.get("duration_min"), "exercises": len(s["exercises"])}
                             for name, s in training["sessions"].items()}}
    if section.startswith("session:"):
        name = section.split(":", 1)[1].strip()
        match = next((n for n in training["sessions"] if n.lower() == name.lower()), None)
        if match is None:
            return {"error": f"séance inconnue : {name}", "sessions": list(training["sessions"])}
        return {"file": "program", "path": f"training.sessions.{match}.exercises",
                "value": training["sessions"][match]["exercises"],
                "fields": "id (stable, garde-le pour garder l'historique), name, hevy (titres Hevy), sets, "
                          "reps [min, max] ou target, rest (s), rest_note, alt, per_side, key, optional, "
                          "start_kg (charge de départ tant qu'il n'y a pas d'historique)"}
    if section == "changes":
        return {"changes": overrides.history(DB, 20)}
    if section == "logged_exercises":
        since = (now().date() - timedelta(days=60)).isoformat()
        rows = DB.conn.execute(
            "SELECT s.exercise, s.exercise_key, w.session, MAX(w.date) AS last, COUNT(DISTINCT w.id) AS workouts "
            "FROM workout_sets s JOIN workouts w ON w.id = s.workout_id WHERE w.date >= ? "
            "GROUP BY s.exercise, s.exercise_key, w.session ORDER BY last DESC", (since,)).fetchall()
        return {"exercises": [{"hevy_title": r["exercise"], "program_id": r["exercise_key"], "session": r["session"],
                               "last": r["last"], "last_sets": _last_sets(r["exercise"]), "workouts": r["workouts"]}
                              for r in rows],
                "note": "program_id null = pas reconnu dans le programme. Mettre ce titre exact dans `hevy` "
                        "d'un exercice rattache son historique."}
    if section in SECTIONS:
        file, path = SECTIONS[section]
        value = docs[file]
        for key in path:
            value = value.get(key, {})
        return {"file": file, "path": ".".join(path), "value": value}
    return {"error": f"section inconnue : {section}",
            "sections": ["overview", "training", "session:<nom>", "changes", "logged_exercises", *SECTIONS]}


@server.tool()
def propose_change(summary: str, ops: list[dict]) -> dict:
    """Prépare un changement sans rien appliquer : le valide et renvoie l'avant/après (`diff`) et un
    `change_id`. summary : une phrase en français (« Cou le lundi et le jeudi »).
    ops : liste de {"file": "program" | "settings", "path": "habits.neck.weekdays", "value": ...} ou
    {"file": ..., "path": ..., "delete": true} (retirer une habitude). Une valeur remplace tout ce qui est
    sous le chemin : pour une séance, envoie la liste complète des exercices
    (path training.sessions.<nom>.exercises). En cas d'`errors`, corrige et repropose."""
    try:
        return overrides.propose(DB, yaml_docs(), summary, ops, now())
    except overrides.ChangeError as exc:
        return {"ok": False, "errors": [str(exc)]}


@server.tool()
def apply_change(change_id: int) -> dict:
    """Applique un changement proposé. Seulement après un oui explicite de l'utilisateur à CE changement,
    dans son dernier message. Rappels et Coach le prennent en compte en moins d'une minute."""
    return _rekeyed(overrides.apply(DB, yaml_docs(), change_id, now()))


@server.tool()
def revert_change(change_id: int) -> dict:
    """Annule un changement appliqué : les réglages d'avant reviennent. Seulement s'il l'a demandé."""
    return _rekeyed(overrides.revert(DB, yaml_docs(), change_id, now()))


def _last_sets(title: str) -> str:
    """'10 kg × 12·10' for the last workout where this Hevy title was logged."""
    rows = DB.conn.execute(
        "SELECT s.weight_kg, s.reps FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "WHERE s.exercise = ? AND w.start = (SELECT MAX(w2.start) FROM workout_sets s2 JOIN workouts w2 "
        "ON w2.id = s2.workout_id WHERE s2.exercise = ?) AND COALESCE(s.set_type, 'normal') != 'warmup' "
        "ORDER BY s.exercise_idx, s.set_idx", (title, title)).fetchall()
    if not rows:
        return ""
    reps = "·".join(str(r["reps"]) for r in rows if r["reps"] is not None)
    weights = {r["weight_kg"] for r in rows if r["weight_kg"]}
    load = (f"{max(weights):g} kg" if len(weights) == 1 else "/".join(f"{r['weight_kg'] or 0:g}" for r in rows) + " kg"
            ) if weights else "PDC"
    return f"{load} × {reps}" if reps else load


def _rekeyed(result: dict) -> dict:
    """After a change, sets already logged under a title the program now knows get their exercise id."""
    if result.get("ok"):
        linked = rekey_sets(DB, load_training(load_program(CONFIG_DIR, db=DB)))
        if linked:
            result["history_linked_sets"] = linked
    return result


@server.tool()
def list_changes(limit: int = 10) -> dict:
    """Les derniers changements (proposés, appliqués, annulés), du plus récent au plus ancien."""
    return {"changes": overrides.history(DB, max(1, min(50, limit)))}


@server.tool()
def get_settings() -> dict:
    """Options de la page Réglages (apparence, synchro d'agenda, fournisseurs mail et Drive), comptes liés
    (sans mot de passe ni jeton) et mode de chaque calendrier (read, two_way, off).
    Les options marquées human (ex. agenda.write) ne se changent que par l'utilisateur dans la page."""
    from core import agenda, settings, sync
    accounts = [{k: v for k, v in settings.public(a).items() if k != "fields"} for a in settings.accounts(DB)]
    options = {k: {"value": settings.get(DB, k), "label": spec["label"], "human": bool(spec.get("human")),
                   **({"choices": spec["choices"]} if "choices" in spec else {})}
               for k, spec in settings.OPTIONS.items()}
    calendars = [{k: c[k] for k in ("id", "name", "source", "sync_mode", "editable", "hidden")}
                 for c in agenda.calendars(DB)]
    return {"options": options, "accounts": accounts, "calendars": calendars, "pending": sum(sync.pending(DB).values()),
            "last_sync": sync.last_result(DB)}


@server.tool()
def set_setting(key: str, value: bool | int | str | None) -> dict:
    """Change une option de Réglages (clé de get_settings), seulement après le oui de l'utilisateur.
    Refusé pour les options human : dis-lui de le faire lui-même dans la page Réglages."""
    from core import settings
    try:
        return {"ok": True, "key": key, "value": settings.put(DB, key, value, now(), actor="themis")}
    except settings.SettingsError as exc:
        return {"ok": False, "error": str(exc)}


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()

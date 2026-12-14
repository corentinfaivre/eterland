"""Push the 4 program sessions to Hevy as routines (folder "Eterland"). Needs HEVY_API_KEY (Hevy Pro).

    .venv/bin/python scripts/hevy_routines.py                    # dry run: exercise -> Hevy mapping
    .venv/bin/python scripts/hevy_routines.py --create-missing   # also create missing custom exercises
    .venv/bin/python scripts/hevy_routines.py --apply            # create or update the routines

Re-run with --apply after changing the sessions in config/program.yaml: routines are updated in place.
In Hevy, start the workout from the routine: the import then knows the session for sure.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import home  # noqa: E402
from core.db import Database  # noqa: E402
from core.hevy import HevyClient, HevyError  # noqa: E402
from core.main import load_env  # noqa: E402
from core.program import load_program  # noqa: E402
from core.training import Exercise, load_training, norm  # noqa: E402

FOLDER = "Eterland"   # default Hevy folder; HEVY_FOLDER in .env overrides it


def resolve(training, templates: list[dict]) -> tuple[dict[str, str], dict[str, list[str]]]:
    by_title = {norm(t["title"]): t for t in templates}
    found, missing = {}, {}
    for exercise in training.by_id.values():
        match = next((by_title[norm(t)] for t in exercise.hevy if norm(t) in by_title), None)
        if match:
            found[exercise.id] = match["id"]
        else:
            close = difflib.get_close_matches(norm(exercise.hevy[0] if exercise.hevy else exercise.name),
                                              list(by_title), n=3, cutoff=0.5)
            missing[exercise.id] = [by_title[c]["title"] for c in close]
    return found, missing


def routine_payload(name: str, exercises: list[Exercise], ids: dict[str, str], folder_id: int, rules: dict) -> dict:
    heavy = next((e for e in exercises if e.reps and e.rest >= 150), None)
    out = []
    for e in exercises:
        sets = []
        if e is heavy:  # program: 2 light sets of the first heavy lift (50 % then 75 %)
            sets += [{"type": "warmup", "weight_kg": None, "reps": None, "rep_range": None}] * 2
        rep_range = {"start": e.reps[0], "end": e.reps[1]} if e.reps else None
        sets += [{"type": "normal", "weight_kg": None, "reps": None, "rep_range": rep_range}] * e.sets
        notes = [n for n in (e.target, f"Repos {e.rest_note}" if e.rest_note else None,
                             f"Si occupé : {e.alt}" if e.alt else None,
                             "par côté" if e.per_side else None, "optionnel" if e.optional else None) if n]
        out.append({"exercise_template_id": ids[e.id], "superset_id": e.superset, "rest_seconds": e.rest or None,
                    "notes": " · ".join(notes) or None, "sets": sets})
    note = " ".join(rules.get(k, "") for k in ("effort", "progression")).strip()
    return {"title": name, "folder_id": folder_id, "notes": note, "exercises": out}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--create-missing", action="store_true", help="create missing exercises as custom ones")
    parser.add_argument("--apply", action="store_true", help="create or update the routines")
    args = parser.parse_args()

    load_env(ROOT / ".env")
    folder = os.environ.get("HEVY_FOLDER", "").strip() or FOLDER
    key = os.environ.get("HEVY_API_KEY", "").strip()
    if not key:
        raise SystemExit("HEVY_API_KEY manquant dans .env (Hevy Pro → hevy.com/settings?developer)")
    training = load_training(load_program(home.config_dir()))
    db = Database(home.db_path())
    hevy = HevyClient(key)

    templates = hevy.exercise_templates()
    found, missing = resolve(training, templates)
    print(f"{len(templates)} exercices dans Hevy · {len(found)} trouvés · {len(missing)} manquants\n")
    for exercise in training.by_id.values():
        status = "OK " if exercise.id in found else "-- "
        print(f"{status} {exercise.name:45} {exercise.hevy[0] if exercise.hevy else ''}")
        if exercise.id in missing and missing[exercise.id]:
            print(f"      proches dans Hevy : {' | '.join(missing[exercise.id])}")

    if missing and args.create_missing:
        for exercise_id in list(missing):
            e = training.by_id[exercise_id]
            title = e.hevy[0] if e.hevy else e.name
            found[exercise_id] = hevy.create_exercise_template(title, e.type, e.equipment, e.muscle)
            print(f"créé : {title}")
            missing.pop(exercise_id)
    if missing:
        print("\nManquants : corrige leur titre Hevy (`hevy:` dans config/program.yaml, un des « proches »)"
              " ou relance avec --create-missing pour en faire des exercices personnalisés.")
        if args.apply:
            raise SystemExit("Routines non envoyées tant qu'il manque des exercices.")
    if not args.apply:
        print("\nAperçu seulement. Relance avec --apply pour créer / mettre à jour les routines.")
        return

    folders = {f["title"]: f["id"] for f in hevy.routine_folders()}
    folder_id = folders.get(folder) or hevy.create_folder(folder)
    known = json.loads(db.get_state("hevy_routines") or "{}")      # routine id -> session
    by_session = {session: rid for rid, session in known.items()}
    existing = {r["id"] for r in hevy.routines()}
    mapping = {}
    for name, exercises in training.sessions.items():
        payload = routine_payload(name, exercises, found, folder_id, training.rules)
        rid = by_session.get(name)
        try:
            if rid and rid in existing:
                hevy.update_routine(rid, payload)
                print(f"mise à jour : {name}")
            else:
                rid = hevy.create_routine(payload)
                print(f"créée : {name}")
        except HevyError as exc:
            raise SystemExit(f"{name} : {exc}")
        mapping[rid] = name
    db.set_state("hevy_routines", json.dumps(mapping))
    print(f"\n{len(mapping)} routines dans le dossier « {folder} ». Lance tes séances depuis ces routines.")


if __name__ == "__main__":
    main()

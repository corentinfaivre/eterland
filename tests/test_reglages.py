"""Réglages bot (9/12/2026): settings changed in the database on top of the YAML files, validated,
applied after the user's OK, reverted on demand, picked up by Rappels and Coach."""
from core.home import EXAMPLE_HOME
import importlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from core import overrides
from core.config import load_config
from core.db import Database
from core.program import load_program
from core.training import load_training

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = EXAMPLE_HOME / "config"
NOW = datetime(2026, 12, 9, 14, 0)


def docs():
    return {f: yaml.safe_load((CONFIG_DIR / f"{f}.yaml").read_text(encoding="utf-8")) for f in overrides.FILES}


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "t.db")


def propose(db, ops, summary="test", now=NOW):
    return overrides.propose(db, docs(), summary, ops, now)


def apply(db, change_id, now=NOW):
    return overrides.apply(db, docs(), change_id, now)


READING = {"label": "Lecture", "detail": "20 min avant de dormir", "weekdays": ["mon", "wed", "fri"], "per_week": 3}


def test_add_a_habit_then_revert(db):
    proposed = propose(db, [{"file": "program", "path": "habits.reading", "value": READING}], "Lecture 3 soirs")
    assert proposed["ok"] and proposed["diff"] == [{"file": "program", "path": "habits.reading", "before": None,
                                                    "after": READING, "removed": False}]
    assert "reading" not in load_program(CONFIG_DIR, db=db).raw["habits"]   # proposed only
    assert overrides.version(db) == "0"

    applied = apply(db, proposed["change_id"])
    assert applied["ok"] and overrides.version(db) == "1"
    program = load_program(CONFIG_DIR, db=db)
    assert program.raw["habits"]["reading"]["label"] == "Lecture"
    assert "posture" in program.raw["habits"]                               # the rest is untouched
    assert "reading" not in load_program(CONFIG_DIR).raw["habits"]          # the YAML itself never changes
    assert apply(db, proposed["change_id"])["ok"] is False                  # applied once only

    reverted = overrides.revert(db, docs(), proposed["change_id"], NOW)
    assert reverted["ok"] and overrides.version(db) == "2"
    assert "reading" not in load_program(CONFIG_DIR, db=db).raw["habits"]
    statuses = [c["status"] for c in overrides.history(db)]
    assert statuses == ["reverted"]


def test_new_habit_shows_in_the_review_and_suivi(db):
    from core import review
    from core.consistency import consistency
    review.start_review_mode(db, NOW.date())
    apply(db, propose(db, [{"file": "program", "path": "habits.reading", "value": READING}])["change_id"])
    program = load_program(CONFIG_DIR, db=db)
    config = load_config(CONFIG_DIR, db=db)
    assert [h["id"] for h in review.habits_for_day(db, program, NOW.date())] == ["posture", "neck", "reading"]
    tz = config.settings.timezone
    data = consistency(db, config, program, NOW.replace(tzinfo=tz))
    assert any(m["id"] == "reading" and m.get("weekly") for m in data["metrics"])


def test_change_a_session_keeps_the_exercise_ids(db):
    upper_a = docs()["program"]["training"]["sessions"]["Upper A"]["exercises"]
    changed = [dict(e) for e in upper_a]
    changed[0]["sets"] = 4                                               # bench: 3 → 4 sets
    changed.append({"id": "incline_db_curl", "name": "Curl incliné haltères", "hevy": ["Incline Curl (Dumbbell)"],
                    "sets": 2, "reps": [10, 15], "rest": 90})
    proposed = propose(db, [{"file": "program", "path": ["training", "sessions", "Upper A", "exercises"],
                             "value": changed}])
    assert proposed["ok"] and "hevy_note" in proposed
    apply(db, proposed["change_id"])
    training = load_training(load_program(CONFIG_DIR, db=db))
    assert training.by_id["db_bench"].sets == 4
    assert [e.id for e in training.sessions["Upper A"]][-1] == "incline_db_curl"
    assert training.sessions["Lower A"] == load_training(load_program(CONFIG_DIR)).sessions["Lower A"]


@pytest.mark.parametrize("op,error", [
    ({"file": "program", "path": "adjustments", "value": []}, "ne fait pas partie"),
    ({"file": "program", "path": "start_weight_kg", "value": 50}, "ne fait pas partie"),
    ({"file": "secrets", "path": "x", "value": 1}, "file doit être"),
    ({"file": "program", "path": "habits.reading", "value": {**READING, "weekdays": ["lundi"]}}, "weekdays"),
    ({"file": "program", "path": "habits.Reading", "value": READING}, "identifiant"),
    ({"file": "program", "path": "daily.kcal", "value": [3300, 3000]}, "daily.kcal"),
    ({"file": "program", "path": "training.weekly_success", "value": 6}, "weekly_success"),
    ({"file": "program", "path": "training.rotation", "value": ["Upper A", "Push"]}, "séance inconnue"),
    ({"file": "program", "path": "training.earliest_start", "value": "8h"}, "earliest_start"),
    ({"file": "settings", "path": "day_types.school.wake", "value": "7h"}, "HH:MM"),
    ({"file": "program", "path": "habits.reading"}, "il manque value"),
])
def test_invalid_changes_are_refused(db, op, error):
    try:
        result = propose(db, [op])
    except overrides.ChangeError as exc:
        result = {"ok": False, "errors": [str(exc)]}
    assert result["ok"] is False and any(error in e for e in result["errors"]), result
    assert db.config_changes() == []   # nothing recorded for a refused change


def test_bad_session_is_refused(db):
    upper_a = [dict(e) for e in docs()["program"]["training"]["sessions"]["Upper A"]["exercises"]]
    upper_a[0]["reps"] = [12, 8]
    result = propose(db, [{"file": "program", "path": "training.sessions.Upper A.exercises", "value": upper_a}])
    assert not result["ok"] and any("min ≤ max" in e for e in result["errors"])
    upper_a[0]["reps"], upper_a[1]["id"] = [6, 10], upper_a[0]["id"]
    result = propose(db, [{"file": "program", "path": "training.sessions.Upper A.exercises", "value": upper_a}])
    assert not result["ok"] and any("même id" in e for e in result["errors"])


def test_wake_time_of_a_day_type(db):
    apply(db, propose(db, [{"file": "settings", "path": "day_types.school.wake", "value": "06:30"}])["change_id"])
    config = load_config(CONFIG_DIR, db=db)
    assert config.settings.day_types["school"]["wake"].strftime("%H:%M") == "06:30"
    assert load_config(CONFIG_DIR).settings.day_types["school"]["wake"].strftime("%H:%M") == "06:40"


def test_remove_a_habit(db):
    apply(db, propose(db, [{"file": "program", "path": "habits.neck", "delete": True}])["change_id"])
    assert list(load_program(CONFIG_DIR, db=db).raw["habits"]) == ["posture"]


def test_old_proposal_expires_and_later_change_blocks_revert(db):
    first = propose(db, [{"file": "program", "path": "training.weekly_success", "value": 2}])
    assert apply(db, first["change_id"], NOW + timedelta(hours=3))["ok"] is False
    a = propose(db, [{"file": "program", "path": "training.weekly_success", "value": 2}])
    apply(db, a["change_id"])
    b = propose(db, [{"file": "program", "path": "training.weekly_success", "value": 4}])
    apply(db, b["change_id"])
    blocked = overrides.revert(db, docs(), a["change_id"], NOW)
    assert blocked["ok"] is False and "plus récent" in blocked["error"]
    assert overrides.revert(db, docs(), b["change_id"], NOW)["ok"]
    assert load_program(CONFIG_DIR, db=db).raw["training"]["weekly_success"] == 2
    assert overrides.revert(db, docs(), a["change_id"], NOW)["ok"]
    assert load_program(CONFIG_DIR, db=db).raw["training"]["weekly_success"] == 3   # back to the YAML


def test_coach_reloads_after_a_change(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "shared.db"))
    import mcp_server.server as coach
    coach = importlib.reload(coach)
    import mcp_config.server as reglages
    reglages = importlib.reload(reglages)
    assert "reading" not in coach.PROGRAM.raw["habits"]
    proposed = reglages.propose_change("Lecture", [{"file": "program", "path": "habits.reading", "value": READING}])
    assert reglages.apply_change(proposed["change_id"])["ok"]
    coach.reload_if_changed()
    assert "reading" in coach.PROGRAM.raw["habits"]
    assert reglages.get_config("habits")["value"]["reading"]["label"] == "Lecture"
    assert "Upper A" in reglages.get_config("overview")["sessions"]
    assert reglages.get_config("session:upper a")["path"] == "training.sessions.Upper A.exercises"
    assert "error" in reglages.get_config("nope")
    assert reglages.list_changes()["changes"][0]["status"] == "applied"
    assert reglages.propose_change("x", [{"file": "program", "path": "adjustments", "value": []}])["ok"] is False


def test_reglages_permissions_are_locked():
    """The bot reads, proposes and applies through its own tools only; no shell, files or web."""
    settings = json.loads((ROOT / "reglages" / ".claude" / "settings.json").read_text(encoding="utf-8"))
    perms = settings["permissions"]
    # No permission prompt ever: a pending prompt freezes the whole bot. Applying waits for his "oui"
    # in the chat (INSTRUCTIONS.md); anything not allowed is refused without asking (dontAsk).
    assert "ask" not in perms
    assert perms["defaultMode"] == "dontAsk"
    assert {"mcp__eterland-config__apply_change", "mcp__eterland-config__revert_change"} <= set(perms["allow"])
    assert {"Bash", "Edit", "Write", "Read", "WebFetch", "WebSearch"} <= set(perms["deny"])
    assert "Je l'applique ?" in (EXAMPLE_HOME / "agents" / "reglages" / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    mcp = json.loads((ROOT / "reglages" / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["eterland-config"]["args"] == ["-m", "mcp_config.server"]


def test_reglages_instructions_reach_the_bot():
    """A CLAUDE.md is skipped when Read is denied: the instructions go through --append-system-prompt-file."""
    assert not (ROOT / "reglages" / "CLAUDE.md").exists()
    assert (EXAMPLE_HOME / "agents" / "reglages" / "INSTRUCTIONS.md").read_text(encoding="utf-8").startswith("# Réglages")
    service = (ROOT / "systemd" / "eterland-reglages.service").read_text(encoding="utf-8")
    assert "--append-system-prompt-file INSTRUCTIONS.md" in service
    assert "Environment=ENABLE_CLAUDEAI_MCP_SERVERS=false" in service
    deny = json.loads((ROOT / "reglages" / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert {"Skill", "mcp__claude_ai_*"} <= set(deny)


def test_a_new_proposal_replaces_the_pending_one(db):
    first = propose(db, [{"file": "program", "path": "habits.reading", "value": READING}])
    second = propose(db, [{"file": "program", "path": "habits.reading", "value": {**READING, "per_week": 4}}])
    assert db.config_change(first["change_id"])["status"] == "replaced"
    assert overrides.apply(db, docs(), first["change_id"], NOW)["ok"] is False
    assert apply(db, second["change_id"])["ok"]


def test_swapping_an_exercise_keeps_what_was_done_in_hevy(tmp_path, monkeypatch):
    """Lower A: hanging leg raise -> "Decline Crunch + Russian Twist" (one exercise, same sets and reps),
    already done in Hevy this week: once applied, those sets count for the new exercise."""
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "shared.db"))
    import mcp_config.server as reglages
    reglages = importlib.reload(reglages)
    start = reglages.now().replace(hour=18, minute=0, second=0, microsecond=0) - timedelta(days=1)
    reglages.DB.upsert_workout({"id": "hevy:w1", "title": "Lower A", "session": "Lower A", "source": "hevy",
                                "start": start, "end": start + timedelta(minutes=70),
                                "exercises": [{"title": "Decline Crush + russian Twist", "key": None,   # his Hevy title
                                               "sets": [{"weight_kg": 10, "reps": 12},
                                                        {"weight_kg": 10, "reps": 10}]}]}, start)
    logged = reglages.get_config("logged_exercises")["exercises"]
    assert logged[0]["hevy_title"] == "Decline Crush + russian Twist" and logged[0]["program_id"] is None
    assert logged[0]["last_sets"] == "10 kg × 12·10"

    exercises = reglages.get_config("session:Lower A")["value"]
    old = next(e for e in exercises if e["id"] == "hanging_leg_raise")
    new = {"id": "decline_crunch_russian_twist", "name": "Crunch décliné + Russian twist",
           "hevy": ["Decline Crush + russian Twist"], "sets": old["sets"], "reps": old["reps"], "rest": old["rest"]}
    swapped = [new if e["id"] == "hanging_leg_raise" else e for e in exercises]
    proposed = reglages.propose_change("Lower A : Decline Crunch + Russian Twist à la place du relevé de jambes",
                                       [{"file": "program", "path": "training.sessions.Lower A.exercises",
                                         "value": swapped}])
    assert proposed["ok"], proposed
    applied = reglages.apply_change(proposed["change_id"])
    assert applied["ok"] and applied["history_linked_sets"] == 2
    assert len(reglages.DB.sets_for("hevy:w1", "decline_crunch_russian_twist")) == 2


def test_start_load_shows_until_there_is_history(db):
    exercises = load_training(load_program(CONFIG_DIR)).sessions["Lower A"]
    raw = [{"id": e.id, "name": e.name, "hevy": list(e.hevy), "sets": e.sets, "rest": e.rest,
            **({"reps": list(e.reps)} if e.reps else {"target": e.target})} for e in exercises]
    raw.append({"id": "cable_crunch", "name": "Crunch poulie", "hevy": ["Cable Crunch"], "sets": 3,
                "reps": [10, 15], "rest": 90, "start_kg": 25})
    assert apply(db, propose(db, [{"file": "program", "path": "training.sessions.Lower A.exercises",
                                   "value": raw}])["change_id"])["ok"]
    from core.training import first_target
    training = load_training(load_program(CONFIG_DIR, db=db))
    assert first_target(training.by_id["cable_crunch"]) == "départ 25 kg × 10+ reps"
    assert first_target(training.by_id["leg_extension"]) == "trouve ta charge"
    bad = [*raw[:-1], {**raw[-1], "start_kg": -5}]
    assert propose(db, [{"file": "program", "path": "training.sessions.Lower A.exercises", "value": bad}])["ok"] is False

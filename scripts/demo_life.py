"""Try the Life page without a server set up: a throwaway database with a fictional week (the example
folder's Alex), served on http://127.0.0.1:8720 with the password "demo". Nothing real is touched.

    python scripts/demo_life.py                 # clock = now
    python scripts/demo_life.py --at 13:10      # freeze the clock at 13:10 today (screenshots)

Needs the front built (cd app && bun run build). Coach is not reachable here: a meal sent from the
page answers with an error, everything else works.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["ETERLAND_HOME"] = str(ROOT / "examples" / "home")

from core import life, review  # noqa: E402
from core.calendar_source import Event  # noqa: E402
from core.db import Database  # noqa: E402
from core.home import EXAMPLE_HOME  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")
SCHOOL = "Emploi du temps"


def at(day: date, hhmm: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(hhmm), tzinfo=PARIS)


def seed(db: Database, today: date, now: datetime) -> None:
    monday = today - timedelta(days=today.weekday())
    review.start_review_mode(db, monday - timedelta(days=7))
    db.set_state("gym_rotation", json.dumps(["Upper A", "Lower A", "Upper B", "Lower B"]))
    db.set_state("gym_next_index", "1")
    first, last = monday - timedelta(days=7), monday + timedelta(days=13)
    events = []
    timetable = {0: [("08:00", "10:00", "Maths"), ("10:15", "12:15", "Algorithmique"), ("13:30", "15:30", "Anglais")],
                 1: [("09:00", "12:00", "Réseaux"), ("13:30", "17:30", "Projet tutoré")],
                 2: [("08:00", "12:00", "Bases de données")],
                 3: [("10:00", "12:00", "Systèmes"), ("13:30", "16:30", "Web")],
                 4: [("08:00", "10:00", "Communication"), ("10:15", "12:15", "Maths")]}
    day = first
    while day <= last:
        for start, end, title in timetable.get(day.weekday(), []):
            events.append(Event(f"c-{day}-{start}", SCHOOL, title, at(day, start), at(day, end), "Bât. B, salle 204",
                                False, "ent"))
        if day.weekday() in (1, 3):
            events.append(Event(f"g-{day}", "Perso", "Salle — Lower A" if day.weekday() == 1 else "Salle — Upper B",
                                at(day, "18:00"), at(day, "19:15"), "", False, "icloud"))
        day += timedelta(days=1)
    events.append(Event("dentist", "Perso", "Dentiste", at(today + timedelta(days=2), "17:45"),
                        at(today + timedelta(days=2), "18:15"), "Cabinet du centre", False, "icloud"))
    events.append(Event("dinner", "Perso", "Dîner chez Léa", at(today + timedelta(days=4), "20:00"),
                        at(today + timedelta(days=4), "23:00"), "", False, "icloud"))
    events.append(Event("exam", SCHOOL, "Partiel de maths", at(today + timedelta(days=3), "08:00"),
                        at(today + timedelta(days=3), "10:00"), "Amphi A", False, "ent"))
    db.replace_events(first, last, events)
    db.set_state("calendar_synced_through", last.isoformat())

    # The days before: meals, weight, habits, a few unticked lines
    for back in range(1, 8):
        d = today - timedelta(days=back)
        stamp = at(d, "21:40")
        db.log_meal(d.isoformat(), "lunch", "Menu CROUS : poulet, riz, yaourt", 850, 1000, 45, "photo", stamp,
                    fat_g=28, carbs_g=120)
        db.log_meal(d.isoformat(), "dinner", "Pâtes bolognaise, 2 œufs", 850, 1000, 48, "text", stamp,
                    fat_g=30, carbs_g=115)
        db.log_weight(d.isoformat(), round(70.1 + (7 - back) * 0.06, 2), at(d, "07:25"))
        db.set_habit(d.isoformat(), "posture", back % 3 != 0, stamp)
        if back % 2:
            db.set_life_mark(d.isoformat(), "check:screens_off", "0", stamp)
        db.set_life_mark(d.isoformat(), "water", str(6 + back % 4), stamp)
        review.confirm_day(db, d, stamp)

    # Today, up to `now`
    t = today.isoformat()
    db.log_weight(t, 70.62, at(today, "07:22"))
    if now.time() >= time(12, 30):
        db.log_meal(t, "lunch", "Menu CROUS : bœuf bourguignon, purée, compote", 900, 1050, 48, "photo",
                    at(today, "12:40"), fat_g=34, carbs_g=118)
    db.set_life_mark(t, "water", "5", now)
    db.set_life_mark(t, "mood", "4", now)
    db.set_life_mark(t, "energy", "3", now)
    db.add_life_reminder("Rappeler le dentiste pour le devis", now - timedelta(days=4))
    db.add_life_reminder("Racheter du skyr et des œufs", now - timedelta(days=1))
    done = db.add_life_reminder("Rendre le livre à la BU", now - timedelta(days=6))
    db.set_life_reminder_done(done, True, now)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--at", help="HH:MM: freeze the clock at that time today")
    parser.add_argument("--port", type=int, default=8720)
    args = parser.parse_args()

    import uvicorn
    from server.app import create_app
    from server.auth import PasswordFile
    from server.coach import CoachClient
    from server.life import LifeService
    from server.store import WebStore

    folder = Path(tempfile.mkdtemp(prefix="eterland-demo-"))
    real = datetime.now(PARIS)
    frozen = at(real.date(), args.at) if args.at else None
    clock = (lambda: frozen) if frozen else (lambda: datetime.now(PARIS))
    now = clock()
    db = Database(folder / "demo.db")
    seed(db, review.current_day(now), now)
    passwords = PasswordFile(folder / "web_auth.json")
    passwords.set("demo")
    service = LifeService(db, EXAMPLE_HOME / "config", clock=clock)
    app = create_app(WebStore(folder / "demo.db"), passwords, CoachClient(key=""), life=service)
    print(f"Démo Life : http://127.0.0.1:{args.port}/#life  (mot de passe : demo)")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

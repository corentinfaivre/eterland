"""Efface les données de test d'avant le vrai démarrage du suivi (lundi 7 décembre 2026).

Usage, sur le VPS, depuis ~/eterland :
    python3 scripts/purge_test_week.py            # simulation : affiche ce qui serait effacé
    python3 scripts/purge_test_week.py --apply    # sauvegarde la base, puis efface

Effacé (dates < 2026-12-07) : repas, poids, rappels du jour (day_items), choix et
confirmations de jour (day_overrides). Gardé : agenda (events), séances et charges
(utiles pour les objectifs de la prochaine séance), modules, journal d'audit. La date de début du suivi passe au 2026-12-07.
"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

DB = Path("data/eterland.db")
START = "2026-12-07"
TABLES = ["meals", "weights", "day_items", "day_overrides"]

apply = "--apply" in sys.argv

if not DB.exists():
    sys.exit(f"Base introuvable : {DB.resolve()} (lance le script depuis ~/eterland)")

conn = sqlite3.connect(DB)
for table in TABLES:
    n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE date < ?", (START,)).fetchone()[0]
    print(f"{table:14} {n:4} ligne(s) avant le {START}")
since = conn.execute("SELECT value FROM state WHERE key = 'review_mode_since'").fetchone()
print(f"début du suivi : {since[0] if since else 'non défini'} -> {START}")

if not apply:
    print("\nSimulation seulement. Relance avec --apply pour effacer.")
    sys.exit(0)

backups = Path("data/backups")
backups.mkdir(parents=True, exist_ok=True)
target = backups / f"eterland-avant-purge-{datetime.now():%Y%m%d-%H%M}.db"
with sqlite3.connect(target) as copy:
    conn.backup(copy)
print(f"\nSauvegarde : {target}")

with conn:
    for table in TABLES:
        conn.execute(f"DELETE FROM {table} WHERE date < ?", (START,))
    conn.execute("INSERT INTO state (key, value) VALUES ('review_mode_since', ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (START,))
    conn.execute("INSERT INTO audit_log (ts, actor, action, detail) VALUES (?, 'admin', 'purge_test_week', ?)",
                 (datetime.now().isoformat(timespec="seconds"), f"< {START}: {', '.join(TABLES)}"))
print("Fait. Les données de test sont effacées.")

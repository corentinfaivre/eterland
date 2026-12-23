"""Réglages: options (one registry, each with its default) and linked accounts.

Adding an option = one line in OPTIONS; the page shows it in its section. Options marked `human` change
something outside Eterland (writing to a real calendar): only the person can turn them on, from the page;
agents (Thémis) can read them but not set them.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime

from .db import Database

KEY = "setting:"


class SettingsError(ValueError):
    pass


OPTIONS = {
    "appearance.glass": {"type": "bool", "default": False, "label": "Liquid glass",
                         "help": "Cartes translucides sur un fond coloré qui bouge doucement."},
    "appearance.glass_level": {"type": "range", "default": 60, "min": 0, "max": 100, "label": "Intensité",
                               "help": "Gardée quand tu coupes et rallumes le liquid glass."},
    "agenda.write": {"type": "bool", "default": False, "human": True, "label": "Écrire dans mes agendas",
                     "help": "Envoie vers iCloud ou Google ce que tu crées, modifies ou supprimes dans Eterland."},
    "agenda.every_min": {"type": "choice", "default": 5, "choices": [5, 15, 30, 60],
                         "label": "Synchroniser toutes les", "unit": "min"},
    "agenda.default_calendar": {"type": "int", "default": None, "label": "Nouveaux événements dans"},
    "nutrition.assume_fixed": {"type": "bool", "default": False, "label": "Repas fixes comptés d'office",
                               "help": "Petit-déj, collation et goûter comptés comme d'habitude sans les cocher."},
    "notify.habits": {"type": "bool", "default": True, "label": "Habitudes",
                      "help": "À l'heure choisie sur chaque habitude, si elle n'est pas encore cochée."},
    "notify.gym": {"type": "bool", "default": True, "label": "Séances de salle",
                   "help": "Avant chaque séance prévue dans ton agenda."},
    "notify.gym_before": {"type": "choice", "default": 60, "choices": [15, 30, 60, 90, 120],
                          "label": "Prévenir avant la séance", "unit": "min"},
    "notify.briefing": {"type": "bool", "default": True, "label": "Briefing d'Argos",
                        "help": "Le matin, si tu ne l'as pas encore ouvert."},
    "notify.briefing_at": {"type": "choice", "default": "07:00", "choices": ["06:30", "07:00", "07:30", "08:00", "09:00"],
                           "label": "Heure du briefing"},
    "notify.journal": {"type": "bool", "default": True, "label": "Journal du soir",
                       "help": "Si rien n'est encore écrit, pour que Milon le lise au bilan."},
    "notify.journal_at": {"type": "choice", "default": "21:00", "choices": ["20:00", "20:30", "21:00", "21:15"],
                          "label": "Heure du journal"},
    "notify.subs": {"type": "bool", "default": True, "label": "Abonnements à résilier",
                    "help": "2 jours avant l'arrêt prévu, puis en urgence la veille et le jour même tant que tu n'as pas confirmé."},
    "notify.subs_at": {"type": "choice", "default": "09:00", "choices": ["08:00", "09:00", "12:00", "18:00"],
                       "label": "Heure des rappels d'abonnement"},
    "notify.renewals": {"type": "bool", "default": True, "label": "Renouvellements annuels",
                        "help": "7 jours avant qu'un abonnement payé à l'année reparte pour un an."},
    "notify.meditation": {"type": "bool", "default": True, "label": "Méditation",
                          "help": "À l'heure de la séance du jour (ton programme), si elle n'est pas encore faite."},
    "health.sleep_goal": {"type": "choice", "default": "8", "choices": ["7", "7.5", "8", "8.5", "9"],
                          "label": "Objectif de sommeil (h)"},
    "health.ask_sleep": {"type": "bool", "default": True, "label": "Demander ma nuit à la première ouverture",
                         "help": "Heure de coucher, de lever et une note, une fois par jour."},
    "mail.provider": {"type": "choice", "default": "none", "human": True, "choices": ["gmail", "icloud_mail", "imap", "none"],
                      "label": "Boîte mail"},
    "drive.provider": {"type": "choice", "default": "none", "human": True, "choices": ["gdrive", "rclone", "server", "none"],
                       "label": "Fichiers"},
    "mail.rounds": {"type": "choice", "default": "matin", "choices": ["matin", "matin_soir"], "label": "Iris passe",
                    "help": "Le matin à 6:00, avant ton briefing. En option, une deuxième fois à 18:00."},
    "notify.mail": {"type": "bool", "default": True, "label": "Mail urgent",
                    "help": "Seulement si un mail trié par Iris au passage du soir demande une réponse rapide."},
}


def get(db: Database, key: str):
    spec = OPTIONS[key]
    raw = db.get_state(KEY + key)
    return spec["default"] if raw is None else json.loads(raw)


def all_values(db: Database) -> dict:
    return {key: get(db, key) for key in OPTIONS}


def put(db: Database, key: str, value, now: datetime, actor: str = "web") -> object:
    spec = OPTIONS.get(key)
    if spec is None:
        raise SettingsError(f"réglage inconnu : {key}")
    if spec.get("human") and actor != "web":
        raise SettingsError("ce réglage touche tes vrais comptes : change-le toi-même dans la page Réglages")
    kind = spec["type"]
    if kind == "bool":
        if not isinstance(value, bool):
            raise SettingsError("oui ou non attendu")
    elif kind == "choice":
        if value not in spec["choices"]:
            raise SettingsError(f"valeur possible : {', '.join(map(str, spec['choices']))}")
    elif kind == "range":
        if not isinstance(value, int) or isinstance(value, bool) or not spec["min"] <= value <= spec["max"]:
            raise SettingsError(f"nombre entre {spec['min']} et {spec['max']} attendu")
    elif kind == "int":
        if value is not None and not isinstance(value, int):
            raise SettingsError("nombre attendu")
    db.set_state(KEY + key, json.dumps(value))
    db.audit(now, actor, "setting", f"{key}={json.dumps(value)}")
    return value


# ---------------------------------------------------------------------- accounts
SECRET_FIELDS = {"password", "client_secret", "refresh_token", "access_token"}
ACCOUNT_ID = re.compile(r"^[a-z][a-z0-9-]{1,40}$")


def env_accounts(school_calendar: str = "") -> list[dict]:
    """Accounts set in the server's .env (before the page existed). Shown, used, not editable here."""
    out = []
    user, password = os.environ.get("ICLOUD_USERNAME", "").strip(), os.environ.get("ICLOUD_APP_PASSWORD", "").strip()
    if user and password:
        out.append({"id": "icloud", "provider": "icloud", "label": user, "from_env": True,
                    "data": {"username": user, "password": password}})
    url = os.environ.get("ENT_ICAL_URL", "").strip()
    if url:
        out.append({"id": "ent", "provider": "ics", "label": school_calendar or "Emploi du temps", "from_env": True,
                    "data": {"url": url, "name": school_calendar or "Emploi du temps"}})
    return out


def accounts(db: Database, school_calendar: str = "", with_env: bool = True) -> list[dict]:
    rows = [{"id": r["id"], "provider": r["provider"], "label": r["label"], "from_env": False,
             "data": json.loads(r["data"] or "{}"), "created_at": r["created_at"]}
            for r in db.conn.execute("SELECT * FROM accounts ORDER BY created_at")]
    if with_env:
        taken = {a["id"] for a in rows}
        rows = [a for a in env_accounts(school_calendar) if a["id"] not in taken] + rows
    return rows


def account(db: Database, account_id: str, school_calendar: str = "") -> dict | None:
    return next((a for a in accounts(db, school_calendar) if a["id"] == account_id), None)


def public(acc: dict) -> dict:
    """What the page may see: never a password or a token."""
    data = acc["data"]
    shown = {k: v for k, v in data.items() if k not in SECRET_FIELDS and k not in ("expires_at",)}
    if acc["provider"] == "ics" and "url" in shown:
        shown["url"] = re.sub(r"(?<=.{24}).+", "…", shown["url"])   # ENT links carry a personal key
    return {"id": acc["id"], "provider": acc["provider"], "label": acc["label"], "from_env": acc["from_env"],
            "fields": shown, "connected": _connected(acc)}


def _connected(acc: dict) -> bool:
    d = acc["data"]
    if acc["provider"] == "google":
        return bool(d.get("refresh_token"))
    if acc["provider"] == "ics":
        return bool(d.get("url"))
    return bool(d.get("username") and d.get("password"))


def save_account(db: Database, account_id: str, provider: str, label: str, data: dict, now: datetime) -> None:
    if not ACCOUNT_ID.match(account_id):
        raise SettingsError("identifiant de compte invalide")
    db.conn.execute(
        "INSERT INTO accounts (id, provider, label, data, created_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET provider = excluded.provider, label = excluded.label, data = excluded.data",
        (account_id, provider, label[:80], json.dumps(data), now.isoformat()))
    db.audit(now, "web", "account_save", f"{account_id} ({provider})")


def update_account_data(db: Database, account_id: str, data: dict) -> None:
    db.conn.execute("UPDATE accounts SET data = ? WHERE id = ?", (json.dumps(data), account_id))


def remove_account(db: Database, account_id: str, now: datetime) -> None:
    """Unlink: its calendars leave Eterland (their copies in iCloud/Google stay untouched)."""
    if db.conn.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone() is None:
        raise SettingsError("ce compte vient du fichier .env du serveur : retire-le là-bas")
    names = [r["name"] for r in db.conn.execute("SELECT name FROM agenda_calendars WHERE account = ?", (account_id,))]
    with db.conn:
        db.conn.execute("BEGIN")
        db.conn.execute("DELETE FROM agenda_links WHERE calendar_id IN "
                        "(SELECT id FROM agenda_calendars WHERE account = ?)", (account_id,))
        db.conn.execute("DELETE FROM agenda_calendars WHERE account = ?", (account_id,))
        db.conn.executemany("DELETE FROM events WHERE calendar = ?", [(n,) for n in names])
        db.conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    db.audit(now, "web", "account_remove", account_id)


def new_account_id(db: Database, provider: str) -> str:
    if provider in ("icloud", "google"):
        return provider
    n = 1
    while db.conn.execute("SELECT 1 FROM accounts WHERE id = ?", (f"{provider}-{n}",)).fetchone():
        n += 1
    return f"{provider}-{n}"

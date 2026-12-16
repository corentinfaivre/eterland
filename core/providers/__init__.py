"""Providers (adapters) for calendars, mail and files. One interface per kind, one adapter per service.

`CATALOG` is what the Réglages page offers. Mail and Drive adapters arrive with Iris (step 12): the choice
is already saved, so nothing changes in the page then.
"""
from __future__ import annotations

from .base import CalendarProvider, ProviderError, RemoteCalendar, RemoteEvent

CATALOG = {
    "calendar": [
        {"id": "icloud", "name": "iCloud", "detail": "Agenda Apple, par CalDAV avec un mot de passe pour app",
         "fields": ["username", "password"], "two_way": True, "ready": True},
        {"id": "google", "name": "Google Agenda", "detail": "Connexion Google une seule fois (agenda, puis Gmail "
         "et Drive)", "fields": ["client_id", "client_secret"], "two_way": True, "ready": True},
        {"id": "caldav", "name": "Autre CalDAV", "detail": "Nextcloud, Fastmail, Baïkal, Proton Bridge…",
         "fields": ["url", "username", "password"], "two_way": True, "ready": True},
        {"id": "ics", "name": "Lien iCal", "detail": "Emploi du temps, jours fériés : lecture seule",
         "fields": ["url", "name"], "two_way": False, "ready": True},
    ],
    "mail": [
        {"id": "gmail", "name": "Gmail", "detail": "Avec le compte Google lié", "account": "google", "ready": False},
        {"id": "icloud_mail", "name": "iCloud Mail", "detail": "IMAP avec le mot de passe pour app iCloud",
         "account": "icloud", "ready": False},
        {"id": "imap", "name": "Autre boîte (IMAP)", "detail": "Fastmail, Proton Bridge, OVH, Outlook…",
         "ready": False},
        {"id": "none", "name": "Aucun", "detail": "Iris ne lit pas tes mails", "ready": True},
    ],
    "drive": [
        {"id": "gdrive", "name": "Google Drive", "detail": "Avec le compte Google lié", "account": "google",
         "ready": False},
        {"id": "rclone", "name": "Autre (rclone)", "detail": "Dropbox, OneDrive, Nextcloud, S3…", "ready": False},
        {"id": "server", "name": "Dossier du serveur", "detail": "Un dossier sur ton serveur, sans compte",
         "ready": False},
        {"id": "none", "name": "Aucun", "detail": "Les agents ne rangent rien", "ready": True},
    ],
}


def build(provider: str, data: dict, save=None) -> CalendarProvider:
    """An adapter for a linked account. `save(data)` stores refreshed tokens."""
    if provider == "icloud":
        from .caldav_provider import CalDAVProvider
        return CalDAVProvider(data.get("username", ""), data.get("password", ""))
    if provider == "caldav":
        from .caldav_provider import CalDAVProvider
        return CalDAVProvider(data.get("username", ""), data.get("password", ""), data.get("url", ""))
    if provider == "google":
        from .google import GoogleProvider
        return GoogleProvider(data, save=save)
    if provider == "ics":
        from .ics import IcsProvider
        return IcsProvider(data.get("url", ""), data.get("name") or "Lien iCal")
    raise ProviderError(f"fournisseur inconnu : {provider}")


__all__ = ["CATALOG", "build", "CalendarProvider", "ProviderError", "RemoteCalendar", "RemoteEvent"]

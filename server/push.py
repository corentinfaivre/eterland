"""Web Push (VAPID): iPhone notifications for the installed PWA (iOS 16.4+).

Keys live in data/vapid_private.pem (600), created once. Subscriptions are rows of push_subscriptions;
a subscription that the push service reports gone (404/410) is deleted.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02, b64urlencode

from .store import WebStore

log = logging.getLogger("eterland.push")

SCHEMA = """
CREATE TABLE IF NOT EXISTS push_subscriptions (
    endpoint    TEXT PRIMARY KEY,
    p256dh      TEXT NOT NULL,
    auth        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    user_agent  TEXT NOT NULL DEFAULT ''
);
"""

# Only real push services: the server never POSTs to an address the page chose freely (SSRF).
ALLOWED_PUSH_HOSTS = ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com")


class Push:
    def __init__(self, store: WebStore, key_path: Path, subject: str | None = None, sender=None):
        self.store = store
        self.key_path = key_path
        self.subject = subject if subject is not None else os.environ.get("WEB_PUBLIC_URL", "").strip()
        self.sender = sender            # tests: fake pywebpush.webpush
        store.conn.executescript(SCHEMA)
        self.vapid = self._load_or_create()

    def _load_or_create(self) -> Vapid02:
        if self.key_path.exists():
            return Vapid02.from_file(str(self.key_path))
        vapid = Vapid02()
        vapid.generate_keys()
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.key_path.with_suffix(".tmp")
        tmp.write_bytes(vapid.private_pem())
        os.chmod(tmp, 0o600)
        tmp.replace(self.key_path)
        return vapid

    @property
    def public_key(self) -> str:
        """applicationServerKey for PushManager.subscribe (uncompressed P-256 point, base64url)."""
        raw = self.vapid.public_key.public_bytes(serialization.Encoding.X962,
                                                 serialization.PublicFormat.UncompressedPoint)
        return b64urlencode(raw)

    # ------------------------------------------------------------------ subscriptions
    def subscribe(self, endpoint: str, p256dh: str, auth: str, user_agent: str = "") -> None:
        host = urlsplit(endpoint).hostname or ""
        if not endpoint.startswith("https://") or not any(host == h or host.endswith("." + h)
                                                         for h in ALLOWED_PUSH_HOSTS):
            raise ValueError("service de push inconnu")
        self.store.conn.execute(
            "INSERT INTO push_subscriptions (endpoint, p256dh, auth, created_at, user_agent) "
            "VALUES (?, ?, ?, datetime('now'), ?) ON CONFLICT(endpoint) DO UPDATE SET "
            "p256dh = excluded.p256dh, auth = excluded.auth",
            (endpoint, p256dh, auth, user_agent[:200]))

    def unsubscribe(self, endpoint: str) -> None:
        self.store.conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,))

    def count(self) -> int:
        return self.store.conn.execute("SELECT count(*) FROM push_subscriptions").fetchone()[0]

    # ------------------------------------------------------------------ send
    def notify(self, title: str, body: str, url: str = "/", tag: str = "eterland", urgent: bool = False) -> int:
        """Sends to every subscribed device. Returns how many accepted it. Never raises.
        urgent: stays on the screen until it is touched, where the system allows it (computers, Android)."""
        if not self.subject:
            log.warning("WEB_PUBLIC_URL missing in .env: push skipped")
            return 0
        sender = self.sender
        if sender is None:
            from pywebpush import webpush as sender  # imported late: heavy (requests, aiohttp)
        payload = json.dumps({"title": title, "body": body[:240], "url": url, "tag": tag,
                              **({"urgent": True} if urgent else {})}, ensure_ascii=False)
        sent = 0
        rows = self.store.conn.execute("SELECT endpoint, p256dh, auth FROM push_subscriptions").fetchall()
        for row in rows:
            info = {"endpoint": row["endpoint"], "keys": {"p256dh": row["p256dh"], "auth": row["auth"]}}
            try:
                sender(subscription_info=info, data=payload, vapid_private_key=self.vapid,
                       vapid_claims={"sub": self.subject}, ttl=12 * 3600, timeout=15,
                       headers={"Urgency": "high"})
                sent += 1
            except Exception as exc:  # noqa: BLE001 - WebPushException, network errors
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):
                    log.info("push subscription gone (%s): removed", status)
                    self.unsubscribe(row["endpoint"])
                else:
                    log.warning("push failed (%s, %s)", type(exc).__name__, status)
        return sent

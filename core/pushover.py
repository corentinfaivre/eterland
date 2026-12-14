"""Minimal async Pushover client (https://pushover.net/api)."""
from __future__ import annotations

import httpx

API = "https://api.pushover.net/1"


class Pushover:
    def __init__(self, app_token: str, user_key: str, client: httpx.AsyncClient | None = None):
        self.app_token = app_token
        self.user_key = user_key
        self.client = client or httpx.AsyncClient(timeout=15)

    async def send(self, message: str, priority: int = 0, title: str = "Eterland",
                   retry: int = 120, expire: int = 900) -> str | None:
        """Send a notification. Returns the receipt for emergency (priority 2) messages."""
        data = {
            "token": self.app_token,
            "user": self.user_key,
            "message": message,
            "title": title,
            "priority": priority,
        }
        if priority == 2:
            data.update(retry=retry, expire=expire)
        response = await self.client.post(f"{API}/messages.json", data=data)
        response.raise_for_status()
        return response.json().get("receipt")

    async def acknowledged(self, receipt: str) -> tuple[bool, bool]:
        """Returns (acknowledged, expired) for an emergency receipt."""
        response = await self.client.get(f"{API}/receipts/{receipt}.json",
                                         params={"token": self.app_token})
        response.raise_for_status()
        body = response.json()
        return bool(body.get("acknowledged")), bool(body.get("expired"))

"""Coach = Hermes Agent, reached through its local OpenAI-compatible API server (127.0.0.1:8642).

One Hermes session per Eterland day (rolls over at 04:00 Paris, like the Telegram chat did): old
messages of another day cannot be taken for today's, all the data lives in the MCP tools.
"""
from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from core.review import current_day

PARIS = ZoneInfo("Europe/Paris")


def session_id(now: datetime | None = None) -> str:
    now = now or datetime.now(PARIS)
    return f"eterland-web-{current_day(now).isoformat()}"


class CoachError(RuntimeError):
    pass


class CoachClient:
    def __init__(self, base_url: str | None = None, key: str | None = None, transport=None):
        self.base_url = (base_url or os.environ.get("HERMES_API_URL", "http://127.0.0.1:8642")).rstrip("/")
        self.key = key if key is not None else os.environ.get("HERMES_API_KEY", "")
        self.transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, transport=self.transport,
                                 headers={"Authorization": f"Bearer {self.key}"},
                                 timeout=httpx.Timeout(10.0, read=300.0))

    async def stream(self, text: str, sid: str, images: list[str] | None = None,
                     model: tuple[str, str] | None = None) -> AsyncIterator[dict]:
        """Yields {"type": "delta", "text"} and {"type": "tool", "name"} events. Raises CoachError.
        images: data: URLs (photo of a meal), sent as OpenAI image_url parts (Hermes API server).
        model: (provider, model) for this request only (Hermes honours it when the provider is given),
        e.g. the stronger model of the reviews; None = Hermes' own default (Haiku)."""
        if not self.key:
            raise CoachError("HERMES_API_KEY manquant dans .env")
        content: str | list = text
        if images:
            content = [{"type": "text", "text": text},
                       *({"type": "image_url", "image_url": {"url": url, "detail": "high"}} for url in images)]
        body = {"model": "hermes-agent", "stream": True,
                "messages": [{"role": "user", "content": content}]}
        if model:
            body["provider"], body["model"] = model
        async with self._client() as client:
            try:
                async with client.stream("POST", "/v1/chat/completions", json=body,
                                         headers={"X-Hermes-Session-Id": sid}) as response:
                    if response.status_code != 200:
                        await response.aread()
                        raise CoachError(f"Hermes a répondu {response.status_code}")
                    event = ""
                    async for line in response.aiter_lines():
                        if line.startswith("event:"):
                            event = line[6:].strip()
                            continue
                        if not line.startswith("data:"):
                            if not line:
                                event = ""
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        try:
                            payload = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if event == "hermes.tool.progress":
                            name = payload.get("tool") or payload.get("name") or ""
                            yield {"type": "tool", "name": str(name)}
                            continue
                        for choice in payload.get("choices") or []:
                            delta = (choice.get("delta") or {}).get("content")
                            if delta:
                                yield {"type": "delta", "text": delta}
            except httpx.HTTPError as exc:
                raise CoachError(f"Hermes injoignable ({type(exc).__name__})") from None

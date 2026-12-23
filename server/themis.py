"""Thémis, the Réglages agent, on `claude -p` (official Claude Code, the person's own Claude plan).

Same tools as the Réglages bot (mcp_config: read the settings, propose a change, apply it after a yes,
revert it), same instructions (ETERLAND_HOME/agents/themis/INSTRUCTIONS.md, else agents/reglages/), no shell,
no files, no web. One Claude Code session per Eterland day, resumed message after message, so "oui" applies
the change proposed just before.

If Claude Code is not installed on the server (or THEMIS_ENGINE=coach), the page falls back to Coach (Hermes)
with a "[Page Réglages]" header, so the panel always answers.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

from core import home

from .coach import CoachError

ROOT = Path(__file__).resolve().parent.parent
WORKDIR = ROOT / "reglages"
TOOLS = ["mcp__eterland-config__get_config", "mcp__eterland-config__propose_change",
         "mcp__eterland-config__apply_change", "mcp__eterland-config__revert_change",
         "mcp__eterland-config__list_changes", "mcp__eterland-config__get_settings",
         "mcp__eterland-config__set_setting"]
WEB_NOTE = ("Ce message vient de la page Réglages de l'app web, pas de Telegram : réponds directement en texte "
            "(Markdown court), sans outil de messagerie. Tu t'appelles Thémis.")


def instructions() -> Path | None:
    for name in ("themis", "reglages"):
        path = home.agents_dir() / name / "INSTRUCTIONS.md"
        if path.exists():
            return path
    return None


class ThemisClient:
    def __init__(self, binary: str | None = None, sessions=None):
        """sessions: get(day) / set(day, id) for the Claude Code session of the day."""
        self.binary = binary if binary is not None else (os.environ.get("CLAUDE_BIN") or shutil.which("claude"))
        self.sessions = sessions
        self.memory = None          # core.qg.Memory, set by the app

    @property
    def available(self) -> bool:
        return bool(self.binary) and os.environ.get("THEMIS_ENGINE", "claude") != "coach"

    def command(self, text: str, resume: str | None) -> list[str]:
        cmd = [self.binary, "-p", text, "--output-format", "stream-json", "--verbose",
               "--mcp-config", str(WORKDIR / ".mcp.json"), "--strict-mcp-config",
               "--permission-mode", "dontAsk", "--allowedTools", *TOOLS,
               "--model", os.environ.get("THEMIS_MODEL", "sonnet"), "--append-system-prompt", WEB_NOTE]
        path = instructions()
        if path:
            cmd += ["--append-system-prompt-file", str(path)]
        if resume:
            cmd += ["--resume", resume]
        return cmd

    async def stream(self, text: str, day: str) -> AsyncIterator[dict]:
        """Yields {"type": "delta", "text"} and {"type": "tool", "name"} like CoachClient. Raises CoachError."""
        resume = self.sessions.get(day) if self.sessions else None
        if self.memory:
            text = self.memory.wrap("reglages", text, day)
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        env.pop("ANTHROPIC_API_KEY", None)     # always the person's plan, never an API key by accident
        proc = await asyncio.create_subprocess_exec(*self.command(text, resume), cwd=WORKDIR, env=env,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                                                    limit=4 * 1024 * 1024)
        said = False
        try:
            async for raw in proc.stdout:
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if event.get("session_id") and self.sessions:
                    self.sessions.set(day, event["session_id"])
                if event.get("type") == "assistant":
                    for part in event.get("message", {}).get("content", []):
                        if part.get("type") == "text" and part.get("text"):
                            yield {"type": "delta", "text": ("\n\n" if said else "") + part["text"]}
                            said = True
                        elif part.get("type") == "tool_use":
                            yield {"type": "tool", "name": part.get("name", "").rsplit("__", 1)[-1]}
                elif event.get("type") == "result" and not event.get("is_error"):
                    # what the run would cost on the API; on a Claude plan it is included, shown for scale
                    if isinstance(event.get("total_cost_usd"), (int, float)):
                        yield {"type": "usage", "cost_usd": float(event["total_cost_usd"])}
                elif event.get("type") == "result" and event.get("is_error"):
                    raise CoachError("Thémis n'a pas pu répondre (limite de l'abonnement ou connexion Claude)")
            code = await proc.wait()
            if code != 0 and not said:
                raise CoachError("Thémis n'a pas pu démarrer (Claude Code est-il connecté sur le serveur ?)")
        finally:
            if proc.returncode is None:
                proc.kill()

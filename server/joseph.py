"""Joseph, the agent of the Finance page, on `claude -p` (the person's own Claude plan).

He reads what the page knows (sent with each message) and can search the web: a price, how to cancel a service, an
explanation about investing. He has no shell, no files and no bank. What he may change is the short list in
`FinanceService.do`, asked for in an ```actions block: note a subscription, plan its end, note money in or out,
follow a price. He never deletes, never says a cancellation is done, never places an order. Financial data is
private, so there is no fallback to another model: without Claude Code the chat says so.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
from collections.abc import AsyncIterator

from core import claude_runner, home

from .coach import CoachError

TOOLS = ("WebSearch",)                 # no WebFetch: a page he reads must not be able to send the figures anywhere
DENY = ("Bash", "Edit", "Write", "Read", "Glob", "Grep", "NotebookEdit", "Task", "WebFetch")
SILENCE = 240
MISSING = "Joseph n'est pas joignable : Claude Code doit être installé et connecté sur le serveur."


class JosephClient:
    def __init__(self, binary: str | None = None, sessions=None):
        """sessions: get(day) / set(day, id), so that a conversation goes on during the day."""
        self.binary = binary if binary is not None else (os.environ.get("CLAUDE_BIN") or shutil.which("claude"))
        self.sessions = sessions
        self.memory = None          # core.qg.Memory, set by the app

    def command(self, resume: str) -> list[str]:
        guide = home.agents_dir() / "joseph" / "INSTRUCTIONS.md"
        return claude_runner.command(self.binary, model=os.environ.get("JOSEPH_MODEL", "sonnet"), tools=TOOLS, deny=DENY,
                                     system_file=str(guide) if guide.is_file() else "", stream=True, resume=resume, lean=True)

    async def stream(self, text: str, brief: dict, day: str) -> AsyncIterator[dict]:
        """Yields {"type": "delta" | "tool" | "usage"} events; each delta is one whole message of the model."""
        if not self.binary:
            raise CoachError(MISSING)
        workdir = home.data_dir() / "joseph"
        workdir.mkdir(parents=True, exist_ok=True)
        resume = (self.sessions.get(day) if self.sessions else None) or ""
        if self.memory:
            text = self.memory.wrap("joseph", text, day)
        prompt = f"<donnees_finance>\n{json.dumps(brief, ensure_ascii=False)}\n</donnees_finance>\n\n{text}"
        proc = await asyncio.create_subprocess_exec(
            *self.command(resume), cwd=workdir, env=claude_runner.environment(), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=4 * 1024 * 1024)
        said = False
        try:
            proc.stdin.write(prompt.encode())
            await proc.stdin.drain()
            proc.stdin.close()
            while raw := await asyncio.wait_for(proc.stdout.readline(), SILENCE):
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if event.get("session_id") and self.sessions:
                    self.sessions.set(day, event["session_id"])
                if event.get("type") == "assistant":
                    for part in event.get("message", {}).get("content", []):
                        if part.get("type") == "text" and part.get("text"):
                            yield {"type": "delta", "text": part["text"]}
                            said = True
                        elif part.get("type") == "tool_use":
                            yield {"type": "tool", "name": part.get("name", "")}
                elif event.get("type") == "result":
                    if event.get("is_error"):
                        raise CoachError("Joseph n'a pas pu répondre (limite de l'abonnement ou connexion Claude).")
                    if isinstance(event.get("total_cost_usd"), (int, float)):
                        yield {"type": "usage", "cost_usd": float(event["total_cost_usd"])}
            if await proc.wait() != 0 and not said:
                raise CoachError(MISSING)
        except asyncio.TimeoutError:
            raise CoachError("Joseph ne répond plus, réessaie dans un moment.") from None
        except (BrokenPipeError, ConnectionResetError):
            raise CoachError(MISSING) from None
        finally:
            if proc.returncode is None:
                proc.kill()

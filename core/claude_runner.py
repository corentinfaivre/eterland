"""One way to run an agent with `claude -p` (the official Claude Code, on the person's own plan) and to read
its answer: Argos and the video workshop use it. Standard library only: the workshop's worker runs under its
own Linux user, with a copy of this file and without the rest of Eterland.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta


class ClaudeError(RuntimeError):
    pass


class LimitReached(ClaudeError):
    """The plan's usage limit. `until`: when to try again."""

    def __init__(self, message: str, until: datetime):
        super().__init__(message)
        self.until = until


@dataclass(frozen=True)
class Run:
    text: str
    cost_usd: float | None = None
    model: str = ""
    turns: int = 0
    denials: int = 0
    raw: dict = field(default_factory=dict, repr=False)


def command(binary: str, *, model: str = "", effort: str = "", tools: tuple[str, ...] = (), deny: tuple[str, ...] = (),
            system_file: str = "", mcp_config: str = "", stream: bool = False, resume: str = "", lean: bool = False) -> list[str]:
    """The prompt goes on stdin. Only the listed tools can run; anything else is refused without asking.
    stream: one JSON event per line, for a chat. resume: the session to go on with.
    lean: only the definitions of the listed tools, and none of the account's skills, plugins and hooks. They are read
    again at each turn (about 40,000 tokens before the first word on 22/12/2026)."""
    cmd = [binary, "-p", "--output-format", *(["stream-json", "--verbose"] if stream else ["json"]), "--permission-mode", "dontAsk", "--strict-mcp-config"]
    if lean:
        cmd += ["--safe-mode", "--tools", ",".join(dict.fromkeys(t.split("(")[0] for t in tools))]
    if mcp_config:
        cmd += ["--mcp-config", mcp_config]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    if deny:
        cmd += ["--disallowedTools", ",".join(deny)]
    if system_file:
        cmd += ["--append-system-prompt-file", system_file]
    if resume:
        cmd += ["--resume", resume]
    return cmd


def plan_usage(text: str) -> dict:
    """The answer of `claude -p "/usage"` (free): {"five": 2, "five_resets": "...", "week": 14, "resets": "..."}."""
    out: dict = {}
    for line in text.splitlines():
        m = re.search(r"current (session|week \(all models\))[^\d]*(\d+(?:\.\d+)?)% used", line, re.I)
        if m:
            week, when = m[1].lower() != "session", re.search(r"resets (.+?)(?: \([^)]*\))?\s*$", line)
            out["week" if week else "five"] = float(m[2])
            out["resets" if week else "five_resets"] = when[1] if when else ""
    return out


def environment(drop: tuple[str, ...] = (), **extra: str) -> dict[str, str]:
    """Never an API key (it would be billed instead of the plan), nor the secrets named in `drop` (prefixes)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", *drop))}
    return {**env, **extra}


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def limit_until(text: str, now: datetime) -> datetime:
    """'resets 4:10am', 'resets Dec 27, 11am' -> that moment; one hour later when it cannot be read."""
    m = re.search(r"resets?\s+(?:at\s+)?(?:([A-Z][a-z]{2})[a-z]*\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)", text)
    if not m:
        return now + timedelta(hours=1)
    month, day, hour, minute, half = m.groups()
    at = now.replace(hour=int(hour) % 12 + (12 if half == "pm" else 0), minute=int(minute or 0), second=0, microsecond=0)
    if month and month.lower() in MONTHS:
        at = at.replace(day=1, month=MONTHS[month.lower()]) + timedelta(days=int(day) - 1)
        if at < now - timedelta(days=2):
            at = at.replace(year=at.year + 1)
    elif at <= now:
        at += timedelta(days=1)
    return max(at, now) + timedelta(minutes=2)


def parse(out: str | bytes, err: str | bytes, now: datetime) -> Run:
    """Reads the JSON answer. `subtype` says "success" even on an error: only `is_error` counts."""
    out, err = (x.decode(errors="replace") if isinstance(x, bytes) else x or "" for x in (out, err))
    try:
        data = json.loads(out)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ClaudeError(err[-300:].strip() or "réponse illisible")
    text = str(data.get("result") or "")
    if data.get("is_error"):
        limited = data.get("api_error") == "usage_limit_reached" or re.search(r"hit your .{0,40}limit|usage limit", text, re.I)
        if limited:
            raise LimitReached(text[:300], limit_until(text, now))
        raise ClaudeError(text[:300] or str(data.get("subtype") or "erreur"))
    used = data.get("modelUsage") or {}
    main = max(used, key=lambda m: (used[m] or {}).get("costUSD") or 0) if used else ""
    cost = data.get("total_cost_usd")
    return Run(text, float(cost) if isinstance(cost, (int, float)) else None, main, int(data.get("num_turns") or 0),
               len(data.get("permission_denials") or []), data)

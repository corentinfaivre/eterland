"""Configure Hermes for Eterland (idempotent). Run from the repo root:

    .venv/bin/python scripts/setup_hermes.py            # apply
    .venv/bin/python scripts/setup_hermes.py --dry-run  # show what would change

- ~/.hermes/config.yaml : adds the eterland MCP server, limits the tools (Telegram and cron)
  to vision + skills + Eterland, mirrors cron deliveries into the chat. A backup is kept.
- ~/.hermes/SOUL.md : Coach identity (previous file backed up).
- ~/.hermes/skills/eterland-* : the review and meal skills.
- ~/.hermes/plugins/hermes-session-reset-policy (pinned, reviewed commit) + session_reset: the Coach
  conversation starts fresh on the first message after 04:00 (Paris), once he has been quiet 1 h.
- API server (127.0.0.1, port of HERMES_API_URL, default 8642, for the web app): API_SERVER_* in ~/.hermes/.env, same key as
  HERMES_API_KEY in the Eterland .env (generated once); same limited tools as Telegram.
- Hermes cron jobs la-evening-review (21:30), la-weekly-review (Sunday 19:00): recreated only with
  COACH_DELIVERY=telegram. By default (web app) they are removed: eterland-web starts both reviews.
"""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
HERMES = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
DRY = "--dry-run" in sys.argv
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
TOOLSETS = ["vision", "skills", "search", "mcp-eterland"]  # search = web_search only, no page fetch

sys.path.insert(0, str(ROOT))
from core.main import load_env  # noqa: E402

load_env(ROOT / ".env")
from core import home  # noqa: E402
COACH = home.agents_dir() / "coach"
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

CRON_JOBS = [
    ("la-evening-review", "30 21 * * *", "Fais le bilan du soir Eterland.", "eterland-evening-review"),
    ("la-weekly-review", "0 19 * * 0", "Fais la revue du dimanche Eterland.", "eterland-weekly-review"),
]
OLD_CRON_JOBS = ["la-monthly-checkin"]   # now part of the Sunday review

# Third-party plugin (MIT, pure stdlib, no network): Hermes >= v2026.9.11 ignores session_reset on its
# own. Pinned to the commit that was read before use; bump only after reading the new diff.
RESET_PLUGIN = "hermes-session-reset-policy"
RESET_PLUGIN_URL = "https://github.com/fastfinge/hermes-session-reset-policy.git"
RESET_PLUGIN_COMMIT = "5a3455f34e9595b48ea0e623bd1dd63179cbd574"
DAY_ROLLOVER_PARIS = 4   # same boundary as core.review.DAY_ROLLOVER


def step(text: str) -> None:
    print(f"==> {text}")


def backup(path: Path) -> None:
    if path.exists() and not DRY:
        shutil.copy2(path, path.with_name(f"{path.name}.bak-{STAMP}"))


def server_hour_for_paris(hour: int) -> int:
    """session_reset.at_hour is read in the server's local time (the VPS may not run on Paris time)."""
    from zoneinfo import ZoneInfo
    paris = datetime.now(ZoneInfo("Europe/Paris")).replace(hour=hour, minute=0, second=0, microsecond=0)
    return paris.astimezone().hour


def install_reset_plugin() -> None:
    target = HERMES / "plugins" / RESET_PLUGIN
    step(f"plugin {RESET_PLUGIN} @ {RESET_PLUGIN_COMMIT[:7]}")
    if DRY:
        return
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", RESET_PLUGIN_URL, str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "fetch", "--quiet", "origin"], check=True)
    subprocess.run(["git", "-C", str(target), "checkout", "--quiet", RESET_PLUGIN_COMMIT], check=True)


def update_config() -> None:
    path = HERMES / "config.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    config = config or {}
    config.setdefault("mcp_servers", {})["eterland"] = {
        "command": str(ROOT / ".venv" / "bin" / "python"),
        "args": ["-m", "mcp_server.server"],
        "cwd": str(ROOT),
    }
    config.setdefault("platform_toolsets", {})["telegram"] = TOOLSETS
    config["platform_toolsets"]["api_server"] = TOOLSETS  # web app: no terminal, no files
    config["toolsets"] = TOOLSETS  # also used by cron runs
    config.setdefault("cron", {})["mirror_delivery"] = True
    config.setdefault("skills", {})["write_approval"] = True  # Coach cannot rewrite its skills silently
    # Fresh conversation each day: old messages of another day cannot be taken for today's (all the
    # data lives in the tools). Not mid-conversation: only after 1 h without a message from him.
    config["session_reset"] = {"mode": "daily", "at_hour": server_hour_for_paris(DAY_ROLLOVER_PARIS),
                               "daily_min_idle_minutes": 60}
    enabled = config.setdefault("plugins", {}).setdefault("enabled", [])
    if RESET_PLUGIN not in enabled:
        enabled.append(RESET_PLUGIN)
    step(f"config.yaml: mcp_servers.eterland, toolsets {TOOLSETS}, cron.mirror_delivery, skills.write_approval, "
         f"session_reset daily {config['session_reset']['at_hour']}:00 server time")
    if not DRY:
        backup(path)
        path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")


def set_env_line(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{key}=")] + [f"{key}={value}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def api_port() -> str:
    """The port Eterland calls Hermes on (HERMES_API_URL in .env), so both always agree. Default 8642."""
    from urllib.parse import urlparse
    url = os.environ.get("HERMES_API_URL", "").strip()
    try:
        port = urlparse(url).port if url else None
    except ValueError:
        port = None
    return str(port or 8642)


def enable_api_server() -> None:
    """Hermes API server for the web app, loopback only. The key never gets printed."""
    port = api_port()
    step(f"API server 127.0.0.1:{port} (key shared with .env HERMES_API_KEY, port from HERMES_API_URL)")
    if DRY:
        return
    key = os.environ.get("HERMES_API_KEY", "").strip()
    if not key:
        key = secrets.token_urlsafe(32)
        set_env_line(ROOT / ".env", "HERMES_API_KEY", key)
    hermes_env = HERMES / ".env"
    for name, value in (("API_SERVER_ENABLED", "true"), ("API_SERVER_HOST", "127.0.0.1"),
                        ("API_SERVER_PORT", port), ("API_SERVER_KEY", key)):
        set_env_line(hermes_env, name, value)


def install_files() -> None:
    soul = HERMES / "SOUL.md"
    step("SOUL.md -> Coach")
    if not DRY:
        backup(soul)
        shutil.copy2(COACH / "SOUL.md", soul)
    for skill_dir in sorted((COACH / "skills").iterdir()):
        target = HERMES / "skills" / skill_dir.name
        step(f"skill {skill_dir.name}")
        if not DRY:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill_dir / "SKILL.md", target / "SKILL.md")


def install_cron() -> None:
    if os.environ.get("COACH_DELIVERY", "web").strip() != "telegram":
        # Web app: the 21:30 and Sunday reviews are started by eterland-web (server/checkins.py).
        for name, *_ in CRON_JOBS:
            step(f"cron {name}: removed (started by the web app)")
            if not DRY:
                subprocess.run(["hermes", "cron", "remove", name], capture_output=True)
        return
    if not CHAT_ID:
        print("TELEGRAM_CHAT_ID missing in .env: cron jobs skipped")
        return
    for name in OLD_CRON_JOBS:
        subprocess.run(["hermes", "cron", "remove", name], capture_output=True)
    for name, schedule, prompt, skill in CRON_JOBS:
        step(f"cron {name} ({schedule})")
        if DRY:
            continue
        subprocess.run(["hermes", "cron", "remove", name], capture_output=True)
        subprocess.run(["hermes", "cron", "create", schedule, prompt, "--name", name, "--skill", skill,
                        "--deliver", f"telegram:{CHAT_ID}", "--timezone", "Europe/Paris"], check=True)


def main() -> None:
    if shutil.which("hermes") is None:
        sys.exit("hermes not found in PATH (run: source ~/.bashrc)")
    install_reset_plugin()
    update_config()
    enable_api_server()
    install_files()
    install_cron()
    print("\nDone. Restart the gateway so it reloads everything:  hermes gateway restart")


if __name__ == "__main__":
    main()

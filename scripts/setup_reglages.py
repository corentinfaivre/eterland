"""Install the Réglages bot (Claude Code + official Telegram channel plugin) as a user service.
Idempotent. Run from the repository root, on the server:

    .venv/bin/python scripts/setup_reglages.py            # apply
    .venv/bin/python scripts/setup_reglages.py --dry-run  # show what would change

Needs: claude (logged in with the user's Claude account), bun, tmux, and REGLAGES_BOT_TOKEN +
TELEGRAM_CHAT_ID in .env. Never prints the token.
- Telegram plugin from the claude-plugins-official marketplace (user scope)
- ~/.claude/channels/telegram/.env (token, 600) and access.json: only TELEGRAM_CHAT_ID can talk to it
- reglages/INSTRUCTIONS.md linked to $ETERLAND_HOME/agents/reglages/INSTRUCTIONS.md (the private folder)
- reglages/ marked as trusted for Claude Code (no dialog in the background terminal)
- systemd user service eterland-reglages (tmux socket "reglages")
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import home  # noqa: E402
from core.main import load_env  # noqa: E402

DRY = "--dry-run" in sys.argv
HOME = Path.home()
CHANNEL_DIR = Path(os.environ.get("TELEGRAM_STATE_DIR", HOME / ".claude" / "channels" / "telegram"))
PLUGIN = "telegram@claude-plugins-official"
WORKDIR = ROOT / "reglages"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def step(text: str) -> None:
    print(f"==> {text}")


def run(*cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    if DRY:
        print("    (dry-run) " + " ".join(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def need(binary: str, hint: str) -> None:
    if shutil.which(binary) is None and not (HOME / ".bun" / "bin" / binary).exists():
        sys.exit(f"{binary} introuvable : {hint}")


def install_plugin() -> None:
    step(f"plugin {PLUGIN}")
    run("claude", "plugin", "marketplace", "add", "anthropics/claude-plugins-official", check=False)
    result = run("claude", "plugin", "install", PLUGIN, "--scope", "user", check=False)
    if result.returncode != 0 and "already" not in (result.stdout + result.stderr).lower():
        sys.exit("installation du plugin en échec :\n" + result.stdout + result.stderr)


def write_channel_files() -> None:
    token = os.environ.get("REGLAGES_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        sys.exit("REGLAGES_BOT_TOKEN et TELEGRAM_CHAT_ID doivent être dans .env (nano .env)")
    step(f"{CHANNEL_DIR}/.env (token) et access.json (seul ton compte : allowlist)")
    if DRY:
        return
    CHANNEL_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    env_file = CHANNEL_DIR / ".env"
    env_file.write_text(f"TELEGRAM_BOT_TOKEN={token}\n", encoding="utf-8")
    env_file.chmod(0o600)
    access_file = CHANNEL_DIR / "access.json"
    access = json.loads(access_file.read_text(encoding="utf-8")) if access_file.exists() else {}
    access.update({"dmPolicy": "allowlist", "groups": {}})
    access["allowFrom"] = sorted(set(access.get("allowFrom", [])) | {chat_id})
    access.setdefault("ackReaction", "👀")
    access.setdefault("chunkMode", "newline")
    access_file.write_text(json.dumps(access, indent=2, ensure_ascii=False), encoding="utf-8")
    access_file.chmod(0o600)


def link_instructions() -> None:
    """The bot's instructions are the person's own: they live in ETERLAND_HOME, not in this repository."""
    source = home.agents_dir() / "reglages" / "INSTRUCTIONS.md"
    target = WORKDIR / "INSTRUCTIONS.md"
    if not source.exists():
        sys.exit(f"{source} introuvable : vérifie ETERLAND_HOME dans .env")
    step(f"{target} -> {source}")
    if DRY:
        return
    if target.is_symlink() or target.exists():
        target.unlink()
    target.symlink_to(source)


def trust_workdir() -> None:
    """Claude Code asks once whether to trust a folder; nobody can answer in the background terminal."""
    path = HOME / ".claude.json"
    step(f"Claude Code : dossier {WORKDIR} approuvé")
    if DRY:
        return
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if path.exists():
        shutil.copy2(path, path.with_name(f".claude.json.bak-{STAMP}"))
    project = data.setdefault("projects", {}).setdefault(str(WORKDIR), {})
    project["hasTrustDialogAccepted"] = True
    project.setdefault("enabledMcpjsonServers", ["eterland-config"])
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def install_service() -> None:
    step("service systemd eterland-reglages")
    target = HOME / ".config" / "systemd" / "user" / "eterland-reglages.service"
    if not DRY:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "systemd" / "eterland-reglages.service", target)
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "eterland-reglages")
    run("systemctl", "--user", "restart", "eterland-reglages")


def main() -> None:
    load_env(ROOT / ".env")
    need("claude", "installe Claude Code et connecte-toi (claude, puis /login)")
    need("bun", "curl -fsSL https://bun.sh/install | bash   puis   source ~/.bashrc")
    need("tmux", "sudo apt-get install -y tmux")
    install_plugin()
    write_channel_files()
    link_instructions()
    trust_workdir()
    install_service()
    print("\nC'est prêt. Écris à Eterland Réglages sur Telegram.")
    print("Voir le terminal du bot :  tmux -L reglages attach   (quitter sans l'arrêter : Ctrl-b puis d)")


if __name__ == "__main__":
    main()

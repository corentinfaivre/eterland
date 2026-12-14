"""Where Eterland finds its code, the person's private folder and the live data.

- The code lives in this repository (ROOT).
- ETERLAND_HOME is the person's private folder (a Git repository of their own): config/, agents/,
  notes/. Without it, the fictional folder examples/home is used, so the app runs out of the box.
- ETERLAND_DATA holds the live data (SQLite database, web push keys, backups). It never goes to Git.
  Default: data/ in this repository (ignored by Git).

Read lazily: callers load .env first, then ask for the paths.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_HOME = ROOT / "examples" / "home"


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser().resolve() if value else default


def home() -> Path:
    return _env_path("ETERLAND_HOME", EXAMPLE_HOME)


def config_dir() -> Path:
    return home() / "config"


def agents_dir() -> Path:
    return home() / "agents"


def data_dir() -> Path:
    return _env_path("ETERLAND_DATA", ROOT / "data")


def db_path() -> Path:
    return _env_path("ETERLAND_DB", data_dir() / "eterland.db")


PATH_KEYS = ("ETERLAND_HOME", "ETERLAND_DATA", "ETERLAND_DB")


def load_paths(env_file: Path) -> None:
    """Read only the ETERLAND_* path lines of .env, for processes that must not load secrets."""
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key.strip() in PATH_KEYS:
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

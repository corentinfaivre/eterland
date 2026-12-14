"""Set (or change) the web app password. Run on the server, from the repository root:

    .venv/bin/python scripts/set_web_password.py

The password is typed in the terminal (never shown, never logged); only its argon2 hash is stored,
in data/web_auth.json (600). Changing it signs out every device.
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import home  # noqa: E402
from core.main import load_env  # noqa: E402
from server.auth import PasswordFile  # noqa: E402
from server.store import WebStore  # noqa: E402

MIN_LENGTH = 12


def main() -> None:
    load_env(ROOT / ".env")   # ETERLAND_HOME / ETERLAND_DATA
    first = getpass.getpass("Nouveau mot de passe de l'app (12 caractères min.) : ")
    if len(first) < MIN_LENGTH:
        sys.exit("Trop court.")
    if getpass.getpass("Encore une fois : ") != first:
        sys.exit("Les deux saisies diffèrent.")
    PasswordFile(home.data_dir() / "web_auth.json").set(first)
    WebStore(home.db_path()).delete_all_sessions()
    print("Mot de passe enregistré. Tous les appareils sont déconnectés.")


if __name__ == "__main__":
    main()

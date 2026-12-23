"""Entry point: python -m server.main (from the repository root). Listens on 127.0.0.1 only;
HTTPS in front is Caddy (deploy/Caddyfile), which sets X-Forwarded-For."""
from __future__ import annotations

import logging
import os

import uvicorn

from core import home
from core.main import load_env

from .app import ROOT, create_app
from .auth import PasswordFile
from .atelier import AtelierService
from .checkins import Checkins
from .life import LifeService
from core.atelier import AtelierStore
from core.db import Database
from .push import Push
from .coach import CoachClient
from .store import WebStore
from .system import RunJournal
from core.qg import Memory, QGStore
from core import agents as agents_mod
from core.system import Monitor, SystemStore, load_config


def build():
    load_env(ROOT / ".env")
    store = WebStore(home.db_path())
    coach = CoachClient()
    push = Push(store, home.data_dir() / "vapid_private.pem")
    monitor = Monitor(SystemStore(home.db_path()), load_config(), notify=push.notify, agents=agents_mod.registry)
    studio = AtelierService(AtelierStore(home.db_path()), push, monitor.store)
    memory = Memory(QGStore(home.db_path()))
    checkins = (Checkins(store, coach, push, journal=RunJournal(monitor.store), paused=studio.paused, memory=memory)
                if os.environ.get("WEB_CHECKINS", "on") != "off" else None)
    life = LifeService(Database(home.db_path()), home.config_dir())
    return create_app(store, PasswordFile(home.data_dir() / "web_auth.json"), coach, push=push, checkins=checkins,
                      life=life, monitor=monitor, studio=studio, memory=memory)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx logs every request URL at INFO; calendar feed URLs carry a private key.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    load_env(ROOT / ".env")  # before reading WEB_PORT: the port can be set in .env
    port = int(os.environ.get("WEB_PORT", "8710"))
    uvicorn.run(build(), host="127.0.0.1", port=port, proxy_headers=True, forwarded_allow_ips="127.0.0.1",
                access_log=False)


if __name__ == "__main__":
    main()

"""Tests never read the real .env: on the server it holds live tokens (a test would message Telegram).
They always run on the fictional folder examples/home, never on a private ETERLAND_HOME."""
import os

import pytest

from core.home import EXAMPLE_HOME

# Set before any test module is imported: the MCP servers read their paths at import time.
os.environ["ETERLAND_HOME"] = str(EXAMPLE_HOME)

SECRETS = ("COACH_BOT_TOKEN", "RAPPELS_BOT_TOKEN", "TELEGRAM_CHAT_ID", "PUSHOVER_APP_TOKEN", "PUSHOVER_USER_KEY",
           "ICLOUD_USERNAME", "ICLOUD_APP_PASSWORD", "ENT_ICAL_URL", "HEVY_API_KEY", "HEARTBEAT_URL",
           "HERMES_API_KEY", "WEB_PUBLIC_URL", "COACH_DELIVERY",
           "ETERLAND_DATA", "ETERLAND_DB")


@pytest.fixture(autouse=True)
def no_real_env(monkeypatch):
    import core.main
    monkeypatch.setattr(core.main, "load_env", lambda path: None)
    for name in SECRETS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ETERLAND_HOME", str(EXAMPLE_HOME))
    monkeypatch.setenv("BRIEFING_LOOP", "off")      # never run claude -p from a test
    monkeypatch.setenv("MAIL_LOOP", "off")


@pytest.fixture(autouse=True)
def fixed_meals_assumed(request, monkeypatch):
    """Most tests were written when breakfast, snack and goûter counted by default. That is now an
    option (off by default); tests marked `ticked_meals` run with the new default."""
    if request.node.get_closest_marker("ticked_meals"):
        return
    import core.review
    monkeypatch.setattr(core.review, "assume_fixed", lambda db: True)

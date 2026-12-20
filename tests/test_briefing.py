"""Argos' briefing: stored once a day, read → habit ticked, written by claude -p or Hermes."""
import asyncio
from datetime import date, datetime

from core import briefing
from core.db import Database
from server.briefing import ArgosClient

MD = """Voilà.
# Briefing du lundi 21 décembre 2026
Actus des dernières 24 h.
## 🔥 À la une
- **Un** fait [Src](https://a.example)
- **Deux** fait [Src](https://b.example)
## 💡 À retenir
Une ligne qui résume.
"""


def test_save_read_and_habit(tmp_path):
    db = Database(tmp_path / "e.db")
    day, now = date(2026, 12, 21), datetime(2026, 12, 21, 5, 40)
    saved = briefing.save(db, day, MD, "claude", now)
    assert saved["markdown"].startswith("# Briefing") and saved["items"] == 2
    assert saved["takeaway"] == "Une ligne qui résume." and not saved["read"]
    briefing.mark_read(db, day, now, {"briefing": {"label": "Lire le briefing"}})
    assert briefing.get(db, day)["read"]
    assert db.conn.execute("SELECT done FROM habits WHERE habit = 'briefing' AND date = ?", (day.isoformat(),)).fetchone()[0] == 1
    assert briefing.latest(db)["date"] == day.isoformat()


def test_prompt_has_no_notion():
    text = briefing.prompt(date(2026, 12, 21))
    assert "Notion" not in text and "Journal" not in text and "Pour toi" in text and "21 décembre 2026" in text


def test_argos_tools_are_web_only():
    cmd = ArgosClient(binary="claude").command("x")
    allowed = cmd[cmd.index("--allowedTools") + 1: cmd.index("--disallowedTools")]
    assert allowed == ["WebSearch", "WebFetch"] and "Bash" in cmd and "--mcp-config" not in cmd


def test_falls_back_to_hermes_without_claude():
    class FakeCoach:
        async def stream(self, text, sid, images=None, model=None):
            yield {"type": "delta", "text": MD}
    md, engine = asyncio.run(ArgosClient(binary="", coach=FakeCoach()).write(date(2026, 12, 21)))
    assert engine == "hermes" and "# Briefing" in md


def test_mcp_get_briefing_for_athena(tmp_path, monkeypatch):
    import importlib
    from datetime import date, datetime

    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    assert server.get_briefing()["briefing"] is None
    assert "error" in server.get_briefing("hier")
    from core import briefing
    briefing.ensure(server.DB)
    briefing.save(server.DB, date(2026, 12, 21), "# Briefing\n\n## 💡 À retenir\n\nUne idée.", "claude",
                  datetime(2026, 12, 21, 5, 40))
    got = server.get_briefing("2026-12-21")["briefing"]
    assert got["takeaway"] == "Une idée." and got["read"] is False
    assert server.get_briefing()["briefing"]["date"] == "2026-12-21"   # latest when today has none

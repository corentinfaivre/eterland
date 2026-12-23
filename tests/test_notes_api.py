"""Notes over HTTP (/api/notes) and through the shared tools Mnémosyne uses."""
import time
import importlib

import pytest

from tests.test_notes import NOTION, PNG, zipped
from tests.test_nutrition import api as nutrition_api, events


@pytest.fixture
def api(tmp_path, monkeypatch):
    return nutrition_api.__wrapped__(tmp_path, monkeypatch)


def test_a_note_from_birth_to_bin(api):
    client, _ = api
    note = client.post("/api/notes", json={"title": "Le ciel", "body": "bleu"}).json()
    url = f"/api/notes/{note['id']}"
    saved = client.put(url, json={"body": "bleu nuit", "rev": note["rev"]}).json()
    assert saved["body"] == "bleu nuit" and saved["rev"] > note["rev"]
    late = client.put(url, json={"body": "gris", "rev": note["rev"]})
    assert late.status_code == 409 and late.json()["note"]["body"] == "bleu nuit"
    assert [n["title"] for n in client.get("/api/notes/search", params={"q": "nuit"}).json()["results"]] == ["Le ciel"]
    client.post(f"{url}/pin", json={"on": True})
    assert client.get(url).json()["pinned"]
    exported = client.get(f"{url}/export")
    assert "bleu nuit" in exported.text and "Le ciel.md" in exported.headers["content-disposition"]
    client.delete(url)
    assert "Le ciel" not in [n["title"] for n in client.get("/api/notes").json()["notes"]]
    client.post(f"{url}/restore")
    assert "Le ciel" in [n["title"] for n in client.get("/api/notes").json()["notes"]]
    client.delete(url)
    client.delete(url, params={"forever": True})
    assert client.get(url).status_code == 422


def test_everything_needs_the_password(api):
    client, _ = api
    client.cookies.clear()
    for path in ("", "/summary", "/export", "/search?q=a", "/files/" + "0" * 32 + ".png"):
        assert client.get(f"/api/notes{path}").status_code == 401, path


def test_import_looks_first_then_brings_in_once(api):
    client, _ = api
    blob = zipped({"Part-1.zip": zipped(NOTION)})
    look = client.post("/api/notes/import/look", params={"name": "a.zip"}, content=blob).json()["groups"]
    before = len(client.get("/api/notes").json()["notes"])
    assert {g["name"] for g in look} >= {"Notes", "Books"}
    assert len(client.get("/api/notes").json()["notes"]) == before
    ask = {"params": {"name": "a.zip", "group": ["Notes", "Books"]}, "content": blob}
    client.post("/api/notes/import", **ask)
    after = len(client.get("/api/notes").json()["notes"])
    client.post("/api/notes/import", **ask)
    assert after > before and len(client.get("/api/notes").json()["notes"]) == after
    assert client.post("/api/notes/import/look", params={"name": "a.zip"}, content=b"PK nope").status_code == 422


def test_pictures_and_paths(api):
    client, _ = api
    url = client.post("/api/notes/files", content=PNG).json()["url"]
    assert client.get(url).content == PNG
    assert client.post("/api/notes/files", content=b"<svg onload=x>").status_code == 422
    assert client.get("/api/notes/files/..%2F..%2Fdb.sqlite").status_code == 404


def test_folders(api):
    client, _ = api
    made = client.post("/api/notes/folders", json={"name": "Voyages", "color": "sauge"}).json()
    note = client.post("/api/notes", json={"title": "Rome", "folder": made["made"]}).json()
    client.put(f"/api/notes/folders/{made['made']}", json={"name": "Voyage"})
    assert "Voyage" in [f["name"] for f in client.get("/api/notes").json()["folders"]]
    client.delete(f"/api/notes/folders/{made['made']}")
    assert client.get(f"/api/notes/{note['id']}").json()["title"] == "Rome"      # the note outlives its folder


def test_mnemosyne_gets_her_role_and_the_open_note(api):
    client, seen = api
    note = client.post("/api/notes", json={"title": "Stoïcisme", "body": "secret du texte"}).json()
    events(client.post("/api/notes/mnemosyne", json={"text": "Résume cette note", "note": note["id"]}))
    asked = seen[-1]["messages"][-1]["content"]
    assert seen[-1]["session"].startswith("mnemosyne-")
    assert "notes_search" in asked and f"id {note['id']}" in asked and asked.endswith("Résume cette note")
    assert "secret du texte" not in asked                                          # she reads it with her tool


def test_mcp_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("ETERLAND_DB", str(tmp_path / "mcp.db"))
    import mcp_server.server as server
    server = importlib.reload(server)
    made = server.notes_write(title="Sapiens", body="Une histoire", folder="Livres", tags=["Histoire"], fields={"statut": "Lu"})
    assert made["ok"] and made["tags"] == ["histoire"]
    assert "error" in server.notes_write(title="sapiens", body="doublon")
    assert "error" in server.notes_write(title="x", folder="Nulle part")
    assert "error" in server.notes_write(id=made["id"], mode="replace", body=" ")
    server.notes_write(id=made["id"], mode="append", body="La suite")
    server.notes_write(id=made["id"], mode="file", fields={"note": 4})
    read = server.notes_read(title="SAPIENS")
    assert read["body"] == "Une histoire\n\nLa suite" and read["fields"] == {"statut": "Lu", "note": 4}
    assert server.notes_search("suite")["notes"][0]["id"] == made["id"]
    assert server.notes_search(folder="livres")["notes"] and "error" in server.notes_search(folder="rien")
    assert "error" in server.notes_read(title="absente")


def test_athena_can_give_her_a_mission(api):
    client, seen = api
    before = len(seen)
    client.post("/api/qg/missions", json={"text": "Résume mes notes sur Rome"})
    for _ in range(100):
        if len(seen) > before:
            break
        time.sleep(0.02)
    asked = seen[before]["messages"][-1]["content"]
    assert "mnemosyne = Mnémosyne" in asked and "iris = Iris" in asked

"""Page Notes: text, folders, links, search, versions, mirrors, import and export, the API and the agents' tools."""
import io
import json
import zipfile
from datetime import datetime, timedelta

import pytest

from core import briefing, notes, notes_io, review
from core.db import Database

NOW = datetime(2026, 12, 23, 10, 0)
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


@pytest.fixture
def db(tmp_path):
    base = Database(tmp_path / "e.db")
    notes.ensure(base)
    return base


def add(db, title, body="", **more):
    return notes.add(db, {"title": title, "body": body, **more}, NOW)


def named(db, name):
    return next(f["id"] for f in notes.folders(db) if f["name"] == name)


def test_folders_are_seeded_once(db):
    assert [f["name"] for f in notes.folders(db)][:4] == ["Idées", "Cours", "Culture", "Livres"]
    notes.delete_folder(db, named(db, "Idées"))
    notes.ensure(db)
    assert "Idées" not in [f["name"] for f in notes.folders(db)]


def test_links_backlinks_and_renaming(db):
    a = add(db, "Épicure")
    b = add(db, "Philosophie", "Voir [[epicure]] et [[Zénon]], puis [[Épicure|lui]].\n\n```\n[[Pas un lien]]\n```")
    note = notes.get(db, b)
    assert [x["title"] for x in note["links"]] == ["Épicure"] and notes.links_of(note["body"]) == ["epicure", "zenon"]
    assert notes.get(db, a)["backlinks"][0]["line"] == "Voir epicure et Zénon, puis lui."
    notes.edit(db, a, {"title": "Épicure de Samos"}, NOW)
    assert "[[Épicure de Samos]] et [[Zénon]], puis [[Épicure de Samos|lui]]" in notes.get(db, b)["body"]
    assert notes.get(db, a)["backlinks"][0]["id"] == b


def test_search_ignores_accents_and_ranks_titles(db):
    body = add(db, "Divers", "La **mémoire** est une étagère.")
    title = add(db, "Mémoire", "Autre chose.")
    add(db, "Rien")
    found = notes.search(db, "memoi")
    assert [n["id"] for n in found] == [title, body]
    assert found[1]["snippet"] == "La \x02mémoire\x03 est une étagère."
    assert notes.search(db, 'etag" OR *') == [] and notes.search(db, "...") == []
    notes.edit(db, body, {"body": "Vide."}, NOW)
    assert [n["id"] for n in notes.search(db, "etagere")] == []
    notes.trash(db, title, NOW)
    assert notes.search(db, "memoire") == []


def test_versions_and_conflicts(db):
    a = add(db, "Texte", "un")
    notes.edit(db, a, {"body": "deux"}, NOW, rev=1)
    notes.edit(db, a, {"body": "trois"}, NOW + timedelta(minutes=2), rev=2)      # same person, same ten minutes: one version
    assert [v["body"] for v in notes.versions(db, a)] == ["un"]
    notes.edit(db, a, {"body": "quatre"}, NOW + timedelta(minutes=3), author="mnemosyne")
    assert [v["body"] for v in notes.versions(db, a)] == ["trois", "un"]
    with pytest.raises(notes.Conflict):
        notes.edit(db, a, {"body": "cinq"}, NOW, rev=3)
    notes.edit(db, a, {"body": "quatre"}, NOW)                                   # nothing changed: no new revision
    assert notes.get(db, a)["rev"] == 4


def test_tags_fields_and_folders(db):
    book = add(db, "Méditations", folder=named(db, "Livres"), tags=["Stoïcisme", "#stoïcisme", " deux mots "], props={"statut": "Lu", "note": 5, "Bad key": 1})
    note = notes.get(db, book)
    assert note["tags"] == ["deux-mots", "stoïcisme"] and note["props"] == {"statut": "Lu", "note": 5}
    with pytest.raises(notes.NotesError):
        add(db, "Non", folder=named(db, "Briefings"))
    sub = notes.save_folder(db, {"name": "Bases de données", "parent": named(db, "Cours"),
                                 "fields": [{"label": "Année d'étude", "type": "number"}, {"label": "Année d'étude", "type": "text"}]})
    assert [f["key"] for f in next(f for f in notes.folders(db) if f["id"] == sub)["fields"]] == ["annee_d_etude", "annee_d_etude_2"]
    with pytest.raises(notes.NotesError):
        notes.save_folder(db, {"name": "Trop profond", "parent": sub})
    with pytest.raises(notes.NotesError):
        notes.save_folder(db, {"name": "x"}, named(db, "Journal"))
    notes.delete_folder(db, named(db, "Livres"))
    assert notes.get(db, book)["folder"] is None


def test_bin(db):
    a = add(db, "Ancienne", "x")
    with pytest.raises(notes.NotesError):
        notes.erase(db, a)
    notes.trash(db, a, NOW)
    assert notes.page(db, NOW)["bin"][0]["id"] == a
    notes.restore(db, a)
    notes.trash(db, a, NOW)
    assert notes.page(db, NOW + timedelta(days=31))["bin"] == []


def test_mirrors_follow_the_originals(db):
    briefing.save(db, NOW.date(), "# Briefing du jour\nActus.\n## 💡 À retenir\nLa paix.", "claude", NOW)
    review.save_review_note(db, datetime(2026, 12, 14).date(), "Belle semaine.", NOW)
    db.set_life_mark("2026-12-22", "note", "Bonne journée.", NOW)
    db.set_life_mark("2026-12-22", "gratitude", json.dumps(["Le café", "", ""]), NOW)
    data = notes.page(db, NOW)
    by = {n["source"]: n for n in data["notes"]}
    assert by["briefing"]["title"].startswith("Briefing du mercredi 23") and by["review"]["title"].startswith("Semaine du lundi 14")
    assert "- Le café" in notes.get(db, by["journal"]["id"])["body"] and by["journal"]["readonly"]
    with pytest.raises(notes.NotesError):
        notes.edit(db, by["journal"]["id"], {"body": "non"}, NOW)
    db.set_life_mark("2026-12-22", "note", "Très bonne journée.", NOW)
    db.conn.execute("DELETE FROM briefings")
    data = notes.page(db, NOW)
    assert {n["source"]: n["excerpt"][:19] for n in data["notes"]} == {"review": "Belle semaine.", "journal": "Très bonne journée."}
    assert len(notes.search(db, "journée")) == 1


def test_a_note_to_read_again(db):
    a = notes.add(db, {"title": "Vieille", "body": "mot " * 20}, NOW - timedelta(days=9))
    add(db, "Neuve", "mot " * 20)
    assert notes.page(db, NOW)["again"] == a and notes.summary(db, NOW)["again"]["title"] == "Vieille"


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


H1, H2, H3 = "a" * 32, "b" * 32, "c" * 32
NOTION = {
    f"System {H1}/Notes {H2}/Jointures {H1}.md": ("# Jointures SQL\n\nArea: Studies\nCreated: December 4, 2026 8:22 AM\nPinned: Yes\nSubject: R1.05 Databases\nTags: sql, cours\n\n"
                                                   f"Voir [la suite](Suite%20{H2}.md) et ![schéma](image.png).\n\n<aside>\nAttention aux NULL\n</aside>\n\nNote: ce texte reste."),
    f"System {H1}/Notes {H2}/Suite {H2}.md": "# Suite\n\nArea: Tech\n\nTexte",
    f"System {H1}/Notes {H2}/image.png": PNG,
    f"System {H1}/Books {H3}/Méditations {H3}.md": "# Méditations\n\nAuthor: Marc Aurèle\nStatus: To Read\n",
    f"System {H1}/Tasks {H1}/Truc {H3[:-1]}d.md": "# Truc\n\nDone: Yes\n",
}


def test_import_from_notion(db, tmp_path):
    files = notes_io.unpack("export.zip", zipped({"Part-1.zip": zipped(NOTION)}))
    found = {g["name"]: g for g in notes_io.groups(notes_io.pages(files))}
    assert found["Notes"]["count"] == 2 and found["Notes"]["on"] and found["Books"]["to"] == "Livres" and not found["Tasks"]["on"]
    assert notes_io.bring_in(db, files, ["Notes", "Books"], tmp_path / "n", NOW) == {"added": 3, "updated": 0, "kept": 0}
    items = {n["title"]: n for n in notes.listing(db)}
    names = {f["id"]: f["name"] for f in notes.folders(db)}
    sql = notes.get(db, items["Jointures SQL"]["id"])
    assert sql["pinned"] and sql["tags"] == ["cours", "sql"] and sql["created_at"] == "2026-12-04T08:22:00" and names[sql["folder"]] == "R1.05 Databases"
    assert "[[Suite]]" in sql["body"] and "> [!note]\n> Attention aux NULL" in sql["body"] and sql["body"].endswith("Note: ce texte reste.")
    assert sql["image"] and (tmp_path / "n" / sql["image"].split("/")[-1]).read_bytes() == PNG
    assert items["Méditations"]["props"] == {"auteur": "Marc Aurèle", "statut": "À lire"} and names[items["Méditations"]["folder"]] == "Livres"
    assert names[items["Suite"]["folder"]] == "Tech"
    notes.edit(db, items["Suite"]["id"], {"body": "Changé ici"}, NOW)
    assert notes_io.bring_in(db, files, ["Notes", "Books"], tmp_path / "n", NOW)["kept"] == 3
    assert notes.get(db, items["Suite"]["id"])["body"] == "Changé ici"


def test_import_refuses_what_it_should(monkeypatch):
    with pytest.raises(notes.NotesError):
        notes_io.unpack("x.zip", b"PK nope")
    with pytest.raises(notes.NotesError):
        notes_io.unpack("x.exe", b"MZ")
    monkeypatch.setattr(notes_io, "MAX_UNPACKED", 1000)
    with pytest.raises(notes.NotesError):
        notes_io.unpack("x.zip", zipped({"a.md": b"0" * 900, "b.md": b"0" * 900}))


def test_export_comes_back(db, tmp_path):
    store = tmp_path / "n"
    url = notes_io.save_image(store, PNG)
    sub = notes.save_folder(db, {"name": "SQL", "parent": named(db, "Cours")})
    add(db, "Une: note/étrange", f"# Titre\n\n![x]({url}) et [[Autre]]", folder=sub, tags=["sql"], props={"note": 4})
    add(db, "Autre", "texte")
    blob = notes_io.export_all(db, store)
    names = zipfile.ZipFile(io.BytesIO(blob)).namelist()
    assert "Cours/SQL/Une note étrange.md" in names and "Autre.md" in names
    other = Database(tmp_path / "b.db")
    notes.ensure(other)
    notes_io.bring_in(other, notes_io.unpack("a.zip", blob), None, tmp_path / "m", NOW)
    back = next(n for n in notes.listing(other) if n["title"] == "Une: note/étrange")
    assert back["tags"] == ["sql"] and back["props"] == {"note": 4} and back["image"] == url
    assert next(f["name"] for f in notes.folders(other) if f["id"] == back["folder"]) == "SQL"


def test_pictures(tmp_path):
    url = notes_io.save_image(tmp_path, PNG)
    assert notes_io.save_image(tmp_path, PNG) == url and len(list(tmp_path.iterdir())) == 1
    with pytest.raises(notes.NotesError):
        notes_io.save_image(tmp_path, b"<svg onload=x>")

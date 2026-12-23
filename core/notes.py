"""Notes: the person's own pages, written in Markdown and kept in Eterland's database.

- A note has a title, a Markdown body, one folder, tags, and the values of its folder's fields (`props`), which is
  what makes Livres or À voir readable as a table.
- `[[Titre]]` links two notes. Links are kept by title, so one can point to a note that does not exist yet; renaming a
  note rewrites the links that lead to it.
- Search is SQLite FTS5 on the plain text (accents ignored, every word a prefix), title first.
- Argos' briefings, the Sunday reviews and the journal have their own homes. `mirror` copies them here, read only, so
  that one search finds everything; the original stays the only place where they change.
- Nothing is lost by accident: a deleted note stays 30 days in the bin, and the text before a change is kept
  (`note_versions`), which also makes an agent's rewrite reversible.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta

from . import briefing
from .db import Database
from .review import REVIEW_NOTE, date_fr

SCHEMA = """
CREATE TABLE IF NOT EXISTS note_folders (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL,
    parent_id INTEGER REFERENCES note_folders(id) ON DELETE SET NULL,
    color     TEXT NOT NULL DEFAULT 'sauge',
    view      TEXT NOT NULL DEFAULT 'cards',        -- cards | list | table
    fields    TEXT NOT NULL DEFAULT '[]',           -- [{key, label, type, options}]
    source    TEXT NOT NULL DEFAULT '',             -- briefing | review | journal: a read-only mirror
    position  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL DEFAULT '',
    folder_id  INTEGER REFERENCES note_folders(id) ON DELETE SET NULL,
    props      TEXT NOT NULL DEFAULT '{}',
    pinned     INTEGER NOT NULL DEFAULT 0,
    source     TEXT NOT NULL DEFAULT '',            -- briefing | review | journal (read only) | notion
    ref        TEXT NOT NULL DEFAULT '',            -- the day, the Monday, the Notion id
    rev        INTEGER NOT NULL DEFAULT 1,          -- +1 at each change of the text, title, folder, tags or fields
    author     TEXT NOT NULL DEFAULT '',            -- who made the last change: '' = the person, else an agent
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_notes_ref ON notes (source, ref) WHERE ref != '';
CREATE INDEX IF NOT EXISTS idx_notes_folder ON notes (folder_id);
CREATE TABLE IF NOT EXISTS note_tags (
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    tag     TEXT NOT NULL,
    PRIMARY KEY (note_id, tag)
);
CREATE TABLE IF NOT EXISTS note_links (
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    target  TEXT NOT NULL,                          -- folded title
    PRIMARY KEY (note_id, target)
);
CREATE INDEX IF NOT EXISTS idx_note_links_target ON note_links (target);
CREATE TABLE IF NOT EXISTS note_versions (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    title   TEXT NOT NULL,
    body    TEXT NOT NULL,
    author  TEXT NOT NULL DEFAULT '',
    at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_note_versions ON note_versions (note_id, id);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(title, body, tags, tokenize = "unicode61 remove_diacritics 2");
"""

MIRRORS = ("briefing", "review", "journal")
COLORS = ("sauge", "peche", "ciel", "lilas", "miel", "rose", "encre")
VIEWS = ("cards", "list", "table")
FIELD_TYPES = ("text", "select", "number", "date", "check", "rating", "url")
MAX_BODY = 400_000
BIN_DAYS = 30
VERSIONS = 30
VERSION_EVERY = timedelta(minutes=10)               # typing does not make one version per save
SEEDED = "notes_seeded"

READ = [{"key": "auteur", "label": "Auteur", "type": "text"},
        {"key": "statut", "label": "Statut", "type": "select", "options": ["À lire", "En cours", "Lu"]},
        {"key": "note", "label": "Note", "type": "rating"},
        {"key": "genre", "label": "Genre", "type": "text"}]
WATCH = [{"key": "type", "label": "Type", "type": "select", "options": ["Film", "Série", "Documentaire", "Vidéo"]},
         {"key": "statut", "label": "Statut", "type": "select", "options": ["À voir", "En cours", "Vu"]},
         {"key": "note", "label": "Note", "type": "rating"},
         {"key": "lien", "label": "Lien", "type": "url"}]
FOLDERS = [  # name, colour, view, fields, source
    ("Idées", "miel", "cards", [], ""), ("Cours", "ciel", "list", [], ""), ("Culture", "peche", "cards", [], ""),
    ("Livres", "lilas", "table", READ, ""), ("À voir", "rose", "table", WATCH, ""),
    ("Journal", "sauge", "list", [], "journal"), ("Briefings", "encre", "list", [], "briefing"), ("Revues du dimanche", "encre", "list", [], "review")]


class NotesError(ValueError):
    pass


class Conflict(NotesError):
    """The note changed elsewhere since it was opened."""


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)
    if db.get_state(SEEDED) is None:
        for i, (name, color, view, fields, source) in enumerate(FOLDERS):
            db.conn.execute("INSERT INTO note_folders (name, color, view, fields, source, position) VALUES (?, ?, ?, ?, ?, ?)",
                            (name, color, view, json.dumps(fields, ensure_ascii=False), source, i))
        db.set_state(SEEDED, "1")


# ---------------------------------------------------------------------- text
def fold(text: str) -> str:
    """Titles are compared without case, accents nor extra spaces."""
    text = unicodedata.normalize("NFKD", text or "").casefold()
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


LINK = re.compile(r"\[\[([^\[\]|\n]+)(\|[^\[\]\n]*)?\]\]")
CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
MATH = re.compile(r"\$\$.+?\$\$|\$(?=[^\s\d$])[^$\n]*\\[^$\n]*\$", re.S)      # formulas say nothing in an excerpt


def links_of(body: str) -> list[str]:
    return list(dict.fromkeys(fold(m[1]) for m in LINK.finditer(CODE.sub(" ", body)) if fold(m[1])))


def plain(body: str) -> str:
    """The words of a Markdown text, for the search and the excerpts."""
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", body)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = LINK.sub(lambda m: (m[2] or "")[1:] or m[1], text)
    text = re.sub(r"^\s*(?:```|~~~).*$", "", text, flags=re.M)
    text = re.sub(r"^\s*\|?[\s:|-]+\|?\s*$", "", text, flags=re.M)
    text = re.sub(r"^\s*(?:#{1,6}\s+|>\s?(?:\[![\w-]+\][-+]?\s*)?|[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)", "", text, flags=re.M)
    text = re.sub(r"<[^>\n]{1,200}>", " ", text)
    text = re.sub(r"(\*\*|__|~~|`|\$\$?)", "", text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+.!|~<>-])", r"\1", text)
    return re.sub(r"[ \t]*\n\s*", "\n", text.replace("|", " ")).strip()


def clean_tag(tag: str) -> str:
    return re.sub(r"\s+", "-", str(tag).strip().lstrip("#").lower())[:40]


def _tags(tags) -> list[str]:
    return list(dict.fromkeys(t for t in (clean_tag(t) for t in tags or []) if t))[:20]


# ---------------------------------------------------------------------- folders
def _folder(db: Database, folder_id: int | None) -> sqlite3.Row | None:
    if folder_id is None:
        return None
    row = db.conn.execute("SELECT * FROM note_folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise NotesError("ce dossier n'existe pas")
    return row


def folders(db: Database) -> list[dict]:
    counts = {r["folder_id"]: r["n"] for r in db.conn.execute(
        "SELECT folder_id, COUNT(*) AS n FROM notes WHERE deleted_at IS NULL GROUP BY folder_id")}
    return [{"id": r["id"], "name": r["name"], "parent": r["parent_id"], "color": r["color"], "view": r["view"],
             "fields": json.loads(r["fields"]), "source": r["source"], "count": counts.get(r["id"], 0)}
            for r in db.conn.execute("SELECT * FROM note_folders ORDER BY position, id")]


def _fields(fields) -> list[dict]:
    out, keys = [], set()
    for f in (fields or [])[:12]:
        label = str(f.get("label", "")).strip()[:30]
        if not label or f.get("type") not in FIELD_TYPES:
            raise NotesError("chaque champ a un nom et un type")
        key = str(f.get("key") or "")
        if not re.fullmatch(r"[a-z0-9_]{1,30}", key):
            key = re.sub(r"[^a-z0-9]+", "_", fold(label)).strip("_")[:30] or "champ"
        base, n = key, 2
        while key in keys:
            key, n = f"{base}_{n}", n + 1
        keys.add(key)
        field = {"key": key, "label": label, "type": f["type"]}
        if f["type"] == "select":
            field["options"] = list(dict.fromkeys(o for o in (str(o).strip()[:40] for o in f.get("options") or []) if o))[:20]
        out.append(field)
    return out


def save_folder(db: Database, data: dict, folder_id: int | None = None) -> int:
    old = _folder(db, folder_id)
    if old is not None and old["source"] and set(data) - {"color", "view"}:
        raise NotesError("ce dossier est rempli par Eterland : seules sa couleur et sa vue se changent")
    new = {**({k: old[k] for k in ("name", "parent_id", "color", "view", "fields")} if old is not None else
              {"name": "", "parent_id": None, "color": "sauge", "view": "cards", "fields": "[]"})}
    if "name" in data:
        new["name"] = str(data["name"] or "").strip()[:60]
    if "parent" in data:
        new["parent_id"] = data["parent"]
    if "fields" in data:
        new["fields"] = json.dumps(_fields(data["fields"]), ensure_ascii=False)
    for key, allowed in (("color", COLORS), ("view", VIEWS)):
        if key in data:
            if data[key] not in allowed:
                raise NotesError(f"{key} inconnu")
            new[key] = data[key]
    if not new["name"]:
        raise NotesError("donne un nom au dossier")
    parent = _folder(db, new["parent_id"])
    if parent is not None and (parent["parent_id"] is not None or parent["source"] or parent["id"] == folder_id
                               or (folder_id and db.conn.execute("SELECT 1 FROM note_folders WHERE parent_id = ?", (folder_id,)).fetchone())):
        raise NotesError("un dossier se range sur deux niveaux au plus")
    if folder_id is None:
        return db.conn.execute(
            "INSERT INTO note_folders (name, parent_id, color, view, fields, position) VALUES (?, ?, ?, ?, ?, "
            "(SELECT COALESCE(MAX(position), 0) + 1 FROM note_folders))", tuple(new.values())).lastrowid
    db.conn.execute("UPDATE note_folders SET name = ?, parent_id = ?, color = ?, view = ?, fields = ? WHERE id = ?",
                    (*new.values(), folder_id))
    return folder_id


def folder_named(db: Database, name: str, parent: int | None = None, create: bool = True, **more) -> int | None:
    """The folder of that name (any level when no parent is asked), made when it does not exist."""
    want = fold(name)
    for r in db.conn.execute("SELECT id, name, parent_id, source FROM note_folders ORDER BY parent_id IS NOT NULL, position"):
        if fold(r["name"]) == want and not r["source"] and (parent is None or r["parent_id"] == parent):
            return r["id"]
    return save_folder(db, {"name": name, "parent": parent, **more}) if create else None


def delete_folder(db: Database, folder_id: int) -> None:
    """The folder goes, its notes stay (without a folder)."""
    if _folder(db, folder_id)["source"]:
        raise NotesError("ce dossier est rempli par Eterland, il ne s'efface pas")
    db.conn.execute("DELETE FROM note_folders WHERE id = ?", (folder_id,))


# ---------------------------------------------------------------------- one note
def _row(db: Database, note_id: int) -> sqlite3.Row:
    row = db.conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise NotesError("cette note n'existe pas")
    return row


def _tag_map(db: Database) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for r in db.conn.execute("SELECT note_id, tag FROM note_tags ORDER BY tag"):
        out.setdefault(r["note_id"], []).append(r["tag"])
    return out


def _view(r: sqlite3.Row, tags: list[str], text: str) -> dict:
    start = re.sub(r"^\s*(?:#{1,6}\s.*|\$\$)$", "", MATH.sub("…", CODE.sub(" ", r["body"][:1500])), flags=re.M)      # prose only
    lines = [x for x in plain(start).split("\n") if x.strip()] or [x for x in text.split("\n") if x.strip()]
    if lines and fold(lines[0]) == fold(r["title"]):
        lines = lines[1:]
    image = re.search(r"!\[[^\]]*\]\((/api/notes/files/[\w.-]+)\)", r["body"])
    return {"id": r["id"], "title": r["title"], "excerpt": " ".join(lines)[:220], "folder": r["folder_id"], "tags": tags,
            "props": json.loads(r["props"]), "pinned": bool(r["pinned"]), "source": r["source"], "ref": r["ref"], "rev": r["rev"],
            "author": r["author"], "readonly": r["source"] in MIRRORS, "words": len(text.split()), "image": image[1] if image else None,
            "created_at": r["created_at"], "updated_at": r["updated_at"], "deleted_at": r["deleted_at"]}


def _index(db: Database, note_id: int, title: str, body: str, tags: list[str]) -> None:
    db.conn.execute("DELETE FROM notes_fts WHERE rowid = ?", (note_id,))
    db.conn.execute("INSERT INTO notes_fts (rowid, title, body, tags) VALUES (?, ?, ?, ?)", (note_id, title, plain(body), " ".join(tags)))
    db.conn.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
    db.conn.executemany("INSERT INTO note_tags VALUES (?, ?)", [(note_id, t) for t in tags])
    db.conn.execute("DELETE FROM note_links WHERE note_id = ?", (note_id,))
    db.conn.executemany("INSERT INTO note_links VALUES (?, ?)", [(note_id, t) for t in links_of(body)])


def _keep(db: Database, row: sqlite3.Row, author: str, now: datetime) -> None:
    """Keeps the text before a change: once per 10 minutes for the same author, always when the author changes."""
    if not row["body"].strip():
        return
    last = db.conn.execute("SELECT at FROM note_versions WHERE note_id = ? ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
    if row["author"] == author and last and now - _when(last["at"], now) < VERSION_EVERY:
        return
    db.conn.execute("INSERT INTO note_versions (note_id, title, body, author, at) VALUES (?, ?, ?, ?, ?)",
                    (row["id"], row["title"], row["body"], row["author"], _stamp(now)))
    db.conn.execute("DELETE FROM note_versions WHERE note_id = ? AND id NOT IN "
                    "(SELECT id FROM note_versions WHERE note_id = ? ORDER BY id DESC LIMIT ?)", (row["id"], row["id"], VERSIONS))


def _stamp(now: datetime) -> str:
    return now.replace(tzinfo=None).isoformat(timespec="seconds")


def _when(text: str, now: datetime) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=now.tzinfo)


def _props(props) -> dict:
    out = {}
    for key, value in list((props or {}).items())[:30]:
        if value in (None, "", []) or not re.fullmatch(r"[a-z0-9_]{1,30}", str(key)):
            continue
        out[key] = value if isinstance(value, (bool, int, float)) else ", ".join(map(str, value))[:500] if isinstance(value, list) else str(value)[:500]
    return out


def add(db: Database, data: dict, now: datetime, author: str = "", source: str = "", ref: str = "", created: str = "", updated: str = "") -> int:
    title, body = str(data.get("title") or "").strip()[:200], str(data.get("body") or "")
    if len(body) > MAX_BODY:
        raise NotesError("cette note est trop longue")
    folder = _folder(db, data.get("folder"))
    if folder is not None and folder["source"] and source != folder["source"]:
        raise NotesError("ce dossier est rempli par Eterland, choisis-en un autre")
    at, tags = _stamp(now), _tags(data.get("tags"))
    note_id = db.conn.execute(
        "INSERT INTO notes (title, body, folder_id, props, pinned, source, ref, author, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (title, body, data.get("folder"), json.dumps(_props(data.get("props")), ensure_ascii=False), int(bool(data.get("pinned"))),
         source, ref, author, created or at, updated or created or at)).lastrowid
    _index(db, note_id, title, body, tags)
    return note_id


def edit(db: Database, note_id: int, data: dict, now: datetime, author: str = "", rev: int | None = None) -> None:
    """Changes only what `data` holds. rev: the version the change was made on; another one raises Conflict."""
    row = _row(db, note_id)
    if row["source"] in MIRRORS:
        raise NotesError("cette note vient d'ailleurs dans Eterland : elle se lit ici, sans s'y modifier")
    if row["deleted_at"]:
        raise NotesError("cette note est dans la corbeille")
    if rev is not None and rev != row["rev"]:
        raise Conflict("cette note a changé entre-temps")
    tags = [r["tag"] for r in db.conn.execute("SELECT tag FROM note_tags WHERE note_id = ? ORDER BY tag", (note_id,))]
    new = {"title": row["title"], "body": row["body"], "folder_id": row["folder_id"], "props": row["props"]}
    if "title" in data:
        new["title"] = str(data["title"] or "").strip()[:200]
    if "body" in data:
        new["body"] = str(data["body"] or "")
        if len(new["body"]) > MAX_BODY:
            raise NotesError("cette note est trop longue")
    if "folder" in data:
        folder = _folder(db, data["folder"])
        if folder is not None and folder["source"]:
            raise NotesError("ce dossier est rempli par Eterland, choisis-en un autre")
        new["folder_id"] = data["folder"]
    if "props" in data:
        new["props"] = json.dumps(_props(data["props"]), ensure_ascii=False)
    after = _tags(data["tags"]) if "tags" in data else tags
    if all(new[k] == row[k] for k in new) and sorted(after) == sorted(tags):
        return
    db.conn.execute("BEGIN IMMEDIATE")
    try:
        if new["body"] != row["body"] or new["title"] != row["title"]:
            _keep(db, row, author, now)
        db.conn.execute("UPDATE notes SET title = ?, body = ?, folder_id = ?, props = ?, author = ?, rev = rev + 1, updated_at = ? WHERE id = ?",
                        (*new.values(), author, _stamp(now), note_id))
        _index(db, note_id, new["title"], new["body"], after)
        if fold(new["title"]) != fold(row["title"]) and row["title"] and new["title"]:
            _relink(db, note_id, row["title"], new["title"])
        db.conn.execute("COMMIT")
    except BaseException:
        db.conn.execute("ROLLBACK")
        raise


def _relink(db: Database, note_id: int, old: str, new: str) -> None:
    """The notes that said [[old]] now say [[new]], unless another note still has the old title."""
    was = fold(old)
    if re.search(r"[\[\]|]", new) or any(fold(r["title"]) == was for r in db.conn.execute(
            "SELECT title FROM notes WHERE deleted_at IS NULL AND id != ?", (note_id,))):
        return
    rows = db.conn.execute("SELECT n.* FROM notes n JOIN note_links l ON l.note_id = n.id WHERE l.target = ?", (was,)).fetchall()
    for r in rows:
        body = LINK.sub(lambda m: f"[[{new}{m[2] or ''}]]" if fold(m[1]) == was else m[0], r["body"])
        db.conn.execute("UPDATE notes SET body = ?, rev = rev + 1 WHERE id = ?", (body, r["id"]))
        _index(db, r["id"], r["title"], body, [t["tag"] for t in db.conn.execute("SELECT tag FROM note_tags WHERE note_id = ?", (r["id"],))])


def pin(db: Database, note_id: int, on: bool) -> None:
    _row(db, note_id)
    db.conn.execute("UPDATE notes SET pinned = ? WHERE id = ?", (int(on), note_id))


def trash(db: Database, note_id: int, now: datetime) -> None:
    if _row(db, note_id)["source"] in MIRRORS:
        raise NotesError("cette note vient d'ailleurs dans Eterland, elle ne s'efface pas ici")
    db.conn.execute("UPDATE notes SET deleted_at = ?, pinned = 0 WHERE id = ?", (_stamp(now), note_id))


def restore(db: Database, note_id: int) -> None:
    _row(db, note_id)
    db.conn.execute("UPDATE notes SET deleted_at = NULL WHERE id = ?", (note_id,))


def erase(db: Database, note_id: int) -> None:
    if not _row(db, note_id)["deleted_at"]:
        raise NotesError("mets d'abord cette note à la corbeille")
    db.conn.execute("DELETE FROM notes_fts WHERE rowid = ?", (note_id,))
    db.conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))


def empty_bin(db: Database, now: datetime) -> None:
    """What has been in the bin for 30 days goes for good."""
    for r in db.conn.execute("SELECT id FROM notes WHERE deleted_at < ?", (_stamp(now - timedelta(days=BIN_DAYS)),)).fetchall():
        erase(db, r["id"])


def versions(db: Database, note_id: int) -> list[dict]:
    return [{"id": r["id"], "title": r["title"], "body": r["body"], "author": r["author"], "at": r["at"], "words": len(plain(r["body"]).split())}
            for r in db.conn.execute("SELECT * FROM note_versions WHERE note_id = ? ORDER BY id DESC", (note_id,))]


def by_title(db: Database, title: str) -> int | None:
    want = fold(title)
    found = [r["id"] for r in db.conn.execute("SELECT id, title FROM notes WHERE deleted_at IS NULL ORDER BY source IN ('briefing', 'review', 'journal'), updated_at DESC")
             if fold(r["title"]) == want]
    return found[0] if found else None


def get(db: Database, note_id: int) -> dict:
    """A note, the notes it leads to and the ones that lead to it."""
    row, tags = _row(db, note_id), _tag_map(db)
    out = {**_view(row, tags.get(note_id, []), plain(row["body"])), "body": row["body"]}
    titles: dict[str, sqlite3.Row] = {}
    for r in db.conn.execute("SELECT id, title FROM notes WHERE deleted_at IS NULL ORDER BY updated_at"):
        titles[fold(r["title"])] = r
    wanted = [r["target"] for r in db.conn.execute("SELECT target FROM note_links WHERE note_id = ?", (note_id,))]
    out["links"] = [{"id": titles[t]["id"], "title": titles[t]["title"]} for t in wanted if t in titles]
    out["backlinks"] = []
    if row["title"]:
        for r in db.conn.execute("SELECT n.* FROM notes n JOIN note_links l ON l.note_id = n.id WHERE l.target = ? AND n.id != ? "
                                 "AND n.deleted_at IS NULL ORDER BY n.updated_at DESC", (fold(row["title"]), note_id)):
            line = next((x for x in r["body"].split("\n") if fold(row["title"]) in links_of(x)), "")
            out["backlinks"].append({"id": r["id"], "title": r["title"], "line": plain(line)[:180]})
    out["versions"] = db.conn.execute("SELECT COUNT(*) AS n FROM note_versions WHERE note_id = ?", (note_id,)).fetchone()["n"]
    return out


# ---------------------------------------------------------------------- the page
def listing(db: Database, bin: bool = False) -> list[dict]:
    tags = _tag_map(db)
    rows = db.conn.execute(f"SELECT n.*, f.body AS text FROM notes n LEFT JOIN notes_fts f ON f.rowid = n.id "
                           f"WHERE n.deleted_at IS {'NOT NULL' if bin else 'NULL'} ORDER BY n.updated_at DESC, n.id DESC")
    return [_view(r, tags.get(r["id"], []), r["text"] or "") for r in rows]


def page(db: Database, now: datetime) -> dict:
    mirror(db, now)
    empty_bin(db, now)
    items = listing(db)
    counts: dict[str, int] = {}
    for n in items:
        for t in n["tags"]:
            counts[t] = counts.get(t, 0) + 1
    return {"notes": items, "folders": folders(db), "tags": [{"tag": t, "count": c} for t, c in sorted(counts.items(), key=lambda x: (-x[1], x[0]))],
            "bin": listing(db, bin=True), "again": again(items, now.date()), "today": now.date().isoformat()}


def again(items: list[dict], today: date) -> int | None:
    """The note to read again today: one of the person's notes, at least a week old, the same all day long."""
    old = sorted(n["id"] for n in items if not n["readonly"] and n["words"] >= 15 and n["updated_at"][:10] <= (today - timedelta(days=7)).isoformat())
    return old[today.toordinal() * 7919 % len(old)] if old else None


def summary(db: Database, now: datetime) -> dict:
    """For the modules of Accueil and Life."""
    mirror(db, now)
    items = listing(db)
    mine = [n for n in items if not n["readonly"]]
    names = {f["id"]: f for f in folders(db)}
    chosen = again(items, now.date())
    short = lambda n: {"id": n["id"], "title": n["title"], "excerpt": n["excerpt"], "updated_at": n["updated_at"],  # noqa: E731
                       "folder": names[n["folder"]]["name"] if n["folder"] in names else "", "color": names[n["folder"]]["color"] if n["folder"] in names else "sauge"}
    return {"count": len(mine), "recent": [short(n) for n in mine[:4]],
            "again": next((short(n) for n in items if n["id"] == chosen), None)}


def search(db: Database, query: str, limit: int = 40, folder: int | None = None, tag: str = "") -> list[dict]:
    """Best matches first. In `snippet`, the found words are between \\x02 and \\x03."""
    words = re.findall(r"\w+", query or "")[:12]
    if not words:
        return []
    match = " ".join(f'"{w}"*' for w in words)
    sql = ("SELECT n.id, n.title, n.folder_id, n.updated_at, n.source, snippet(notes_fts, 1, char(2), char(3), '…', 18) AS snippet "
           "FROM notes_fts JOIN notes n ON n.id = notes_fts.rowid WHERE notes_fts MATCH ? AND n.deleted_at IS NULL")
    args: list = [match]
    if folder is not None:
        sql += " AND (n.folder_id = ? OR n.folder_id IN (SELECT id FROM note_folders WHERE parent_id = ?))"
        args += [folder, folder]
    if tag:
        sql += " AND EXISTS (SELECT 1 FROM note_tags t WHERE t.note_id = n.id AND t.tag = ?)"
        args.append(clean_tag(tag))
    rows = db.conn.execute(sql + " ORDER BY bm25(notes_fts, 8.0, 1.0, 4.0), n.updated_at DESC LIMIT ?", (*args, limit))
    return [{"id": r["id"], "title": r["title"], "folder": r["folder_id"], "updated_at": r["updated_at"], "source": r["source"],
             "snippet": " ".join(r["snippet"].split())} for r in rows]


# ---------------------------------------------------------------------- briefings, reviews, journal
def _journal(marks: dict[str, str]) -> str:
    parts = [marks.get("note", "").strip()]
    if marks.get("highlight"):
        parts.append(f"## Moment fort\n\n{marks['highlight']}")
    try:
        good = [g for g in json.loads(marks.get("gratitude") or "[]") if g]
    except ValueError:
        good = []
    if good:
        parts.append("## Trois bonnes choses\n\n" + "\n".join(f"- {g}" for g in good))
    return "\n\n".join(p for p in parts if p)


def mirror(db: Database, now: datetime) -> None:
    """Brings the briefings, the Sunday reviews and the journal up to date in their folders."""
    briefing.ensure(db)
    wanted: dict[tuple[str, str], tuple[str, str, str]] = {}
    for r in db.conn.execute("SELECT date, markdown, created_at FROM briefings"):
        body = re.sub(r"\A\s*# [^\n]*\n+", "", r["markdown"])
        wanted["briefing", r["date"]] = (f"Briefing du {date_fr(date.fromisoformat(r['date']))}", body, r["created_at"])
    for r in db.conn.execute("SELECT key, value FROM state WHERE key LIKE ?", (REVIEW_NOTE + "%",)):
        day = r["key"][len(REVIEW_NOTE):]
        wanted["review", day] = (f"Semaine du {date_fr(date.fromisoformat(day))}", r["value"],
                                 f"{date.fromisoformat(day) + timedelta(days=6)}T19:00")
    days: dict[str, dict[str, str]] = {}
    for r in db.conn.execute("SELECT date, key, value FROM life_marks WHERE key IN ('note', 'gratitude', 'highlight')"):
        days.setdefault(r["date"], {})[r["key"]] = r["value"] or ""
    for day, marks in days.items():
        if body := _journal(marks):
            title = date_fr(date.fromisoformat(day))
            wanted["journal", day] = (title[:1].upper() + title[1:], body, f"{day}T21:00")
    have = {(r["source"], r["ref"]): r for r in db.conn.execute("SELECT * FROM notes WHERE source IN ('briefing', 'review', 'journal')")}
    home = {r["source"]: r["id"] for r in db.conn.execute("SELECT id, source FROM note_folders WHERE source != ''")}
    for key, (title, body, at) in wanted.items():
        at, old = at[:16] + ":00", have.pop(key, None)
        if old is None:
            add(db, {"title": title, "body": body, "folder": home.get(key[0])}, now, source=key[0], ref=key[1], created=at)
        elif old["body"] != body or old["title"] != title:
            db.conn.execute("UPDATE notes SET title = ?, body = ?, rev = rev + 1, updated_at = ? WHERE id = ?", (title, body, at, old["id"]))
            _index(db, old["id"], title, body, [t["tag"] for t in db.conn.execute("SELECT tag FROM note_tags WHERE note_id = ?", (old["id"],))])
    for gone in have.values():
        db.conn.execute("DELETE FROM notes_fts WHERE rowid = ?", (gone["id"],))
        db.conn.execute("DELETE FROM notes WHERE id = ?", (gone["id"],))

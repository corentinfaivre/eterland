"""Notes in and out: Markdown files, the export of the whole page, and the import of a Notion export.

Notion ("Exporter > Markdown et CSV") gives a zip, sometimes a zip of zips, where each page is `Titre <32 hex>.md`: a
`# Titre`, then for a page of a database its properties as `Nom: valeur` lines, then the text. Links and images are
relative paths. A page's group is its database (the folder it sits in), and the person picks the groups to bring in.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import yaml

from . import notes
from .db import Database

MAX_FILES = 5000
MAX_UNPACKED = 400 * 1024 * 1024
MAX_IMAGE = 15 * 1024 * 1024
IMAGES = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg", b"GIF8": "gif", b"RIFF": "webp"}
HEX = re.compile(r"\s+([0-9a-f]{32})(?:_all)?$")
# what Eterland already keeps elsewhere: offered, but not ticked
ELSEWHERE = ("tasks", "events", "daily habits", "nutrition log", "workouts", "exercise log", "body metrics", "subscriptions", "system", "watchlist")
KNOWN = {"books": "Livres", "daily log": "Journal Notion"}
AREAS = {"studies": "Cours", "health": "Santé", "faith": "Foi", "work": "Travail", "ideas": "Idées", "tech": "Tech"}
PROPS = {"author": "auteur", "status": "statut", "genre": "genre", "rating": "note", "type": "type", "summary": "resume", "url": "lien",
         "subject": "matiere", "topic": "sujet", "language": "langage"}
VALUES = {"to read": "À lire", "reading": "En cours", "read": "Lu", "finished": "Lu", "done": "Lu", "to watch": "À voir", "watching": "En cours", "watched": "Vu"}
SKIP = ("created", "edited", "inbox", "pinned", "tags", "area", "briefing")
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


@dataclass
class Page:
    title: str
    body: str
    group: str
    path: str
    ref: str = ""
    props: dict = field(default_factory=dict)


# ---------------------------------------------------------------------- images
def image_kind(data: bytes) -> str | None:
    kind = next((ext for magic, ext in IMAGES.items() if data.startswith(magic)), None)
    return None if kind == "webp" and data[8:12] != b"WEBP" else kind


def save_image(folder: Path, data: bytes) -> str:
    """Stores a picture under the hash of its content; returns its address in a note."""
    kind = image_kind(data)
    if kind is None:
        raise notes.NotesError("cette image n'est pas lisible (PNG, JPEG, WebP ou GIF)")
    if len(data) > MAX_IMAGE:
        raise notes.NotesError("cette image est trop lourde (15 Mo au plus)")
    name = f"{hashlib.sha256(data).hexdigest()[:32]}.{kind}"
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / name).exists():
        (folder / name).write_bytes(data)
    return f"/api/notes/files/{name}"


# ---------------------------------------------------------------------- export
def slug(title: str) -> str:
    return " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title).split()).strip(" .")[:90] or "Sans titre"


def to_markdown(note: dict, folder: str = "", images: str = "") -> str:
    """One file: the fields in a YAML header (Obsidian reads it), then the text."""
    head = {"titre": note["title"], "dossier": folder, "tags": note["tags"], **note["props"],
            "cree": note["created_at"], "modifie": note["updated_at"]}
    head = yaml.safe_dump({k: v for k, v in head.items() if v not in ("", [], None)}, allow_unicode=True, sort_keys=False)
    body = note["body"].replace("/api/notes/files/", images) if images else note["body"]
    return f"---\n{head}---\n\n{body.strip()}\n"


def export_all(db: Database, files: Path) -> bytes:
    names, out, taken = {f["id"]: f for f in notes.folders(db)}, io.BytesIO(), set()

    def where(folder_id) -> str:
        f = names.get(folder_id)
        return "" if f is None else "/".join(filter(None, [where(f["parent"]), slug(f["name"])]))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in notes.listing(db):
            note = {**item, "body": db.conn.execute("SELECT body FROM notes WHERE id = ?", (item["id"],)).fetchone()["body"]}
            folder = where(note["folder"])
            path = base = f"{folder}/{slug(note['title'])}".lstrip("/")
            n = 2
            while path.lower() in taken:
                path, n = f"{base} ({n})", n + 1
            taken.add(path.lower())
            z.writestr(f"{path}.md", to_markdown(note, folder, "../" * path.count("/") + "images/"))
        for image in sorted(files.glob("*.*")) if files.is_dir() else []:
            z.write(image, f"images/{image.name}", zipfile.ZIP_STORED)
    return out.getvalue()


# ---------------------------------------------------------------------- import
def unpack(name: str, data: bytes) -> dict[str, bytes]:
    """path -> content, for a .md file, a zip, or Notion's zip of zips. Nothing is written on disk."""
    if not data.startswith(b"PK"):
        if not name.lower().endswith((".md", ".markdown", ".txt")):
            raise notes.NotesError("choisis un fichier .zip ou .md")
        return {PurePosixPath(name).name: data}
    out: dict[str, bytes] = {}
    left = [MAX_UNPACKED]

    def read(blob: bytes, depth: int) -> None:
        try:
            z = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile:
            raise notes.NotesError("ce fichier zip est abîmé") from None
        with z:
            for info in z.infolist():
                kind = info.filename.lower().rsplit(".", 1)[-1]
                if info.is_dir() or kind not in ("md", "markdown", "zip", "png", "jpg", "jpeg", "gif", "webp"):
                    continue
                if len(out) >= MAX_FILES:
                    raise notes.NotesError("cet export est trop gros")
                with z.open(info) as f:                         # read by its real size: the announced one can lie
                    content = f.read(left[0] + 1)
                left[0] -= len(content)
                if left[0] < 0:
                    raise notes.NotesError("cet export est trop gros")
                if kind == "zip":
                    if depth < 2:
                        read(content, depth + 1)
                else:
                    out[info.filename.replace("\\", "/")] = content
    read(data, 0)
    return out


def _bare(part: str) -> str:
    return HEX.sub("", part)


def _date(text: str) -> str:
    """"December 4, 2026 8:22 AM" or "2026-12-04" -> ISO, '' when it is something else."""
    m = re.match(r"(\w+) (\d{1,2}), (\d{4})(?: (\d{1,2}):(\d{2}) ?([AP]M)?)?", text)
    if m and m[1].lower() in MONTHS:
        hour = int(m[4] or 12)
        if m[6]:
            hour = hour % 12 + (12 if m[6] == "PM" else 0)
        try:
            return datetime(int(m[3]), MONTHS[m[1].lower()], int(m[2]), hour, int(m[5] or 0)).isoformat()
        except ValueError:
            return ""
    try:
        return datetime.fromisoformat(text[:19]).isoformat()
    except ValueError:
        return ""


def _tidy(body: str) -> str:
    """Notion's own marks in the Markdown of Eterland: callouts, folds, wide formulas."""
    def callout(m: re.Match) -> str:
        lines = [x for x in m[1].strip().split("\n")]
        return "> [!note]\n" + "\n".join(f"> {x}".rstrip() for x in lines)
    body = re.sub(r"<aside>\n?(.*?)\n?</aside>", callout, body, flags=re.S)
    body = re.sub(r"</?(?:details|summary|br)\s*/?>", "", body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def pages(files: dict[str, bytes]) -> list[Page]:
    out = []
    for path, data in files.items():
        if not path.lower().endswith((".md", ".markdown", ".txt")):
            continue
        parts = PurePosixPath(path).parts
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").lstrip("\ufeff")
        stem = PurePosixPath(parts[-1]).stem
        ref = HEX.search(stem)
        title, props = _bare(stem), {}
        if text.startswith("---\n") and "\n---" in text[4:]:            # a header, as our own export writes it
            head, _, text = text[4:].partition("\n---")
            try:
                loaded = yaml.safe_load(head)
            except yaml.YAMLError:
                loaded = None
            props = {str(k): v for k, v in loaded.items()} if isinstance(loaded, dict) else {}
            named = props.pop("titre", None) or props.pop("title", None)
            title, text = str(named or title), text.lstrip("\n")
        else:
            named = None
        if not named and (m := re.match(r"\s*# ([^\n]*)\n*", text)):
            title, text = (m[1].strip() or title), text[m.end():]
            if ref:                                                     # a page of a Notion database: its properties
                while m := re.match(r"([A-Z][\w /%()-]{0,40}): ([^\n]*)(?:\n|\Z)", text):
                    props[m[1]] = m[2].strip()
                    text = text[m.end():]
        group = str(props.pop("dossier", "") or "") or (_bare(parts[-2]) if len(parts) > 1 else "")
        out.append(Page("" if title == "Untitled" else title[:200], _tidy(text), group, path, ref[1] if ref else "", props))
    return out


def groups(found: list[Page]) -> list[dict]:
    """What an export holds, to choose from."""
    out: dict[str, dict] = {}
    for p in found:
        g = out.setdefault(p.group, {"name": p.group, "count": 0, "words": 0, "examples": []})
        g["count"] += 1
        g["words"] += len(p.body.split())
        if p.title and len(g["examples"]) < 3:
            g["examples"].append(p.title)
    return [{**g, "to": "Par matière" if g["name"].lower() == "notes" else KNOWN.get(g["name"].lower(), g["name"] or "Sans dossier"),
             "on": g["name"].lower() not in ELSEWHERE and (g["words"] > 0 or g["name"].lower() in KNOWN)}
            for g in sorted(out.values(), key=lambda g: (-g["count"], g["name"]))]


def _place(db: Database, p: Page, low: dict) -> int | None:
    """The folder of an imported page: its subject inside Cours, else its area, else its group (our own export gives
    the full path, "Cours/Bases de données")."""
    if p.ref and low.get("subject"):
        home = notes.folder_named(db, "Cours", view="list", color="ciel")
        return notes.folder_named(db, str(low["subject"]), parent=home, view="list", color="ciel")
    if p.ref and low.get("area"):
        return notes.folder_named(db, AREAS.get(str(low["area"]).lower(), str(low["area"])))
    parts = [x for x in p.group.split("/") if x][:2]
    if not parts:
        return None
    home = notes.folder_named(db, KNOWN.get(parts[0].lower(), parts[0]))
    return notes.folder_named(db, parts[1], parent=home) if len(parts) > 1 else home


def bring_in(db: Database, files: dict[str, bytes], chosen: list[str] | None, store: Path, now: datetime) -> dict:
    """Adds the pages of the chosen groups. Importing again updates what was imported, unless it was changed here since."""
    found = [p for p in pages(files) if chosen is None or p.group in chosen]
    done = {"added": 0, "updated": 0, "kept": 0}
    titles = {p.path: p.title for p in found}

    def body_of(p: Page) -> str:
        base = PurePosixPath(p.path).parent

        def link(m: re.Match) -> str:
            target = unquote(m[3])
            if re.match(r"[a-z]+:", target) or target.startswith(("/", "#")):
                return m[0]
            parts: list[str] = []
            for x in (*base.parts, *PurePosixPath(target).parts):
                if x != "..":
                    parts.append(x)
                elif parts:
                    parts.pop()
            path = "/".join(parts)
            if m[1] and path in files:
                try:
                    return f"![{m[2]}]({save_image(store, files[path])})"
                except notes.NotesError:
                    return m[2]
            if titles.get(path):
                return f"[[{titles[path]}]]"
            return m[2]                                                 # a file or a page that was not brought in
        return re.sub(r"(!?)\[([^\]\n]*)\]\(((?:[^()\n]|\([^()\n]*\))+)\)", link, p.body)

    for p in found:
        low = {k.lower(): v for k, v in p.props.items()}
        if not p.title and not p.body.strip():
            continue
        folder = _place(db, p, low)
        tags = low.get("tags") or []
        props = {}
        for key, value in low.items():
            if key in SKIP or key in ("cree", "modifie", "subject") or not value:
                continue
            name = PROPS.get(key) or re.sub(r"[^a-z0-9]+", "_", notes.fold(key)).strip("_")[:30]
            props[name] = VALUES.get(str(value).lower(), value) if key == "status" else value
        data = {"title": p.title, "body": body_of(p), "folder": folder, "props": props,
                "tags": tags if isinstance(tags, list) else tags.split(","), "pinned": str(low.get("pinned", "")).lower() == "yes"}
        ref = p.ref or hashlib.sha256(f"{p.path}\n{p.body}".encode()).hexdigest()[:32]
        old = db.conn.execute("SELECT * FROM notes WHERE source = 'notion' AND ref = ?", (ref,)).fetchone()
        created = _date(str(low.get("created") or low.get("cree") or low.get("date") or ""))
        edited = _date(str(low.get("edited") or low.get("modifie") or ""))
        if old is None:
            notes.add(db, data, now, source="notion", ref=ref, created=created, updated=edited)
            done["added"] += 1
        elif old["author"] == "" and old["rev"] == 1 and not old["deleted_at"] and old["body"] != data["body"]:
            db.conn.execute("UPDATE notes SET title = ?, body = ?, props = ? WHERE id = ?",
                            (data["title"], data["body"], json.dumps(notes._props(props), ensure_ascii=False), old["id"]))
            notes._index(db, old["id"], data["title"], data["body"], notes._tags(data["tags"]))
            done["updated"] += 1
        else:
            done["kept"] += 1
    return done

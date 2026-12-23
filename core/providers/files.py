"""File adapters ("Drive"): Google Drive, any rclone remote (Dropbox, OneDrive, Nextcloud, S3...), or a folder of
the server. Three verbs only: search, read, save. Nothing can be deleted, overwritten or shared, and everything
Eterland writes goes under one folder named "Eterland".
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath
from typing import Protocol

import httpx

from .base import ProviderError
from .google import GoogleProvider
from .mail import safe_name

DRIVE = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
EXPORT = {"application/vnd.google-apps.document": "text/plain", "application/vnd.google-apps.spreadsheet": "text/csv",
          "application/vnd.google-apps.presentation": "text/plain"}
MAX_READ = 15 * 1024 * 1024
HOME = "Eterland"


class FilesProvider(Protocol):
    kind: str
    name: str

    def search(self, query: str, limit: int = 10) -> list[dict]: ...       # {"id", "name", "mime", "modified", "url"}
    def read(self, file_id: str) -> tuple[str, str]: ...                    # (name, text)
    def save(self, folder: str, name: str, mime: str, data: bytes) -> dict: ...   # {"path", "url"}


def folders(path: str) -> list[str]:
    """'Factures/2026' -> its parts, each one a plain name: no '..', no absolute path."""
    parts = [safe_name(p) for p in path.replace("\\", "/").split("/") if p.strip(". ")]
    return parts[:4]


def numbered(name: str, taken) -> str:
    """'a.pdf' -> 'a (2).pdf' when it exists: a file is never replaced."""
    stem, dot, ext = name.rpartition(".")
    stem, tail = (stem, f".{ext}") if dot and stem else (name, "")
    out, n = name, 2
    while taken(out):
        out, n = f"{stem} ({n}){tail}", n + 1
    return out


def text_of(name: str, mime: str, data: bytes) -> str:
    if mime == "application/pdf" or name.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader
            pages = PdfReader(io.BytesIO(data)).pages
            text = "\n\n".join((p.extract_text() or "") for p in pages[:60]).strip()
        except Exception:  # noqa: BLE001 - a broken or encrypted file
            raise ProviderError("ce PDF est illisible") from None
        if not text:
            raise ProviderError("ce PDF ne contient que des images")
        return text
    if mime.startswith("text/") or re.search(r"\.(txt|md|csv|json|ya?ml|ics|log|tex)$", name, re.I):
        return data.decode("utf-8", "replace")
    raise ProviderError("format pas lisible ici (texte, PDF, Google Docs et Sheets le sont)")


# ---------------------------------------------------------------------- Google Drive
class GoogleDrive:
    kind, name = "gdrive", "Google Drive"

    def __init__(self, data: dict, save=None, transport=None):
        self.auth, self.transport = GoogleProvider(data, save=save, transport=transport), transport

    def _call(self, method: str, url: str, **kwargs) -> httpx.Response:
        with httpx.Client(timeout=90, transport=self.transport,
                          headers={"Authorization": f"Bearer {self.auth._token()}"}) as client:
            r = client.request(method, url, **kwargs)
        if r.status_code == 403:
            raise ProviderError("Google Drive refuse l'accès : autorise Drive dans Réglages, et active l'API Drive dans Google Cloud")
        if r.status_code >= 400:
            raise ProviderError(f"Google Drive a répondu {r.status_code}")
        return r

    def _find(self, query: str, limit: int, order: str = "") -> list[dict]:
        params = {"q": query, "pageSize": limit, "fields": "files(id,name,mimeType,modifiedTime,webViewLink,size)"}
        return self._call("GET", f"{DRIVE}/files", params={**params, **({"orderBy": order} if order else {})}).json().get("files", [])

    def search(self, query: str, limit: int = 10) -> list[dict]:
        q = _quote(query.strip()[:100])
        # only the person's own files: a document shared by a stranger is not something an agent should read
        found = self._find(f"(name contains '{q}' or fullText contains '{q}') and 'me' in owners and trashed = false "
                           f"and mimeType != '{FOLDER}'", limit)
        return [{"id": f["id"], "name": f["name"], "mime": f.get("mimeType", ""), "modified": f.get("modifiedTime", "")[:10],
                 "url": f.get("webViewLink", "")} for f in found]

    def read(self, file_id: str) -> tuple[str, str]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{5,200}", file_id):
            raise ProviderError("fichier inconnu")
        meta = self._call("GET", f"{DRIVE}/files/{file_id}", params={"fields": "name,mimeType,size,ownedByMe"}).json()
        if not meta.get("ownedByMe"):
            raise ProviderError("ce fichier appartient à quelqu'un d'autre : les agents ne lisent que les tiens")
        if int(meta.get("size") or 0) > MAX_READ:
            raise ProviderError("fichier trop lourd à lire")
        mime = meta.get("mimeType", "")
        if mime in EXPORT:
            r = self._call("GET", f"{DRIVE}/files/{file_id}/export", params={"mimeType": EXPORT[mime]})
            return meta["name"], r.content.decode("utf-8", "replace").lstrip("\ufeff")
        return meta["name"], text_of(meta["name"], mime, self._call("GET", f"{DRIVE}/files/{file_id}", params={"alt": "media"}).content)

    def _folder(self, name: str, parent: str) -> str:
        found = self._find(f"name = '{_quote(name)}' and '{parent}' in parents and mimeType = '{FOLDER}' and trashed = false", 1)
        if found:
            return found[0]["id"]
        return self._call("POST", f"{DRIVE}/files", params={"fields": "id"},
                          json={"name": name, "mimeType": FOLDER, "parents": [parent]}).json()["id"]

    def save(self, folder: str, name: str, mime: str, data: bytes) -> dict:
        parent, parts = "root", [HOME, *folders(folder)]
        for part in parts:
            parent = self._folder(part, parent)
        name = numbered(safe_name(name), lambda n: bool(self._find(f"name = '{_quote(n)}' and '{parent}' in parents and trashed = false", 1)))
        # resumable upload: works for a video as for a small PDF
        start = self._call("POST", UPLOAD, params={"uploadType": "resumable", "fields": "id,webViewLink"},
                           json={"name": name, "parents": [parent]},
                           headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(len(data))})
        made = self._call("PUT", start.headers["location"], content=data, headers={"Content-Type": mime}).json()
        return {"path": "/".join([*parts, name]), "url": made.get("webViewLink", "")}


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


# ---------------------------------------------------------------------- a folder of the server
class ServerFolder:
    kind, name = "server", "Dossier du serveur"

    def __init__(self, root: Path):
        self.root = root

    def _files(self):
        base = self.root.resolve()
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(base):
                yield p.relative_to(base).as_posix(), p

    def search(self, query: str, limit: int = 10) -> list[dict]:
        from datetime import date
        words = query.lower().split()
        found = [(rel, p) for rel, p in self._files() if all(w in rel.lower() for w in words)]
        found.sort(key=lambda x: -x[1].stat().st_mtime)
        return [{"id": rel, "name": p.name, "mime": "", "modified": date.fromtimestamp(p.stat().st_mtime).isoformat(), "url": ""}
                for rel, p in found[:limit]]

    def read(self, file_id: str) -> tuple[str, str]:
        path = dict(self._files()).get(file_id)
        if path is None:
            raise ProviderError("fichier inconnu")
        if path.stat().st_size > MAX_READ:
            raise ProviderError("fichier trop lourd à lire")
        return path.name, text_of(path.name, "", path.read_bytes())

    def save(self, folder: str, name: str, mime: str, data: bytes) -> dict:
        target = self.root.joinpath(HOME, *folders(folder))
        target.mkdir(parents=True, exist_ok=True)
        name = numbered(safe_name(name), lambda n: (target / n).exists())
        with (target / name).open("xb") as f:
            f.write(data)
        return {"path": "/".join([HOME, *folders(folder), name]), "url": ""}


# ---------------------------------------------------------------------- rclone
class Rclone:
    """`remote` is a name made once on the server with `rclone config` (rclone keeps its own tokens)."""
    kind = "rclone"

    def __init__(self, remote: str, run=None):
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ .-]{0,60}", remote):
            raise ProviderError("nom de remote rclone invalide")
        self.remote, self.name, self._exec = remote, remote, run or subprocess.run

    def _run(self, *args: str, data: bytes | None = None, missing_ok: bool = False) -> bytes:
        binary = shutil.which("rclone") or "rclone"
        try:
            r = self._exec([binary, *args], input=data, capture_output=True, timeout=120)
        except FileNotFoundError:
            raise ProviderError("rclone n'est pas installé sur le serveur") from None
        except subprocess.TimeoutExpired:
            raise ProviderError(f"{self.remote} ne répond pas") from None
        if r.returncode and not (missing_ok and r.returncode == 3):       # 3: the folder does not exist yet
            raise ProviderError(f"rclone n'a pas pu joindre « {self.remote} »")
        return r.stdout

    def check(self) -> None:
        self._run("lsjson", f"{self.remote}:", "--max-depth", "1")

    def _list(self, *args: str, missing_ok: bool = False) -> list[dict]:
        return json.loads(self._run("lsjson", *args, "--files-only", missing_ok=missing_ok) or b"[]")

    def search(self, query: str, limit: int = 10) -> list[dict]:
        words = re.sub(r"[*?\[\]{}\\/]", " ", query).split()
        if not words:
            return []
        rows = [r for r in self._list(f"{self.remote}:", "-R", "--ignore-case", "--include", f"*{words[0]}*")
                if all(w.lower() in r["Path"].lower() for w in words)]
        rows.sort(key=lambda r: r.get("ModTime", ""), reverse=True)
        return [{"id": r["Path"], "name": r["Name"], "mime": r.get("MimeType", ""), "modified": r.get("ModTime", "")[:10], "url": ""}
                for r in rows[:limit]]

    def read(self, file_id: str) -> tuple[str, str]:
        if ".." in PurePosixPath(file_id).parts or file_id.startswith("/"):
            raise ProviderError("fichier inconnu")
        name = PurePosixPath(file_id).name
        return name, text_of(name, "", self._run("cat", "--head", str(MAX_READ), f"{self.remote}:{file_id}"))

    def save(self, folder: str, name: str, mime: str, data: bytes) -> dict:
        where = "/".join([HOME, *folders(folder)])
        there = {r["Name"] for r in self._list(f"{self.remote}:{where}", missing_ok=True)}
        name = numbered(safe_name(name), lambda n: n in there)
        self._run("rcat", f"{self.remote}:{where}/{name}", data=data)
        return {"path": f"{where}/{name}", "url": ""}

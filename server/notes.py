"""Page Notes: /api/notes/... on core/notes.py. The list carries excerpts only; a note's text is read when it opens."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from core import home, notes, notes_io

from . import mnemosyne
from .life import LOCK, LifeService, locked

MAX_IMPORT = 150 * 1024 * 1024


class NoteBody(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=notes.MAX_BODY)
    folder: int | None = None
    tags: list[str] | None = Field(default=None, max_length=20)
    props: dict[str, str | int | float | bool | None] | None = None


class NoteEdit(NoteBody):
    rev: int | None = None


class FolderBody(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    parent: int | None = None
    color: str | None = Field(default=None, max_length=10)
    view: str | None = Field(default=None, max_length=10)
    fields: list[dict] | None = Field(default=None, max_length=12)


class PinBody(BaseModel):
    on: bool


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    note: int | None = None


def mnemosyne_prompt(life: LifeService, text: str, note: int | None = None) -> str:
    """A message for Mnémosyne, with her role, the folders, the tags and the note open on the screen."""
    with LOCK:
        data = notes.page(life.db, life.now())
    shown = next((n for n in data["notes"] if n["id"] == note), None)
    return mnemosyne.wrap(text, life.now(), [f["name"] for f in data["folders"]], [t["tag"] for t in data["tags"]], shown)


def notes_router(life: LifeService, coach, user, stream_agent, recall=lambda agent, text, session: text) -> APIRouter:
    router = APIRouter(prefix="/api/notes", dependencies=[Depends(user)])
    files: Path = home.data_dir() / "notes"
    with LOCK:
        notes.ensure(life.db)

    def run(func, *args, **kwargs):
        try:
            with LOCK:
                return func(life.db, *args, **kwargs)
        except notes.Conflict as exc:
            raise HTTPException(409, str(exc)) from None
        except notes.NotesError as exc:
            raise HTTPException(422, str(exc)) from None

    async def upload(request: Request, most: int) -> bytes:
        parts, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > most:
                raise HTTPException(413, "fichier trop lourd")
            parts.append(chunk)
        return b"".join(parts)

    @router.get("")
    def page():
        return run(notes.page, life.now())

    @router.get("/summary")
    @locked
    def summary():
        return notes.summary(life.db, life.now())

    @router.get("/search")
    def search(q: str, folder: int | None = None):
        return {"results": run(notes.search, q[:200], folder=folder)}

    @router.post("")
    def add(body: NoteBody):
        return run(notes.get, run(notes.add, body.model_dump(exclude_unset=True), life.now()))

    @router.get("/export")
    def export():
        name = f"notes-eterland-{life.now():%Y-%m-%d}.zip"
        return Response(run(notes_io.export_all, files), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ------------------------------------------------------------------ import and pictures (raw body: no form parser)
    @router.post("/import/look")
    async def look(request: Request, name: str = "notes.zip"):
        data = await upload(request, MAX_IMPORT)
        try:
            found = await run_in_threadpool(lambda: notes_io.groups(notes_io.pages(notes_io.unpack(name, data))))
        except notes.NotesError as exc:
            raise HTTPException(422, str(exc)) from None
        if not found:
            raise HTTPException(422, "aucune page Markdown dans ce fichier : choisis « Markdown et CSV » à l'export")
        return {"groups": found}

    @router.post("/import")
    async def bring_in(request: Request, name: str = "notes.zip"):
        chosen = request.query_params.getlist("group") or None
        data = await upload(request, MAX_IMPORT)

        def work():
            try:
                unpacked = notes_io.unpack(name, data)
            except notes.NotesError as exc:
                raise HTTPException(422, str(exc)) from None
            return run(notes_io.bring_in, unpacked, chosen, files, life.now())
        return await run_in_threadpool(work)

    @router.post("/files")
    async def picture(request: Request):
        data = await upload(request, notes_io.MAX_IMAGE)
        try:
            return {"url": await run_in_threadpool(notes_io.save_image, files, data)}
        except notes.NotesError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/files/{name}")
    def file(name: str):
        if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp)", name) or not (files / name).is_file():
            raise HTTPException(404)
        return FileResponse(files / name)

    # ------------------------------------------------------------------ folders
    @router.post("/folders")
    def folder_add(body: FolderBody):
        made = run(notes.save_folder, body.model_dump(exclude_unset=True))
        return {"made": made, "folders": run(notes.folders)}

    @router.put("/folders/{folder_id}")
    def folder_edit(folder_id: int, body: FolderBody):
        run(notes.save_folder, body.model_dump(exclude_unset=True), folder_id)
        return {"folders": run(notes.folders)}

    @router.delete("/folders/{folder_id}")
    def folder_delete(folder_id: int):
        run(notes.delete_folder, folder_id)
        return {"folders": run(notes.folders)}

    # ------------------------------------------------------------------ Mnémosyne
    @router.post("/mnemosyne")
    async def ask(body: AskBody):
        sid = f"mnemosyne-{life.day(None)}"
        prompt = await run_in_threadpool(lambda: mnemosyne_prompt(life, recall("mnemosyne", body.text, sid), body.note))
        return await stream_agent("mnemosyne", lambda: coach.stream(prompt, sid), body.text, sid)

    # ------------------------------------------------------------------ one note
    @router.get("/{note_id}")
    def one(note_id: int):
        return run(notes.get, note_id)

    @router.put("/{note_id}")
    def edit(note_id: int, body: NoteEdit):
        data = body.model_dump(exclude_unset=True)
        rev = data.pop("rev", None)
        try:
            run(notes.edit, note_id, data, life.now(), rev=rev)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            return JSONResponse({"detail": exc.detail, "note": run(notes.get, note_id)}, status_code=409)
        return run(notes.get, note_id)

    @router.post("/{note_id}/pin")
    def pin(note_id: int, body: PinBody):
        run(notes.pin, note_id, body.on)
        return {"ok": True}

    @router.delete("/{note_id}")
    def delete(note_id: int, forever: bool = False):
        run(notes.erase, note_id) if forever else run(notes.trash, note_id, life.now())
        return {"ok": True}

    @router.post("/{note_id}/restore")
    def restore(note_id: int):
        run(notes.restore, note_id)
        return {"ok": True}

    @router.get("/{note_id}/versions")
    def versions(note_id: int):
        return {"versions": run(notes.versions, note_id)}

    @router.get("/{note_id}/export")
    def export_one(note_id: int):
        note = run(notes.get, note_id)
        folder = next((f["name"] for f in run(notes.folders) if f["id"] == note["folder"]), "")
        name = re.sub(r"[^\w .-]+", "", notes_io.slug(note["title"]), flags=re.A).strip() or "note"
        return Response(notes_io.to_markdown(note, folder), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.md"'})

    return router

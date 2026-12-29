"""Keeps the branch `videos-inbox` small (called by server.inbox every 20 minutes, does its work once a night).

A video published for more than four days leaves the branch, with its card. The branch is written again as one commit without
history: removing a file alone would leave its 90 MB in the repository for ever. So the older versions of a replaced video go too.

A video only leaves when the Studio received it, published it, and still has its file (or the person removed that file).
The push is refused by the server of git when the branch moved in the meantime: nothing is lost, the next night does it.
"""
from __future__ import annotations

import logging
import subprocess
from datetime import datetime, time, timedelta
from pathlib import Path

import yaml

from core.atelier import slugify
from server.atelier import AtelierService

log = logging.getLogger(__name__)
KEEP = timedelta(days=4)
FROM, UNTIL = time(4, 0), time(6, 40)       # no scheduled task of the other project at that time
QUIET = timedelta(minutes=30)               # someone may still be delivering
REMOTE = "stats"                            # the only remote allowed to write


def gone(service: AtelierService, title: str, now: datetime) -> bool:
    """This story is published for long enough, nothing else of it is waiting, and its file is safe."""
    jobs = [j for j in map(dict, service.store.conn.execute("SELECT * FROM video_jobs WHERE state != 'cancelled'"))
            if slugify(j["title"]) == slugify(title)]
    return bool(jobs) and all(
        j["state"] == "published" and now - datetime.fromisoformat(j["published_at"]) > KEEP
        and (j["cleaned"] or service._readable(service.folder(j) / f"{j['slug']}{j['ext']}")) for j in jobs)


def leaving(service: AtelierService, box, files: dict[str, str], now: datetime) -> list[str]:
    taken, out = service.store.get("inbox_taken", []) or [], []
    for name, sha in files.items():
        card = f"{Path(name).stem}.yaml"
        if not name.endswith(".mp4") or sha not in taken or card not in files:
            continue
        if service.store.conn.execute("SELECT 1 FROM agent_notes WHERE key = ?", (f"inbox:{sha}",)).fetchone():
            continue                            # refused: this version was never published
        try:
            title = str(box.card(card)["title"])
        except (ValueError, yaml.YAMLError):
            continue
        if gone(service, title, now):
            out += [name, card]
    return out


def rewrite(box, ref: str, branch: str, names: list[str]) -> None:
    """The same branch without these files, in one commit. Refused if the branch is no longer the one that was read."""
    here = box._open()

    def git(*cmd: str, data: bytes = b"") -> str:
        return subprocess.run(["git", "-C", str(here), "-c", "user.name=Eterland", "-c", "user.email=eterland@localhost", *cmd],
                              check=True, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900).stdout.decode()
    seen = git("rev-parse", ref).strip()
    rows = [r for r in git("ls-tree", "-z", seen).split("\0") if r and r.split("\t", 1)[1] not in names]
    tree = git("mktree", "-z", "--missing", data="".join(f"{r}\0" for r in rows).encode()).strip()
    commit = git("commit-tree", tree, "-m", f"Remove {len(names) // 2} published videos").strip()
    address = box._run(box.repo, "config", f"remote.{REMOTE}.url").decode().strip()
    git("push", "-q", f"--force-with-lease=refs/heads/{branch}:{seen}", address, f"{commit}:refs/heads/{branch}")


def run(service: AtelierService, box, now: datetime, ref: str, branch: str) -> int:
    """Returns the number of videos that left."""
    store, day = service.store, now.date().isoformat()
    if not FROM <= now.time() < UNTIL or store.get("inbox_tidied") == day:
        return 0
    try:
        files = box.files()
        if now - datetime.fromisoformat(box.git("log", "-1", "--format=%cI", ref).decode().strip()) < QUIET:
            return 0
        names = leaving(service, box, files, now)
        if names:
            rewrite(box, ref, branch, names)
    except (subprocess.SubprocessError, OSError) as exc:
        log.error("tidy: %s", type(exc).__name__)
        store.once(f"tidy:{now:%G-%V}", "important", "Le ménage du dépôt des vidéos n'a pas marché",
                   "Rien n'est perdu. Le serveur réessaie cette nuit, puis chaque nuit.", now, "/#studio")
        return 0
    store.put("inbox_tidied", day)
    if names:
        service.did("pheme", f"Ménage du dépôt : {len(names) // 2} vidéo(s) déjà publiée(s)")
    return len(names) // 2

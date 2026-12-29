"""Brings the finished videos into the Studio when they are made in another Claude project (state "maker" = "social").

That project leaves each video on the branch `videos-inbox` of a private repository. A timer of the server runs this every
20 minutes:

    python -m server.inbox --repo ~/<repository> [--db PATH]        one round
    python -m server.inbox --on | --off                             who makes the videos: the other project, or the workshop

One video = <name>.mp4 (95 MB at most) + <name>.yaml: {title, caption, day?, slot?, replace?, scores?}. When the Studio already plans
a video of that title, the file takes its place: same day, same hour, same series. `day` and `slot` ask for another moment,
`replace: true` also takes the place of a video that is already ready. A file with a wrong size, length or no sound is
refused, with a notification. `scores` = marks out of 100 given by its maker {overall, script, hook, animation, drawings}, each one
optional; a bad one is ignored, never a reason to refuse the video. The branch is read through a throwaway repository, so the server keeps one copy of a video; a
version whose place was taken leaves the server (it stays on the branch). In the evening, a video still missing for the next day is announced once.
The Sunday review also travels with it: see server/weekly.py. Published videos leave it at night: see server/tidy.py.
Nothing is published here: the Studio does it at the hour of the video, if automatic publishing is on.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from core import atelier, pauses
from core.atelier import AtelierError, AtelierStore, slugify
from core.system import SystemStore
from server import tidy, weekly
from server.atelier import AtelierService

log = logging.getLogger(__name__)
BRANCH, REF = "videos-inbox", "refs/atelier/inbox"
READER = "inbox-reader-"
REDO = "À refaire dans Eterland Social."


class Box:
    """The branch, read through a throwaway repository: what it downloads leaves the disk with it. `repo` is a local clone, used
    for its address and its key only."""

    def __init__(self, repo: Path):
        self.repo = repo
        self._reader: tempfile.TemporaryDirectory | None = None

    @staticmethod
    def _run(repo: Path, *cmd: str, out=subprocess.PIPE) -> bytes:
        return subprocess.run(["git", "-C", str(repo), *cmd], check=True, stdout=out, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, timeout=600).stdout

    def git(self, *cmd: str, out=subprocess.PIPE) -> bytes:
        return self._run(self._open(), *cmd, out=out)

    def _open(self) -> Path:
        if self._reader is None:
            # beside the clone, not in /tmp: that one is memory on the server
            home = Path(self._run(self.repo, "rev-parse", "--absolute-git-dir").decode().strip())
            for old in home.glob(f"{READER}*"):         # a round cut by a restart
                shutil.rmtree(old, ignore_errors=True)
            reader = tempfile.TemporaryDirectory(prefix=READER, dir=home, ignore_cleanup_errors=True)
            path = Path(reader.name)
            self._run(path, "init", "-q", "--bare")
            for row in self._run(self.repo, "config", "--local", "--list", "-z").decode().split("\0"):
                key, _, value = row.partition("\n")
                if key in ("remote.origin.url", "core.sshcommand") or key.startswith(("url.", "credential.")):
                    self._run(path, "config", "--add", key, value)
            self._run(path, "config", "remote.origin.promisor", "true")
            self._run(path, "config", "remote.origin.partialclonefilter", "blob:none")
            self._reader = reader
        return Path(self._reader.name)

    def files(self) -> dict[str, str]:
        """Names and versions only: a file is downloaded when it is read."""
        self.git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", f"+{BRANCH}:{REF}")
        rows = (line.split("\t") for line in self.git("ls-tree", REF).decode().splitlines())
        return {name: info.split()[2] for info, name in rows}

    def card(self, name: str) -> dict:
        data = yaml.safe_load(self.git("show", f"{REF}:{name}").decode())
        if not isinstance(data, dict) or not str(data.get("title") or "").strip():
            raise ValueError("fiche sans titre")
        return data


def asked_day(about: dict, today: date) -> date | None:
    day = about.get("day")
    day = day if isinstance(day, date) or not day else date.fromisoformat(str(day))
    return day if day and day >= today else None


def asked_slot(about: dict) -> str:
    slot = about.get("slot") or ""
    return f"{slot // 60:02d}:{slot % 60:02d}" if isinstance(slot, int) else str(slot)      # YAML reads 19:10 as 1150


def faults(video: Path) -> str:
    """What makes the file unfit for the channel ('' = nothing)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json",
                          str(video)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=60).stdout
    data = json.loads(out or b"{}")
    pictures = next((x for x in data.get("streams", []) if x["codec_type"] == "video"), None)
    seconds = float((data.get("format") or {}).get("duration") or 0)
    if not pictures:
        return "fichier illisible"
    if (pictures["width"], pictures["height"]) != (1080, 1920):
        return f"format {pictures['width']} x {pictures['height']} au lieu de 1080 x 1920"
    if not any(x["codec_type"] == "audio" for x in data["streams"]):
        return "pas de son"
    return "" if 60 < seconds <= 100 else f"durée {seconds:.0f} s"


def take(service: AtelierService, box: Box, name: str, sha: str, about: dict, now: datetime) -> None:
    """One delivered video: checked, then put in the calendar. Raises AtelierError with the reason when it is refused."""
    store, title = service.store, " ".join(str(about["title"]).split())
    states = ("planned", "ready") if about.get("replace") is True else ("planned",)
    rows = store.conn.execute(f"SELECT * FROM video_jobs WHERE running_step IS NULL AND state IN ({','.join('?' * len(states))}) "
                              "ORDER BY planned_date, id", states).fetchall()
    # by title: the internal name of a video replaced once already ends with a number
    same = next((r for r in rows if slugify(r["title"]) == slugify(title)), None)
    caption = str(about.get("caption") or "").strip() or (service.texts(dict(same))["caption"] if same else "")
    store.own_videos.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=store.own_videos, suffix=".part", delete=False) as part:
        file = Path(part.name)
        box.git("cat-file", "blob", sha, out=part)
    try:
        file.chmod(0o640)
        wrong = faults(file) or ("" if caption else "pas de légende")
        if wrong:
            raise AtelierError(wrong)
        day, slot = asked_day(about, now.date()), asked_slot(about)
        if day and store._taken(day.isoformat(), same["id"] if same else 0):
            day = None                                  # that day is full: its own place, or the first free day
        if same:
            store.cancel(same["id"], now)
            if day is None:
                day, slot = max(date.fromisoformat(same["planned_date"]), now.date()), slot or same["slot"]
        job = service.keep_video(file, title, name, day, slot, atelier.SOCIAL)
    finally:
        file.unlink(missing_ok=True)
    store.texts(job["id"], now, caption, "")
    store.rate(job["id"], now, about.get("scores"))
    store.follow_up(job["id"], dict(same) if same else None)
    if same and same["own"] and same["source"] == atelier.SOCIAL:
        shutil.rmtree(service.folder(dict(same)), ignore_errors=True)


def take_all(service: AtelierService, box: Box, now: datetime) -> int:
    """One round. Returns the number of videos received."""
    store = service.store
    if pauses.find(store.conn, now, pole=atelier.POLE):
        return 0
    files, taken, n = box.files(), store.get("inbox_taken", []) or [], 0
    for name, sha in files.items():
        card = f"{Path(name).stem}.yaml"
        if not name.endswith(".mp4") or sha in taken or card not in files:
            continue
        title = Path(name).stem
        try:
            about = box.card(card)
            title = str(about["title"])
            take(service, box, name, sha, about, now)
            service.did("dedale", f"Vidéo livrée : {title}")
            service.did("pheme", f"Reçue et vérifiée : {title}")
            n += 1
        except (AtelierError, ValueError, yaml.YAMLError) as exc:
            log.warning("%s: %s", name, exc)
            store.once(f"inbox:{sha}", "important", f"Vidéo refusée : {title}", f"{str(exc)[:200]}. {REDO}", now, "/#studio")
            service.did("pheme", f"Vidéo refusée : {title}", str(exc))
        taken.append(sha)
        store.put("inbox_taken", taken[-300:])
    return n


def missing(store: AtelierStore, now: datetime) -> None:
    tomorrow = (now + timedelta(days=1)).date().isoformat()
    if now.time() < atelier.LATE_AT:
        return
    late = [j["title"] for j in store.jobs(0) if j["planned_date"] == tomorrow and j["state"] == "planned" and not j["stopped"]]
    if late:
        store.once(f"inbox-late:{tomorrow}", "important", f"Pas encore reçue pour demain : {', '.join(late)}",
                   "Vérifie la tâche programmée dans Eterland Social.", now, "/#studio")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ask = argparse.ArgumentParser()
    ask.add_argument("--repo", type=Path)
    ask.add_argument("--db", type=Path, default=Path(__file__).resolve().parent.parent / "data/eterland.db")
    ask.add_argument("--on", action="store_true")
    ask.add_argument("--off", action="store_true")
    a = ask.parse_args()
    store, now = AtelierStore(a.db), datetime.now(ZoneInfo("Europe/Paris"))
    if a.on or a.off:
        store.put("maker", atelier.SOCIAL if a.on else "")
        return 0
    if a.repo is None:
        ask.error("--repo")
    if not store.outside():
        return 0
    seen = {"at": now.isoformat(timespec="seconds"), "ok": True}
    try:
        service, box = AtelierService(store, runs=SystemStore(a.db)), Box(a.repo)
        take_all(service, box, now)
        weekly.run(service, box, now)
        tidy.run(service, box, now, REF, BRANCH)
    except (subprocess.SubprocessError, OSError) as exc:
        log.error("%s", type(exc).__name__)
        seen["ok"] = False
        last = store.get("inbox") or {}
        seen["last_ok"] = last.get("last_ok") or last.get("at")
        if seen["last_ok"] and now - datetime.fromisoformat(seen["last_ok"]) > timedelta(hours=3):
            store.once(f"inbox-down:{now:%Y%m%d}", "important", "Phémé n'arrive plus à récupérer les vidéos",
                       "Le dépôt privé ne répond plus depuis 3 heures.", now, "/#studio")
    store.put("inbox", seen)
    missing(store, now)
    return 0 if seen["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

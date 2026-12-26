"""The Sunday night review, when the videos are made in another Claude project (called by server.inbox every 20 minutes).

1. Sunday from 23:00, the figures of the last 90 days, one reading a day, go to the branch `videos-stats` of the private repository, as
   figures.json. No model is involved. The push uses the git remote `stats` of the clone: the only one allowed to write.
2. The other project reads them, draws its conclusions, changes its own rules, and leaves review.yaml on the branch
   `videos-inbox`: {week, text, changes: [{rule, before, after, why}]}.
3. The review is shown in the Studio, with a notification. A review that never came is announced once.
"""
from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime, timedelta

import yaml

from core.atelier import slugify
from server.atelier import AtelierService

log = logging.getLogger(__name__)
BRANCH, REMOTE, FILE, REVIEW = "videos-stats", "stats", "figures.json", "review.yaml"
SEND_AT = timedelta(hours=23)           # Sunday; tried again until the same hour on Monday
WAIT = timedelta(hours=13)              # Monday noon: the review should be there
YOUNG = timedelta(days=3)               # TikTok gives the watch time one or two days late
PAST = 90                               # days of videos sent
MAX_CHANGES = 3


def sunday(now: datetime) -> datetime | None:
    """The Sunday whose review is running, from 23:00 to the same hour on Monday."""
    day = now - SEND_AT
    return day if day.weekday() == 6 else None


def figures(service: AtelierService, now: datetime, week: str) -> dict:
    videos = service.results(PAST)
    for v in videos:
        online = now - datetime.fromisoformat(v["published_at"])
        v |= {"name": slugify(v["title"]), "this_week": online < timedelta(days=7), "too_recent": online < YOUNG,
              "daily": service.store.daily(v["id"])}
    return {"week": week, "made_at": now.isoformat(timespec="seconds"), "read_at": service.store.get("stats_read"),
            "account": service.store.get("audience"), "previous_review": service.store.get("review"),
            "meaning": {"avg_s": "seconds watched on average", "full": "share of viewers who saw the end, 0 to 1",
                        "follows": "followers gained", "null": "not known yet, never zero",
                        "score": "overall mark out of 100 given by its maker before publication, `scores` = the same for each part "
                                 "(script, hook, animation, drawings); null or absent = not marked",
                        "too_recent": "online for less than 3 days: do not judge it yet",
                        "daily": "totals since the publication, last reading of each day, taken at `at` (null = hour unknown): compare at the same age"},
            "videos": videos}


def push(box, content: dict) -> None:
    """One commit without history: the branch only holds the latest figures."""
    def git(*cmd: str, data: bytes) -> str:
        return subprocess.run(["git", "-C", str(box.repo), "-c", "user.name=Eterland", "-c", "user.email=eterland@localhost", *cmd],
                              check=True, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120).stdout.decode().strip()
    blob = git("hash-object", "-w", "--stdin", data=json.dumps(content, ensure_ascii=False, indent=1).encode())
    tree = git("mktree", data=f"100644 blob {blob}\t{FILE}\n".encode())
    commit = git("commit-tree", tree, "-m", f"Figures of week {content['week']}", data=b"")
    git("push", "-q", REMOTE, f"+{commit}:refs/heads/{BRANCH}", data=b"")


def send(service: AtelierService, box, now: datetime) -> bool:
    store, day = service.store, sunday(now)
    if day is None or store.get("figures_sent") == f"{day:%G-%V}":
        return False
    week = f"{day:%G-%V}"
    content = figures(service, now, week)
    if not content["videos"]:
        return False
    try:
        push(box, content)
    except (subprocess.SubprocessError, OSError) as exc:
        log.error("figures: %s", type(exc).__name__)
        store.once(f"figures:{week}", "important", "Les chiffres de la semaine ne sont pas partis",
                   "Le serveur n'arrive pas à écrire dans le dépôt privé. Je réessaie toutes les 20 minutes.", now, "/#studio")
        return False
    store.put("figures_sent", week)
    service.did("pheme", "Chiffres de la semaine envoyés")
    return True


def read(data: object) -> tuple[str, str]:
    """(week, text to show) of review.yaml. ValueError when it cannot be used."""
    if not isinstance(data, dict) or not str(data.get("week") or "").strip() or not str(data.get("text") or "").strip():
        raise ValueError("bilan sans semaine ou sans texte")
    changes = data.get("changes") or []
    if not isinstance(changes, list) or not all(isinstance(c, dict) and c.get("rule") and c.get("after") for c in changes):
        raise ValueError("liste des changements illisible")
    if len(changes) > MAX_CHANGES:
        raise ValueError(f"{len(changes)} règles changées, {MAX_CHANGES} au plus")
    lines = [f"- **{c['rule']}** : {c['after']}" + (f" (avant : {c['before']})" if c.get("before") else "")
             + (f". {c['why']}" if c.get("why") else "") for c in changes]
    return str(data["week"]).strip(), "\n\n".join([str(data["text"]).strip()[:4000],
                                                    *(["**Règles changées**\n" + "\n".join(lines)] if lines else [])])


def take(service: AtelierService, box, now: datetime) -> bool:
    store = service.store
    sha = box.files().get(REVIEW)
    if not sha or sha == store.get("review_taken"):
        return False
    try:
        week, text = read(yaml.safe_load(box.git("show", sha).decode()))
        if week != store.get("figures_sent"):
            raise ValueError(f"bilan de la semaine {week}, pas de la dernière envoyée")
    except (ValueError, yaml.YAMLError) as exc:
        store.once(f"review-bad:{sha}", "important", "Bilan de la semaine refusé",
                   f"{str(exc)[:200]}. À refaire dans Eterland Social.", now, "/#studio")
        store.put("review_taken", sha)
        return False
    store.put("review", {"week": week, "at": now.isoformat(timespec="seconds"), "text": text, "by": "Eterland Social"})
    store.put("review_taken", sha)
    store.once(f"review:{week}", "info", "Le bilan de la semaine est prêt", "Ce qui a marché, et ce qui change.", now,
               "/#studio?review=1")
    return True


def late(service: AtelierService, now: datetime) -> None:
    store, day = service.store, sunday(now)
    if day is None or now - day.replace(hour=23, minute=0, second=0, microsecond=0) < WAIT:
        return
    week = f"{day:%G-%V}"
    if store.get("figures_sent") == week and (store.get("review") or {}).get("week") != week:
        store.once(f"review-late:{week}", "important", "Bilan de la semaine pas encore reçu",
                   "Vérifie la tâche du dimanche dans Eterland Social.", now, "/#studio")


def run(service: AtelierService, box, now: datetime) -> None:
    send(service, box, now)
    take(service, box, now)
    late(service, now)

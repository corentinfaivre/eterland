"""The registry of agents: one folder per agent in ETERLAND_HOME/agents, described by its agent.yaml.

agent.yaml holds only who the agent is (name, pole, role, engine, colour...). The page Système reads it to
show whether each agent runs well, the Accueil Team module to draw its tile, and the future QG to place it.
Adding an agent = adding a folder; nothing in the app changes.

    nom: Milon
    pole: Gymnase
    role: Coach (muscu, nutrition, organisation)
    origine: Milon de Crotone, lutteur légendaire
    couleur: "#6d7cf2"
    moteur: hermes          # hermes | claude
    modele: haiku
    chat: coach             # id of its conversation in the app, if it has one
    page: salle             # page that opens its chat
    actif: true             # false = planned, not running yet
    max_par_jour: 40        # runs a day; past it the agent answers again tomorrow (the planned reviews always run)
    planning:               # what it does by itself, for the QG calendar (the hours the code knows are added alone)
      - {quoi: Relevé, heure: "09:00", jours: [lun, jeu]}
      - {quoi: Récupère les vidéos, toutes_les: 20}
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import home

log = logging.getLogger(__name__)

ENGINES = {"hermes": "Hermes", "claude": "Claude Code", "projet": "Claude, dans un autre projet", "code": "Code, sans IA"}


@dataclass(frozen=True)
class Agent:
    id: str
    nom: str
    pole: str = ""
    role: str = ""
    origine: str = ""
    description: str = ""
    couleur: str = "#7f8a9c"
    moteur: str = "hermes"
    modele: str = ""
    chat: str = ""
    page: str = ""
    actif: bool = True
    max_par_jour: int | None = None
    outils: tuple[str, ...] = field(default_factory=tuple)
    planning: tuple[dict, ...] = field(default_factory=tuple)

    @property
    def engine_label(self) -> str:
        return ENGINES.get(self.moteur, self.moteur)

    def public(self) -> dict:
        return {"id": self.id, "name": self.nom, "pole": self.pole, "role": self.role, "origin": self.origine,
                "description": self.description, "color": self.couleur, "engine": self.moteur,
                "engine_label": self.engine_label, "model": self.modele, "chat": self.chat, "page": self.page,
                "active": self.actif, "max_per_day": self.max_par_jour, "letter": self.nom[:1].upper(),
                "tools": list(self.outils)}


def _load(folder: Path) -> Agent | None:
    path = folder / "agent.yaml"
    if not path.is_file():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        log.warning("agent.yaml illisible (%s): %s", folder.name, exc)
        return None
    if not isinstance(data, dict) or not data.get("nom"):
        return None
    known = {f for f in Agent.__dataclass_fields__} - {"id", "outils", "planning"}
    values = {k: data[k] for k in known if k in data and data[k] is not None}
    values["actif"] = bool(values.get("actif", True))
    if "max_par_jour" in values:
        try:
            values["max_par_jour"] = int(values["max_par_jour"])
        except (TypeError, ValueError):
            values.pop("max_par_jour")
    for key in ("nom", "pole", "role", "origine", "description", "couleur", "moteur", "modele", "chat", "page"):
        if key in values:
            values[key] = str(values[key]).strip()
    tools = data.get("outils") or []
    planning = data.get("planning")
    return Agent(id=folder.name, outils=tuple(str(t) for t in tools if t),
                 planning=tuple(p for p in planning if isinstance(p, dict)) if isinstance(planning, list) else (), **values)


def registry(root: Path | None = None) -> list[Agent]:
    """Every agent with an agent.yaml, active ones first, then by name."""
    root = root or home.agents_dir()
    if not root.is_dir():
        return []
    agents = [a for a in (_load(p) for p in sorted(root.iterdir()) if p.is_dir()) if a]
    return sorted(agents, key=lambda a: (not a.actif, a.nom.lower()))


def by_chat(agents: list[Agent], chat: str) -> Agent | None:
    """The agent behind a conversation id of the app (coach, themis)."""
    return next((a for a in agents if a.chat == chat or a.id == chat), None)

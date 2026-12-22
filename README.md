# Eterland

*Le monde qui grandit avec toi.*

Eterland est un tableau de bord de vie assisté par IA, open source et auto-hébergé : une app web
(PC et mobile, installable sur iPhone comme PWA) servie par ton propre serveur. Chaque pôle de ta vie
est une planète de ton système solaire : Life, Salle, Bibliothèque, Finance…

> **Statut : étape 2 (page Life).** Le code vient de LifeAgent, l'outil personnel dont Eterland
> est la suite : rappels, Coach (repas, salle, poids), bilan du soir, web push. Les pages Eterland
> arrivent étape par étape.

## La page Life

La journée façon planner : la semaine en anneaux de progression, le planning du jour calculé depuis ton
emploi du temps (cours de l'ENT inclus) et **déjà coché** une fois l'heure passée (tu décoches ce que tu
n'as pas fait, désactivable), les repas avec kcal et macros, l'eau, l'humeur, l'énergie, les habitudes,
les rappels et ce qui arrive. Un repas se note par texte ou photo : Coach l'estime et l'enregistre.
Le bilan de 21:30 lit tout ce qui est coché.

Pour l'essayer sans rien configurer (semaine fictive, mot de passe `demo`) :

```
cd app && bun install && bun run build && cd ..
python scripts/demo_life.py --at 13:10     # http://127.0.0.1:8720/#life
```

## Sécurité d'abord : jamais ouvert sur Internet

Eterland s'utilise en local ou derrière un VPN (Tailscale ou WireGuard), jamais avec un port web public.
HTTPS reste obligatoire (l'iPhone l'exige pour la PWA) : certificat par défi DNS, ou `tailscale cert`.
Le login (argon2, cookie de session, blocage par IP) reste en place derrière le VPN.

> `scripts/install_caddy.sh` vient encore de LifeAgent et ouvre les ports 80 et 443. La version
> « VPN seulement » (défi DNS, pare-feu limité à l'interface du VPN) arrive avec l'installeur.

## Ton dossier privé : `ETERLAND_HOME`

Le code est public, tes données ne le sont jamais.

| Quoi | Où | Dans Git ? |
| --- | --- | --- |
| Le code (ce dépôt) | `~/eterland` | oui, public |
| Ta config, tes agents, tes notes | `ETERLAND_HOME` (ex. `~/eterland-home`) | oui, **dans ton propre dépôt privé** |
| Données vivantes (base SQLite, clés push, sauvegardes) | `ETERLAND_DATA` (par défaut `data/`) | jamais |
| Secrets (tokens, clés d'API) | `.env` (chmod 600) | jamais |

Sans `ETERLAND_HOME`, l'app utilise `examples/home/`, un dossier fictif (Alex, un étudiant qui fait
une prise de masse) : de quoi l'essayer sans rien configurer. Les tests tournent toujours dessus.

```
examples/home/
  config/          settings.yaml, program.yaml, pantry.yaml, modules/*.yaml
  agents/coach/    SOUL.md + skills/ (Coach, via Hermes)
  agents/reglages/ INSTRUCTIONS.md (Réglages, via Claude Code)
```

## Structure

```
core/         cœur Python : base SQLite, planificateur, rappels, bilans, salle (core/home.py : les chemins)
server/       FastAPI : login, chat Coach, web push, bilans du soir
app/          Svelte 5 + Vite (bun) : la PWA, style Papier clair et sombre (app/src/lib/look/)
atelier/      ouvrier de l'Atelier des Muses (page Studio) : service sous son propre utilisateur Linux
mcp_server/   outils MCP de Coach
mcp_config/   outils MCP de Réglages (lire et modifier la config, avec validation)
reglages/     dossier de travail de Claude Code pour Réglages (permissions)
scripts/      installation et maintenance sur le serveur (Debian ou Ubuntu)
systemd/      services utilisateur eterland-core, eterland-web, eterland-reglages
deploy/       Caddy, fail2ban
examples/     dossier privé fictif
tests/        ~300 tests (pytest)
```

## Développer

```
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
cd app && bun install && bun run build && cd ..
.venv/bin/python scripts/set_web_password.py
.venv/bin/python -m server.main          # http://127.0.0.1:8710
cd app && bun run dev                    # front en direct, /api vers le serveur
```

## Claude et les autres modèles

- Les agents qui utilisent un abonnement Claude passent uniquement par `claude -p` (ou `claude`),
  le Claude Code officiel, installé tel quel et connecté par la personne elle-même sur son serveur.
- Eterland ne lit jamais `~/.claude/.credentials.json` et ne transmet jamais de token OAuth à un autre
  outil. Hermes, le SDK Agent et les autres moteurs utilisent une clé d'API.
- Eterland n'est ni affilié à Anthropic ni approuvé par Anthropic ; il utilise Claude Code.

## Licence

MIT, voir [LICENSE](LICENSE).

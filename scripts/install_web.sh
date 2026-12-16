#!/usr/bin/env bash
# Install or update the Eterland web app (PWA) as a systemd user service.
# Run from the repository root, after scripts/install_core.sh:  bash scripts/install_web.sh
# Listens on 127.0.0.1:8710 only. HTTPS = Caddy (scripts/install_caddy.sh).
set -euo pipefail
cd "$(dirname "$0")/.."

BUN="$(command -v bun || echo "$HOME/.bun/bin/bun")"
[[ -x "$BUN" ]] || { echo "bun introuvable (curl -fsSL https://bun.sh/install | bash)"; exit 1; }

echo "==> Python dependencies + tests"
.venv/bin/pip install --quiet -r requirements-dev.txt
if ! .venv/bin/python -m pytest -q; then
  echo "!! Tests en échec : rien n'a été redémarré."
  exit 1
fi

echo "==> Front (Svelte) build"
(cd app && "$BUN" install --frozen-lockfile) >/dev/null
(cd app && "$BUN" run build) | tail -n 4

if [[ ! -f data/web_auth.json ]]; then
  echo "==> Pas encore de mot de passe : .venv/bin/python scripts/set_web_password.py"
fi
if ! grep -q '^HERMES_API_KEY=.' .env; then
  echo "==> HERMES_API_KEY absent : lance .venv/bin/python scripts/setup_hermes.py puis hermes gateway restart"
fi

echo "==> systemd user service"
mkdir -p ~/.config/systemd/user
cp systemd/eterland-web.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable eterland-web
systemctl --user restart eterland-web
sleep 2
systemctl --user --no-pager status eterland-web | head -n 8
# The port the service really listens on: systemd environment (drop-in), else .env, else the default.
PORT="$(systemctl --user show eterland-web -p Environment --value | tr ' ' '\n' | sed -n 's/^WEB_PORT=//p' | tail -n 1)"
[[ -n "$PORT" ]] || PORT="$(sed -n 's/^WEB_PORT=//p' .env 2>/dev/null | tail -n 1 | tr -d "\"' ")"
PORT="${PORT:-8710}"
curl -fsS "http://127.0.0.1:$PORT/api/me" && echo " (port $PORT)"

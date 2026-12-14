#!/usr/bin/env bash
# Install or update the Eterland core as a systemd user service.
# Run as your normal user from the repository root:  bash scripts/install_core.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if ! python3 -c "import venv, ensurepip" 2>/dev/null; then
  echo "==> Installing python3-venv (sudo)"
  sudo apt-get install -y python3-venv
fi

echo "==> Python environment"
[[ -d .venv ]] || python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements-dev.txt

echo "==> Tests"
if ! .venv/bin/python -m pytest -q; then
  echo
  echo "!! Tests en échec : le service N'A PAS été redémarré (l'ancienne version tourne toujours)."
  echo "!! Envoie la sortie ci-dessus à Claude."
  exit 1
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  echo "Created .env from .env.example: fill it in (nano .env), then run this script again."
  exit 0
fi
chmod 600 .env
mkdir -p data

echo "==> systemd user service"
mkdir -p ~/.config/systemd/user
cp systemd/eterland-core.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable eterland-core
systemctl --user restart eterland-core
sleep 3
systemctl --user --no-pager status eterland-core | head -n 12

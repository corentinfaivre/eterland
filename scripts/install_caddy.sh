#!/usr/bin/env bash
# HTTPS for the web app: Caddy (official apt repo) in front of 127.0.0.1:8710, ports 80/443 opened in
# ufw, fail2ban jail on wrong app passwords. Needs sudo. Idempotent.
#
#   bash scripts/install_caddy.sh app.example.ovh
#
# Before: the domain's A record points to this VPS (check: getent hosts app.example.ovh).
# Cloudflare DNS: proxy OFF (grey cloud). Behind the orange proxy Caddy would see Cloudflare's IPs:
# fail2ban and the per-IP lockout would ban Cloudflare instead of the attacker.
set -euo pipefail
cd "$(dirname "$0")/.."
DOMAIN="${1:?usage: bash scripts/install_caddy.sh <domaine>}"
[[ "$DOMAIN" =~ ^[a-z0-9.-]+\.[a-z]{2,}$ ]] || { echo "Domaine invalide : $DOMAIN"; exit 1; }

MY_IP="$(curl -4fsS https://api.ipify.org || true)"
DNS_IP="$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}')"
if [[ -n "$MY_IP" && "$DNS_IP" != "$MY_IP" ]]; then
  echo "!! $DOMAIN pointe vers '${DNS_IP:-rien}', ce VPS est $MY_IP. Corrige le DNS (ou attends la propagation)."
  echo "!! Cloudflare : le nuage doit être GRIS (DNS only), sinon le certificat et fail2ban ne marchent pas."
  exit 1
fi

if ! command -v caddy >/dev/null; then
  echo "==> Caddy (dépôt officiel)"
  sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl gnupg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
  sudo apt-get update
  sudo apt-get install -y caddy
fi

echo "==> Caddyfile ($DOMAIN)"
sudo install -m 644 deploy/Caddyfile /etc/caddy/Caddyfile
sudo mkdir -p /etc/systemd/system/caddy.service.d
printf '[Service]\nEnvironment=ETERLAND_DOMAIN=%s\n' "$DOMAIN" \
  | sudo tee /etc/systemd/system/caddy.service.d/eterland.conf >/dev/null
sudo systemctl daemon-reload
sudo env ETERLAND_DOMAIN="$DOMAIN" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
# Caddy (user caddy) writes this log, fail2ban (root) reads it: the file must belong to caddy.
sudo install -d -o caddy -g caddy -m 755 /var/log/caddy
[[ -f /var/log/caddy/eterland.log ]] || sudo install -o caddy -g caddy -m 640 /dev/null /var/log/caddy/eterland.log
sudo chown caddy:caddy /var/log/caddy/eterland.log
sudo chmod 640 /var/log/caddy/eterland.log
sudo systemctl enable caddy
sudo systemctl restart caddy

echo "==> .env : WEB_PUBLIC_URL (contact des notifications push)"
grep -v '^WEB_PUBLIC_URL=' .env > .env.tmp || true
echo "WEB_PUBLIC_URL=https://$DOMAIN" >> .env.tmp
mv .env.tmp .env && chmod 600 .env
systemctl --user restart eterland-web

echo "==> Pare-feu : 80 et 443"
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

echo "==> fail2ban : jail eterland-web"
sudo install -m 644 deploy/fail2ban/eterland-web.conf /etc/fail2ban/filter.d/eterland-web.conf
sudo install -m 644 deploy/fail2ban/eterland-web.local /etc/fail2ban/jail.d/eterland-web.local
sudo systemctl restart fail2ban
for _ in $(seq 1 20); do sudo fail2ban-client ping >/dev/null 2>&1 && break; sleep 1; done
sudo fail2ban-client status eterland-web | tail -n 3

echo "==> Test"
sleep 5
curl -fsS "https://$DOMAIN/api/me" && echo && echo "OK : https://$DOMAIN"

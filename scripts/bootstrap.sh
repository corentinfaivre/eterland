#!/usr/bin/env bash
# Eterland - server bootstrap (Debian 13)
# Creates the admin user, hardens SSH, enables firewall, fail2ban and automatic security updates.
#
# Usage (run as the default OVH user, with sudo):
#   sudo bash bootstrap.sh <new_user> ["<extra public key>" ...]
# Example:
#   sudo bash bootstrap.sh alex "ssh-ed25519 AAAA... yubikey"
#
# Keys installed for <new_user> = keys already in the calling user's authorized_keys
# + every extra public key passed as argument. The script aborts if that list is empty.
# Existing SSH sessions stay open: test a NEW session before closing the current one.

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo: sudo bash $0 <new_user> [\"<public key>\" ...]" >&2
  exit 1
fi

NEW_USER="${1:-}"
if [[ -z "$NEW_USER" ]]; then
  echo "Missing username. Usage: sudo bash $0 <new_user> [\"<public key>\" ...]" >&2
  exit 1
fi
shift
EXTRA_KEYS=("$@")

CALLER="${SUDO_USER:-root}"
CALLER_HOME="$(getent passwd "$CALLER" | cut -d: -f6)"
TIMEZONE="Europe/Paris"

log() { printf '\n==> %s\n' "$*"; }

# ---------------------------------------------------------------- packages
log "Updating system"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get full-upgrade -yq
apt-get install -yq sudo ufw fail2ban python3-systemd unattended-upgrades \
  apt-listchanges git curl ca-certificates

# ---------------------------------------------------------------- timezone
log "Setting timezone to $TIMEZONE"
timedatectl set-timezone "$TIMEZONE"

# ---------------------------------------------------------------- user
if id "$NEW_USER" &>/dev/null; then
  log "User $NEW_USER already exists"
else
  log "Creating user $NEW_USER (you will be asked for a password, used only for sudo)"
  adduser --gecos "" "$NEW_USER"
fi
usermod -aG sudo "$NEW_USER"

# ---------------------------------------------------------------- SSH keys
log "Installing SSH keys for $NEW_USER"
USER_HOME="$(getent passwd "$NEW_USER" | cut -d: -f6)"
AUTH_FILE="$USER_HOME/.ssh/authorized_keys"
install -d -m 700 -o "$NEW_USER" -g "$NEW_USER" "$USER_HOME/.ssh"
touch "$AUTH_FILE"

if [[ -s "$CALLER_HOME/.ssh/authorized_keys" && "$CALLER_HOME" != "$USER_HOME" ]]; then
  cat "$CALLER_HOME/.ssh/authorized_keys" >> "$AUTH_FILE"
fi
for key in "${EXTRA_KEYS[@]}"; do
  if [[ "$key" =~ ^(ssh-ed25519|sk-ssh-ed25519@openssh.com|ecdsa-sha2-|ssh-rsa)\  ]]; then
    printf '%s\n' "$key" >> "$AUTH_FILE"
  else
    echo "Ignored argument (not a public key): ${key:0:30}..." >&2
  fi
done
# Deduplicate, keep order
awk 'NF && !seen[$0]++' "$AUTH_FILE" > "$AUTH_FILE.tmp" && mv "$AUTH_FILE.tmp" "$AUTH_FILE"
chown "$NEW_USER:$NEW_USER" "$AUTH_FILE"
chmod 600 "$AUTH_FILE"

KEY_COUNT="$(grep -c . "$AUTH_FILE" || true)"
if [[ "$KEY_COUNT" -eq 0 ]]; then
  echo "No SSH key installed for $NEW_USER: aborting before SSH hardening to avoid a lockout." >&2
  exit 1
fi
echo "$KEY_COUNT key(s) installed for $NEW_USER"

# ---------------------------------------------------------------- SSH hardening
log "Hardening SSH (no root login, no password login)"
cat > /etc/ssh/sshd_config.d/00-hardening.conf <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
MaxAuthTries 3
X11Forwarding no
EOF
echo "AllowUsers $NEW_USER" > /etc/ssh/sshd_config.d/10-allowusers.conf
sshd -t
systemctl restart ssh

# ---------------------------------------------------------------- default provider user
if [[ "$CALLER" != "root" && "$CALLER" != "$NEW_USER" ]]; then
  log "Locking default user $CALLER (SSH blocked by AllowUsers, password locked, sudo rule removed)"
  rm -f "$CALLER_HOME/.ssh/authorized_keys"
  usermod -L "$CALLER"
  grep -l "^$CALLER " /etc/sudoers.d/* 2>/dev/null | xargs -r rm -f
fi

# ---------------------------------------------------------------- fail2ban
log "Configuring fail2ban"
cat > /etc/fail2ban/jail.local <<'EOF'
[sshd]
enabled  = true
backend  = systemd
maxretry = 5
bantime  = 1h
EOF
systemctl enable --now fail2ban
systemctl restart fail2ban

# ---------------------------------------------------------------- firewall
log "Configuring firewall (deny incoming, allow outgoing, allow SSH)"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw --force enable

# ---------------------------------------------------------------- automatic updates
log "Enabling automatic security updates"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
systemctl enable --now unattended-upgrades

# ---------------------------------------------------------------- services after logout
log "Allowing $NEW_USER services to run after logout (needed for Hermes gateway)"
loginctl enable-linger "$NEW_USER"

# ---------------------------------------------------------------- summary
log "Done"
cat <<EOF

Next steps:
  1. Do NOT close this session.
  2. In a NEW terminal, test:  ssh $NEW_USER@<server_ip>   then   sudo -v
  3. Test the backup key as well.
  4. If both work, you can close this session.

Status:
  Timezone : $(timedatectl show -p Timezone --value)
  Firewall : $(ufw status | head -n1)
  fail2ban : $(systemctl is-active fail2ban)
EOF

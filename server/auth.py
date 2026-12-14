"""Single-user login: argon2 password hash in data/web_auth.json, session cookie, login throttling."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

COOKIE = "la_session"
MAX_FAILURES = 5          # then locked for LOCK_SECONDS
LOCK_SECONDS = 15 * 60

_hasher = PasswordHasher()


class PasswordFile:
    def __init__(self, path: Path):
        self.path = path

    def configured(self) -> bool:
        return self.path.exists()

    def set(self, password: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"hash": _hasher.hash(password)}), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def verify(self, password: str) -> bool:
        if not self.configured():
            return False
        stored = json.loads(self.path.read_text(encoding="utf-8"))["hash"]
        try:
            ok = _hasher.verify(stored, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
        if ok and _hasher.check_needs_rehash(stored):
            self.set(password)
        return ok


class Throttle:
    """Per client IP: after MAX_FAILURES wrong passwords, that IP is refused for LOCK_SECONDS.
    (fail2ban also bans it at the firewall from the 401s in Caddy's access log.)"""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.failures: dict[str, int] = {}
        self.locked_until: dict[str, float] = {}

    def locked(self, ip: str) -> int:
        """Seconds left, 0 if open."""
        left = int(self.locked_until.get(ip, 0.0) - self.clock())
        if left <= 0:
            self.locked_until.pop(ip, None)
            return 0
        return left

    def fail(self, ip: str) -> None:
        self.failures[ip] = self.failures.get(ip, 0) + 1
        if self.failures[ip] >= MAX_FAILURES:
            self.locked_until[ip] = self.clock() + LOCK_SECONDS
            self.failures.pop(ip)
        if len(self.failures) > 10_000:   # bounded memory under a distributed attack
            self.failures.clear()

    def success(self, ip: str) -> None:
        self.failures.pop(ip, None)

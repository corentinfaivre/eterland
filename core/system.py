"""Système: the health of the server and of the agents, measured by Eterland itself.

No extra install (no Docker, no agent to deploy): psutil reads CPU, memory, disk and network every minute,
`systemctl is-active` and HTTP pings tell whether each service is up, and every agent run is written to a
journal. Everything lands in the shared SQLite database and is kept 30 days.

- sys_samples: one row a minute (CPU %, RAM %, disk %, network bytes/s in and out, load).
- sys_checks: one row per service and minute (up or not), for the uptime bars.
- sys_alerts: what went wrong, when it started, when it ended (CPU, RAM, disk, a service down, Hermes budget,
  an agent failing, an old backup). A new alert sends a notification once.
- agent_runs: the journal of agent runs (who, which engine, chat or scheduled, start, end, error, cost).

The services to watch are listed in ETERLAND_HOME/config/system.yaml (see examples/home/config/system.yaml).
"""
from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import home

log = logging.getLogger(__name__)
PARIS = ZoneInfo("Europe/Paris")
KEEP_DAYS = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS sys_samples (
    ts       INTEGER PRIMARY KEY,   -- unix seconds
    cpu      REAL, ram REAL, disk REAL,
    net_in   REAL, net_out REAL,    -- bytes per second
    load1    REAL
);
CREATE TABLE IF NOT EXISTS sys_checks (
    service  TEXT NOT NULL,
    ts       INTEGER NOT NULL,
    ok       INTEGER NOT NULL,
    PRIMARY KEY (service, ts)
);
CREATE TABLE IF NOT EXISTS sys_alerts (
    id          INTEGER PRIMARY KEY,
    key         TEXT NOT NULL,          -- cpu | ram | disk | service:<id> | budget | agent:<id> | backup
    level       TEXT NOT NULL,          -- warn | crit
    title       TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    started_at  INTEGER NOT NULL,
    last_at     INTEGER NOT NULL,
    resolved_at INTEGER,
    seen        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_alerts_open ON sys_alerts (key, resolved_at);
CREATE TABLE IF NOT EXISTS agent_runs (
    id          INTEGER PRIMARY KEY,
    agent       TEXT NOT NULL,          -- folder id in ETERLAND_HOME/agents (coach, reglages...)
    engine      TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL DEFAULT 'chat',   -- chat | scan | planifié
    label       TEXT NOT NULL DEFAULT '',
    started_at  INTEGER NOT NULL,
    ended_at    INTEGER,
    ok          INTEGER,                -- NULL while it runs
    error       TEXT NOT NULL DEFAULT '',
    tools       INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL,
    session     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_runs_agent ON agent_runs (agent, started_at);
"""

DEFAULTS = {
    "alerts": {"cpu": 90, "ram": 90, "disk": 85, "budget_eur": 10.0, "budget_warn_eur": 8.0, "backup_hours": 30},
    "usd_eur": 0.86,
    "backups": {"hour": "03:30", "keep": 14},
    "services": [
        {"id": "eterland", "name": "Eterland", "kind": "self", "about": "Ce site et son serveur"},
        {"id": "hermes", "name": "Hermes", "kind": "http", "url": "${HERMES_API_URL}/health",
         "about": "Le moteur de Milon"},
    ],
}


def _locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------- configuration
def load_config(path: Path | None = None) -> dict:
    path = path or home.config_dir() / "system.yaml"
    data: dict = {}
    if path.is_file():
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            log.warning("system.yaml illisible: %s", exc)
    out = {**DEFAULTS, **{k: v for k, v in data.items() if v is not None}}
    out["alerts"] = {**DEFAULTS["alerts"], **(data.get("alerts") or {})}
    out["backups"] = {**DEFAULTS["backups"], **(data.get("backups") or {})}
    services = []
    for s in out.get("services") or []:
        if isinstance(s, dict) and s.get("id") and s.get("kind") in ("self", "http", "systemd"):
            services.append({"name": s["id"], "about": "", **s})
    out["services"] = services
    return out


def _expand(value: str) -> str:
    defaults = {"HERMES_API_URL": "http://127.0.0.1:8642"}
    return os.path.expandvars(value.replace("${HERMES_API_URL}", os.environ.get("HERMES_API_URL") or
                                            defaults["HERMES_API_URL"]))


# ---------------------------------------------------------------------- store
class SystemStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.executescript(SCHEMA)
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(sys_alerts)")}
        if "why" not in cols:       # Heimdall's words; alerts from before him are left as they are
            self.conn.execute("ALTER TABLE sys_alerts ADD COLUMN why TEXT NOT NULL DEFAULT ''")
            self.conn.execute("ALTER TABLE sys_alerts ADD COLUMN advice TEXT NOT NULL DEFAULT ''")

    # samples
    @_locked
    def add_sample(self, ts: int, **values) -> None:
        cols = ("cpu", "ram", "disk", "net_in", "net_out", "load1")
        self.conn.execute(f"INSERT OR REPLACE INTO sys_samples (ts, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})",
                          (ts, *(values.get(c) for c in cols)))

    @_locked
    def samples(self, since: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM sys_samples WHERE ts >= ? ORDER BY ts", (since,)).fetchall()

    # checks
    @_locked
    def add_check(self, service: str, ts: int, ok: bool) -> None:
        self.conn.execute("INSERT OR REPLACE INTO sys_checks (service, ts, ok) VALUES (?, ?, ?)", (service, ts, int(ok)))

    @_locked
    def checks(self, service: str, since: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT ts, ok FROM sys_checks WHERE service = ? AND ts >= ? ORDER BY ts",
                                 (service, since)).fetchall()

    @_locked
    def last_checks(self, service: str, n: int = 2) -> list[bool]:
        rows = self.conn.execute("SELECT ok FROM sys_checks WHERE service = ? ORDER BY ts DESC LIMIT ?",
                                 (service, n)).fetchall()
        return [bool(r["ok"]) for r in rows]

    @_locked
    def last_change(self, service: str) -> int | None:
        """Start of the current up (or down) streak."""
        last = self.conn.execute("SELECT ok FROM sys_checks WHERE service = ? ORDER BY ts DESC LIMIT 1",
                                 (service,)).fetchone()
        if last is None:
            return None
        row = self.conn.execute(
            "SELECT MIN(ts) AS t FROM sys_checks WHERE service = ? AND ts > COALESCE("
            "(SELECT MAX(ts) FROM sys_checks WHERE service = ? AND ok != ?), 0)",
            (service, service, last["ok"])).fetchone()
        return row["t"]

    # alerts
    @_locked
    def open_alert(self, key: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM sys_alerts WHERE key = ? AND resolved_at IS NULL", (key,)).fetchone()

    @_locked
    def raise_alert(self, key: str, level: str, title: str, detail: str, ts: int) -> bool:
        """True when the alert is new (worth a notification)."""
        row = self.open_alert(key)
        if row:
            self.conn.execute("UPDATE sys_alerts SET last_at = ?, level = ?, title = ?, detail = ? WHERE id = ?",
                              (ts, level, title, detail, row["id"]))
            worse = row["level"] != level and level == "crit"
            if worse:
                self.conn.execute("UPDATE sys_alerts SET why = '', advice = '' WHERE id = ?", (row["id"],))
            return worse
        self.conn.execute("INSERT INTO sys_alerts (key, level, title, detail, started_at, last_at) "
                          "VALUES (?, ?, ?, ?, ?, ?)", (key, level, title, detail, ts, ts))
        return True

    @_locked
    def resolve_alert(self, key: str, ts: int) -> None:
        self.conn.execute("UPDATE sys_alerts SET resolved_at = ? WHERE key = ? AND resolved_at IS NULL", (ts, key))

    @_locked
    def unexplained(self, since: int) -> list[dict]:
        """The open alerts nobody explained yet. One that is already over is not worth a call nor a notification."""
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sys_alerts WHERE why = '' AND resolved_at IS NULL AND last_at >= ? ORDER BY id", (since,))]

    @_locked
    def explained(self, key: str, level: str, since: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM sys_alerts WHERE key = ? AND level = ? AND why != '' AND started_at >= ? "
                                 "ORDER BY id DESC LIMIT 1", (key, level, since)).fetchone()

    @_locked
    def explain_alert(self, alert_id: int, why: str, advice: str) -> None:
        self.conn.execute("UPDATE sys_alerts SET why = ?, advice = ? WHERE id = ?", (why, advice, alert_id))

    @_locked
    def alerts(self, since: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM sys_alerts WHERE resolved_at IS NULL OR last_at >= ? "
            "ORDER BY resolved_at IS NOT NULL, last_at DESC LIMIT ?", (since, limit)).fetchall()

    @_locked
    def mark_seen(self) -> None:
        self.conn.execute("UPDATE sys_alerts SET seen = 1 WHERE seen = 0")

    # agent runs
    @_locked
    def start_run(self, agent: str, engine: str, kind: str, label: str, session: str, ts: int) -> int:
        cur = self.conn.execute("INSERT INTO agent_runs (agent, engine, kind, label, started_at, session) "
                                "VALUES (?, ?, ?, ?, ?, ?)", (agent, engine, kind, label[:120], ts, session))
        return int(cur.lastrowid)

    @_locked
    def end_run(self, run_id: int, ok: bool, ts: int, error: str = "", tools: int = 0,
                cost_usd: float | None = None) -> None:
        self.conn.execute("UPDATE agent_runs SET ended_at = ?, ok = ?, error = ?, tools = ?, cost_usd = ? WHERE id = ?",
                          (ts, int(ok), error[:300], tools, cost_usd, run_id))

    @_locked
    def runs(self, agent: str | None = None, since: int = 0, limit: int = 50) -> list[sqlite3.Row]:
        if agent:
            return self.conn.execute("SELECT * FROM agent_runs WHERE agent = ? AND started_at >= ? "
                                     "ORDER BY started_at DESC LIMIT ?", (agent, since, limit)).fetchall()
        return self.conn.execute("SELECT * FROM agent_runs WHERE started_at >= ? ORDER BY started_at DESC LIMIT ?",
                                 (since, limit)).fetchall()

    @_locked
    def run_stats(self, since: int) -> dict[str, dict]:
        rows = self.conn.execute(
            "SELECT agent, COUNT(*) AS n, SUM(ok = 0) AS errors, MAX(started_at) AS last, "
            "AVG(CASE WHEN ended_at IS NOT NULL THEN ended_at - started_at END) AS avg_s, "
            "SUM(COALESCE(cost_usd, 0)) AS cost FROM agent_runs WHERE started_at >= ? GROUP BY agent",
            (since,)).fetchall()
        return {r["agent"]: dict(r) for r in rows}

    @_locked
    def last_run(self, agent: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM agent_runs WHERE agent = ? ORDER BY started_at DESC LIMIT 1",
                                 (agent,)).fetchone()

    @_locked
    def runs_per_day(self, agent: str, since: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT date(started_at, 'unixepoch', 'localtime') AS day, COUNT(*) AS n, SUM(ok = 0) AS errors "
            "FROM agent_runs WHERE agent = ? AND started_at >= ? GROUP BY day ORDER BY day", (agent, since)).fetchall()

    @_locked
    def prune(self, now: int, days: int = KEEP_DAYS) -> None:
        edge = now - days * 86400
        self.conn.execute("DELETE FROM sys_samples WHERE ts < ?", (edge,))
        self.conn.execute("DELETE FROM sys_checks WHERE ts < ?", (edge,))
        self.conn.execute("DELETE FROM sys_alerts WHERE resolved_at IS NOT NULL AND resolved_at < ?", (edge,))
        self.conn.execute("DELETE FROM agent_runs WHERE started_at < ?", (now - 180 * 86400,))


# ---------------------------------------------------------------------- measures
class Sampler:
    """CPU / RAM / disk / network now. psutil is optional: without it the page says so."""

    def __init__(self, disk_path: Path | None = None):
        self.disk_path = str(disk_path or home.data_dir())
        self.prev: tuple[float, int, int] | None = None
        try:
            import psutil  # noqa: PLC0415
            self.psutil = psutil
            psutil.cpu_percent(interval=None)  # first call primes the counter
        except ImportError:  # pragma: no cover - listed in requirements
            self.psutil = None

    def read(self) -> dict | None:
        ps = self.psutil
        if ps is None:
            return None
        now = time.monotonic()
        net = ps.net_io_counters()
        rate_in = rate_out = None
        if self.prev:
            t0, r0, s0 = self.prev
            dt = max(now - t0, 1e-3)
            rate_in, rate_out = max(net.bytes_recv - r0, 0) / dt, max(net.bytes_sent - s0, 0) / dt
        self.prev = (now, net.bytes_recv, net.bytes_sent)
        try:
            disk = ps.disk_usage(self.disk_path)
        except OSError:
            disk = ps.disk_usage("/")
        load = os.getloadavg()[0] if hasattr(os, "getloadavg") else None
        return {"cpu": ps.cpu_percent(interval=None), "ram": ps.virtual_memory().percent, "disk": disk.percent,
                "net_in": rate_in, "net_out": rate_out, "load1": load}

    def facts(self) -> dict:
        ps = self.psutil
        if ps is None:
            return {"available": False}
        mem = ps.virtual_memory()
        try:
            disk = ps.disk_usage(self.disk_path)
        except OSError:
            disk = ps.disk_usage("/")
        os_name = ""
        try:
            for line in Path("/etc/os-release").read_text().splitlines():
                if line.startswith("PRETTY_NAME="):
                    os_name = line.split("=", 1)[1].strip('"')
        except OSError:
            os_name = os.uname().sysname if hasattr(os, "uname") else ""
        return {"available": True, "cpus": ps.cpu_count() or 1, "ram_total": mem.total, "ram_used": mem.total - mem.available,
                "disk_total": disk.total, "disk_used": disk.used, "boot": int(ps.boot_time()), "os": os_name,
                "host": os.uname().nodename if hasattr(os, "uname") else ""}


# ---------------------------------------------------------------------- services
def _systemctl(unit: str, user: bool, run=subprocess.run) -> tuple[bool, int | None]:
    """(active, since unix seconds). No sudo needed to read a unit's state."""
    cmd = ["systemctl", *(["--user"] if user else []), "show", unit, "-p", "ActiveState",
           "-p", "ActiveEnterTimestampMonotonic", "-p", "ActiveEnterTimestamp", "--timestamp=unix"]
    try:
        out = run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False, None
    values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    since = values.get("ActiveEnterTimestamp", "").lstrip("@")
    return values.get("ActiveState") == "active", int(since) if since.isdigit() else None


async def check_service(service: dict, http_get=None) -> dict:
    """{ok, detail, since?} for one service of system.yaml."""
    kind = service["kind"]
    if kind == "self":
        return {"ok": True, "detail": "répond"}
    if kind == "systemd":
        if not shutil.which("systemctl"):
            return {"ok": False, "detail": "systemctl absent"}
        ok, since = await asyncio.to_thread(_systemctl, service.get("unit", service["id"]), bool(service.get("user")))
        return {"ok": ok, "detail": "actif" if ok else "arrêté", "since": since}
    if kind == "http":
        url = _expand(service.get("url", ""))
        try:
            if http_get is None:
                import httpx  # noqa: PLC0415
                async with httpx.AsyncClient(timeout=5) as client:
                    response = await client.get(url)
                code = response.status_code
            else:
                code = await http_get(url)
        except Exception:  # noqa: BLE001 - any failure is "down"
            return {"ok": False, "detail": "injoignable"}
        return {"ok": code < 500, "detail": f"HTTP {code}"}
    return {"ok": True, "detail": ""}


# ---------------------------------------------------------------------- Hermes spend
def hermes_db() -> Path:
    explicit = os.environ.get("HERMES_STATE_DB", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    base = os.environ.get("HERMES_HOME", "").strip() or "~/.hermes"
    return Path(base).expanduser() / "state.db"


def hermes_spend(month_start: int, path: Path | None = None) -> dict:
    """What Hermes spent since `month_start`, from its own session store (read only)."""
    path = path or hermes_db()
    if not path.is_file():
        return {"available": False, "usd": 0.0, "sessions": 0, "tokens_in": 0, "tokens_out": 0, "days": []}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        try:
            total = conn.execute(
                "SELECT COUNT(*) AS n, SUM(COALESCE(actual_cost_usd, estimated_cost_usd, 0)) AS usd, "
                "SUM(input_tokens) AS tin, SUM(output_tokens) AS tout FROM sessions WHERE started_at >= ?",
                (month_start,)).fetchone()
            days = conn.execute(
                "SELECT date(started_at, 'unixepoch', 'localtime') AS day, "
                "SUM(COALESCE(actual_cost_usd, estimated_cost_usd, 0)) AS usd FROM sessions "
                "WHERE started_at >= ? GROUP BY day ORDER BY day", (month_start,)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        log.warning("Hermes state.db: %s", exc)
        return {"available": False, "usd": 0.0, "sessions": 0, "tokens_in": 0, "tokens_out": 0, "days": []}
    return {"available": True, "usd": float(total["usd"] or 0), "sessions": int(total["n"] or 0),
            "tokens_in": int(total["tin"] or 0), "tokens_out": int(total["tout"] or 0),
            "days": [{"day": r["day"], "usd": float(r["usd"] or 0)} for r in days]}


# ---------------------------------------------------------------------- backups
def backups_dir() -> Path:
    return home.data_dir() / "backups"


def backup_now(db_path: Path | None = None, keep: int = 14, now: datetime | None = None) -> Path:
    """Consistent copy of the live database (SQLite backup API) into data/backups/auto-*.db. Keeps the last
    `keep` automatic copies; hand-made copies (other names) are never touched."""
    db_path = db_path or home.db_path()
    now = now or datetime.now(PARIS)
    target_dir = backups_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"auto-eterland-{now:%Y%m%d-%H%M}.db"
    src = sqlite3.connect(db_path)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    os.chmod(target, 0o600)
    autos = sorted(target_dir.glob("auto-eterland-*.db"))
    for old in autos[:-keep] if keep > 0 else []:
        old.unlink(missing_ok=True)
    return target


def backups_list() -> list[dict]:
    folder = backups_dir()
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix in (".db", ".gz", ".sqlite")]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size": p.stat().st_size, "at": int(p.stat().st_mtime), "auto": p.name.startswith("auto-")}
            for p in files]


# ---------------------------------------------------------------------- the monitor
@dataclass
class Notifier:
    send: object = None   # callable(title, body, url, tag)

    def __call__(self, title: str, body: str) -> None:
        if not self.send:
            return

        def go() -> None:
            try:
                self.send(title, body, "/#systeme", "eterland-systeme")
            except Exception:  # noqa: BLE001 - a notification failure must not stop the monitor
                log.exception("notification système")
        threading.Thread(target=go, daemon=True).start()   # web push does network I/O: off the event loop


class Monitor:
    """Measures every minute, checks the services, raises and resolves alerts, makes the nightly backup."""

    def __init__(self, store: SystemStore, config: dict | None = None, sampler: Sampler | None = None,
                 notify=None, agents=None, clock=time.time):
        self.store = store
        self.config = config or load_config()
        self.sampler = sampler or Sampler()
        self.notify = Notifier(notify)
        self.agents = agents or (lambda: [])
        self.clock = clock
        self.status: dict[str, dict] = {}
        self.watchman = lambda: False       # True when Heimdall is on duty: he announces the alert, with his explanation

    def month_start(self, now: float | None = None) -> int:
        d = datetime.fromtimestamp(now or self.clock(), PARIS)
        return int(d.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())

    def spend(self) -> dict:
        data = hermes_spend(self.month_start())
        rate = float(self.config.get("usd_eur") or 0.86)
        a = self.config["alerts"]
        data["eur"] = round(data["usd"] * rate, 2)
        data["budget_eur"] = float(a["budget_eur"])
        data["warn_eur"] = float(a["budget_warn_eur"])
        data["rate"] = rate
        data["days"] = [{**d, "eur": round(d["usd"] * rate, 3)} for d in data["days"]]
        return data

    async def tick(self) -> None:
        ts = int(self.clock())
        ts -= ts % 60
        sample = self.sampler.read()
        if sample:
            self.store.add_sample(ts, **sample)
        for service in self.config["services"]:
            result = await check_service(service)
            self.status[service["id"]] = result
            self.store.add_check(service["id"], ts, result["ok"])
        self.evaluate(ts)

    # -------------------------------------------------------------- alerts
    def _set(self, key: str, active: bool, level: str, title: str, detail: str, ts: int) -> None:
        if active:
            if self.store.raise_alert(key, level, title, detail, ts) and not self.watchman():
                self.notify(title, detail)
        else:
            self.store.resolve_alert(key, ts)

    def evaluate(self, ts: int) -> None:
        a = self.config["alerts"]
        recent = self.store.samples(ts - 5 * 60)
        if recent:
            cpu = [r["cpu"] for r in recent if r["cpu"] is not None]
            avg = sum(cpu) / len(cpu) if cpu else 0
            self._set("cpu", len(cpu) >= 3 and avg >= a["cpu"], "warn", "Processeur très chargé",
                      f"{avg:.0f} % en moyenne sur 5 minutes (seuil {a['cpu']} %).", ts)
            last = recent[-1]
            if last["ram"] is not None:
                self._set("ram", last["ram"] >= a["ram"], "crit" if last["ram"] >= 97 else "warn", "Mémoire presque pleine",
                          f"{last['ram']:.0f} % de la RAM utilisée (seuil {a['ram']} %).", ts)
            if last["disk"] is not None:
                self._set("disk", last["disk"] >= a["disk"], "crit" if last["disk"] >= 95 else "warn", "Disque presque plein",
                          f"{last['disk']:.0f} % du disque utilisé (seuil {a['disk']} %).", ts)
        for service in self.config["services"]:
            last = self.store.last_checks(service["id"], 2)
            down = len(last) == 2 and not any(last)
            self._set(f"service:{service['id']}", down, "crit", f"{service['name']} ne répond plus",
                      f"{service['name']} est arrêté depuis au moins 2 minutes.", ts)
        spend = self.spend()
        if spend["available"]:
            over, warn = spend["eur"] >= spend["budget_eur"], spend["eur"] >= spend["warn_eur"]
            self._set("budget", warn, "crit" if over else "warn",
                      "Plafond Hermes dépassé" if over else "Budget Hermes bientôt atteint",
                      f"{spend['eur']:.2f} € dépensés ce mois sur {spend['budget_eur']:.0f} €.".replace(".", ","), ts)
        for agent in self.agents():
            if not agent.actif:
                continue
            runs = self.store.runs(agent.id, since=ts - 86400, limit=20)
            failed = [r for r in runs if r["ok"] == 0]
            bad = bool(runs) and (runs[0]["ok"] == 0 and len(failed) >= 2 or len(failed) >= 3)
            self._set(f"agent:{agent.id}", bad, "warn", f"{agent.nom} a des erreurs",
                      f"{len(failed)} échec(s) sur ses {len(runs)} dernières exécutions (24 h). "
                      f"Dernière erreur : {failed[0]['error'] or 'inconnue'}." if failed else "", ts)
        backups = backups_list()
        hours = a["backup_hours"]
        newest = backups[0]["at"] if backups else None
        stale = newest is None or ts - newest > hours * 3600
        self._set("backup", stale, "warn", "Pas de sauvegarde récente",
                  "Aucune sauvegarde de la base n'a encore été faite." if newest is None else
                  f"Dernière sauvegarde il y a {(ts - newest) // 3600} h.", ts)

    # -------------------------------------------------------------- loops
    async def loop(self, every: float = 60.0) -> None:
        await asyncio.sleep(2)
        while True:
            try:
                await self.tick()
                self.store.prune(int(self.clock()))
            except Exception:  # noqa: BLE001
                log.exception("système: mesure")
            await asyncio.sleep(every - (self.clock() % every))

    async def backup_loop(self) -> None:
        done_for = ""
        while True:
            now = datetime.fromtimestamp(self.clock(), PARIS)
            hour, minute = (int(x) for x in str(self.config["backups"]["hour"]).split(":"))
            key = now.date().isoformat()
            if (now.hour, now.minute) >= (hour, minute) and done_for != key:
                done_for = key
                try:
                    path = await asyncio.to_thread(backup_now, None, int(self.config["backups"]["keep"]), now)
                    log.info("sauvegarde: %s", path.name)
                except Exception:  # noqa: BLE001
                    log.exception("sauvegarde échouée")
            await asyncio.sleep(60)


# ---------------------------------------------------------------------- page data
def _bucket(rows: list[sqlite3.Row], start: int, end: int, n: int) -> list[dict]:
    """Average the samples into n buckets (charts never draw 40 000 points)."""
    step = max((end - start) / n, 60)
    out: dict[int, dict] = {}
    for r in rows:
        i = int((r["ts"] - start) // step)
        b = out.setdefault(i, {"n": 0, "cpu": 0.0, "ram": 0.0, "disk": 0.0, "net_in": 0.0, "net_out": 0.0, "nn": 0})
        b["n"] += 1
        for k in ("cpu", "ram", "disk"):
            b[k] += r[k] or 0
        if r["net_in"] is not None:
            b["nn"] += 1
            b["net_in"] += r["net_in"]
            b["net_out"] += r["net_out"] or 0
    series = []
    for i in sorted(out):
        b = out[i]
        series.append({"t": int(start + i * step + step / 2), "cpu": round(b["cpu"] / b["n"], 1),
                       "ram": round(b["ram"] / b["n"], 1), "disk": round(b["disk"] / b["n"], 1),
                       "net_in": round(b["net_in"] / b["nn"]) if b["nn"] else None,
                       "net_out": round(b["net_out"] / b["nn"]) if b["nn"] else None})
    return series


RANGES = {"1h": 3600, "24h": 86400, "7j": 7 * 86400, "30j": 30 * 86400}


def metrics(store: SystemStore, span: str, now: int, points: int = 120) -> list[dict]:
    seconds = RANGES.get(span, 3600)
    start = now - seconds
    rows = store.samples(start)
    if span == "1h":
        return [{"t": r["ts"], "cpu": r["cpu"], "ram": r["ram"], "disk": r["disk"], "net_in": r["net_in"],
                 "net_out": r["net_out"]} for r in rows]
    return _bucket(rows, start, now, points)


def uptime_bars(store: SystemStore, service: str, now: int, days: int = 30) -> dict:
    """One bar per day (share of minutes up), plus the share over the whole period."""
    start = now - days * 86400
    rows = store.checks(service, start)
    per: dict[str, list[int]] = {}
    for r in rows:
        day = datetime.fromtimestamp(r["ts"], PARIS).date().isoformat()
        per.setdefault(day, []).append(r["ok"])
    today = datetime.fromtimestamp(now, PARIS).date()
    bars = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        v = per.get(d)
        bars.append({"day": d, "share": round(sum(v) / len(v), 4) if v else None, "down_min": (len(v) - sum(v)) if v else 0})
    total = [r["ok"] for r in rows]
    return {"bars": bars, "share": round(sum(total) / len(total), 5) if total else None}


def as_json(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def dumps(value) -> str:  # pragma: no cover - debugging helper
    return json.dumps(value, ensure_ascii=False, default=str)

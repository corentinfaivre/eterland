"""Système page API: /api/system/... — server health, services, alerts, agents and their journal, backups."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from core import agents as agents_mod
from core import system
from core.system import Monitor, SystemStore

STARTED = int(time.time())


class RunJournal:
    """Writes one line per agent run in agent_runs. Used around every chat, scan and scheduled run."""

    def __init__(self, store: SystemStore, registry=agents_mod.registry):
        self.store = store
        self.registry = registry

    def agent_for(self, chat: str):
        return agents_mod.by_chat(self.registry(), chat)

    def start(self, chat: str, kind: str, label: str, session: str) -> int | None:
        try:
            agent = self.agent_for(chat)
            return self.store.start_run(agent.id if agent else chat, agent.moteur if agent else "", kind, label,
                                        session, int(time.time()))
        except Exception:  # noqa: BLE001 - the journal must never break a chat
            return None

    def end(self, run_id: int | None, ok: bool, error: str = "", tools: int = 0, cost_usd: float | None = None) -> None:
        if run_id is None:
            return
        try:
            self.store.end_run(run_id, ok, int(time.time()), error, tools, cost_usd)
        except Exception:  # noqa: BLE001
            pass


def _level(alerts: list[dict]) -> str:
    open_ = [a for a in alerts if a["resolved_at"] is None]
    if any(a["level"] == "crit" for a in open_):
        return "crit"
    return "warn" if open_ else "ok"


def system_router(monitor: Monitor, user, registry=agents_mod.registry) -> APIRouter:
    router = APIRouter(prefix="/api/system", dependencies=[Depends(user)])
    store = monitor.store

    def services(now: int) -> list[dict]:
        out = []
        for s in monitor.config["services"]:
            state = monitor.status.get(s["id"])
            last = store.last_checks(s["id"], 1)
            ok = state["ok"] if state else (last[0] if last else None)
            since = (state or {}).get("since") or (STARTED if s["kind"] == "self" else store.last_change(s["id"]))
            up = system.uptime_bars(store, s["id"], now, 30)
            out.append({"id": s["id"], "name": s["name"], "about": s.get("about", ""), "kind": s["kind"],
                        "ok": ok, "detail": (state or {}).get("detail", ""), "since": since, "share": up["share"]})
        return out

    def agents(now: int) -> list[dict]:
        month = monitor.month_start(now)
        stats = store.run_stats(month)
        midnight = datetime.fromtimestamp(now, system.PARIS).replace(hour=0, minute=0, second=0, microsecond=0)
        day = store.run_stats(int(midnight.timestamp()))       # same count as the daily limit (max_par_jour)
        out = []
        for a in registry():
            st, d = stats.get(a.id, {}), day.get(a.id, {})
            last = store.last_run(a.id)
            open_alert = store.open_alert(f"agent:{a.id}")
            state = "off" if not a.actif else "error" if open_alert else "run" if last and last["ok"] is None and \
                now - last["started_at"] < 600 else "ok" if last else "idle"
            out.append({**a.public(), "state": state, "runs_month": st.get("n", 0), "errors_month": st.get("errors") or 0,
                        "runs_day": d.get("n", 0), "errors_day": d.get("errors") or 0,
                        "avg_s": round(st["avg_s"], 1) if st.get("avg_s") else None,
                        "cost_usd_month": round(st.get("cost") or 0, 3),
                        "last": system.as_json(last)})
        return out

    @router.get("")
    def overview():
        now = int(time.time())
        rows = [dict(a) for a in store.alerts(now - 7 * 86400)]
        spark = system.metrics(store, "1h", now)
        last = spark[-1] if spark else None
        backups = system.backups_list()
        return {
            "now": now,
            "level": _level(rows),
            "facts": monitor.sampler.facts(),
            "current": last,
            "spark": spark,
            "services": services(now),
            "alerts": rows,
            "unseen": sum(1 for a in rows if not a["seen"]),
            "agents": agents(now),
            "spend": monitor.spend(),
            "backups": {"last": backups[0] if backups else None, "count": len(backups),
                        "auto": sum(1 for b in backups if b["auto"]), "hour": monitor.config["backups"]["hour"],
                        "keep": monitor.config["backups"]["keep"]},
            "thresholds": monitor.config["alerts"],
            "started": STARTED,
        }

    @router.get("/metrics")
    def metrics(span: str = "1h"):
        if span not in system.RANGES:
            raise HTTPException(400, "période inconnue")
        return {"span": span, "series": system.metrics(store, span, int(time.time()))}

    @router.get("/services/{service_id}")
    def service(service_id: str):
        now = int(time.time())
        found = next((s for s in services(now) if s["id"] == service_id), None)
        if found is None:
            raise HTTPException(404)
        day = [{"t": r["ts"], "ok": bool(r["ok"])} for r in store.checks(service_id, now - 86400)]
        history = [dict(a) for a in store.alerts(now - 30 * 86400, 200) if a["key"] == f"service:{service_id}"]
        return {**found, "bars": system.uptime_bars(store, service_id, now, 30)["bars"], "day": day,
                "incidents": history}

    @router.get("/agents/{agent_id}")
    def agent(agent_id: str):
        now = int(time.time())
        found = next((a for a in agents(now) if a["id"] == agent_id), None)
        if found is None:
            raise HTTPException(404)
        return {**found, "runs": [dict(r) for r in store.runs(agent_id, limit=60)],
                "per_day": [dict(r) for r in store.runs_per_day(agent_id, now - 30 * 86400)]}

    @router.get("/runs")
    def runs(limit: int = 40):
        names = {a.id: a for a in registry()}
        return {"runs": [{**dict(r), "name": names[r["agent"]].nom if r["agent"] in names else r["agent"],
                          "color": names[r["agent"]].couleur if r["agent"] in names else None}
                         for r in store.runs(limit=min(max(limit, 1), 200))]}

    @router.post("/alerts/seen")
    def seen():
        store.mark_seen()
        return {"ok": True}

    @router.post("/backup")
    async def backup():
        try:
            path = await asyncio.to_thread(system.backup_now, None, int(monitor.config["backups"]["keep"]))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, f"sauvegarde impossible : {type(exc).__name__}") from exc
        monitor.evaluate(int(time.time()))
        return {"ok": True, "name": path.name, "at": int(datetime.now().timestamp())}

    return router

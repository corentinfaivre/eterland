"""Page Finance: /api/finance/... Every change answers with the whole page, so the figures always agree.
Prices come from core/quotes.py, asked for by the page when it opens and never while the database is locked."""
from __future__ import annotations

import logging
import threading
from datetime import date

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError

from core import finance, quotes

from .atelier import split_actions
from .joseph import JosephClient
from .life import LOCK, LifeService, locked

log = logging.getLogger("eterland.finance")
Day = Field(default=None, max_length=10)


class SubBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    cents: int = Field(ge=0, le=100_000_000)
    service: str = Field(default="", max_length=40)
    plan: str = Field(default="", max_length=60)
    category: str = Field(default="autre", max_length=20)
    currency: str = Field(default="EUR", max_length=3)
    unit: str = Field(default="month", max_length=5)
    every: int = Field(default=1, ge=1, le=36)
    started: str = Field(max_length=10)
    anchor: str | None = Day
    trial_until: str | None = Day
    card_id: int | None = None
    project_id: int | None = None
    url: str = Field(default="", max_length=500)
    manage_url: str = Field(default="", max_length=500)
    account: str = Field(default="", max_length=120)
    usage: str = Field(default="", max_length=10)
    note: str = Field(default="", max_length=1000)


class SubEdit(SubBody):
    price_since: str | None = Day              # a new price from that day; None = the current one was wrong


class EndBody(BaseModel):
    end_on: str = Field(max_length=10)
    confirmed: bool = False                    # already cancelled on the service's site


class CardBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    bank: str = Field(default="", max_length=40)
    kind: str = Field(default="debit", max_length=10)
    network: str = Field(default="", max_length=12)
    last4: str = Field(default="", max_length=4)
    expires: str = Field(default="", max_length=7)
    look: str = Field(default="sauge", max_length=10)


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str = Field(default="", max_length=7)
    note: str = Field(default="", max_length=1000)


class MoveBody(BaseModel):
    way: str = Field(max_length=3)
    label: str = Field(min_length=1, max_length=80)
    cents: int = Field(gt=0, le=100_000_000)
    currency: str = Field(default="EUR", max_length=3)
    source: str = Field(default="", max_length=40)
    project_id: int | None = None
    day: str | None = Day
    note: str = Field(default="", max_length=500)


class AssetBody(BaseModel):
    kind: str = Field(max_length=10)
    name: str = Field(min_length=1, max_length=80)
    symbol: str = Field(default="", max_length=20)
    ref: str = Field(default="", max_length=80)


class PriceBody(BaseModel):
    price: float = Field(ge=0, lt=1e9)


class TradeBody(BaseModel):
    side: str = Field(max_length=4)
    qty: float = Field(gt=0, lt=1e12)
    price: float = Field(ge=0, lt=1e9)
    fees: float = Field(default=0, ge=0, lt=1e9)
    day: str | None = Day


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class JosephSessions:
    """Claude Code session of the day, in the database state table."""

    def __init__(self, db):
        self.db = db

    def get(self, day: str) -> str | None:
        with LOCK:
            return self.db.get_state(f"joseph_session:{day}")

    def set(self, day: str, sid: str) -> None:
        with LOCK:
            self.db.set_state(f"joseph_session:{day}", sid)


class FinanceService:
    def __init__(self, life: LifeService, joseph: JosephClient | None = None, transport=None):
        self.life, self.transport = life, transport               # transport: fake price sources (tests, demo)
        self.joseph = joseph or JosephClient(sessions=JosephSessions(life.db))
        self.refreshing = threading.Lock()

    @property
    def db(self):
        return self.life.db

    def today(self):
        return self.life.now().date()                             # a payment day starts at midnight, not at 4 am

    def page(self) -> dict:
        with LOCK:
            return finance.page(self.db, self.today())

    def refresh(self) -> dict:
        failed: list[str] = []
        if self.refreshing.acquire(timeout=30):                    # two open tabs: the second waits, then finds fresh prices
            try:
                with LOCK:
                    want = quotes.due(self.db, self.life.now())
                got = quotes.fetch(want, self.transport)
                failed = got["failed"]
                with LOCK:
                    quotes.store(self.db, got, self.life.now())
            finally:
                self.refreshing.release()
        return {**self.page(), "failed": failed}

    # ------------------------------------------------------------------ Joseph
    def brief(self) -> dict:
        """What Joseph is told: figures in euros, no note nor login."""
        data = self.page()
        cards = {c["id"]: c["name"] for c in data["cards"]}
        eur = lambda cents: round(cents / 100, 2)  # noqa: E731
        return {
            "maintenant": f"{self.life.now():%Y-%m-%d %H:%M}",
            "categories": list(finance.CATEGORIES),
            "totaux": {k: eur(data["totals"][k]) for k in ("month", "paid", "left", "per_month", "per_year", "saved_year")},
            "abonnements": [{"id": s["id"], "nom": s["name"], "formule": s["plan"], "categorie": s["category"],
                             "prix": eur(s["cents"]), "devise": s["currency"], "rythme": s["rhythm"], "par_mois_eur": eur(s["month_cents"]),
                             "debut": s["started"], "prochain": s["next"], "etat": s["state"], "arret": s["end_on"],
                             "arret_confirme": bool(s["end_confirmed"]), "essai_jusqu_au": s["trial_until"], "utilisation": s["usage"],
                             "deja_paye_eur": eur(s["spent_cents"]), "carte": cards.get(s["card_id"]), "projet": s["project_id"]}
                            for s in data["subs"]],
            "cartes": [{"id": c["id"], "nom": c["name"], "expire": c["expires"], "par_mois_eur": eur(c["month_cents"])} for c in data["cards"]],
            "projets": [{"id": p["id"], "nom": p["name"], "investi_eur": eur(p["invested"]), "gagne_eur": eur(p["earned"]),
                         "cout_mensuel_eur": eur(p["month_cost"])} for p in data["business"]["projects"]],
            "derniers_mouvements": [{"jour": m["day"], "sens": m["way"], "nom": m["label"], "source": m["source"],
                                     "eur": eur(m["eur_cents"])} for m in data["business"]["moves"][:20]],
            "investissements": [{"id": a["id"], "nom": a["name"], "symbole": a["symbol"], "type": a["kind"], "prix_eur": a["price"],
                                 "variation_jour_pct": a["change_pct"], "quantite": a["qty"], "investi_eur": a["paid"],
                                 "valeur_eur": a["value"]} for a in data["invest"]["assets"]],
        }

    def do(self, action: dict) -> str:
        """One action Joseph asks for; the line shown in the chat."""
        now, today = self.life.now(), self.today()
        try:
            with LOCK:
                kind = action.get("do")
                if kind == "add_sub":
                    body = SubBody(**{"started": today.isoformat(), **{k: v for k, v in action.items() if k != "do"}})
                    finance.add_sub(self.db, body.model_dump(), now)
                    return f"✓ Abonnement ajouté : **{body.name}**"
                if kind == "stop_sub":
                    sub = finance.get_sub(self.db, int(action["id"]))
                    finance.plan_end(self.db, sub["id"], action["end_on"], False, now)
                    day = finance.fr_day(date.fromisoformat(action["end_on"]), today)
                    return f"✓ **{sub['name']}** s'arrête avant le {day}. À toi de résilier sur leur site, je te le rappelle 2 jours avant."
                if kind == "usage":
                    sub = finance.get_sub(self.db, int(action["id"]))
                    finance.edit_sub(self.db, sub["id"], {"usage": action.get("usage")}, today)
                    return f"✓ Utilisation notée pour **{sub['name']}**"
                if kind == "add_move":
                    body = MoveBody(**{k: v for k, v in action.items() if k != "do"})
                    finance.save_move(self.db, body.model_dump(), now)
                    return f"✓ {'Revenu' if body.way == 'in' else 'Dépense'} noté{'' if body.way == 'in' else 'e'} : **{body.label}**"
                if kind == "follow":
                    body = AssetBody(**{k: v for k, v in action.items() if k != "do"})
                    finance.add_asset(self.db, body.model_dump(), now)
                    return f"✓ Cours suivi : **{body.name}**"
            return "✗ Action inconnue"
        except (finance.FinanceError, KeyError, TypeError, ValueError) as exc:
            reason = "informations incomplètes" if isinstance(exc, (KeyError, ValidationError)) else str(exc)
            return f"✗ Pas fait : {reason}"

    async def chat(self, text: str):
        said = False
        async for event in self.joseph.stream(text, self.brief(), self.today().isoformat()):
            if event["type"] != "delta":
                yield event
                continue
            shown, actions = split_actions(event["text"])
            shown = "\n\n".join(filter(None, [shown.strip(), *(self.do(a) for a in actions)]))
            if shown:
                yield {"type": "delta", "text": ("\n\n" if said else "") + shown}
                said = True


def finance_router(service: FinanceService, user, stream_agent) -> APIRouter:
    router = APIRouter(prefix="/api/finance", dependencies=[Depends(user)])

    def change(func, *args) -> dict:
        try:
            with LOCK:
                made = func(service.db, *args)
        except finance.FinanceError as exc:
            raise HTTPException(422, str(exc)) from None
        return {**service.page(), "made": made}

    @router.get("")
    def show():
        return service.page()

    @router.get("/summary")
    @locked
    def summary():
        return finance.summary(service.db, service.today())

    @router.post("/refresh")
    def refresh():
        return service.refresh()

    @router.post("/subs")
    def sub_add(body: SubBody):
        return change(finance.add_sub, body.model_dump(), service.life.now())

    @router.put("/subs/{sub_id}")
    def sub_edit(sub_id: int, body: SubEdit):
        return change(finance.edit_sub, sub_id, body.model_dump(), service.today())

    @router.delete("/subs/{sub_id}")
    def sub_delete(sub_id: int):
        return change(finance.delete_sub, sub_id)

    @router.post("/subs/{sub_id}/end")
    def sub_end(sub_id: int, body: EndBody):
        return change(finance.plan_end, sub_id, body.end_on, body.confirmed, service.life.now())

    @router.post("/subs/{sub_id}/confirm")
    def sub_confirm(sub_id: int):
        return change(finance.confirm_end, sub_id, service.life.now())

    @router.post("/subs/{sub_id}/keep")
    def sub_keep(sub_id: int):
        return change(finance.keep, sub_id)

    @router.post("/subs/{sub_id}/charged")
    def sub_charged(sub_id: int):
        return change(finance.charged_anyway, sub_id, service.today())

    @router.post("/cards")
    def card_add(body: CardBody):
        return change(finance.save_card, body.model_dump(), service.life.now())

    @router.put("/cards/{card_id}")
    def card_edit(card_id: int, body: CardBody):
        return change(finance.save_card, body.model_dump(), service.life.now(), card_id)

    @router.delete("/cards/{card_id}")
    def card_delete(card_id: int):
        return change(finance.delete_card, card_id)

    @router.post("/projects")
    def project_add(body: ProjectBody):
        return change(finance.save_project, body.model_dump(), service.life.now())

    @router.put("/projects/{project_id}")
    def project_edit(project_id: int, body: ProjectBody):
        return change(finance.save_project, body.model_dump(), service.life.now(), project_id)

    @router.delete("/projects/{project_id}")
    def project_delete(project_id: int):
        return change(finance.delete_project, project_id)

    @router.post("/moves")
    def move_add(body: MoveBody):
        return change(finance.save_move, body.model_dump(), service.life.now())

    @router.put("/moves/{move_id}")
    def move_edit(move_id: int, body: MoveBody):
        return change(finance.save_move, body.model_dump(), service.life.now(), move_id)

    @router.delete("/moves/{move_id}")
    def move_delete(move_id: int):
        return change(finance.delete_move, move_id)

    @router.get("/search")
    def search(q: str):
        q = q.strip()[:40]
        if len(q) < 2:
            return {"results": []}
        try:
            with quotes.client(service.transport) as http:
                return {"results": quotes.search(http, q)}
        except httpx.HTTPError:
            return {"results": []}

    @router.post("/assets")
    def asset_add(body: AssetBody):
        made = change(finance.add_asset, body.model_dump(), service.life.now())["made"]
        return {**service.refresh(), "made": made}

    @router.put("/assets/{asset_id}/price")
    def asset_price(asset_id: int, body: PriceBody):
        return change(finance.set_price, asset_id, body.price, service.life.now())

    @router.delete("/assets/{asset_id}")
    def asset_delete(asset_id: int):
        return change(finance.delete_asset, asset_id)

    @router.post("/assets/{asset_id}/trades")
    def trade_add(asset_id: int, body: TradeBody):
        return change(finance.add_trade, asset_id, body.model_dump(), service.life.now())

    @router.delete("/trades/{trade_id}")
    def trade_delete(trade_id: int):
        return change(finance.delete_trade, trade_id)

    @router.post("/joseph")
    async def joseph(body: AskBody):
        return await stream_agent("joseph", lambda: service.chat(body.text), body.text, f"joseph-{service.today()}")

    return router

"""Finance: subscriptions and the cards that pay them, money in and out of each business, investments.

Everything is typed by the person (or by Joseph when asked): Eterland never talks to a bank and never moves
money. A card is only a label: no full number is ever stored, at most its last 4 digits.

A subscription is a price, a rhythm and an anchor (any one of its payment days); every past and coming payment is
computed from them, so nothing has to be entered month after month. Stopping one is a two-step thing: `end_on` is
the payment that must NOT happen, and `end_confirmed` says the person really cancelled it on the service's site.
Until then it counts as running, and `alerts` asks: 2 days before, then urgently the day before and the day itself.

Amounts are integers in cents, in the currency of the service; totals are in euros (core/quotes.py keeps the rates).
"""
from __future__ import annotations

import calendar
import json
import re
from datetime import date, datetime, time, timedelta

from . import settings
from .db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS fin_cards (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    bank       TEXT NOT NULL DEFAULT '',
    kind       TEXT NOT NULL DEFAULT 'debit',
    network    TEXT NOT NULL DEFAULT '',
    last4      TEXT NOT NULL DEFAULT '',          -- never more than 4 digits
    expires    TEXT NOT NULL DEFAULT '',          -- YYYY-MM
    look       TEXT NOT NULL DEFAULT 'sauge',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_projects (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    color      TEXT NOT NULL DEFAULT '',
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_subs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    service       TEXT NOT NULL DEFAULT '',       -- id in the page's catalogue (logo, colour), '' = none
    plan          TEXT NOT NULL DEFAULT '',
    category      TEXT NOT NULL DEFAULT 'autre',
    currency      TEXT NOT NULL DEFAULT 'EUR',
    unit          TEXT NOT NULL DEFAULT 'month',  -- week | month | year
    every         INTEGER NOT NULL DEFAULT 1,
    started       TEXT NOT NULL,
    anchor        TEXT NOT NULL,                  -- any one payment day
    trial_until   TEXT,                           -- first paid day after a free trial
    card_id       INTEGER REFERENCES fin_cards(id) ON DELETE SET NULL,
    project_id    INTEGER REFERENCES fin_projects(id) ON DELETE SET NULL,
    url           TEXT NOT NULL DEFAULT '',
    manage_url    TEXT NOT NULL DEFAULT '',       -- where it is cancelled
    account       TEXT NOT NULL DEFAULT '',       -- the e-mail or login used
    usage         TEXT NOT NULL DEFAULT '',       -- souvent | parfois | rare
    note          TEXT NOT NULL DEFAULT '',
    end_on        TEXT,                           -- the payment that must not happen
    end_confirmed TEXT,                           -- when the person said it is really cancelled
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_prices (
    sub_id INTEGER NOT NULL REFERENCES fin_subs(id) ON DELETE CASCADE,
    since  TEXT NOT NULL,
    cents  INTEGER NOT NULL,
    PRIMARY KEY (sub_id, since)
);
CREATE TABLE IF NOT EXISTS fin_moves (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER REFERENCES fin_projects(id) ON DELETE SET NULL,
    way        TEXT NOT NULL,                     -- in | out
    label      TEXT NOT NULL,
    source     TEXT NOT NULL DEFAULT '',
    cents      INTEGER NOT NULL,
    currency   TEXT NOT NULL DEFAULT 'EUR',
    day        TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_assets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,                     -- crypto | etf | action | autre
    name       TEXT NOT NULL,
    symbol     TEXT NOT NULL DEFAULT '',
    ref        TEXT NOT NULL DEFAULT '',          -- id at the price source, '' = price typed by hand
    price      REAL,                              -- last price, in euros
    change_pct REAL,                              -- since the day before
    price_at   TEXT,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_trades (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id   INTEGER NOT NULL REFERENCES fin_assets(id) ON DELETE CASCADE,
    side       TEXT NOT NULL,                     -- buy | sell
    day        TEXT NOT NULL,
    qty        REAL NOT NULL,
    price      REAL NOT NULL,                     -- euros per unit
    fees       REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fin_quotes (
    asset_id INTEGER NOT NULL REFERENCES fin_assets(id) ON DELETE CASCADE,
    day      TEXT NOT NULL,
    price    REAL NOT NULL,                       -- closing price, in euros
    PRIMARY KEY (asset_id, day)
);
"""

CATEGORIES = {"ia": "IA", "loisirs": "Loisirs", "outils": "Outils", "serveurs": "Serveurs et domaines",
              "quotidien": "Quotidien", "autre": "Autre"}
UNITS = {"week": "semaine", "month": "mois", "year": "an"}
CARD_KINDS = ("debit", "credit", "virtuelle", "compte")
CARD_LOOKS = ("sauge", "encre", "argent", "peche", "nuit", "or")
NETWORKS = ("", "visa", "mastercard", "amex", "paypal")
USAGES = ("", "souvent", "parfois", "rare")
ASSET_KINDS = ("crypto", "etf", "action", "autre")
CURRENCIES = ("EUR", "USD", "GBP", "CHF")
FALLBACK_RATES = {"USD": 0.86, "GBP": 1.15, "CHF": 1.07}   # euros for 1, until the first daily rates arrive
RATES_KEY = "finance:rates"
MONTHS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
             "novembre", "décembre")


class FinanceError(ValueError):
    pass


def ensure(db: Database) -> None:
    db.conn.executescript(SCHEMA)


# ---------------------------------------------------------------------- small helpers
def _day(value, what: str = "date") -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise FinanceError(f"{what} invalide (AAAA-MM-JJ)") from None


def _text(value, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _url(value) -> str:
    """Only web links: the page puts them in an <a href>."""
    value = str(value or "").strip()[:500]
    if not value:
        return ""
    if "://" not in value:
        value = f"https://{value}"
    if not re.match(r"^https?://[^\s/]+\.[^\s]+$", value):
        raise FinanceError("lien invalide")
    return value


def _choice(value, allowed, what: str):
    if value not in allowed:
        raise FinanceError(f"{what} : {', '.join(str(a) for a in allowed if a)}")
    return value


def _exists(db: Database, table: str, row_id: int) -> None:
    if db.conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is None:
        raise FinanceError("introuvable")


def _link(db: Database, table: str, row_id) -> int | None:
    if row_id in (None, 0, ""):
        return None
    _exists(db, table, int(row_id))
    return int(row_id)


def add_months(day: date, n: int) -> date:
    """Same day n months later, or the last day of a shorter month (31 January + 1 = 28 February)."""
    index = day.year * 12 + day.month - 1 + n
    year, month = divmod(index, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def fr_day(day: date, today: date | None = None) -> str:
    year = "" if today is None or day.year == today.year else f" {day.year}"
    return f"{'1er' if day.day == 1 else day.day} {MONTHS_FR[day.month - 1]}{year}"


def money(cents: float, currency: str = "EUR") -> str:
    sign = "€" if currency == "EUR" else currency
    return f"{cents / 100:,.2f}".replace(",", " ").replace(".", ",") + f" {sign}"


def rates(db: Database) -> dict:
    """{"day": when the rates were read (None = built-in estimates), "eur": euros for 1 unit of each currency}."""
    saved = json.loads(db.get_state(RATES_KEY) or "{}")
    return {"day": saved.get("day"), "eur": {"EUR": 1.0, **FALLBACK_RATES, **saved.get("eur", {})}}


# ---------------------------------------------------------------------- payments
def occurrence(sub: dict, k: int) -> date:
    anchor = date.fromisoformat(sub["anchor"])
    if sub["unit"] == "week":
        return anchor + timedelta(weeks=k * sub["every"])
    return add_months(anchor, k * sub["every"] * (12 if sub["unit"] == "year" else 1))


def charges(sub: dict, first: date, last: date, today: date) -> list[date]:
    """The payment days between two dates (both included). A stop that was planned but not confirmed once its day
    has come does not count: the service is still charging until the person says otherwise."""
    start = date.fromisoformat(sub["trial_until"] or sub["started"])
    if start > first:
        first = start
    end = date.fromisoformat(sub["end_on"]) if sub["end_on"] else None
    if end and (sub["end_confirmed"] or end > today):
        last = min(last, end - timedelta(days=1))
    if first > last:
        return []
    step = {"week": 7, "month": 30.44, "year": 365.25}[sub["unit"]] * sub["every"]
    k = int((first - date.fromisoformat(sub["anchor"])).days // step) - 1
    out = []
    while (day := occurrence(sub, k)) <= last:
        if day >= first:
            out.append(day)
        k += 1
    return out


def price_on(sub: dict, day: date) -> int:
    """The price in force on a day (prices are sorted by date; the first one also covers what came before)."""
    current = sub["prices"][0]["cents"]
    for p in sub["prices"]:
        if p["since"] <= day.isoformat():
            current = p["cents"]
    return current


def monthly(sub: dict, cents: float) -> float:
    per = {"week": 52 / 12, "month": 1, "year": 1 / 12}[sub["unit"]]
    return cents * per / sub["every"]


def rhythm(sub: dict) -> str:
    n, unit = sub["every"], UNITS[sub["unit"]]
    if n == 1:
        return {"week": "par semaine", "month": "par mois", "year": "par an"}[sub["unit"]]
    return f"tous les {n} {unit if unit == 'mois' else unit + 's'}" if sub["unit"] != "week" else f"toutes les {n} semaines"


# ---------------------------------------------------------------------- reading
def _rows(db: Database) -> list[dict]:
    prices: dict[int, list] = {}
    for r in db.conn.execute("SELECT * FROM fin_prices ORDER BY since"):
        prices.setdefault(r["sub_id"], []).append({"since": r["since"], "cents": r["cents"]})
    return [{**dict(r), "prices": prices.get(r["id"]) or [{"since": r["started"], "cents": 0}]}
            for r in db.conn.execute("SELECT * FROM fin_subs ORDER BY id")]


def state_of(sub: dict, today: date) -> str:
    """active | trial | ending (stop planned) | late (its day came, never confirmed) | ended"""
    if sub["end_on"]:
        if sub["end_on"] > today.isoformat():
            return "ending"
        return "ended" if sub["end_confirmed"] else "late"
    if sub["trial_until"] and sub["trial_until"] > today.isoformat():
        return "trial"
    return "active"


def _public(sub: dict, today: date, fx: dict) -> dict:
    rate = fx[sub["currency"]]
    cents = price_on(sub, today)
    past = charges(sub, date.fromisoformat(sub["started"]), today, today)
    coming = charges(sub, today + timedelta(days=1), add_months(today, 36), today)
    state = state_of(sub, today)
    per_month = monthly(sub, cents) * rate
    # the dates a stop can be set on: the payments that would come if nothing was planned
    free = charges({**sub, "end_on": None}, today + timedelta(days=1), add_months(today, 36), today)
    days = charges(sub, add_months(today.replace(day=1), -6), add_months(today, 12), today)
    end_in = (date.fromisoformat(sub["end_on"]) - today).days if sub["end_on"] else None
    return {**sub, "cents": cents, "rhythm": rhythm(sub), "state": state,
            "month_cents": round(per_month), "year_cents": round(per_month * 12),
            "spent_cents": round(sum(price_on(sub, d) for d in past) * rate), "payments": len(past),
            "last": past[-1].isoformat() if past else None, "next": coming[0].isoformat() if coming else None,
            "stops": [d.isoformat() for d in free], "days": [d.isoformat() for d in days], "end_in": end_in,
            "to_confirm": bool(sub["end_on"] and not sub["end_confirmed"] and end_in <= 2)}


def _months(subs: list[dict], today: date, fx: dict, back: int = 5, ahead: int = 6) -> list[dict]:
    """What subscriptions take each month, by category; `paid` is the part already gone in the current month."""
    out = []
    for n in range(-back, ahead + 1):
        first = add_months(today.replace(day=1), n)
        last = add_months(first, 1) - timedelta(days=1)
        by: dict[str, float] = {}
        paid = 0.0
        for s in subs:
            for d in charges(s, first, last, today):
                value = price_on(s, d) * fx[s["currency"]]
                by[s["category"]] = by.get(s["category"], 0) + value
                paid += value if d <= today else 0
        out.append({"month": f"{first:%Y-%m}", "by": {k: round(v) for k, v in by.items()},
                    "cents": round(sum(by.values())), "paid": round(paid), "ahead": n})
    return out


def _coming(subs: list[dict], today: date, fx: dict, days: int) -> list[dict]:
    out = []
    for s in subs:
        for d in charges(s, today, today + timedelta(days=days), today):
            out.append({"sub": s["id"], "day": d.isoformat(), "in_days": (d - today).days,
                        "cents": round(price_on(s, d) * fx[s["currency"]])})
    return sorted(out, key=lambda c: (c["day"], -c["cents"]))


def _business(db: Database, subs: list[dict], today: date, fx: dict) -> dict:
    """Per project: what was put in (its subscriptions and one-off costs), what came back."""
    moves = [{**dict(r), "eur_cents": round(r["cents"] * fx[r["currency"]])}
             for r in db.conn.execute("SELECT * FROM fin_moves ORDER BY day DESC, id DESC")]
    keys = [f"{add_months(today.replace(day=1), n):%Y-%m}" for n in range(-11, 1)]
    months = {k: {"month": k, "in": 0, "out": 0} for k in keys}
    projects = [dict(r) for r in db.conn.execute("SELECT * FROM fin_projects ORDER BY id")]
    totals = {p["id"]: {"in": 0, "out": 0, "subs": 0} for p in projects}
    for m in moves:
        if m["day"] > today.isoformat():
            continue
        if m["project_id"] in totals:
            totals[m["project_id"]][m["way"]] += m["eur_cents"]
        if m["day"][:7] in months:
            months[m["day"][:7]][m["way"]] += m["eur_cents"]
    for s in subs:
        if s["project_id"] not in totals:
            continue
        for d in charges(s, date.fromisoformat(s["started"]), today, today):
            value = round(price_on(s, d) * fx[s["currency"]])
            totals[s["project_id"]]["out"] += value
            totals[s["project_id"]]["subs"] += value
            if f"{d:%Y-%m}" in months:
                months[f"{d:%Y-%m}"]["out"] += value
    for p in projects:
        t = totals[p["id"]]
        running = [s for s in subs if s["project_id"] == p["id"] and state_of(s, today) != "ended"]
        p.update(earned=t["in"], invested=t["out"], from_subs=t["subs"], net=t["in"] - t["out"],
                 month_cost=round(sum(monthly(s, price_on(s, today)) * fx[s["currency"]] for s in running)),
                 subs=[s["id"] for s in running])
    return {"projects": projects, "moves": moves, "months": list(months.values()),
            "earned": sum(t["in"] for t in totals.values()), "invested": sum(t["out"] for t in totals.values())}


def _position(trades: list[dict], price: float | None) -> dict:
    """Average cost: a sale takes its share of what was paid, the rest keeps the same cost per unit."""
    qty = paid = realised = 0.0
    for t in trades:
        if t["side"] == "buy":
            qty += t["qty"]
            paid += t["qty"] * t["price"] + t["fees"]
        else:
            share = min(1.0, t["qty"] / qty) if qty else 0.0
            realised += t["qty"] * t["price"] - t["fees"] - paid * share
            paid -= paid * share
            qty = max(0.0, qty - t["qty"])
    if qty < 1e-9:
        qty = paid = 0.0
    value = qty * price if price is not None else None
    return {"qty": qty, "paid": round(paid, 2), "average": paid / qty if qty else None, "realised": round(realised, 2),
            "value": None if value is None else round(value, 2),
            "gain": None if value is None or not qty else round(value - paid, 2),
            "gain_pct": None if value is None or not paid else round((value / paid - 1) * 100, 2)}


def _investments(db: Database, today: date) -> dict:
    trades: dict[int, list] = {}
    for r in db.conn.execute("SELECT * FROM fin_trades ORDER BY day, id"):
        trades.setdefault(r["asset_id"], []).append(dict(r))
    first = (today - timedelta(days=365)).isoformat()
    quotes: dict[int, dict] = {}
    for r in db.conn.execute("SELECT * FROM fin_quotes WHERE day >= ? ORDER BY day", (first,)):
        quotes.setdefault(r["asset_id"], {})[r["day"]] = r["price"]
    assets = []
    for r in db.conn.execute("SELECT * FROM fin_assets ORDER BY id"):
        a, mine = dict(r), trades.get(r["id"], [])
        a.update(trades=mine[::-1], **_position(mine, a["price"]),
                 history=[{"day": d, "price": p} for d, p in quotes.get(a["id"], {}).items()])
        assets.append(a)
    held = [a for a in assets if a["qty"]]
    days = sorted({d for a in assets if a["trades"] for d in quotes.get(a["id"], {})})
    line = []
    for d in days:
        value = paid = 0.0
        for a in assets:
            before = [t for t in a["trades"][::-1] if t["day"] <= d]
            known = [p for q, p in quotes.get(a["id"], {}).items() if q <= d]
            if before and known:
                pos = _position(before, known[-1])
                value, paid = value + pos["value"], paid + pos["paid"]
        if paid:
            line.append({"day": d, "value": round(value, 2), "paid": round(paid, 2)})
    priced = [a for a in held if a["value"] is not None]
    return {"assets": assets, "line": line, "value": round(sum(a["value"] for a in priced), 2),
            "paid": round(sum(a["paid"] for a in priced), 2), "unpriced": len(held) - len(priced),
            "realised": round(sum(a["realised"] for a in assets), 2)}


def in_days(n: int) -> str:
    return {0: "aujourd'hui", 1: "demain"}.get(n, f"dans {n} jours")


def _advice(subs: list[dict], cards: list[dict], today: date) -> list[dict]:
    """What is worth a look, found by plain rules (no AI, nothing leaves the server). Most pressing first."""
    out = []
    running = [s for s in subs if s["state"] != "ended"]
    for s in running:
        if s["state"] == "trial" and (left := (date.fromisoformat(s["trial_until"]) - today).days) <= 10:
            out.append({"tone": "warn", "sub": s["id"], "title": f"L'essai {s['name']} finit {in_days(left)}",
                        "text": f"Sans rien faire, tu paies {money(s['cents'], s['currency'])} le {fr_day(date.fromisoformat(s['trial_until']), today)}."})
        elif s["unit"] == "year" and not s["end_on"] and s["next"] and (left := (date.fromisoformat(s["next"]) - today).days) <= 30:
            out.append({"tone": "warn", "sub": s["id"], "title": f"{s['name']} se renouvelle pour un an {in_days(left)}",
                        "text": "C'est le moment de décider si tu le gardes."})
    for c in cards:
        if not c["expires"] or not c["subs"]:
            continue
        year, month = map(int, c["expires"].split("-"))
        left = (add_months(date(year, month, 1), 1) - today).days
        if left <= 60:
            n = len(c["subs"])
            out.append({"tone": "warn", "card": c["id"],
                        "title": f"{c['name']} {'a expiré' if left <= 0 else 'expire bientôt'}",
                        "text": f"{n} abonnement{'s' if n > 1 else ''} à passer sur une autre carte."})
    for s in running:
        if s["usage"] == "rare" and not s["end_on"]:
            out.append({"tone": "idea", "sub": s["id"], "title": f"{s['name']} te sert peu",
                        "text": f"L'arrêter te rendrait {money(s['year_cents'])} par an."})
    for key, label in CATEGORIES.items():
        same = [s for s in running if s["category"] == key and not s["end_on"]]
        if key != "autre" and len(same) >= 3:
            out.append({"tone": "idea", "category": key, "title": f"{len(same)} abonnements en {label}",
                        "text": f"Ensemble, {money(sum(s['month_cents'] for s in same))} par mois. Un seul suffit peut-être."})
    loose = [s for s in running if not s["card_id"]]
    if loose and cards:
        out.append({"tone": "info", "sub": loose[0]["id"], "title": f"{len(loose)} abonnement{'s' if len(loose) > 1 else ''} sans carte",
                    "text": "Dis avec quelle carte tu paies pour savoir quoi changer si elle expire."})
    return out[:6]


def page(db: Database, today: date) -> dict:
    """Everything the Finance page shows; each change sends it back whole (a person has tens of rows, not thousands)."""
    ensure(db)
    known = rates(db)
    fx, rows = known["eur"], _rows(db)
    subs = [_public(s, today, fx) for s in rows]
    running = [s for s in subs if s["state"] not in ("ended", "trial")]
    cards = [dict(r) for r in db.conn.execute("SELECT * FROM fin_cards ORDER BY id")]
    for c in cards:
        mine = [s for s in subs if s["card_id"] == c["id"] and s["state"] != "ended"]
        c.update(subs=[s["id"] for s in mine], month_cents=sum(s["month_cents"] for s in mine if s["state"] != "trial"))
    months = _months(rows, today, fx)
    now = next(m for m in months if m["ahead"] == 0)
    stopped = [s for s in subs if s["state"] == "ended" or s["state"] == "ending" and s["end_confirmed"]]
    return {
        "today": today.isoformat(), "categories": [{"id": k, "label": v} for k, v in CATEGORIES.items()],
        "subs": subs, "cards": cards, "months": months, "coming": _coming(rows, today, fx, 45),
        "totals": {"month": now["cents"], "paid": now["paid"], "left": now["cents"] - now["paid"],
                   "per_month": sum(s["month_cents"] for s in running), "per_year": sum(s["year_cents"] for s in running),
                   "running": len([s for s in subs if s["state"] != "ended"]),
                   "saved_year": sum(s["year_cents"] for s in stopped), "stopped": len(stopped)},
        "confirm": sorted((s["id"] for s in subs if s["to_confirm"]),
                          key=lambda i: next(s["end_on"] for s in subs if s["id"] == i)),
        "advice": _advice(subs, cards, today), "business": _business(db, rows, today, fx),
        "invest": _investments(db, today), "rates": known,
    }


def summary(db: Database, today: date) -> dict:
    """The few figures of the Accueil module."""
    data = page(db, today)
    names = {s["id"]: s for s in data["subs"]}
    return {"today": data["today"], "totals": data["totals"], "months": data["months"],
            "coming": [{**c, "name": names[c["sub"]]["name"], "service": names[c["sub"]]["service"]} for c in data["coming"][:4]],
            "confirm": [{"id": i, "name": names[i]["name"], "end_on": names[i]["end_on"], "end_in": names[i]["end_in"]}
                        for i in data["confirm"]]}


# ---------------------------------------------------------------------- subscriptions: writing
SUB_FIELDS = ("name", "service", "plan", "category", "currency", "unit", "every", "started", "anchor", "trial_until",
              "card_id", "project_id", "url", "manage_url", "account", "usage", "note")


def _clean_sub(db: Database, data: dict) -> dict:
    name = _text(data.get("name"), 60)
    if not name:
        raise FinanceError("donne un nom à l'abonnement")
    started = _day(data.get("started"), "date de début")
    trial = _day(data["trial_until"], "fin de l'essai") if data.get("trial_until") else None
    if trial and trial < started:
        raise FinanceError("l'essai finit avant d'avoir commencé")
    every = int(data.get("every") or 1)
    if not 1 <= every <= 36:
        raise FinanceError("rythme entre 1 et 36")
    return {"name": name, "service": re.sub(r"[^a-z0-9-]", "", str(data.get("service") or "").lower())[:40],
            "plan": _text(data.get("plan"), 60), "category": _choice(data.get("category") or "autre", CATEGORIES, "catégorie"),
            "currency": _choice(data.get("currency") or "EUR", CURRENCIES, "devise"),
            "unit": _choice(data.get("unit") or "month", UNITS, "rythme"), "every": every,
            "started": started.isoformat(), "trial_until": trial.isoformat() if trial else None,
            "anchor": _day(data.get("anchor") or trial or started, "jour de prélèvement").isoformat(),
            "card_id": _link(db, "fin_cards", data.get("card_id")),
            "project_id": _link(db, "fin_projects", data.get("project_id")),
            "url": _url(data.get("url")), "manage_url": _url(data.get("manage_url")),
            "account": _text(data.get("account"), 120), "usage": _choice(data.get("usage") or "", USAGES, "utilisation"),
            "note": str(data.get("note") or "").strip()[:1000]}


def _cents(value) -> int:
    try:
        cents = int(value)
    except (TypeError, ValueError):
        raise FinanceError("montant invalide") from None
    if not 0 <= cents <= 100_000_000:
        raise FinanceError("montant invalide")
    return cents


def add_sub(db: Database, data: dict, now: datetime) -> int:
    ensure(db)
    row, cents = _clean_sub(db, data), _cents(data.get("cents"))
    with db.conn:
        cur = db.conn.execute(
            f"INSERT INTO fin_subs ({', '.join(SUB_FIELDS)}, created_at) VALUES ({', '.join('?' * (len(SUB_FIELDS) + 1))})",
            (*(row[f] for f in SUB_FIELDS), now.isoformat(timespec="seconds")))
        db.conn.execute("INSERT INTO fin_prices (sub_id, since, cents) VALUES (?, ?, ?)", (cur.lastrowid, row["started"], cents))
    return cur.lastrowid


def get_sub(db: Database, sub_id: int) -> dict:
    ensure(db)
    found = next((s for s in _rows(db) if s["id"] == sub_id), None)
    if found is None:
        raise FinanceError("abonnement introuvable")
    return found


def edit_sub(db: Database, sub_id: int, changes: dict, today: date) -> None:
    """`price_since`: the day a new price starts. Without it, a changed amount corrects the current price."""
    sub = get_sub(db, sub_id)
    row = _clean_sub(db, {**sub, **{k: v for k, v in changes.items() if k in SUB_FIELDS}})
    with db.conn:
        db.conn.execute(f"UPDATE fin_subs SET {', '.join(f'{f} = ?' for f in SUB_FIELDS)} WHERE id = ?",
                        (*(row[f] for f in SUB_FIELDS), sub_id))
        if changes.get("cents") is not None:
            cents = _cents(changes["cents"])
            if changes.get("price_since"):
                db.conn.execute("INSERT INTO fin_prices (sub_id, since, cents) VALUES (?, ?, ?) "
                                "ON CONFLICT(sub_id, since) DO UPDATE SET cents = excluded.cents",
                                (sub_id, _day(changes["price_since"]).isoformat(), cents))
            else:
                since = [p["since"] for p in sub["prices"] if p["since"] <= today.isoformat()] or [sub["prices"][0]["since"]]
                db.conn.execute("UPDATE fin_prices SET cents = ? WHERE sub_id = ? AND since = ?", (cents, sub_id, since[-1]))


def delete_sub(db: Database, sub_id: int) -> None:
    ensure(db)
    with db.conn:
        db.conn.execute("DELETE FROM fin_prices WHERE sub_id = ?", (sub_id,))
        db.conn.execute("DELETE FROM fin_subs WHERE id = ?", (sub_id,))


def plan_end(db: Database, sub_id: int, end_on, confirmed: bool, now: datetime) -> None:
    """The person decided to stop: `end_on` is the payment to avoid (any day from the start on)."""
    sub, end = get_sub(db, sub_id), _day(end_on, "date d'arrêt")
    if end.isoformat() < sub["started"]:
        raise FinanceError("l'arrêt est avant le début")
    db.conn.execute("UPDATE fin_subs SET end_on = ?, end_confirmed = ? WHERE id = ?",
                    (end.isoformat(), now.isoformat(timespec="minutes") if confirmed else None, sub_id))


def confirm_end(db: Database, sub_id: int, now: datetime) -> None:
    if not get_sub(db, sub_id)["end_on"]:
        raise FinanceError("aucun arrêt prévu pour cet abonnement")
    db.conn.execute("UPDATE fin_subs SET end_confirmed = ? WHERE id = ?", (now.isoformat(timespec="minutes"), sub_id))


def keep(db: Database, sub_id: int) -> None:
    """Back to a running subscription."""
    get_sub(db, sub_id)
    db.conn.execute("UPDATE fin_subs SET end_on = NULL, end_confirmed = NULL WHERE id = ?", (sub_id,))


def charged_anyway(db: Database, sub_id: int, today: date) -> None:
    """The stop came too late: aim at the next payment, and ask again before it."""
    sub = get_sub(db, sub_id)
    coming = charges({**sub, "end_on": None}, today + timedelta(days=1), add_months(today, 40), today)
    if not coming:
        raise FinanceError("aucun prélèvement à venir")
    db.conn.execute("UPDATE fin_subs SET end_on = ?, end_confirmed = NULL WHERE id = ?", (coming[0].isoformat(), sub_id))


# ---------------------------------------------------------------------- cards, projects, money in and out
def save_card(db: Database, data: dict, now: datetime, card_id: int | None = None) -> int:
    ensure(db)
    last4 = re.sub(r"\D", "", str(data.get("last4") or ""))
    if len(last4) > 4:
        raise FinanceError("seulement les 4 derniers chiffres : le numéro complet ne doit pas être gardé ici")
    expires = str(data.get("expires") or "")
    if expires and not re.match(r"^20\d\d-(0[1-9]|1[0-2])$", expires):
        raise FinanceError("expiration au format AAAA-MM")
    name = _text(data.get("name"), 40)
    if not name:
        raise FinanceError("donne un nom à la carte")
    row = (name, _text(data.get("bank"), 40), _choice(data.get("kind") or "debit", CARD_KINDS, "type"),
           _choice(data.get("network") or "", NETWORKS, "réseau"), last4, expires,
           _choice(data.get("look") or "sauge", CARD_LOOKS, "couleur"))
    if card_id is None:
        return db.conn.execute("INSERT INTO fin_cards (name, bank, kind, network, last4, expires, look, created_at) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*row, now.isoformat(timespec="seconds"))).lastrowid
    _exists(db, "fin_cards", card_id)
    db.conn.execute("UPDATE fin_cards SET name = ?, bank = ?, kind = ?, network = ?, last4 = ?, expires = ?, look = ? "
                    "WHERE id = ?", (*row, card_id))
    return card_id


def _drop(db: Database, table: str, column: str, users: tuple[str, ...], row_id: int) -> None:
    """Remove a row and unlink what pointed to it (foreign keys are not enforced on every connection)."""
    ensure(db)
    with db.conn:
        for user in users:
            db.conn.execute(f"UPDATE {user} SET {column} = NULL WHERE {column} = ?", (row_id,))
        db.conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))


def delete_card(db: Database, card_id: int) -> None:
    _drop(db, "fin_cards", "card_id", ("fin_subs",), card_id)


def delete_project(db: Database, project_id: int) -> None:
    _drop(db, "fin_projects", "project_id", ("fin_subs", "fin_moves"), project_id)


def save_project(db: Database, data: dict, now: datetime, project_id: int | None = None) -> int:
    ensure(db)
    name = _text(data.get("name"), 60)
    if not name:
        raise FinanceError("donne un nom au projet")
    color = str(data.get("color") or "")
    if color and not re.match(r"^#[0-9a-fA-F]{6}$", color):
        raise FinanceError("couleur invalide")
    note = str(data.get("note") or "").strip()[:1000]
    if project_id is None:
        return db.conn.execute("INSERT INTO fin_projects (name, color, note, created_at) VALUES (?, ?, ?, ?)",
                               (name, color, note, now.isoformat(timespec="seconds"))).lastrowid
    _exists(db, "fin_projects", project_id)
    db.conn.execute("UPDATE fin_projects SET name = ?, color = ?, note = ? WHERE id = ?", (name, color, note, project_id))
    return project_id


def save_move(db: Database, data: dict, now: datetime, move_id: int | None = None) -> int:
    ensure(db)
    label, cents = _text(data.get("label"), 80), _cents(data.get("cents"))
    if not label or not cents:
        raise FinanceError("il faut un nom et un montant")
    row = (_link(db, "fin_projects", data.get("project_id")), _choice(data.get("way"), ("in", "out"), "sens"), label,
           _text(data.get("source"), 40), cents, _choice(data.get("currency") or "EUR", CURRENCIES, "devise"),
           _day(data.get("day") or now.date()).isoformat(), str(data.get("note") or "").strip()[:500])
    if move_id is None:
        return db.conn.execute("INSERT INTO fin_moves (project_id, way, label, source, cents, currency, day, note, created_at) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*row, now.isoformat(timespec="seconds"))).lastrowid
    _exists(db, "fin_moves", move_id)
    db.conn.execute("UPDATE fin_moves SET project_id = ?, way = ?, label = ?, source = ?, cents = ?, currency = ?, day = ?, "
                    "note = ? WHERE id = ?", (*row, move_id))
    return move_id


def delete_move(db: Database, move_id: int) -> None:
    ensure(db)
    db.conn.execute("DELETE FROM fin_moves WHERE id = ?", (move_id,))


# ---------------------------------------------------------------------- investments: writing
def add_asset(db: Database, data: dict, now: datetime) -> int:
    """`ref` = its id at the price source; an asset with no trade is simply followed."""
    ensure(db)
    name = _text(data.get("name"), 80)
    if not name:
        raise FinanceError("donne un nom")
    kind, ref = _choice(data.get("kind"), ASSET_KINDS, "type"), _text(data.get("ref"), 80)
    if ref and not re.match(r"^[A-Za-z0-9.^=_-]+$", ref):
        raise FinanceError("symbole invalide")
    if ref and db.conn.execute("SELECT 1 FROM fin_assets WHERE kind = ? AND ref = ?", (kind, ref)).fetchone():
        raise FinanceError(f"tu suis déjà {name}")
    return db.conn.execute("INSERT INTO fin_assets (kind, name, symbol, ref, created_at) VALUES (?, ?, ?, ?, ?)",
                           (kind, name, _text(data.get("symbol"), 20).upper(), ref, now.isoformat(timespec="seconds"))).lastrowid


def set_price(db: Database, asset_id: int, price: float, now: datetime) -> None:
    """A price typed by hand (something no source knows)."""
    ensure(db)
    _exists(db, "fin_assets", asset_id)
    if not 0 <= price < 1e9:
        raise FinanceError("prix invalide")
    with db.conn:
        db.conn.execute("UPDATE fin_assets SET price = ?, change_pct = NULL, price_at = ? WHERE id = ?",
                        (price, now.isoformat(timespec="minutes"), asset_id))
        db.conn.execute("INSERT INTO fin_quotes (asset_id, day, price) VALUES (?, ?, ?) ON CONFLICT(asset_id, day) "
                        "DO UPDATE SET price = excluded.price", (asset_id, now.date().isoformat(), price))


def delete_asset(db: Database, asset_id: int) -> None:
    ensure(db)
    with db.conn:
        for table in ("fin_trades", "fin_quotes"):
            db.conn.execute(f"DELETE FROM {table} WHERE asset_id = ?", (asset_id,))
        db.conn.execute("DELETE FROM fin_assets WHERE id = ?", (asset_id,))


def add_trade(db: Database, asset_id: int, data: dict, now: datetime) -> int:
    """Notes a purchase or a sale already made elsewhere: Eterland never places an order."""
    ensure(db)
    _exists(db, "fin_assets", asset_id)
    side, day = _choice(data.get("side"), ("buy", "sell"), "sens"), _day(data.get("day") or now.date())
    qty, price, fees = float(data.get("qty") or 0), float(data.get("price") or 0), float(data.get("fees") or 0)
    if not (0 < qty < 1e12 and 0 <= price < 1e9 and 0 <= fees < 1e9):
        raise FinanceError("quantité ou prix invalide")
    if side == "sell":
        held = _position([dict(r) for r in db.conn.execute(
            "SELECT * FROM fin_trades WHERE asset_id = ? AND day <= ? ORDER BY day, id", (asset_id, day.isoformat()))], None)["qty"]
        if qty > held + 1e-9:
            raise FinanceError(f"tu n'en avais que {held:g} ce jour-là")
    return db.conn.execute("INSERT INTO fin_trades (asset_id, side, day, qty, price, fees, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (asset_id, side, day.isoformat(), qty, price, fees, now.isoformat(timespec="seconds"))).lastrowid


def delete_trade(db: Database, trade_id: int) -> None:
    ensure(db)
    db.conn.execute("DELETE FROM fin_trades WHERE id = ?", (trade_id,))


# ---------------------------------------------------------------------- notifications
def alerts(db: Database, now: datetime) -> list[dict]:
    """Sent once each, from the chosen hour until midnight (a restart must not lose the last warning)."""
    if not settings.get(db, "notify.subs"):
        return []
    today = now.date()
    if now.time() < time.fromisoformat(settings.get(db, "notify.subs_at")):
        return []
    ensure(db)
    out = []

    def once(sub: dict, what: str, title: str, body: str, urgent: bool = False) -> None:
        key = f"notified:finance:{sub['id']}:{what}"
        if db.get_state(key):
            return
        db.set_state(key, now.isoformat(timespec="minutes"))
        out.append({"title": title, "body": body, "url": f"/#finance?t=abonnements&sub={sub['id']}",
                    "tag": f"finance-{sub['id']}", "urgent": urgent})

    for s in _rows(db):
        price = money(price_on(s, today), s["currency"])
        if s["end_on"] and not s["end_confirmed"]:
            left = (date.fromisoformat(s["end_on"]) - today).days
            if left == 2:
                once(s, f"{s['end_on']}:2", f"{s['name']} s'arrête dans 2 jours",
                     f"As-tu bien résilié ? Sinon {price} partent le {fr_day(date.fromisoformat(s['end_on']), today)}. Touche pour confirmer.")
            elif left in (0, 1):
                once(s, f"{s['end_on']}:{left}", f"🔴 Urgent : résilie {s['name']} {'maintenant' if left == 0 else 'aujourd’hui'}",
                     f"{price} partent {'aujourd’hui' if left == 0 else 'demain'} et tu n'as pas confirmé la résiliation.", urgent=True)
        elif not s["end_on"] and s["trial_until"] and (date.fromisoformat(s["trial_until"]) - today).days == 2:
            once(s, f"trial:{s['trial_until']}", f"L'essai {s['name']} finit dans 2 jours",
                 f"Garde-le ou résilie : {price} partent le {fr_day(date.fromisoformat(s['trial_until']), today)}.")
        elif not s["end_on"] and s["unit"] == "year" and settings.get(db, "notify.renewals") \
                and (due := charges(s, today + timedelta(days=7), today + timedelta(days=7), today)):
            once(s, f"renew:{due[0]}", f"{s['name']} se renouvelle dans 7 jours",
                 f"{price} pour un an, le {fr_day(due[0], today)}. Tu le gardes ?")
    return out

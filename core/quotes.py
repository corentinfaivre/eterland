"""Prices for the Finance page: one adapter per kind of asset, all free and without a key.

- crypto: CoinGecko's public API (about 5 calls a minute; its data must be credited, the page does it)
- ETFs and shares: the chart feed of Yahoo Finance. It is not an official API: it can change or stop, and then the
  price typed by hand takes over.
- currencies: the European Central Bank's daily rates, through frankfurter.dev

Nothing personal is sent: only the symbols followed. Network calls never hold the database lock: `fetch` reads,
`store` writes. Prices are kept in euros, past ones converted at today's rate."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone

import httpx

from . import finance
from .db import Database

log = logging.getLogger(__name__)
COINGECKO = "https://api.coingecko.com/api/v3"
YAHOO = "https://query1.finance.yahoo.com"
ECB = "https://api.frankfurter.dev/v1/latest"
FRESH = timedelta(minutes=10)
YAHOO_KINDS = {"ETF": "etf", "MUTUALFUND": "etf", "EQUITY": "action", "INDEX": "autre", "CRYPTOCURRENCY": None}


def client(transport=None) -> httpx.Client:
    return httpx.Client(timeout=12, transport=transport, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})


def _get(http: httpx.Client, url: str, **params) -> dict:
    response = http.get(url, params=params)
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------- adapters
def _day(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()


def crypto(http: httpx.Client, assets: list[dict]) -> dict[int, dict]:
    """One call for every price; one more per coin whose past is missing."""
    data = _get(http, f"{COINGECKO}/simple/price", ids=",".join(a["ref"] for a in assets), vs_currencies="eur",
                include_24hr_change="true")
    out = {}
    for a in assets:
        found = data.get(a["ref"]) or {}
        if found.get("eur") is None:
            continue
        out[a["id"]] = {"price": float(found["eur"]), "change": found.get("eur_24h_change"), "history": []}
        if a["stale"]:
            try:
                past = _get(http, f"{COINGECKO}/coins/{a['ref']}/market_chart", vs_currency="eur", days=365, interval="daily")
                out[a["id"]]["history"] = [(_day(t / 1000), float(p)) for t, p in past.get("prices", [])]
            except (httpx.HTTPError, ValueError, KeyError) as exc:       # the price itself is still good
                log.info("coingecko history %s: %s", a["ref"], type(exc).__name__)
    return out


def listed(http: httpx.Client, asset: dict, fx: dict) -> dict | None:
    data = _get(http, f"{YAHOO}/v8/finance/chart/{asset['ref']}", range="1y" if asset["stale"] else "5d", interval="1d")
    result = ((data.get("chart") or {}).get("result") or [None])[0]
    if not result or result["meta"].get("regularMarketPrice") is None:
        return None
    currency = result["meta"].get("currency") or "EUR"
    rate = fx["GBP"] / 100 if currency == "GBp" else fx.get(currency)     # London quotes in pence
    if rate is None:
        return None
    closes = [(_day(t), c * rate) for t, c in zip(result.get("timestamp") or [],
              ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []) if c is not None]
    price = float(result["meta"]["regularMarketPrice"]) * rate
    today = _day(result["meta"].get("regularMarketTime") or datetime.now(timezone.utc).timestamp())
    before = [c for d, c in closes if d < today]
    return {"price": price, "change": (price / before[-1] - 1) * 100 if before and before[-1] else None, "history": closes}


def search(http: httpx.Client, text: str) -> list[dict]:
    """Coins, ETFs and shares whose name or symbol match. One source failing does not hide the other."""
    out = []
    try:
        for q in _get(http, f"{YAHOO}/v1/finance/search", q=text, quotesCount=8, newsCount=0).get("quotes", []):
            kind = YAHOO_KINDS.get(q.get("quoteType"))
            if kind and q.get("symbol"):
                out.append({"kind": kind, "ref": q["symbol"], "symbol": q["symbol"],
                            "name": q.get("longname") or q.get("shortname") or q["symbol"], "place": q.get("exchDisp") or ""})
    except (httpx.HTTPError, ValueError) as exc:
        log.info("yahoo search: %s", type(exc).__name__)
    try:
        for c in _get(http, f"{COINGECKO}/search", query=text).get("coins", [])[:5]:
            out.append({"kind": "crypto", "ref": c["id"], "symbol": c.get("symbol", ""), "name": c["name"], "place": "Crypto"})
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.info("coingecko search: %s", type(exc).__name__)
    wanted = text.strip().lower()
    return sorted(out, key=lambda a: wanted not in (a["name"].lower(), a["symbol"].lower()))      # exact matches first


# ---------------------------------------------------------------------- refresh
def due(db: Database, now: datetime) -> dict:
    """What is worth asking for now: prices older than ten minutes, and the day's exchange rates."""
    finance.ensure(db)
    old = (now.date() - timedelta(days=4)).isoformat()
    # the past is asked for again when it is missing: a source may refuse it (too many calls) while giving the price
    known = {r["asset_id"] for r in db.conn.execute(
        "SELECT asset_id FROM fin_quotes GROUP BY asset_id HAVING max(day) >= ? AND count(*) >= 10", (old,))}
    assets = [{"id": r["id"], "kind": r["kind"], "ref": r["ref"], "stale": r["id"] not in known}
              for r in db.conn.execute("SELECT * FROM fin_assets WHERE ref != ''")
              if not r["price_at"] or datetime.fromisoformat(r["price_at"]) <= now - FRESH]
    money = finance.rates(db)
    return {"assets": assets, "rates": money["day"] != now.date().isoformat(), "fx": money["eur"]}


def fetch(want: dict, transport=None) -> dict:
    """The network part, without the database. A source that fails is left out: the last known price stays."""
    out: dict = {"prices": {}, "rates": None, "failed": []}
    if not want["assets"] and not want["rates"]:
        return out
    with client(transport) as http:
        fx = want["fx"]
        if want["rates"]:
            try:
                per_euro = _get(http, ECB, base="EUR", symbols="USD,GBP,CHF")["rates"]
                out["rates"] = {k: round(1 / v, 6) for k, v in per_euro.items() if v}
                fx = {**fx, **out["rates"]}
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                log.info("exchange rates: %s", type(exc).__name__)
                out["failed"].append("taux de change")
        coins = [a for a in want["assets"] if a["kind"] == "crypto"]
        if coins:
            try:
                out["prices"].update(crypto(http, coins))
            except (httpx.HTTPError, ValueError) as exc:
                log.info("coingecko: %s", type(exc).__name__)
                out["failed"].append("CoinGecko")
        for a in (a for a in want["assets"] if a["kind"] != "crypto"):
            try:
                if (found := listed(http, a, fx)) is not None:
                    out["prices"][a["id"]] = found
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                log.info("yahoo %s: %s", a["ref"], type(exc).__name__)
                if "Yahoo Finance" not in out["failed"]:
                    out["failed"].append("Yahoo Finance")
    return out


def store(db: Database, got: dict, now: datetime) -> None:
    today = now.date().isoformat()
    if got["rates"]:
        db.set_state(finance.RATES_KEY, json.dumps({"day": today, "eur": got["rates"]}))
    first = (date.fromisoformat(today) - timedelta(days=370)).isoformat()
    with db.conn:
        for asset_id, q in got["prices"].items():
            if db.conn.execute("SELECT 1 FROM fin_assets WHERE id = ?", (asset_id,)).fetchone() is None:
                continue                                    # removed while the network answered
            db.conn.execute("UPDATE fin_assets SET price = ?, change_pct = ?, price_at = ? WHERE id = ?",
                            (q["price"], q["change"], now.isoformat(timespec="minutes"), asset_id))
            db.conn.executemany("INSERT INTO fin_quotes (asset_id, day, price) VALUES (?, ?, ?) ON CONFLICT(asset_id, day) "
                                "DO UPDATE SET price = excluded.price",
                                [(asset_id, d, p) for d, p in [*q["history"], (today, q["price"])] if d >= first])

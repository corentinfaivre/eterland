"""Page Finance: payment days, stopping a subscription and its reminders, business, investments, prices, Joseph."""
import asyncio
import json
from datetime import date, datetime, timedelta

import httpx
import pytest

from core import finance, quotes, settings
from core.db import Database
from server.finance import FinanceService
from server.joseph import JosephClient

NOW = datetime(2026, 12, 23, 10, 0)
TODAY = NOW.date()


@pytest.fixture
def db(tmp_path):
    base = Database(tmp_path / "e.db")
    finance.ensure(base)
    return base


def sub(db, **more):
    return finance.add_sub(db, {"name": "Studio Pro", "cents": 1000, "started": "2026-09-12", **more}, NOW)


def shown(db, sub_id, today=TODAY):
    return next(s for s in finance.page(db, today)["subs"] if s["id"] == sub_id)


def test_payment_days_follow_the_calendar(db):
    s = finance.get_sub(db, sub(db, started="2026-10-31"))
    days = finance.charges(s, date(2026, 10, 1), date(2027, 3, 31), TODAY)
    assert [d.isoformat() for d in days] == ["2026-10-31", "2026-11-30", "2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31"]
    weekly = finance.get_sub(db, sub(db, started="2026-12-01", unit="week", every=2))
    assert [d.day for d in finance.charges(weekly, date(2026, 12, 1), date(2026, 12, 31), TODAY)] == [1, 15, 29]
    leap = finance.get_sub(db, sub(db, started="2024-02-29", unit="year"))
    assert [d.isoformat() for d in finance.charges(leap, date(2025, 1, 1), date(2028, 12, 31), TODAY)] == \
        ["2025-02-28", "2026-02-28", "2027-02-28", "2028-02-29"]


def test_anchor_may_be_any_payment_day(db):
    s = finance.get_sub(db, sub(db, started="2026-09-03", anchor="2027-01-12"))
    assert [d.isoformat() for d in finance.charges(s, date(2026, 1, 1), date(2027, 1, 31), TODAY)] == \
        ["2026-09-12", "2026-10-12", "2026-11-12", "2026-12-12", "2027-01-12"]


def test_totals_prices_and_currencies(db):
    a = sub(db)                                                            # 10 € a month since September: 4 payments
    b = sub(db, name="Domaine", cents=1200, unit="year", started="2026-03-01")
    c = sub(db, name="Cloud", cents=1000, currency="USD", started="2026-12-01")
    finance.edit_sub(db, a, {"cents": 1500, "price_since": "2026-12-01"}, TODAY)
    data = finance.page(db, TODAY)
    assert shown(db, a)["spent_cents"] == 3 * 1000 + 1500 and shown(db, a)["cents"] == 1500
    assert shown(db, b)["month_cents"] == 100 and shown(db, b)["next"] == "2027-03-01"
    assert shown(db, c)["month_cents"] == 860                              # built-in rate until the first refresh
    assert data["totals"]["per_month"] == 1500 + 100 + 860
    assert data["totals"]["month"] == 1500 + 860 and data["totals"]["left"] == 0
    finance.edit_sub(db, a, {"cents": 1400}, TODAY)                        # a correction, not a new price
    assert [p["cents"] for p in shown(db, a)["prices"]] == [1000, 1400]


def test_a_free_trial_costs_nothing_before_its_end(db):
    s = sub(db, started="2026-12-20", trial_until="2026-12-27")
    view = shown(db, s)
    assert view["state"] == "trial" and view["next"] == "2026-12-27" and view["spent_cents"] == 0
    assert finance.page(db, TODAY)["totals"]["per_month"] == 0
    assert "finit dans 4 jours" in finance.page(db, TODAY)["advice"][0]["title"]


def test_stop_then_confirm(db):
    s = sub(db)
    assert shown(db, s)["stops"][:2] == ["2027-01-12", "2027-02-12"]
    finance.plan_end(db, s, "2027-02-12", False, NOW)
    view = shown(db, s)
    assert view["state"] == "ending" and view["next"] == "2027-01-12"
    assert [m["cents"] for m in finance.page(db, TODAY)["months"] if m["ahead"] >= 0][:4] == [1000, 1000, 0, 0]
    # its day came and nothing was confirmed: the money is still leaving
    late = shown(db, s, date(2027, 2, 13))
    assert late["state"] == "late" and late["to_confirm"] and late["last"] == "2027-02-12"
    finance.charged_anyway(db, s, date(2027, 2, 13))
    assert shown(db, s, date(2027, 2, 13))["end_on"] == "2027-03-12"
    finance.confirm_end(db, s, NOW)
    after = finance.page(db, date(2027, 3, 13))
    assert after["subs"][0]["state"] == "ended" and after["totals"]["saved_year"] == 12000 and after["confirm"] == []
    finance.keep(db, s)
    assert shown(db, s)["state"] == "active"


def test_reminders_two_days_before_then_urgent(db):
    s = sub(db)
    finance.plan_end(db, s, "2027-01-12", False, NOW)
    at = lambda day, hour=9: finance.alerts(db, datetime(2027, 1, day, hour, 0))  # noqa: E731
    assert at(9) == [] and at(10, 8) == []                                 # too early in the day
    first = at(10)
    assert len(first) == 1 and not first[0]["urgent"] and f"sub={s}" in first[0]["url"]
    assert at(10, 11) == []                                                # once
    urgent = at(11, 22)                                                    # the server was off all day: still sent
    assert urgent[0]["urgent"] and "demain" in urgent[0]["body"] and "10,00 €" in urgent[0]["body"]
    assert at(12)[0]["urgent"] and at(13) == []


def test_no_urgent_reminder_once_confirmed_or_switched_off(db):
    s = sub(db)
    finance.plan_end(db, s, "2027-01-12", False, NOW)
    finance.alerts(db, datetime(2027, 1, 10, 9))
    finance.confirm_end(db, s, NOW)
    assert finance.alerts(db, datetime(2027, 1, 11, 9)) == []
    finance.keep(db, s)
    finance.plan_end(db, s, "2027-02-12", False, NOW)
    settings.put(db, "notify.subs", False, NOW)
    assert finance.alerts(db, datetime(2027, 2, 11, 9)) == []


def test_trial_and_yearly_reminders(db):
    sub(db, name="Essai", started="2026-12-20", trial_until="2026-12-27")
    sub(db, name="Domaine", unit="year", started="2026-01-01")
    assert [a["title"] for a in finance.alerts(db, datetime(2026, 12, 25, 9))] == \
        ["L'essai Essai finit dans 2 jours", "Domaine se renouvelle dans 7 jours"]


def test_cards_never_keep_a_full_number(db):
    with pytest.raises(finance.FinanceError):
        finance.save_card(db, {"name": "Perso", "last4": "4242424242424242"}, NOW)
    card = finance.save_card(db, {"name": "Perso", "last4": "4242", "expires": "2027-01"}, NOW)
    s = sub(db, card_id=card)
    data = finance.page(db, TODAY)
    assert data["cards"][0]["month_cents"] == 1000 and any(a.get("card") == card for a in data["advice"])
    finance.delete_card(db, card)
    assert shown(db, s)["card_id"] is None


def test_links_are_web_links(db):
    assert shown(db, sub(db, url="exemple.com/compte"))["url"] == "https://exemple.com/compte"
    for bad in ("javascript:alert(1)", "javascript://x.com/%0aalert(1)", "file:///etc/passwd"):
        with pytest.raises(finance.FinanceError):
            sub(db, url=bad)


def test_business_counts_its_subscriptions(db):
    p = finance.save_project(db, {"name": "Chaîne"}, NOW)
    sub(db, project_id=p)
    finance.save_move(db, {"way": "out", "label": "Micro", "cents": 5900, "project_id": p, "day": "2026-11-02"}, NOW)
    finance.save_move(db, {"way": "in", "label": "Vente", "cents": 2000, "currency": "USD", "project_id": p, "day": "2026-12-10"}, NOW)
    finance.save_move(db, {"way": "in", "label": "Prévu", "cents": 9900, "project_id": p, "day": "2027-01-10"}, NOW)
    b = finance.page(db, TODAY)["business"]
    assert b["projects"][0]["invested"] == 5900 + 4000 and b["projects"][0]["earned"] == 1720
    assert b["projects"][0]["month_cost"] == 1000
    assert b["months"][-1] == {"month": "2026-12", "in": 1720, "out": 1000} and b["months"][-2]["out"] == 6900
    finance.delete_project(db, p)
    assert finance.page(db, TODAY)["business"]["moves"][0]["project_id"] is None


def test_positions_use_the_average_cost(db):
    a = finance.add_asset(db, {"kind": "etf", "name": "Monde", "symbol": "cw8"}, NOW)
    finance.add_trade(db, a, {"side": "buy", "qty": 2, "price": 100, "fees": 2, "day": "2026-10-01"}, NOW)
    finance.add_trade(db, a, {"side": "buy", "qty": 2, "price": 120, "day": "2026-11-01"}, NOW)
    finance.add_trade(db, a, {"side": "sell", "qty": 1, "price": 130, "day": "2026-12-01"}, NOW)
    finance.set_price(db, a, 140, NOW)
    got = finance.page(db, TODAY)["invest"]
    pos = got["assets"][0]
    assert pos["qty"] == 3 and pos["average"] == pytest.approx(110.5) and pos["realised"] == 19.5
    assert pos["value"] == 420 and pos["gain"] == 88.5 and got["line"][-1] == {"day": "2026-12-23", "value": 420, "paid": 331.5}
    with pytest.raises(finance.FinanceError):
        finance.add_trade(db, a, {"side": "sell", "qty": 5, "price": 130}, NOW)


def sources(request: httpx.Request) -> httpx.Response:
    path, noon = request.url.path, datetime(2026, 12, 22, 12).timestamp()
    if path.endswith("/latest"):
        return httpx.Response(200, json={"rates": {"USD": 1.25, "GBP": 0.8, "CHF": 1.0}})
    if path.endswith("/simple/price"):
        return httpx.Response(200, json={"bitcoin": {"eur": 80000, "eur_24h_change": -1.5}})
    if path.endswith("/market_chart"):
        return httpx.Response(429)
    if "/chart/" in path:
        currency = "GBp" if path.endswith(".L") else "USD"
        return httpx.Response(200, json={"chart": {"result": [{
            "meta": {"regularMarketPrice": 110, "currency": currency, "regularMarketTime": noon + 86400},
            "timestamp": [noon, noon + 86400], "indicators": {"quote": [{"close": [100, None]}]}}]}})
    return httpx.Response(503)


def test_prices_come_in_euros_and_a_broken_source_is_left_out(db):
    btc = finance.add_asset(db, {"kind": "crypto", "name": "Bitcoin", "ref": "bitcoin"}, NOW)
    us = finance.add_asset(db, {"kind": "action", "name": "Apple", "ref": "AAPL"}, NOW)
    uk = finance.add_asset(db, {"kind": "etf", "name": "World", "ref": "SWDA.L"}, NOW)
    quotes.store(db, quotes.fetch(quotes.due(db, NOW), httpx.MockTransport(sources)), NOW)
    got = {a["id"]: a for a in finance.page(db, TODAY)["invest"]["assets"]}
    assert got[btc]["price"] == 80000 and got[btc]["change_pct"] == -1.5
    assert got[us]["price"] == pytest.approx(88) and got[us]["change_pct"] == pytest.approx(10)
    assert got[uk]["price"] == pytest.approx(1.375)                        # pence
    assert quotes.due(db, NOW + timedelta(minutes=5)) | {"fx": None} == {"assets": [], "rates": False, "fx": None}
    down = quotes.fetch(quotes.due(db, NOW + timedelta(hours=1)), httpx.MockTransport(lambda r: httpx.Response(500)))
    assert down["prices"] == {} and set(down["failed"]) == {"CoinGecko", "Yahoo Finance"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    import tests.test_nutrition as tn
    return tn.api.__wrapped__(tmp_path, monkeypatch)[0]


def test_api_round_trip(client):
    made = client.post("/api/finance/subs", json={"name": "Musique", "cents": 1214, "started": "2026-10-14"}).json()
    assert made["totals"]["per_month"] == 1214 and made["subs"][0]["next"] == "2026-12-14"
    ended = client.post(f"/api/finance/subs/{made['made']}/end", json={"end_on": "2026-12-14"}).json()
    assert ended["confirm"] == [made["made"]]                              # two days left (the test clock says 12/12)
    assert client.get("/api/finance/summary").json()["confirm"][0]["end_in"] == 2
    assert client.post(f"/api/finance/subs/{made['made']}/confirm").json()["confirm"] == []
    assert client.post("/api/finance/subs", json={"name": "x", "cents": 1, "started": "hier"}).status_code == 422
    assert client.post("/api/finance/subs/99/confirm").status_code == 422
    assert client.post("/api/finance/cards", json={"name": "Perso", "last4": "42424242"}).status_code == 422
    client.post("/api/logout")
    assert client.get("/api/finance").status_code == 401


class FakeJoseph:
    def __init__(self, text):
        self.text, self.brief = text, None

    async def stream(self, text, brief, day):
        self.brief = brief
        yield {"type": "tool", "name": "WebSearch"}
        yield {"type": "delta", "text": self.text}


def test_joseph_notes_only_what_is_on_his_list(tmp_path):
    from core.home import EXAMPLE_HOME
    from server.life import LifeService
    life = LifeService(Database(tmp_path / "e.db"), EXAMPLE_HOME / "config", clock=lambda: NOW)
    s = sub(life.db, note="mot de passe : hunter2", account="alex@exemple.fr") if finance.ensure(life.db) is None else 0
    asked = [{"do": "add_sub", "name": "Musique", "cents": 1214}, {"do": "stop_sub", "id": s, "end_on": "2027-01-12"},
             {"do": "delete_sub", "id": s}, {"do": "add_move", "way": "in"}]
    joseph = FakeJoseph(f"Je note.\n```actions\n{json.dumps(asked)}\n```")
    service = FinanceService(life, joseph=joseph)

    async def talk():
        return [e async for e in service.chat("ajoute")]

    text = asyncio.run(talk())[-1]["text"]
    assert "```" not in text and text.count("✓") == 2 and text.count("✗") == 2
    assert {x["name"]: x["state"] for x in service.page()["subs"]} == {"Studio Pro": "ending", "Musique": "active"}
    assert "hunter2" not in json.dumps(joseph.brief) and "alex@" not in json.dumps(joseph.brief)


def test_joseph_only_has_web_search():
    cmd = JosephClient(binary="claude").command("")
    assert cmd[cmd.index("--tools") + 1] == "WebSearch" and cmd[cmd.index("--allowedTools") + 1] == "WebSearch"
    assert "--append-system-prompt-file" in cmd


def test_a_missing_past_is_asked_again(db):
    from core import quotes
    now = datetime(2026, 12, 23, 10)
    coin = finance.add_asset(db, {"kind": "crypto", "name": "Bitcoin", "ref": "bitcoin"}, now)
    finance.set_price(db, coin, 100, now)
    later = datetime(2026, 12, 23, 11)
    assert quotes.due(db, later)["assets"][0]["stale"]
    for k in range(1, 12):
        db.conn.execute("INSERT INTO fin_quotes (asset_id, day, price) VALUES (?, ?, 1)", (coin, f"2026-12-{k:02d}"))
    assert not quotes.due(db, later)["assets"][0]["stale"]

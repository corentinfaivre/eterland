"""Web Push (VAPID keys, subscriptions, sending) and the 21:30 / Sunday check-ins started by the web app."""
import asyncio
import json
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.auth import PasswordFile
from server.checkins import CHECKINS, PARIS, Checkins, due
from server.coach import CoachClient
from server.push import Push
from server.store import WebStore

APPLE = "https://web.push.apple.com/QAbc123"


class Gone(Exception):
    def __init__(self, status):
        self.response = type("R", (), {"status_code": status})()


@pytest.fixture
def store(tmp_path):
    return WebStore(tmp_path / "db.sqlite")


def test_vapid_key_created_once_and_private(store, tmp_path):
    key = tmp_path / "vapid.pem"
    first = Push(store, key, "https://x.dev")
    assert oct(key.stat().st_mode & 0o777) == "0o600"
    assert len(first.public_key) == 87                       # 65-byte uncompressed point, base64url
    assert Push(store, key, "https://x.dev").public_key == first.public_key


def test_only_real_push_services(store, tmp_path):
    push = Push(store, tmp_path / "k.pem", "https://x.dev")
    push.subscribe(APPLE, "p", "a")
    for bad in ("http://web.push.apple.com/x", "https://evil.example/x", "https://web.push.apple.com.evil.io/x",
                "https://127.0.0.1/x"):
        with pytest.raises(ValueError):
            push.subscribe(bad, "p", "a")
    assert push.count() == 1


def test_notify_sends_and_drops_gone_devices(store, tmp_path):
    calls = []

    def sender(**kwargs):
        calls.append(kwargs)
        if "gone" in kwargs["subscription_info"]["endpoint"]:
            raise Gone(410)

    push = Push(store, tmp_path / "k.pem", "https://eterland.example.dev", sender=sender)
    push.subscribe(APPLE, "p", "a")
    push.subscribe("https://web.push.apple.com/gone", "p", "a")
    assert push.notify("📋 Bilan du soir", "Petit-déj comme d'habitude ?", "/#coach") == 1
    assert push.count() == 1
    payload = json.loads(calls[0]["data"])
    assert payload == {"title": "📋 Bilan du soir", "body": "Petit-déj comme d'habitude ?", "url": "/#coach",
                       "tag": "eterland"}
    assert calls[0]["vapid_claims"] == {"sub": "https://eterland.example.dev"}


def test_real_pywebpush_encrypts_and_signs(store, tmp_path):
    """The real library with our key object: encrypted body + VAPID header, to a fake push service."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from py_vapid import b64urlencode
    from pywebpush import webpush
    import os

    device = ec.generate_private_key(ec.SECP256R1())
    p256dh = b64urlencode(device.public_key().public_bytes(serialization.Encoding.X962,
                                                           serialization.PublicFormat.UncompressedPoint))
    seen = []

    class Session:
        def post(self, url, data=None, headers=None, timeout=None):
            seen.append((url, data, headers))
            return type("R", (), {"status_code": 201, "text": "", "ok": True, "headers": {}})()

    def sender(**kwargs):
        return webpush(requests_session=Session(), **kwargs)

    push = Push(store, tmp_path / "k.pem", "https://x.dev", sender=sender)
    push.subscribe(APPLE, p256dh, b64urlencode(os.urandom(16)))
    assert push.notify("t", "secret body") == 1
    url, body, headers = seen[0]
    assert url == APPLE and b"secret body" not in body
    assert headers["content-encoding"] == "aes128gcm"
    assert headers["authorization"].startswith("vapid t=")


def test_no_subject_no_push(store, tmp_path):
    push = Push(store, tmp_path / "k.pem", "", sender=lambda **k: pytest.fail("sent"))
    push.subscribe(APPLE, "p", "a")
    assert push.notify("t", "b") == 0


def test_push_api(store, tmp_path):
    passwords = PasswordFile(tmp_path / "auth.json")
    passwords.set("correct horse battery")
    sent = []
    push = Push(store, tmp_path / "k.pem", "https://x.dev", sender=lambda **k: sent.append(k))
    client = TestClient(create_app(store, passwords, CoachClient(key="k"), dist=tmp_path, push=push),
                        base_url="https://testserver")
    assert client.get("/api/push/key").status_code == 401
    client.post("/api/login", json={"password": "correct horse battery"})
    assert client.get("/api/push/key").json()["key"] == push.public_key
    body = {"endpoint": APPLE, "keys": {"p256dh": "p", "auth": "a"}}
    assert client.post("/api/push/subscribe", json=body).status_code == 200
    assert client.post("/api/push/subscribe", json={**body, "endpoint": "https://evil.example/x"}).status_code == 422
    assert client.post("/api/push/test").json() == {"sent": 1}
    assert client.post("/api/push/unsubscribe", json={"endpoint": APPLE}).status_code == 200
    assert push.count() == 0


# ---------------------------------------------------------------------- check-ins
def at(day: int, hhmm: str) -> datetime:
    hour, minute = map(int, hhmm.split(":"))
    return datetime(2026, 12, day, hour, minute, tzinfo=PARIS)   # 14/12/2026 = Monday, 20/12 = Sunday


def test_due_window():
    evening, weekly = CHECKINS
    assert not due(evening, at(14, "21:29"), None)
    assert due(evening, at(14, "21:30"), None)
    assert due(evening, at(14, "23:00"), None)                    # restarted late: still runs
    assert not due(evening, at(14, "23:31"), None)                # too late: skipped
    assert not due(evening, at(14, "21:40"), "2026-12-14")        # already done today
    assert not due(weekly, at(14, "19:00"), None)                 # Monday
    assert due(weekly, at(20, "19:00"), None)                     # Sunday


def test_checkin_runs_coach_once_and_notifies(store, tmp_path):
    prompts = []

    def handler(request):
        prompts.append((json.loads(request.content)["messages"][0]["content"],
                        request.headers["x-hermes-session-id"]))
        return httpx.Response(200, content=b'data: {"choices": [{"delta": {"content": "Petit-dej comme d\'habitude ?"}}]}'
                                            b"\n\ndata: [DONE]\n\n")

    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(handler))
    pushed = []
    push = Push(store, tmp_path / "k.pem", "https://x.dev", sender=lambda **k: pushed.append(json.loads(k["data"])))
    push.subscribe(APPLE, "p", "a")
    checkins = Checkins(store, coach, push)
    assert asyncio.run(checkins.tick(at(14, "21:30"))) == ["evening"]
    assert asyncio.run(checkins.tick(at(14, "21:31"))) == []
    assert "eterland-evening-review" in prompts[0][0] and prompts[0][1] == "eterland-web-2026-12-14"
    assert [m["content"] for m in store.messages("coach")] == ["Petit-dej comme d'habitude ?"]
    assert pushed == [{"title": "📋 Bilan du soir", "body": "Petit-dej comme d'habitude ?", "url": "/#coach",
                       "tag": "evening"}]


def test_checkin_failure_still_tells_him(store, tmp_path):
    def down(request):
        raise httpx.ConnectError("refused")
    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(down))
    pushed = []
    push = Push(store, tmp_path / "k.pem", "https://x.dev", sender=lambda **k: pushed.append(json.loads(k["data"])))
    push.subscribe(APPLE, "p", "a")
    asyncio.run(Checkins(store, coach, push).tick(at(14, "21:30")))
    assert "pas pu" in pushed[0]["body"]

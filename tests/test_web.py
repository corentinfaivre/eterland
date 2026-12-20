"""Web app: login, sessions, CSRF guard, Coach chat through the Hermes API (faked)."""
import json
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.auth import MAX_FAILURES, PasswordFile, Throttle
from server.coach import PARIS, CoachClient, session_id
from server.store import WebStore

PASSWORD = "correct horse battery"


def hermes_transport(seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        chunks = [
            'event: hermes.tool.progress\ndata: {"tool": "get_day"}\n\n',
            'data: {"choices": [{"delta": {"content": "Salut "}}]}\n\n',
            'data: {"choices": [{"delta": {"content": "Alex"}}]}\n\n',
            "data: [DONE]\n\n",
        ]
        return httpx.Response(200, content="".join(chunks).encode(),
                              headers={"content-type": "text/event-stream"})
    return httpx.MockTransport(handler)


@pytest.fixture
def env(tmp_path):
    store = WebStore(tmp_path / "db.sqlite")
    passwords = PasswordFile(tmp_path / "web_auth.json")
    passwords.set(PASSWORD)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    seen: list = []
    coach = CoachClient(base_url="http://hermes", key="k", transport=hermes_transport(seen))
    client = TestClient(create_app(store, passwords, coach, dist=dist), base_url="https://testserver")
    return client, store, seen


def login(client):
    return client.post("/api/login", json={"password": PASSWORD})


def test_password_file_is_private_and_hashed(tmp_path):
    path = tmp_path / "web_auth.json"
    PasswordFile(path).set(PASSWORD)
    assert PASSWORD not in path.read_text()
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert PasswordFile(path).verify(PASSWORD)
    assert not PasswordFile(path).verify("wrong")
    assert not PasswordFile(tmp_path / "missing.json").verify(PASSWORD)


def test_login_sets_strict_cookie_and_unlocks_api(env):
    client, _, _ = env
    assert client.get("/api/chat/coach").status_code == 401
    response = login(client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
    assert client.get("/api/me").json()["logged_in"] is True
    assert client.get("/api/chat/coach").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/chat/coach").status_code == 401


def test_wrong_password_then_lockout(env, caplog):
    client, _, _ = env
    for _ in range(MAX_FAILURES):
        assert client.post("/api/login", json={"password": "nope"}).status_code == 401
    assert login(client).status_code == 429   # even the right one, while locked
    assert "web login failed ip=testclient" in caplog.text


def test_throttle_is_per_ip_and_reopens():
    now = [0.0]
    throttle = Throttle(clock=lambda: now[0])
    for _ in range(MAX_FAILURES):
        throttle.fail("1.2.3.4")
    assert throttle.locked("1.2.3.4") > 0
    assert throttle.locked("5.6.7.8") == 0      # an attacker cannot lock Alex out
    now[0] += 3600
    assert throttle.locked("1.2.3.4") == 0


def test_cross_origin_post_refused(env):
    client, _, _ = env
    response = client.post("/api/login", json={"password": PASSWORD}, headers={"origin": "https://evil.example"})
    assert response.status_code == 403
    assert client.post("/api/login", json={"password": PASSWORD},
                       headers={"origin": "https://testserver"}).status_code == 200


def test_security_headers_and_spa_fallback(env):
    client, _, _ = env
    response = client.get("/coach")
    assert response.text == "<html>app</html>"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert client.get("/../../etc/passwd").text == "<html>app</html>"


def test_coach_chat_streams_and_stores(env):
    client, store, seen = env
    login(client)
    with client.stream("POST", "/api/chat/coach", json={"text": "70.9"}) as response:
        events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
    kinds = [event["type"] for event in events]
    assert kinds[0] == "accepted" and kinds[-1] == "done"
    assert {"type": "tool", "name": "get_day"} in events
    assert events[-1]["text"] == "Salut Alex"
    request = seen[0]
    assert request.headers["authorization"] == "Bearer k"
    assert request.headers["x-hermes-session-id"].startswith("eterland-web-")
    assert json.loads(request.content)["messages"] == [{"role": "user", "content": "70.9"}]
    history = client.get("/api/chat/coach").json()["messages"]
    assert [(m["role"], m["content"]) for m in history] == [("user", "70.9"), ("assistant", "Salut Alex")]


def test_coach_unreachable_is_reported_without_details(env, tmp_path):
    _, store, _ = env
    def boom(request):
        raise httpx.ConnectError("refused 127.0.0.1:8642")
    coach = CoachClient(base_url="http://hermes", key="k", transport=httpx.MockTransport(boom))
    passwords = PasswordFile(tmp_path / "web_auth.json")
    client = TestClient(create_app(store, passwords, coach, dist=tmp_path / "dist"), base_url="https://testserver")
    login(client)
    with client.stream("POST", "/api/chat/coach", json={"text": "salut"}) as response:
        events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
    assert events[-1] == {"type": "error", "text": "Hermes injoignable (ConnectError)"}


def test_session_rolls_over_at_4am():
    assert session_id(datetime(2026, 12, 15, 3, 59, tzinfo=PARIS)) == "eterland-web-2026-12-14"
    assert session_id(datetime(2026, 12, 15, 4, 0, tzinfo=PARIS)) == "eterland-web-2026-12-15"


def test_sessions_expire_and_are_hashed(tmp_path):
    store = WebStore(tmp_path / "db.sqlite")
    token = store.create_session("ua")
    assert store.session_valid(token)
    assert store.conn.execute("SELECT count(*) FROM web_sessions WHERE token_hash = ?", (token,)).fetchone()[0] == 0
    store.conn.execute("UPDATE web_sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert not store.session_valid(token)


def test_athena_chat_has_its_own_session_and_hidden_role(env):
    client, store, seen = env
    login(client)
    with client.stream("POST", "/api/chat/athena", json={"text": "rappelle-moi d'appeler la banque"}) as response:
        events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
    assert events[-1]["type"] == "done"
    request = seen[0]
    assert request.headers["x-hermes-session-id"].startswith("athena-")
    sent = json.loads(request.content)["messages"][0]["content"]
    assert sent.startswith("[Athéna") and sent.endswith("rappelle-moi d'appeler la banque")
    history = client.get("/api/chat/athena").json()["messages"]
    assert [(m["role"], m["content"]) for m in history][0] == ("user", "rappelle-moi d'appeler la banque")
    assert client.get("/api/chat/coach").json()["messages"] == []      # Milon's chat stays apart

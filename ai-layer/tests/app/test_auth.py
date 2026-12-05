from fastapi.testclient import TestClient

from app import main
from app.session.context import UserContext


def _client(monkeypatch, env_token):
    seen = []

    async def fake_build(token, client=None):
        seen.append(token)
        return UserContext(token=token, user_id="u", org_id="o", org_type="PARTNER", allowed_modules={"PRT005"})

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main, "dotenv_values", lambda path: {"DEV_BEARER_TOKEN": env_token})
    # _dev_token falls back to settings.DEV_BEARER_TOKEN (read from .env at import): pin it too, so the
    # tests behave the same with or without a local .env token
    monkeypatch.setattr(main.settings, "DEV_BEARER_TOKEN", env_token)
    return TestClient(main.app), seen


def test_env_token_used_when_no_header(monkeypatch):
    c, seen = _client(monkeypatch, "Bearer fromenv")
    with c:
        assert c.get("/tools").status_code == 200
    assert seen == ["fromenv"]  # "Bearer " prefix tolerated


def test_header_wins_over_env_token(monkeypatch):
    c, seen = _client(monkeypatch, "fromenv")
    with c:
        assert c.get("/tools", headers={"Authorization": "Bearer fromheader"}).status_code == 200
    assert seen == ["fromheader"]


def test_no_token_anywhere_is_401(monkeypatch):
    c, _ = _client(monkeypatch, "")
    with c:
        assert c.get("/tools").status_code == 401


def test_env_token_ignored_for_non_local_clients(monkeypatch):
    _client(monkeypatch, "fromenv")
    from types import SimpleNamespace as NS
    assert main._dev_token(NS(client=NS(host="203.0.113.9"))) is None
    assert main._dev_token(NS(client=NS(host="127.0.0.1"))) == "fromenv"
    assert main._dev_token(NS(client=None)) is None


def test_malformed_header_does_not_fall_back_to_env(monkeypatch):
    c, seen = _client(monkeypatch, "fromenv")
    with c:
        assert c.get("/tools", headers={"Authorization": "abc"}).status_code == 401
    assert seen == []

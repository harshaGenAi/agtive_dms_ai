"""The optional features as the app wires them: language, focus, usage and quota, blocks, retries, rate limit."""
import asyncio
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.history import create_history
from app.session.context import UserContext
from app.session.store import MemoryStore


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def database():
    with tempfile.TemporaryDirectory() as folder:
        yield f"sqlite+aiosqlite:///{(Path(folder) / 'wiring.db').as_posix()}"


class Spy:
    def __init__(self):
        self.calls = []


def make_client(monkeypatch, history, spy, tokens=20):
    async def fake_build(token, client=None):
        return UserContext(token=token, user_id=token, org_id="o", org_type="PARTNER", allowed_modules=set(),
                           role="Partner Admin")

    async def fake_answer(self, ctx, hist, question, **kw):
        spy.calls.append({"question": question, "history": len(hist), **kw})
        return {"answer": "ok", "followups": [], "sources": [{"tool": "t1", "ok": True, "args": {"limit": 5}}],
                "tool_calls": 1, "files": [], "cards": [],
                "blocks": [{"type": "table", "title": "T", "columns": [], "rows": [], "total_rows": 0, "truncated": False}],
                "usage": {"model": "m", "input_tokens": tokens // 2, "output_tokens": tokens // 2, "total_tokens": tokens,
                          "llm_calls": 1, "tool_ms": [{"tool": "t1", "ms": 12}]},
                "focus": {"period": {"date_from": "2026-10-01", "date_to": "2026-10-31"}}}

    async def fake_history(url):
        return history

    fresh = MemoryStore(max_turns=main.MAX_HISTORY_TURNS)

    async def fake_store(*a, **k):
        return fresh

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(main.ChatEngine, "answer", fake_answer)
    monkeypatch.setattr(main, "create_history", fake_history)
    monkeypatch.setattr(main, "create_store", fake_store)
    return TestClient(main.app)


def auth(user):
    return {"Authorization": f"Bearer {user}"}


def chat(c, user="u1", message="hi", headers=None, **body):
    return c.post("/chat", json={"message": message, "session_id": f"s-{user}", **body},
                  headers={**auth(user), **(headers or {})})


def test_the_answer_carries_blocks_but_not_usage_or_focus(monkeypatch, database):
    spy = Spy()
    with make_client(monkeypatch, run(create_history(database)), spy) as c:
        body = chat(c).json()
    assert body["blocks"][0]["type"] == "table"
    assert "usage" not in body and "focus" not in body


def test_focus_is_kept_between_turns(monkeypatch, database):
    spy = Spy()
    with make_client(monkeypatch, run(create_history(database)), spy) as c:
        chat(c)
        chat(c, message="and last month?")
    assert spy.calls[0]["focus"] in (None, {})
    assert spy.calls[1]["focus"]["period"]["date_from"] == "2026-10-01"


def test_language_comes_from_the_request_then_the_saved_preference(monkeypatch, database):
    spy = Spy()
    with make_client(monkeypatch, run(create_history(database)), spy) as c:
        chat(c, language="ta")
        assert c.put("/preferences", json={"language": "hi"}, headers=auth("u1")).status_code == 200
        chat(c)                       # no language in the request: the saved one
        chat(c, language="bn")        # the request wins
        c.put("/preferences", json={"language": "en"}, headers=auth("u1"))
        chat(c)                       # English saved = let the model mirror the user
    assert [call["language"] for call in spy.calls] == ["ta", "hi", "bn", None]


def test_a_bad_language_code_is_refused(monkeypatch, database):
    with make_client(monkeypatch, run(create_history(database)), Spy()) as c:
        assert chat(c, language="english").status_code == 422


def test_usage_is_recorded_and_the_quota_stops_the_next_question(monkeypatch, database):
    spy = Spy()
    monkeypatch.setattr(main.settings, "DAILY_TOKEN_QUOTA_PER_USER", 30)
    with make_client(monkeypatch, run(create_history(database)), spy, tokens=20) as c:
        assert chat(c).status_code == 200
        mine = c.get("/usage/me", headers=auth("u1")).json()
        assert "20" in str(mine)
        assert chat(c).status_code == 200          # 20 of 30 used: still allowed
        assert chat(c).status_code == 429          # 40 of 30
        assert chat(c, user="u2").status_code == 200  # another user is not affected


def test_a_retry_with_the_same_key_does_not_ask_the_model_again(monkeypatch, database):
    spy = Spy()
    with make_client(monkeypatch, run(create_history(database)), spy) as c:
        first = chat(c, headers={"Idempotency-Key": "k-1"})
        second = chat(c, headers={"Idempotency-Key": "k-1"})
        third = chat(c, headers={"Idempotency-Key": "k-2"})
    assert len(spy.calls) == 2
    assert second.headers.get("Idempotent-Replay") == "true" and second.json() == first.json()
    assert "Idempotent-Replay" not in third.headers


def test_the_same_key_with_another_question_is_a_conflict(monkeypatch, database):
    with make_client(monkeypatch, run(create_history(database)), Spy()) as c:
        assert chat(c, message="a", headers={"Idempotency-Key": "k-1"}).status_code == 200
        assert chat(c, message="b", headers={"Idempotency-Key": "k-1"}).status_code == 409


def test_chat_is_rate_limited_per_user(monkeypatch, database):
    monkeypatch.setattr(main.settings, "RATE_LIMIT_PER_USER_PER_MINUTE", 2)
    with make_client(monkeypatch, run(create_history(database)), Spy()) as c:
        assert [chat(c).status_code for _ in range(3)] == [200, 200, 429]
        limited = chat(c)
        assert limited.status_code == 429 and int(limited.headers["Retry-After"]) >= 1
        assert chat(c, user="u2").status_code == 200


def test_the_feature_routes_are_mounted_and_need_a_database(monkeypatch):
    from app.history import NullHistory
    with make_client(monkeypatch, NullHistory(), Spy()) as c:
        for method, path in (("get", "/feedback/mine?session_id=s1"), ("get", "/reports"), ("get", "/preferences"),
                             ("get", "/usage/me")):
            assert getattr(c, method)(path, headers=auth("u1")).status_code == 503, path
        assert c.post("/export", json={"session_id": "s-u1", "message_index": 1, "format": "xlsx"},
                      headers=auth("u1")).status_code == 503
        assert c.get("/alerts", headers=auth("u1")).status_code in (200, 503)
        assert chat(c).status_code == 200  # chat itself is unaffected


def test_a_rated_and_exported_answer_round_trip(monkeypatch, database):
    with make_client(monkeypatch, run(create_history(database)), Spy()) as c:
        chat(c)
        vote = c.post("/feedback", json={"session_id": "s-u1", "message_index": 1, "rating": "up"}, headers=auth("u1"))
        assert vote.status_code in (200, 201)
        out = c.post("/export", json={"session_id": "s-u1", "message_index": 1, "format": "xlsx"}, headers=auth("u1"))
        assert out.status_code == 200 and out.content[:2] == b"PK"
        saved = c.post("/reports", json={"session_id": "s-u1", "message_index": 1, "title": "Weekly"}, headers=auth("u1"))
        assert saved.status_code in (200, 201)

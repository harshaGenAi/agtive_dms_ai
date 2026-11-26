import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.session import UserContext


def _req():
    return httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _resp(status):
    return httpx.Response(status, request=_req())


CASES = [
    (anthropic.RateLimitError("x", response=_resp(429), body=None), 429),
    (anthropic.AuthenticationError("x", response=_resp(401), body=None), 503),
    (anthropic.APITimeoutError(request=_req()), 502),
    (anthropic.APIConnectionError(request=_req()), 502),
    (anthropic.InternalServerError("x", response=_resp(500), body=None), 502),
    (RuntimeError("boom"), 500),
]


@pytest.mark.parametrize("exc,status", CASES)
def test_model_failure_maps_to_clean_error_and_keeps_history(monkeypatch, exc, status):
    async def fake_build(token, client=None):
        return UserContext(token=token, user_id="u", org_id="o", org_type="PARTNER", allowed_modules={"PRT005"})

    async def boom(self, *a, **k):
        raise exc

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.settings, "ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(main.ChatEngine, "answer", boom)
    main._sessions.clear()
    with TestClient(main.app) as c:
        r = c.post("/chat", json={"message": "hi", "session_id": "s1"}, headers={"Authorization": "Bearer t"})
    assert r.status_code == status
    assert "boom" not in r.text and "Traceback" not in r.text  # no internals leaked
    assert main._sessions["s1"]["turns"] == []  # failed turn is not stored


def _stream_client(monkeypatch, events):
    async def fake_build(token, client=None):
        return UserContext(token=token, user_id="u", org_id="o", org_type="PARTNER", allowed_modules={"PRT005"})

    async def fake_stream(self, *a, **k):
        for e in events:
            if isinstance(e, Exception):
                raise e
            yield e

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.ChatEngine, "stream", fake_stream)
    monkeypatch.setattr(main.settings, "ANTHROPIC_API_KEY", "k")
    main._sessions.clear()
    return TestClient(main.app)


def test_chat_stream_sends_sse_events_and_remembers_turn(monkeypatch):
    # the engine's done result as it is today: followups always, files and cards when there are any
    done = {"answer": "hi there", "sources": [], "tool_calls": 0, "followups": ["And last month?"],
            "files": [{"file_id": "f1", "name": "t.csv", "size": 3, "kind": "template"}],
            "cards": [{"type": "confirm_upload", "file_id": "f2", "kind": "products", "rows": 2, "label": "Upload"}]}
    c = _stream_client(monkeypatch, [{"type": "token", "text": "hi "}, {"type": "token", "text": "there"},
                                     {"type": "done", "result": done}])
    with c:  # runs the lifespan (app.state.http etc.) like the other tests in this file
        r = c.post("/chat/stream", json={"message": "q", "session_id": "s1"}, headers={"Authorization": "Bearer t"})
    assert r.headers["content-type"].startswith("text/event-stream")
    kinds = [l[7:] for l in r.text.splitlines() if l.startswith("event: ")]
    assert kinds == ["session", "token", "token", "done", "followups", "files", "card"]
    assert '"questions": ["And last month?"]' in r.text
    assert main._sessions["s1"]["turns"][-1] == {"role": "assistant", "content": "hi there"}


def test_chat_stream_failure_becomes_error_event_and_keeps_history(monkeypatch):
    c = _stream_client(monkeypatch, [{"type": "token", "text": "x"},
                                     anthropic.RateLimitError("x", response=_resp(429), body=None)])
    r = c.post("/chat/stream", json={"message": "q", "session_id": "s2"}, headers={"Authorization": "Bearer t"})
    assert "event: error" in r.text and '"status": 429' in r.text
    assert main._sessions["s2"]["turns"] == []

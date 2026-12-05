"""Saved reports: save from an answer, run again with fresh data, owner only. Own small app, SQLite file."""
import asyncio
import tempfile
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import text

import tools
from app.history import create_history
from app.history.features import Features
from app.routes import reports as reports_routes
from app.session.context import UserContext

_db = {"url": ""}
MODULES = "PRT005,PRT011"
SOURCES = [
    {"tool": "list_orders", "args": {"limit": 5}, "endpoint": "/orders", "ok": True},
    {"tool": "list_orders", "args": {"limit": 5}, "endpoint": "/orders", "ok": True},  # a duplicate
    {"tool": "get_order_totals", "args": {}, "ok": False},  # failed: not re-run
    {"tool": "get_order", "ok": True},  # no args: not re-run
]


@pytest.fixture(autouse=True)
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'history.db').as_posix()}"
        yield


def run(coro):
    return asyncio.run(coro)


def owner(user="u1"):
    return UserContext(token="t", user_id=user, org_id="PRT00001", org_type="PARTNER", allowed_modules=set(MODULES.split(",")),
                       role="Partner Admin")


async def seed(history, user="u1", sid="s1", sources=SOURCES):
    await history.record_turn(ctx=owner(user), session_id=sid, question="Order summary?", answer="12 orders.",
                              sources=sources, files=0, duration_ms=5)


def make_client(history, handler=None):
    app = FastAPI()

    async def current_context(x_user: str = Header(default="u1"), x_modules: str = Header(default=MODULES)):
        ctx = owner(x_user)
        ctx.allowed_modules = {m for m in x_modules.split(",") if m}
        return ctx

    calls = []

    def default_handler(request):
        calls.append(request)
        return httpx.Response(200, json={"data": [{"order_id": "O%d" % len(calls)}]})

    app.state.features = Features.from_history(history)
    app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler or default_handler))
    app.include_router(reports_routes.make_router(current_context))
    client = TestClient(app)
    client.backend_calls = calls
    return client


def save(c, user="u1", sid="s1", index=1, title="Orders"):
    return c.post("/reports", json={"session_id": sid, "message_index": index, "title": title}, headers={"X-User": user})


def fresh():
    history = run(create_history(_db["url"]))
    run(seed(history))
    return history


def test_save_keeps_only_repeatable_calls():
    c = make_client(fresh())
    r = save(c)
    assert r.status_code == 201
    body = r.json()
    assert body["calls"] == [{"tool": "list_orders", "args": {"limit": 5}}]
    assert (body["title"], body["question"], body["answer"]) == ("Orders", "Order summary?", "12 orders.")
    assert body["last_run_at"] is None
    assert [i["id"] for i in c.get("/reports", headers={"X-User": "u1"}).json()["items"]] == [body["id"]]
    assert c.get(f"/reports/{body['id']}").json()["calls"] == body["calls"]


def test_an_answer_with_nothing_to_repeat_is_refused_clearly():
    history = run(create_history(_db["url"]))
    run(seed(history, sources=[{"tool": "list_orders", "ok": True}]))  # no recorded args
    r = save(make_client(history))
    assert r.status_code == 422 and "cannot be saved as a report" in r.json()["detail"]
    run(seed(history, sid="s2", sources=None))
    assert save(make_client(history), sid="s2").status_code == 422


def test_save_checks_ownership_and_message_kind():
    c = make_client(fresh())
    assert save(c, user="u2").status_code == 404
    assert save(c, index=0).status_code == 422  # the user message
    assert save(c, index=7).status_code == 404


def test_run_calls_the_tool_again_with_fresh_data():
    c = make_client(fresh())
    rid = save(c).json()["id"]
    first = c.post(f"/reports/{rid}/run").json()
    second = c.post(f"/reports/{rid}/run").json()
    assert (first["title"], first["question"]) == ("Orders", "Order summary?")
    assert first["ran_at"]
    (res,) = first["results"]
    assert res["tool"] == "list_orders" and res["ok"] is True
    assert res["data"]["ok"] is True
    assert len(c.backend_calls) == 2  # no cache: each run goes to the backend
    assert second["results"][0]["data"] != first["results"][0]["data"]
    assert c.get(f"/reports/{rid}").json()["last_run_at"] is not None


def test_a_tool_the_user_may_no_longer_use_is_skipped():
    c = make_client(fresh())
    rid = save(c).json()["id"]
    got = c.post(f"/reports/{rid}/run", headers={"X-Modules": ""}).json()  # the menu lock removed the module
    assert got["results"] == [{"tool": "list_orders", "ok": False, "data": None,
                               "note": "Skipped: you can no longer use this tool"}]
    assert c.backend_calls == []


def test_a_failing_backend_is_reported_not_raised():
    def handler(request):
        return httpx.Response(500, json={"error": "boom"})
    c = make_client(fresh(), handler)
    rid = save(c).json()["id"]
    (res,) = c.post(f"/reports/{rid}/run").json()["results"]
    assert res["ok"] is False and res["note"]


def test_run_uses_a_patched_registry_and_caps_at_eight_calls(monkeypatch):
    from langchain_core.tools import tool

    @tool
    def ping(n: int = 0) -> str:
        """Fake tool."""
        return '{"ok": true, "n": %d}' % n

    monkeypatch.setattr(tools, "tools_for", lambda *a, **k: [ping])
    c = make_client(fresh())
    rid = save(c).json()["id"]
    many = [{"tool": "ping", "args": {"n": i}} for i in range(12)]
    got = run_with_calls(c, rid, many)
    assert [r["data"]["n"] for r in got] == list(range(8))
    assert all(r["ok"] for r in got)


def run_with_calls(c, rid, calls):
    """Run the route's own helper on a long call list (saving caps at 8 too, so go around it)."""
    app = c.app
    request = type("R", (), {"app": app})()
    return run(reports_routes.run_calls(calls, owner(), request))


def test_saving_caps_the_calls_at_eight():
    from app.history.reports import calls_from_sources
    sources = [{"tool": "t", "args": {"n": i}, "ok": True} for i in range(12)]
    assert len(calls_from_sources(sources)) == 8


def test_reports_are_private_and_deletable():
    c = make_client(fresh())
    rid = save(c).json()["id"]
    assert c.get(f"/reports/{rid}", headers={"X-User": "u2"}).status_code == 404
    assert c.post(f"/reports/{rid}/run", headers={"X-User": "u2"}).status_code == 404
    assert c.delete(f"/reports/{rid}", headers={"X-User": "u2"}).status_code == 404
    assert c.get("/reports", headers={"X-User": "u2"}).json() == {"items": []}
    assert c.delete(f"/reports/{rid}").json() == {"deleted": True}
    assert c.get(f"/reports/{rid}").status_code == 404


def test_validation_errors_are_422():
    c = make_client(fresh())
    assert c.post("/reports", json={"session_id": "s1", "message_index": 1, "title": ""}).status_code == 422
    assert c.post("/reports", json={"session_id": "s1", "message_index": 1, "title": "x" * 201}).status_code == 422
    assert c.post("/reports", json={"session_id": "a b", "message_index": 1, "title": "t"}).status_code == 422
    assert c.post("/reports", json={"session_id": "s1", "message_index": -1, "title": "t"}).status_code == 422
    assert c.get("/reports/not-an-id").status_code == 422


def test_503_when_history_is_off():
    c = make_client(run(create_history("")))
    rid = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    assert save(c).status_code == 503
    assert c.get("/reports").status_code == 503
    assert c.get(f"/reports/{rid}").status_code == 503
    assert c.post(f"/reports/{rid}/run").status_code == 503
    assert c.delete(f"/reports/{rid}").status_code == 503


def test_a_broken_database_never_raises():
    async def go():
        h = await create_history(_db["url"])
        await seed(h)
        repo = Features.from_history(h).reports
        async with h.engine.begin() as conn:
            await conn.execute(text("drop table saved_reports"))
        assert (await repo.create("u1", "s1", 1, "t")) == ("unavailable", None)
        assert await repo.list("u1") == []
        assert await repo.get("u1", "x") is None
        assert await repo.delete("u1", "x") is False
        await repo.touch("u1", "x")
    run(go())

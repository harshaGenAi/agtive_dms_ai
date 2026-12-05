"""Feedback: one vote per user and answer, owner only. Runs on SQLite files; builds its own small app."""
import asyncio
import json
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.history import create_history
from app.history.features import Features
from app.routes import feedback as feedback_routes
from app.session.context import UserContext

_db = {"url": ""}


@pytest.fixture(autouse=True)
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'history.db').as_posix()}"
        yield


def run(coro):
    return asyncio.run(coro)


def ctx(user="u1"):
    return UserContext(token="t", user_id=user, org_id="o1", org_type="PARTNER", allowed_modules=set(), role="Partner Admin")


async def seed(history, user="u1", sid="s1", q="How many orders?", a="12 orders.", sources=None):
    await history.record_turn(ctx=ctx(user), session_id=sid, question=q, answer=a, sources=sources, files=0,
                              duration_ms=5)


def make_client(history):
    app = FastAPI()

    async def current_context(x_user: str = Header(default="u1")):
        return ctx(x_user)

    app.state.features = Features.from_history(history)
    app.include_router(feedback_routes.make_router(current_context))
    return TestClient(app)


def rate(c, user="u1", sid="s1", index=1, rating="up", reason=None, **extra):
    body = {"session_id": sid, "message_index": index, "rating": rating, **extra}
    if reason is not None:
        body["reason"] = reason
    return c.post("/feedback", json=body, headers={"X-User": user})


def test_owner_rates_an_answer_and_sees_it():
    history = run(create_history(_db["url"]))
    run(seed(history))
    c = make_client(history)
    assert rate(c, rating="down", reason="wrong total").json() == {"saved": True, "message_index": 1, "rating": "down"}
    items = c.get("/feedback/mine?session_id=s1", headers={"X-User": "u1"}).json()["items"]
    assert [(i["message_index"], i["rating"], i["reason"]) for i in items] == [(1, "down", "wrong total")]


def test_a_second_vote_replaces_the_first():
    history = run(create_history(_db["url"]))
    run(seed(history))
    c = make_client(history)
    rate(c, rating="down", reason="bad")
    assert rate(c, rating="up").status_code == 200
    items = c.get("/feedback/mine?session_id=s1", headers={"X-User": "u1"}).json()["items"]
    assert [(i["rating"], i["reason"]) for i in items] == [("up", None)]


def test_only_the_owner_can_rate_or_read_votes():
    history = run(create_history(_db["url"]))
    run(seed(history))
    c = make_client(history)
    assert rate(c, user="u2").status_code == 404  # someone else's chat looks like a missing one
    rate(c, user="u1")
    assert c.get("/feedback/mine?session_id=s1", headers={"X-User": "u2"}).json() == {"items": []}
    assert rate(c, index=9).status_code == 404


def test_the_user_message_cannot_be_rated():
    history = run(create_history(_db["url"]))
    run(seed(history))
    assert rate(make_client(history), index=0).status_code == 422


def test_validation_errors_are_422():
    history = run(create_history(_db["url"]))
    run(seed(history))
    c = make_client(history)
    assert rate(c, rating="meh").status_code == 422
    assert rate(c, reason="x" * 501).status_code == 422
    assert rate(c, index=-1).status_code == 422
    assert rate(c, sid="a b").status_code == 422
    assert rate(c, extra_field=1).status_code == 422
    assert c.get("/feedback/mine?session_id=" + "x" * 129, headers={"X-User": "u1"}).status_code == 422


def test_503_when_history_is_off():
    c = make_client(run(create_history("")))
    assert rate(c).status_code == 503
    assert c.get("/feedback/mine?session_id=s1").status_code == 503


def test_regression_rows_have_question_answer_tools_and_no_user_id():
    async def go():
        h = await create_history(_db["url"])
        await seed(h, user="u1", sid="a", q="Orders?", a="12", sources=[{"tool": "list_orders", "ok": True},
                                                                       {"tool": "get_order_totals", "ok": True}])
        await seed(h, user="u2", sid="b", q="Invoices?", a="3", sources=None)
        repo = Features.from_history(h).feedback
        assert await repo.vote("u1", "a", 1, "down", "wrong") == "ok"
        assert await repo.vote("u2", "b", 1, "up", None) == "ok"
        rows = await repo.regression_rows(10)
        assert rows == [{"question": "Invoices?", "answer": "3", "tools": [], "rating": "up", "reason": None},
                        {"question": "Orders?", "answer": "12", "tools": ["list_orders", "get_order_totals"],
                         "rating": "down", "reason": "wrong"}]
        assert [r["question"] for r in await repo.regression_rows(10, rating="down")] == ["Orders?"]
        assert len(await repo.regression_rows(1)) == 1
        assert "u1" not in json.dumps(rows)
    run(go())


def test_export_script_refuses_without_the_flag_and_writes_jsonl_with_it(capsys):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import export_feedback

    assert export_feedback.main(["--out", "never.jsonl"]) == 2
    assert "Refusing to run" in capsys.readouterr().err

    async def go(out):
        h = await create_history(_db["url"])
        await seed(h, sources=[{"tool": "list_orders", "ok": True}])
        assert await Features.from_history(h).feedback.vote("u1", "s1", 1, "up", None) == "ok"
        return await export_feedback.export(_db["url"], out, None, 10)
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "f.jsonl"
        assert run(go(out)) == 1
        line = json.loads(out.read_text(encoding="utf-8").strip())
        assert line == {"question": "How many orders?", "answer": "12 orders.", "tools": ["list_orders"],
                        "rating": "up", "reason": None}


def test_a_broken_database_never_raises():
    async def go():
        h = await create_history(_db["url"])
        await seed(h)
        repo = Features.from_history(h).feedback
        async with h.engine.begin() as conn:
            await conn.execute(text("drop table feedback"))
        assert await repo.vote("u1", "s1", 1, "up", None) == "unavailable"
        assert await repo.mine("u1", "s1") == []
        assert await repo.regression_rows(5) == []
    run(go())

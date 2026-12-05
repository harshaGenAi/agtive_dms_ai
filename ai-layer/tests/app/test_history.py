"""Conversation history and audit log. The SQL is the same on Postgres; the tests run it on SQLite."""
import asyncio
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import main
from app.history import HistoryStore, NullHistory, create_history
from app.history.models import audit_log
from app.session.context import UserContext
from app.session.store import MemoryStore

SQLITE = "sqlite+aiosqlite:///:memory:"  # only for the URL-conversion test
_db = {"url": SQLITE}


@pytest.fixture(autouse=True)
def database():
    """A SQLite file per test (the tests use several event loops, which an in-memory database cannot span)."""
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'history.db').as_posix()}"
        yield


def ctx(user="u1", org="o1", org_type="PARTNER"):
    return UserContext(token="t", user_id=user, org_id=org, org_type=org_type, allowed_modules=set(), role="Partner Admin")


def run(coro):
    return asyncio.run(coro)


async def new_store():
    return await create_history(_db["url"])


async def turn(store, user="u1", sid="s1", q="How many orders?", a="12 orders.", sources=None, files=0):
    await store.record_turn(ctx=ctx(user), session_id=sid, question=q, answer=a, sources=sources, files=files,
                            duration_ms=40)


# ---- the store ----
def test_a_turn_creates_the_conversation_and_both_messages():
    async def go():
        s = await new_store()
        await turn(s, sources=[{"tool": "list_my_orders", "ok": True, "url": "/orders"}])
        conv = await s.get_conversation("u1", "s1")
        assert conv["title"] == "How many orders?"
        assert [(m["role"], m["content"]) for m in conv["messages"]] == [("user", "How many orders?"),
                                                                         ("assistant", "12 orders.")]
        assert conv["messages"][1]["sources"][0]["tool"] == "list_my_orders"
        assert (await s.list_conversations("u1"))[0]["message_count"] == 2
    run(go())


def test_a_second_turn_extends_the_same_conversation():
    async def go():
        s = await new_store()
        await turn(s)
        await turn(s, q="And invoices?", a="3 invoices.")
        conv = await s.get_conversation("u1", "s1")
        assert len(conv["messages"]) == 4 and conv["title"] == "How many orders?"
        assert (await s.list_conversations("u1"))[0]["message_count"] == 4
    run(go())


def test_a_long_first_question_makes_a_short_title():
    async def go():
        s = await new_store()
        await turn(s, q="word " * 100)
        title = (await s.list_conversations("u1"))[0]["title"]
        assert len(title) <= 80 and title.endswith("…")
    run(go())


def test_users_only_see_and_open_their_own_conversations():
    async def go():
        s = await new_store()
        await turn(s, user="u1", sid="a")
        await turn(s, user="u2", sid="b")
        assert [c["id"] for c in await s.list_conversations("u1")] == ["a"]
        assert await s.get_conversation("u1", "b") is None  # someone else's looks like a missing one
        assert await s.recent_turns("u1", "b", 10) == []
        assert await s.delete_conversation("u1", "b") is False
        assert await s.get_conversation("u2", "b") is not None
    run(go())


def test_a_user_cannot_write_into_another_users_conversation():
    async def go():
        s = await new_store()
        await turn(s, user="u1", sid="a")
        await turn(s, user="u2", sid="a", q="intruder", a="x")
        assert len((await s.get_conversation("u1", "a"))["messages"]) == 2
    run(go())


def test_recent_turns_are_the_last_messages_oldest_first():
    async def go():
        s = await new_store()
        for i in range(4):
            await turn(s, q=f"q{i}", a=f"a{i}")
        got = await s.recent_turns("u1", "s1", 4)
        assert [t["content"] for t in got] == ["q2", "a2", "q3", "a3"]
        assert got[0] == {"role": "user", "content": "q2"}
    run(go())


def test_list_is_newest_first_and_pages():
    async def go():
        s = await new_store()
        for sid in ("a", "b", "c"):
            await turn(s, sid=sid)
            await asyncio.sleep(1.1)  # SQLite timestamps have a one second resolution
        assert [c["id"] for c in await s.list_conversations("u1")] == ["c", "b", "a"]
        assert [c["id"] for c in await s.list_conversations("u1", limit=1, offset=1)] == ["b"]
    run(go())


def test_delete_removes_messages_but_keeps_the_audit_rows():
    async def go():
        s = await new_store()
        await turn(s)
        assert await s.delete_conversation("u1", "s1") is True
        assert await s.get_conversation("u1", "s1") is None
        async with s.engine.connect() as conn:
            assert (await conn.execute(text("select count(*) from messages"))).scalar() == 0
            assert (await conn.execute(text("select count(*) from audit_log"))).scalar() == 1
    run(go())


# ---- the audit log ----
def test_audit_row_has_who_and_which_tools_but_no_text():
    async def go():
        s = await new_store()
        await turn(s, q="secret question about Ravi", a="secret answer", files=1,
                   sources=[{"tool": "get_my_orders", "ok": True, "rows": [{"mobile": "9876543210"}]},
                            {"tool": "get_my_invoices", "ok": False}])
        async with s.engine.connect() as conn:
            row = (await conn.execute(select(audit_log))).one()
        assert (row.user_id, row.org_id, row.org_type, row.role) == ("u1", "o1", "PARTNER", "Partner Admin")
        assert row.status == "ok" and row.tool_count == 2 and row.file_count == 1 and row.duration_ms == 40
        assert row.tools == [{"tool": "get_my_orders", "ok": True}, {"tool": "get_my_invoices", "ok": False}]
        assert row.question_chars == len("secret question about Ravi")
        dump = " ".join(str(v) for v in row)
        assert "Ravi" not in dump and "secret" not in dump and "9876543210" not in dump
    run(go())


def test_a_failed_chat_is_audited_with_its_status():
    async def go():
        s = await new_store()
        await s.record_failure(ctx=ctx(), session_id="s1", question_chars=20, files=0, error_status=502, duration_ms=9)
        async with s.engine.connect() as conn:
            row = (await conn.execute(select(audit_log))).one()
        assert (row.status, row.error_status, row.tool_count) == ("error", 502, None)
    run(go())


# ---- when the database is missing or down ----
def test_no_url_means_history_is_off():
    store = run(create_history(""))
    assert isinstance(store, NullHistory) and store.enabled is False
    run(turn(store))  # does nothing, raises nothing
    assert run(store.list_conversations("u1")) == []


def test_postgres_urls_use_the_asyncpg_driver():
    from app.history.store import _async_url
    assert _async_url("postgresql://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert _async_url("postgres://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert _async_url(SQLITE) == SQLITE


def test_a_broken_database_never_raises():
    async def go():
        s = await new_store()
        async with s.engine.begin() as conn:
            await conn.execute(text("drop table messages"))
        await turn(s)  # the write fails: logged, not raised
        assert await s.list_conversations("u1") == []
        assert await s.get_conversation("u1", "s1") is None
        assert await s.recent_turns("u1", "s1", 4) == []
        assert await s.delete_conversation("u1", "s1") is False
    run(go())


def test_an_unreachable_database_at_start_up_still_gives_a_store():
    store = run(create_history("sqlite+aiosqlite:////nonexistent-dir/x/y.db"))
    assert isinstance(store, HistoryStore)
    run(turn(store))


# ---- through the API ----
def _client(monkeypatch, history):
    async def fake_build(token, client=None):
        return UserContext(token=token, user_id=token, org_id="o", org_type="PARTNER", allowed_modules=set())

    async def fake_answer(self, ctx, hist, question, **k):
        if question == "boom":
            raise RuntimeError("llm down")
        return {"answer": f"seen {len(hist)}", "followups": [], "sources": [{"tool": "t1", "ok": True}],
                "tool_calls": 1, "files": [], "cards": []}

    async def fake_create_history(url):
        return history

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(main.ChatEngine, "answer", fake_answer)
    monkeypatch.setattr(main, "create_history", fake_create_history)
    # a fresh in-memory session store every time = an app restart or an expired fast copy
    fresh = MemoryStore(max_turns=main.MAX_HISTORY_TURNS)
    async def fake_create_store(*a, **k):
        return fresh
    monkeypatch.setattr(main, "create_store", fake_create_store)
    return TestClient(main.app)


def auth(user):
    return {"Authorization": f"Bearer {user}"}


def chat(c, user, message="hi", sid="s1"):
    return c.post("/chat", json={"message": message, "session_id": sid}, headers=auth(user))


def test_api_stores_chats_and_lists_them(monkeypatch):
    history = run(new_store())
    with _client(monkeypatch, history) as c:
        assert chat(c, "u1").status_code == 200
        items = c.get("/conversations", headers=auth("u1")).json()["items"]
        assert [(i["id"], i["message_count"], i["title"]) for i in items] == [("s1", 2, "hi")]
        conv = c.get("/conversations/s1", headers=auth("u1")).json()
        assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
        assert conv["messages"][1]["sources"] == [{"tool": "t1", "ok": True}]
        assert c.get("/conversations", headers=auth("u2")).json()["items"] == []
        assert c.get("/conversations/s1", headers=auth("u2")).status_code == 404


def test_api_continues_a_chat_after_the_fast_copy_is_lost(monkeypatch):
    history = run(new_store())
    answers = []
    for _ in range(3):
        with _client(monkeypatch, history) as c:  # new app and empty session store each time
            answers.append(chat(c, "u1").json()["answer"])
    assert answers == ["seen 0", "seen 2", "seen 4"]


def test_api_does_not_load_another_users_history(monkeypatch):
    history = run(new_store())
    with _client(monkeypatch, history) as c:
        chat(c, "u1")
    with _client(monkeypatch, history) as c:
        assert chat(c, "u2").json()["answer"] == "seen 0"  # same session id, different user: nothing carried over
    assert len(run(history.get_conversation("u1", "s1"))["messages"]) == 2


def test_api_audits_a_failed_chat(monkeypatch):
    history = run(new_store())
    with _client(monkeypatch, history) as c:
        assert chat(c, "u1", message="boom").status_code == 500
    async def rows():
        async with history.engine.connect() as conn:
            return (await conn.execute(select(audit_log))).all()
    (row,) = run(rows())
    assert (row.status, row.error_status, row.user_id) == ("error", 500, "u1")


def test_api_delete_removes_the_chat_and_only_the_owners(monkeypatch):
    history = run(new_store())
    with _client(monkeypatch, history) as c:
        chat(c, "u1")
        assert c.delete("/conversations/s1", headers=auth("u2")).status_code == 404
        assert c.delete("/conversations/s1", headers=auth("u1")).json() == {"deleted": True}
        assert c.get("/conversations/s1", headers=auth("u1")).status_code == 404
        assert c.delete("/conversations/s1", headers=auth("u1")).status_code == 404


def test_api_routes_answer_503_when_history_is_off(monkeypatch):
    with _client(monkeypatch, NullHistory()) as c:
        assert chat(c, "u1").status_code == 200  # chat itself is unaffected
        for call in (c.get("/conversations", headers=auth("u1")), c.get("/conversations/s1", headers=auth("u1")),
                     c.delete("/conversations/s1", headers=auth("u1"))):
            assert call.status_code == 503


def test_api_rejects_a_bad_session_id_in_the_path(monkeypatch):
    with _client(monkeypatch, run(new_store())) as c:
        assert c.get("/conversations/a b", headers=auth("u1")).status_code in (404, 422)
        assert c.get("/conversations/" + "x" * 129, headers=auth("u1")).status_code == 422
        assert c.get("/conversations?limit=0", headers=auth("u1")).status_code == 422

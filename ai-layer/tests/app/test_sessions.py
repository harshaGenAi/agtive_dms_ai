"""Chat session store: memory and Redis (fakeredis) behave the same; Redis adds persistence and sharing."""
import asyncio

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app import main
from app.session.context import UserContext
from app.session.store import MemoryStore, RedisStore, SessionOwnerError, create_store


def run(coro):
    return asyncio.run(coro)


def redis_store(client=None, **kw):
    client = client or fakeredis.FakeAsyncRedis(decode_responses=True)
    return RedisStore(client, ttl=kw.pop("ttl", 60), **kw), client


@pytest.fixture(params=["memory", "redis"])
def store(request):
    return MemoryStore(max_turns=2) if request.param == "memory" else redis_store(max_turns=2)[0]


def test_new_session_is_empty_then_remembers(store):
    async def go():
        s = await store.open("a", "u1")
        assert s["turns"] == []
        await store.remember("a", s, "q1", "a1")
        return (await store.open("a", "u1"))["turns"]
    assert run(go()) == [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]


def test_only_the_last_turns_are_kept(store):
    async def go():
        s = await store.open("a", "u1")
        for i in range(4):
            await store.remember("a", s, f"q{i}", f"a{i}")
        return [t["content"] for t in (await store.open("a", "u1"))["turns"]]
    assert run(go()) == ["q2", "a2", "q3", "a3"]  # max_turns=2


def test_another_user_cannot_open_the_session(store):
    async def go():
        await store.open("a", "u1")
        await store.open("a", "u2")
    with pytest.raises(SessionOwnerError):
        run(go())


def test_sessions_are_separate(store):
    async def go():
        a = await store.open("a", "u1")
        await store.remember("a", a, "qa", "aa")
        return (await store.open("b", "u1"))["turns"]
    assert run(go()) == []


def test_redis_history_survives_a_restart():
    """A new store on the same Redis (a restarted worker) sees the old turns."""
    async def go():
        s1, client = redis_store()
        s = await s1.open("a", "u1")
        await s1.remember("a", s, "q", "ans")
        s2, _ = redis_store(client)
        return await s2.open("a", "u1")
    got = run(go())
    assert got["turns"][1]["content"] == "ans" and got["user_id"] == "u1"


def test_redis_two_workers_appending_at_once_lose_nothing():
    async def go():
        s1, client = redis_store(max_turns=10)
        s2, _ = redis_store(client, max_turns=10)
        a, b = await s1.open("a", "u1"), await s2.open("a", "u1")
        await asyncio.gather(s1.remember("a", a, "q1", "a1"), s2.remember("a", b, "q2", "a2"))
        return sorted(t["content"] for t in (await s1.open("a", "u1"))["turns"])
    assert run(go()) == ["a1", "a2", "q1", "q2"]


def test_redis_keys_expire():
    async def go():
        s, client = redis_store(ttl=30)
        sess = await s.open("a", "u1")
        await s.remember("a", sess, "q", "a")
        return await client.ttl("agtive:ai:session:a:owner"), await client.ttl("agtive:ai:session:a:turns")
    owner_ttl, turns_ttl = run(go())
    assert 0 < owner_ttl <= 30 and 0 < turns_ttl <= 30


def test_redis_ignores_a_corrupt_turn():
    async def go():
        s, client = redis_store()
        await s.open("a", "u1")
        await client.rpush("agtive:ai:session:a:turns", "not json", '{"role": "user"}',
                           '{"role": "user", "content": "ok"}')
        return (await s.open("a", "u1"))["turns"]
    assert run(go()) == [{"role": "user", "content": "ok"}]


class _Down:
    """A Redis client whose every call fails."""
    def __getattr__(self, name):
        async def fail(*a, **k):
            raise ConnectionError("redis is down")
        return fail

    def pipeline(self, **k):
        raise ConnectionError("redis is down")


def test_redis_down_means_no_history_not_an_error():
    async def go():
        s = RedisStore(_Down(), ttl=60)
        sess = await s.open("a", "u1")
        await s.remember("a", sess, "q", "a")  # must not raise
        return sess
    sess = run(go())
    assert sess["user_id"] == "u1"
    assert [t["content"] for t in sess["turns"]] == ["q", "a"]  # this request still sees its own turn


def test_no_url_means_memory_store():
    mem = MemoryStore()
    assert run(create_store("", ttl=1, max_turns=1, memory=mem)) is mem


def test_unreachable_url_still_gives_a_redis_store():
    mem = MemoryStore()
    got = run(create_store("redis://127.0.0.1:1/0", ttl=1, max_turns=1, memory=mem))
    assert isinstance(got, RedisStore)
    run(got.close())


def test_seed_restores_turns_and_forget_removes_them(store):
    async def go():
        sess = await store.open("s1", "u1")
        turns = [{"role": "user", "content": f"q{i}"} if i % 2 == 0 else {"role": "assistant", "content": f"a{i}"}
                 for i in range(6)]
        await store.seed("s1", sess, turns)
        assert len(sess["turns"]) == 4  # max_turns=2 pairs
        assert (await store.open("s1", "u1"))["turns"] == turns[-4:]
        await store.forget("s1")
        assert (await store.open("s1", "u2"))["turns"] == []  # gone, so even another user can take the id
    run(go())


# ---- through the API ----
def _client(monkeypatch, store=None):
    async def fake_build(token, client=None):
        return UserContext(token=token, user_id=token, org_id="o", org_type="PARTNER", allowed_modules=set())

    async def fake_answer(self, ctx, history, question, **k):
        return {"answer": f"seen {len(history)} earlier messages", "followups": [], "sources": [],
                "tool_calls": [], "files": [], "cards": []}

    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(main.ChatEngine, "answer", fake_answer)
    if store is not None:
        async def fake_create(*a, **k):
            return store
        monkeypatch.setattr(main, "create_store", fake_create)
    return TestClient(main.app)


def _chat(c, token, sid="s1"):
    return c.post("/chat", json={"message": "hi", "session_id": sid}, headers={"Authorization": f"Bearer {token}"})


def test_api_keeps_history_in_redis_across_app_restarts(monkeypatch):
    shared = fakeredis.FakeAsyncRedis(decode_responses=True)
    for expected in ("seen 0 earlier messages", "seen 2 earlier messages", "seen 4 earlier messages"):
        store = RedisStore(shared, ttl=60, max_turns=5)
        with _client(monkeypatch, store) as c:  # a fresh app each loop = a restart
            assert _chat(c, "u1").json()["answer"] == expected


def test_api_refuses_another_users_session_in_redis(monkeypatch):
    store = RedisStore(fakeredis.FakeAsyncRedis(decode_responses=True), ttl=60)
    with _client(monkeypatch, store) as c:
        assert _chat(c, "u1").status_code == 200
        assert _chat(c, "u2").status_code == 403


def test_api_rejects_a_session_id_that_is_not_plain(monkeypatch):
    with _client(monkeypatch) as c:
        for bad in ("a b", "x" * 129, "a\nb", "k:{evil}*"):
            assert _chat(c, "u1", sid=bad).status_code == 422, bad
        assert _chat(c, "u1", sid="ok-1_a.b:c").status_code == 200

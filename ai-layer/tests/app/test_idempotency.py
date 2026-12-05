"""Idempotency-Key: replay, 409 while running, 409 on a different body, 2xx only, fail open."""
import asyncio

import fakeredis
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.idempotency import (MemoryIdempotencyStore, NullIdempotency, RedisIdempotencyStore, create_idempotency,
                                  run_once, store_key)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class Ask(BaseModel):
    question: str


def build(store, user="u1"):
    app = FastAPI()
    app.state.runs = 0
    app.state.release = None  # an asyncio.Event a test can use to hold the first request

    @app.post("/chat")
    async def chat(req: Ask, request: Request):
        async def handler():
            app.state.runs += 1
            if app.state.release is not None:
                await app.state.release.wait()
            if req.question == "fail":
                raise HTTPException(502, "backend down")
            return {"answer": f"run {app.state.runs}"}
        return await run_once(store, request, user, "POST /chat", req.model_dump_json().encode(), handler)

    @app.post("/other")
    async def other(request: Request):
        async def handler():
            app.state.runs += 1
            return JSONResponse({"n": app.state.runs}, status_code=201)
        return await run_once(store, request, user, "POST /other", b"", handler)

    @app.post("/bad")
    async def bad(request: Request):
        async def handler():
            app.state.runs += 1
            return JSONResponse({"error": "no"}, status_code=422)
        return await run_once(store, request, user, "POST /bad", b"", handler)

    return app


@pytest.fixture(params=["memory", "redis"])
def store(request):
    if request.param == "memory":
        return MemoryIdempotencyStore(86400, clock=Clock())
    return RedisIdempotencyStore(fakeredis.FakeAsyncRedis(decode_responses=True), 86400)


def post(client, q="hi", key="k1", path="/chat"):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(path, json={"question": q}, headers=headers)


def test_retry_gets_the_first_answer(store):
    app = build(store)
    client = TestClient(app)
    first = post(client)
    again = post(client)
    assert first.json() == again.json() == {"answer": "run 1"}
    assert "idempotent-replay" not in first.headers
    assert again.headers["idempotent-replay"] == "true"
    assert app.state.runs == 1


def test_without_header_every_request_runs(store):
    app = build(store)
    client = TestClient(app)
    assert post(client, key=None).json() == {"answer": "run 1"}
    assert post(client, key=None).json() == {"answer": "run 2"}


def test_different_key_runs_again(store):
    app = build(store)
    client = TestClient(app)
    post(client, key="a")
    assert post(client, key="b").json() == {"answer": "run 2"}


def test_same_key_other_body_is_409(store):
    app = build(store)
    client = TestClient(app)
    post(client, q="one")
    r = post(client, q="two")
    assert r.status_code == 409 and "different request" in r.json()["detail"]
    assert app.state.runs == 1


def test_key_is_scoped_to_user_and_route(store):
    app_a, app_b = build(store, "u1"), build(store, "u2")
    ca, cb = TestClient(app_a), TestClient(app_b)
    post(ca)
    assert post(cb).json() == {"answer": "run 1"}  # another user, same key: its own first run
    assert app_b.state.runs == 1
    r1 = post(ca, path="/other")  # same user and key, another route
    assert r1.status_code == 201 and r1.json() == {"n": 2}


def test_status_and_body_of_a_response_are_replayed(store):
    app = build(store)
    client = TestClient(app)
    first = client.post("/other", headers={"Idempotency-Key": "k"})
    again = client.post("/other", headers={"Idempotency-Key": "k"})
    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json() == {"n": 1} and again.headers["idempotent-replay"] == "true"


def test_errors_are_not_kept_and_can_be_retried(store):
    app = build(store)
    client = TestClient(app)
    assert post(client, q="fail").status_code == 502
    assert post(client, q="fail").status_code == 502
    assert app.state.runs == 2  # the key was released after the error
    assert client.post("/bad", headers={"Idempotency-Key": "k"}).status_code == 422
    assert client.post("/bad", headers={"Idempotency-Key": "k"}).status_code == 422
    assert app.state.runs == 4


@pytest.mark.parametrize("key", ["", "a b", "x" * 129, "k/1", "k;drop"])
def test_invalid_key_is_400(store, key):
    client = TestClient(build(store))
    r = client.post("/chat", json={"question": "hi"}, headers={"Idempotency-Key": key})
    assert r.status_code == 400 and "Idempotency-Key" in r.json()["detail"]


def test_valid_keys(store):
    client = TestClient(build(store))
    for key in ("x" * 128, "a", "550e8400-e29b-41d4-a716-446655440000", "req_1.2:3"):
        assert post(client, key=key).status_code == 200


def test_retry_while_running_is_409(store):
    app = build(store)

    async def go():
        import httpx
        app.state.release = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            h = {"Idempotency-Key": "k"}
            first = asyncio.create_task(c.post("/chat", json={"question": "hi"}, headers=h))
            await asyncio.sleep(0.05)
            second = await c.post("/chat", json={"question": "hi"}, headers=h)
            assert second.status_code == 409 and second.headers["retry-after"] == "2"
            assert "still running" in second.json()["detail"]
            app.state.release.set()
            assert (await first).json() == {"answer": "run 1"}
            third = await c.post("/chat", json={"question": "hi"}, headers=h)
            assert third.json() == {"answer": "run 1"} and third.headers["idempotent-replay"] == "true"
    asyncio.run(go())
    assert app.state.runs == 1


def test_entries_expire_after_ttl():
    clock = Clock()
    store = MemoryIdempotencyStore(86400, clock=clock)
    app = build(store)
    client = TestClient(app)
    post(client)
    clock.now += 86399
    assert post(client).headers["idempotent-replay"] == "true"
    clock.now += 2
    assert post(client).json() == {"answer": "run 2"}


def test_abandoned_running_entry_unblocks_after_its_timeout():
    clock = Clock()
    store = MemoryIdempotencyStore(86400, running_seconds=60, clock=clock)

    async def go():
        assert (await store.begin("u1", "r", "k", "fp")).state == "new"  # worker dies here
        assert (await store.begin("u1", "r", "k", "fp")).state == "busy"
        clock.now += 61
        assert (await store.begin("u1", "r", "k", "fp")).state == "new"
    asyncio.run(go())


def test_redis_keys_have_ttls_and_hide_ids():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    store = RedisIdempotencyStore(client, 86400, running_seconds=180)

    async def go():
        await store.begin("user-77", "POST /chat", "k1", "fp")
        k = store_key("user-77", "POST /chat", "k1")
        assert 0 < await client.ttl(k) <= 180
        await store.finish("user-77", "POST /chat", "k1", "fp", 200, {"a": 1})
        assert 180 < await client.ttl(k) <= 86400
        assert "user-77" not in k
    asyncio.run(go())


def test_big_answer_is_not_kept(store):
    async def go():
        await store.begin("u1", "r", "k", "fp")
        await store.finish("u1", "r", "k", "fp", 200, {"x": "y" * 1_100_000})
        assert (await store.begin("u1", "r", "k", "fp")).state == "new"  # released, not stored
    asyncio.run(go())


def test_memory_store_is_bounded():
    store = MemoryIdempotencyStore(86400, max_entries=2)

    async def go():
        for k in ("a", "b", "c"):
            await store.begin("u1", "r", k, "fp")
        assert len(store.items) == 2
    asyncio.run(go())


def test_redis_down_runs_the_handler_anyway():
    class Broken:
        async def set(self, *a, **k):
            raise ConnectionError("down")

        get = delete = set

        async def aclose(self):
            raise ConnectionError("down")

    store = RedisIdempotencyStore(Broken(), 86400)
    app = build(store)
    client = TestClient(app)
    assert post(client).json() == {"answer": "run 1"}
    assert post(client).json() == {"answer": "run 2"}  # no replay, but no failure either

    asyncio.run(store.close())


def test_damaged_redis_entry_is_replaced():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    store = RedisIdempotencyStore(client, 86400)

    async def go():
        await client.set(store_key("u1", "r", "k"), "garbage")
        assert (await store.begin("u1", "r", "k", "fp")).state == "new"
    asyncio.run(go())


def test_null_store_and_no_user_just_run():
    app = build(NullIdempotency())
    client = TestClient(app)
    assert post(client).json() == {"answer": "run 1"}
    assert post(client).json() == {"answer": "run 2"}
    app = build(MemoryIdempotencyStore(60), user=None)
    client = TestClient(app)
    assert post(client).json() == {"answer": "run 1"}
    assert post(client).json() == {"answer": "run 2"}


def test_create_idempotency_choices():
    async def go():
        assert isinstance(await create_idempotency("", 0), NullIdempotency)
        assert isinstance(await create_idempotency("", 60), MemoryIdempotencyStore)
        redis = await create_idempotency("redis://localhost:6399/0", 60)
        assert isinstance(redis, RedisIdempotencyStore)
        await redis.close()
    asyncio.run(go())

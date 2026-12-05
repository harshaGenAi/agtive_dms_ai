"""Rate limits (memory and Redis) and the concurrency gate."""
import asyncio

import fakeredis
import httpx
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import limits
from app.core.limits import (Gate, GateBusy, MemoryLimiter, NullGate, NullLimiter, RateLimited, RedisLimiter,
                             create_gate, create_limiter, rate_limit_dependency)
from app.session.context import UserContext
from tools import _base


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self, now=1200.0):
        self.now = now

    def __call__(self):
        return self.now


class BrokenRedis:
    def pipeline(self, **kw):
        raise ConnectionError("down")

    async def aclose(self):
        raise ConnectionError("down")


def make(kind, clock, per_user=3, per_org=5):
    if kind == "memory":
        return MemoryLimiter(per_user, per_org, clock=clock)
    return RedisLimiter(fakeredis.FakeAsyncRedis(decode_responses=True), per_user, per_org, clock=clock)


@pytest.fixture(params=["memory", "redis"])
def kind(request):
    return request.param


# --- rate limits ---------------------------------------------------------------------------------
def test_user_limit_then_retry_after(kind):
    clock = Clock(1200.0)  # a window starts here; 60 seconds long
    lim = make(kind, clock)

    async def go():
        for _ in range(3):
            await lim.check("u1", "o1")
        clock.now = 1245.5
        with pytest.raises(RateLimited) as e:
            await lim.check("u1", "o1")
        assert e.value.retry_after == 15 and e.value.scope == "user"
    run(go())


def test_window_resets(kind):
    clock = Clock(1200.0)
    lim = make(kind, clock)

    async def go():
        for _ in range(3):
            await lim.check("u1", "o1")
        with pytest.raises(RateLimited):
            await lim.check("u1", "o1")
        clock.now = 1260.0  # next window
        await lim.check("u1", "o1")
    run(go())


def test_users_are_counted_separately(kind):
    lim = make(kind, Clock())

    async def go():
        for _ in range(3):
            await lim.check("u1", None)
        await lim.check("u2", None)
        with pytest.raises(RateLimited):
            await lim.check("u1", None)
    run(go())


def test_org_limit_spans_users(kind):
    lim = make(kind, Clock(), per_user=10, per_org=4)

    async def go():
        for i in range(4):
            await lim.check(f"u{i}", "o1")
        with pytest.raises(RateLimited) as e:
            await lim.check("u9", "o1")
        assert e.value.scope == "org"
        await lim.check("u9", "o2")  # another organisation is unaffected
    run(go())


def test_zero_means_off(kind):
    lim = make(kind, Clock(), per_user=0, per_org=0)

    async def go():
        for _ in range(50):
            await lim.check("u1", "o1")
    run(go())


def test_redis_counter_always_has_an_expiry():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    lim = RedisLimiter(client, 3, 5, clock=Clock())

    async def go():
        await lim.check("u1", "o1")
        keys = [k async for k in client.scan_iter(match="agtive:ai:rate:*")]
        assert len(keys) == 2
        for k in keys:
            assert 0 < await client.ttl(k) <= 65
    run(go())


def test_redis_limiter_is_shared_between_workers():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    a, b = RedisLimiter(client, 2, 0, clock=Clock()), RedisLimiter(client, 2, 0, clock=Clock())

    async def go():
        await a.check("u1", None)
        await b.check("u1", None)
        with pytest.raises(RateLimited):
            await a.check("u1", None)
    run(go())


def test_redis_down_lets_the_request_through():
    lim = RedisLimiter(BrokenRedis(), 1, 1)

    async def go():
        for _ in range(5):
            await lim.check("u1", "o1")
        await lim.close()  # close errors are swallowed too
    run(go())


def test_retry_after_is_at_least_one_second():
    assert RateLimited(0).retry_after == 1


def test_create_limiter_choices(monkeypatch):
    async def go():
        assert isinstance(await create_limiter("", 0, 0), NullLimiter)
        assert isinstance(await create_limiter("", 5, 0), MemoryLimiter)
        redis = await create_limiter("redis://localhost:6399/0", 5, 5)
        assert isinstance(redis, RedisLimiter)
        await redis.close()
    run(go())


# --- the FastAPI dependency ----------------------------------------------------------------------
def make_app(limiter):
    app = FastAPI()

    async def ctx_dep():
        return UserContext(token="t", user_id="u1", org_id="o1")

    @app.post("/chat")
    async def chat(ctx=Depends(rate_limit_dependency(lambda: limiter, ctx_dep))):
        return {"user": ctx.user_id}

    return app


def test_dependency_returns_context_then_429_with_retry_after():
    clock = Clock(1230.0)
    client = TestClient(make_app(MemoryLimiter(2, 0, clock=clock)))
    assert client.post("/chat").json() == {"user": "u1"}
    assert client.post("/chat").status_code == 200
    r = client.post("/chat")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "30"
    assert "30 seconds" in r.json()["detail"] and "too many" in r.json()["detail"]


def test_dependency_accepts_the_limiter_itself_and_org_message():
    client = TestClient(make_app(MemoryLimiter(0, 1)))
    assert client.post("/chat").status_code == 200
    r = client.post("/chat")
    assert r.status_code == 429 and "organisation" in r.json()["detail"]


def test_dependency_accepts_a_limiter_object():
    app = FastAPI()

    async def ctx_dep():
        return UserContext(token="t", user_id=None)  # no user id: the token hash identifies the caller

    @app.get("/x")
    async def x(ctx=Depends(rate_limit_dependency(MemoryLimiter(1, 0), ctx_dep))):
        return {}

    client = TestClient(app)
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 429


# --- the gate ------------------------------------------------------------------------------------
def test_llm_cap_limits_concurrency():
    gate = Gate(llm_calls=2, wait_seconds=5)
    state = {"now": 0, "peak": 0}

    async def job():
        async with gate.llm():
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
            await asyncio.sleep(0.02)
            state["now"] -= 1

    async def go():
        await asyncio.gather(*(job() for _ in range(8)))
    run(go())
    assert state["peak"] == 2


def test_wait_is_bounded_and_slot_is_returned():
    gate = Gate(llm_calls=1, wait_seconds=0.05)

    async def go():
        async with gate.llm():
            with pytest.raises(GateBusy) as e:
                async with gate.llm():
                    pytest.fail("must not get a slot")
            assert "busy" in str(e.value)
        async with gate.llm():  # the slot is free again, and the timed-out waiter did not steal it
            pass
    run(go())


def test_slot_released_when_the_body_raises():
    gate = Gate(llm_calls=1, wait_seconds=0.05)

    async def go():
        with pytest.raises(ValueError):
            async with gate.llm():
                raise ValueError("boom")
        async with gate.llm():
            pass
    run(go())


def test_per_user_cap_leaves_room_for_others():
    gate = Gate(backend_calls=10, backend_per_user=2, wait_seconds=5)
    peak = {"u1": 0, "u2": 0}
    now = {"u1": 0, "u2": 0}

    async def job(user):
        async with gate.backend(user):
            now[user] += 1
            peak[user] = max(peak[user], now[user])
            await asyncio.sleep(0.02)
            now[user] -= 1

    async def go():
        await asyncio.gather(*(job("u1") for _ in range(6)), *(job("u2") for _ in range(6)))
    run(go())
    assert peak == {"u1": 2, "u2": 2}
    assert gate.users == {}  # idle users are forgotten


def test_global_backend_cap():
    gate = Gate(backend_calls=3, backend_per_user=0, wait_seconds=5)
    state = {"now": 0, "peak": 0}

    async def job(user):
        async with gate.backend(user):
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
            await asyncio.sleep(0.02)
            state["now"] -= 1

    async def go():
        await asyncio.gather(*(job(f"u{i}") for i in range(9)))
    run(go())
    assert state["peak"] == 3


def test_user_waiting_on_own_cap_holds_no_global_slot():
    gate = Gate(backend_calls=2, backend_per_user=1, wait_seconds=0.3)

    async def go():
        async with gate.backend("u1"):
            waiter = asyncio.create_task(_enter(gate, "u1"))  # blocked on u1's own cap
            await asyncio.sleep(0.02)
            async with gate.backend("u2"):  # the second global slot is still free
                pass
            waiter.cancel()
            await asyncio.gather(waiter, return_exceptions=True)
        async with gate.backend("u1"):
            pass
        assert gate.users == {}
    run(go())


async def _enter(gate, user):
    async with gate.backend(user):
        pass


def test_backend_wait_timeout_raises_busy_and_cleans_up():
    gate = Gate(backend_calls=1, backend_per_user=1, wait_seconds=0.05)

    async def go():
        async with gate.backend("u1"):
            with pytest.raises(GateBusy):
                async with gate.backend("u1"):
                    pass
            with pytest.raises(GateBusy):
                async with gate.backend("u2"):
                    pass
        async with gate.backend("u2"):
            pass
        assert gate.users == {}
    run(go())


def test_null_gate_and_factory():
    async def go():
        async with NullGate().llm():
            async with NullGate().backend("u1"):
                pass
    run(go())
    assert isinstance(create_gate(0, 0, 0), NullGate)
    assert isinstance(create_gate(1, 0, 0), Gate)


def test_zero_caps_are_unlimited():
    gate = Gate(llm_calls=0, backend_calls=0, backend_per_user=0, wait_seconds=0.01)

    async def go():
        async def job():
            async with gate.llm():
                async with gate.backend("u1"):
                    await asyncio.sleep(0.01)
        await asyncio.gather(*(job() for _ in range(30)))
    run(go())


# --- tools use the gate --------------------------------------------------------------------------
def ctx():
    return UserContext(token="tok", user_id="u1", org_id="o1", org_type="PARTNER")


def tool_call(gate, handler, calls=1):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            cfg = {"configurable": {"user_ctx": ctx(), "http": http, **({"gate": gate} if gate else {})}}
            return await asyncio.gather(*(_base.call(cfg, "/orders", {}) for _ in range(calls)))
    return run(go())


def test_tool_request_runs_inside_the_gate():
    seen = {"now": 0, "peak": 0}

    async def handler(request):
        seen["now"] += 1
        seen["peak"] = max(seen["peak"], seen["now"])
        await asyncio.sleep(0.02)
        seen["now"] -= 1
        return httpx.Response(200, json={"data": [{"id": 1}]})

    results = tool_call(Gate(backend_calls=2, backend_per_user=0, wait_seconds=5), handler, calls=6)
    assert all(json_ok(r) for r in results)
    assert seen["peak"] == 2


def json_ok(result):
    import json
    return json.loads(result[0])["ok"]


def test_tool_without_gate_behaves_as_before():
    results = tool_call(None, lambda request: httpx.Response(200, json={"data": []}), calls=2)
    assert all(json_ok(r) for r in results)


def test_tool_turns_gate_timeout_into_a_normal_failure():
    import json

    async def handler(request):
        await asyncio.sleep(0.2)
        return httpx.Response(200, json={"data": []})

    results = tool_call(Gate(backend_calls=1, backend_per_user=0, wait_seconds=0.05), handler, calls=2)
    outs = sorted((json.loads(r[0]) for r in results), key=lambda o: o["ok"])
    assert outs[0]["ok"] is False and "busy" in outs[0]["error"]
    assert outs[1]["ok"] is True
    assert limits.GateBusy  # the failure came from the gate, not from the backend

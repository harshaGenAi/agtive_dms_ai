"""The per-token user-context cache: hits, expiry, isolation between tokens, failures never cached."""
import asyncio
import base64
import json

import fakeredis
import httpx
import pytest

from app.session import context
from app.session.context import UserContext, build_context, set_context_cache
from app.session.context_cache import (MemoryContextCache, NullContextCache, RedisContextCache, context_key,
                                       create_context_cache)


def run(coro):
    return asyncio.run(coro)


def jwt(sub):
    body = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode().rstrip("=")
    return f"h.{body}.s"


MENU = {"data": [{"module_id": "PRT005", "permissions": {"view": True}}]}


class Backend:
    """A fake backend that counts calls and answers per token."""

    def __init__(self, menu_status=200, me_status=200):
        self.calls = []
        self.menu_status = menu_status
        self.me_status = me_status

    def handler(self, request):
        token = request.headers["authorization"].split()[1]
        self.calls.append((request.url.path, token))
        if request.url.path.endswith("/auth/menu"):
            return httpx.Response(self.menu_status, json=MENU)
        if self.me_status != 200:
            return httpx.Response(self.me_status, json={})
        return httpx.Response(200, json={"data": {"user_id": f"user-of-{token}", "org_id": "o1", "org_type": "PARTNER",
                                                  "role": {"name": "Admin"}}})

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))


@pytest.fixture(autouse=True)
def no_cache_after():
    yield
    set_context_cache(None)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture(params=["memory", "redis"])
def cache(request):
    clock = Clock()
    if request.param == "memory":
        c = MemoryContextCache(120, clock=clock)
    else:
        c = RedisContextCache(fakeredis.FakeAsyncRedis(decode_responses=True), 120)
    c.clock = clock
    return c


def test_second_call_is_served_from_cache(cache):
    backend = Backend()
    set_context_cache(cache)

    async def go():
        async with backend.client() as http:
            a = await build_context("tokA", http)
            b = await build_context("tokA", http)
        return a, b
    a, b = run(go())
    assert len(backend.calls) == 2  # menu + me, once
    assert b.user_id == "user-of-tokA" and b.org_type == "PARTNER" and b.role == "Admin"
    assert b.allowed_modules == {"PRT005"} and b.token == "tokA"
    assert a == b


def test_tokens_never_mix(cache):
    backend = Backend()
    set_context_cache(cache)

    async def go():
        async with backend.client() as http:
            a = await build_context("tokA", http)
            b = await build_context("tokB", http)
            a2 = await build_context("tokA", http)
            b2 = await build_context("tokB", http)
        return a, b, a2, b2
    a, b, a2, b2 = run(go())
    assert (a.user_id, b.user_id) == ("user-of-tokA", "user-of-tokB")
    assert (a2.user_id, a2.token) == ("user-of-tokA", "tokA")
    assert (b2.user_id, b2.token) == ("user-of-tokB", "tokB")
    assert len(backend.calls) == 4


def test_memory_entry_expires():
    clock = Clock()
    cache = MemoryContextCache(120, clock=clock)
    backend = Backend()
    set_context_cache(cache)

    async def go():
        async with backend.client() as http:
            await build_context("tokA", http)
            clock.now += 119
            await build_context("tokA", http)
            assert len(backend.calls) == 2
            clock.now += 2
            await build_context("tokA", http)
    run(go())
    assert len(backend.calls) == 4


def test_redis_entry_has_a_ttl_and_holds_no_token():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    set_context_cache(RedisContextCache(client, 120))
    backend = Backend()

    async def go():
        async with backend.client() as http:
            await build_context("secret-token-value", http)
        keys = [k async for k in client.scan_iter(match="*")]
        assert keys == [context_key("secret-token-value")]
        assert "secret-token-value" not in keys[0]
        assert 0 < await client.ttl(keys[0]) <= 120
        assert "token" not in json.loads(await client.get(keys[0]))
    run(go())


def test_failed_menu_is_not_cached(cache):
    backend = Backend(menu_status=500)
    set_context_cache(cache)

    async def go():
        async with backend.client() as http:
            for _ in range(2):
                with pytest.raises(httpx.HTTPStatusError):
                    await build_context("tokA", http)
            backend.menu_status = 200
            return await build_context("tokA", http)
    ctx = run(go())
    assert ctx.allowed_modules == {"PRT005"}
    assert len(backend.calls) == 4  # two failed menu calls, then menu + me


def test_failed_profile_is_not_cached(cache):
    backend = Backend(me_status=500)
    set_context_cache(cache)

    async def go():
        async with backend.client() as http:
            first = await build_context(jwt("jwt-user"), http)
            backend.me_status = 200
            second = await build_context(jwt("jwt-user"), http)
        return first, second
    first, second = run(go())
    assert first.user_id == "jwt-user"  # the JWT fallback served this one, but it was not kept
    assert second.user_id.startswith("user-of-")


def test_ttl_zero_and_no_cache_always_call_backend():
    backend = Backend()

    async def go():
        async with backend.client() as http:
            await build_context("tokA", http)
            await build_context("tokA", http)
            set_context_cache(NullContextCache())
            await build_context("tokA", http)
    run(go())
    assert len(backend.calls) == 6


def test_redis_down_is_a_miss_not_an_error():
    class Broken:
        async def get(self, *a, **k):
            raise ConnectionError("down")

        set = get

        async def aclose(self):
            raise ConnectionError("down")

    cache = RedisContextCache(Broken(), 120)
    set_context_cache(cache)
    backend = Backend()

    async def go():
        async with backend.client() as http:
            ctx = await build_context("tokA", http)
        await cache.close()
        return ctx
    assert run(go()).user_id == "user-of-tokA"


def test_damaged_entry_is_a_miss():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    set_context_cache(RedisContextCache(client, 120))
    backend = Backend()

    async def go():
        await client.set(context_key("tokA"), "not json")
        async with backend.client() as http:
            return await build_context("tokA", http)
    assert run(go()).user_id == "user-of-tokA"


def test_memory_cache_is_bounded():
    cache = MemoryContextCache(120, max_entries=2)

    async def go():
        for t in ("a", "b", "c"):
            await cache.set(t, UserContext(token=t, user_id=t))
        assert await cache.get("a") is None
        assert (await cache.get("c")).user_id == "c"
    run(go())


def test_create_context_cache_choices():
    async def go():
        assert isinstance(await create_context_cache("", 0), NullContextCache)
        assert isinstance(await create_context_cache("", 5), MemoryContextCache)
        redis = await create_context_cache("redis://localhost:6399/0", 5)
        assert isinstance(redis, RedisContextCache)
        await redis.close()
    run(go())
    assert context._cache is None  # creating a cache does not install it

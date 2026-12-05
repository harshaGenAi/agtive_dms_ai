"""The short-lived tool-result cache: stores, keys, and how `call` uses it."""
import asyncio
import json

import fakeredis
import httpx
import pytest

from app.core.cache import MemoryCache, NullCache, RedisCache, SingleFlight, cache_key, create_cache
from app.session.context import UserContext
from tools._base import call


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def result(text="x", ok=True):
    return text, {"endpoint": "GET /p", "ok": ok}


# ---- keys ----
def test_key_depends_on_user_token_and_request():
    base = cache_key("u1", "tok", ["/p", {"a": 1}])
    assert base == cache_key("u1", "tok", ["/p", {"a": 1}])
    assert base == cache_key("u1", "tok", ["/p", {"a": 1}])
    assert len({base, cache_key("u2", "tok", ["/p", {"a": 1}]), cache_key("u1", "tok2", ["/p", {"a": 1}]),
                cache_key("u1", "tok", ["/p", {"a": 2}]), cache_key("u1", "tok", ["/q", {"a": 1}])}) == 5
    assert base.startswith("agtive:ai:tool:u1:")
    assert "tok" not in base.split(":", 4)[-1].replace("tool", "")  # the token itself is never in the key


def test_key_ignores_dict_order():
    assert cache_key("u", "t", {"a": 1, "b": 2}) == cache_key("u", "t", {"b": 2, "a": 1})


# ---- memory store ----
def test_memory_hit_then_expiry():
    clock = Clock()
    c = MemoryCache(ttl=60, clock=clock)
    run(c.set("k", result("hello")))
    assert run(c.get("k")) == ("hello", {"endpoint": "GET /p", "ok": True})
    clock.now += 59
    assert run(c.get("k")) is not None
    clock.now += 2
    assert run(c.get("k")) is None and c.size == 0


def test_memory_drops_the_oldest_when_full():
    c = MemoryCache(ttl=60, max_bytes=400)
    for i in range(5):
        run(c.set(f"k{i}", result("y" * 100)))
    assert run(c.get("k0")) is None and run(c.get("k4")) is not None
    assert c.size <= 400


def test_a_result_that_is_too_big_is_not_kept():
    c = MemoryCache(ttl=60)
    run(c.set("k", result("z" * 1_100_000)))
    assert run(c.get("k")) is None


def test_clear_user_only_clears_that_user():
    c = MemoryCache(ttl=60)
    run(c.set(cache_key("u1", "t", 1), result()))
    run(c.set(cache_key("u12", "t", 1), result()))  # a user id that starts with the other's must not match
    run(c.set(cache_key("u2", "t", 1), result()))
    run(c.clear_user("u1"))
    assert run(c.get(cache_key("u1", "t", 1))) is None
    assert run(c.get(cache_key("u12", "t", 1))) is not None and run(c.get(cache_key("u2", "t", 1))) is not None


# ---- redis store ----
def redis_cache(ttl=60):
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    return RedisCache(client, ttl), client


def test_redis_round_trip_with_ttl_and_shared_between_instances():
    a, client = redis_cache(ttl=30)
    run(a.set("agtive:ai:tool:u1:x:1", result("hi")))
    assert run(RedisCache(client, 30).get("agtive:ai:tool:u1:x:1"))[0] == "hi"
    assert 0 < run(client.ttl("agtive:ai:tool:u1:x:1")) <= 30


def test_redis_clear_user():
    c, client = redis_cache()
    for user in ("u1", "u12", "u2"):
        run(c.set(cache_key(user, "t", 1), result()))
    run(c.clear_user("u1"))
    assert run(c.get(cache_key("u1", "t", 1))) is None
    assert run(c.get(cache_key("u12", "t", 1))) is not None


def test_redis_ignores_a_corrupt_value():
    c, client = redis_cache()
    run(client.set("k", "not json"))
    run(client.set("k2", json.dumps([1, 2])))
    assert run(c.get("k")) is None and run(c.get("k2")) is None


def test_redis_down_is_a_miss_not_an_error():
    class Broken:
        async def get(self, *a, **k): raise ConnectionError("down")
        async def set(self, *a, **k): raise ConnectionError("down")
        def scan_iter(self, *a, **k): raise ConnectionError("down")
    c = RedisCache(Broken(), 60)
    assert run(c.get("k")) is None
    run(c.set("k", result()))
    run(c.clear_user("u1"))


def test_create_cache_picks_the_store():
    assert isinstance(run(create_cache("", 0)), NullCache)
    assert isinstance(run(create_cache("redis://localhost:6379/0", 0)), NullCache)  # ttl 0 wins
    assert isinstance(run(create_cache("", 60)), MemoryCache)
    assert isinstance(run(create_cache("redis://localhost:6379/0", 60)), RedisCache)


# ---- single flight ----
def test_identical_loads_started_together_run_once():
    calls = []

    async def loader():
        calls.append(1)
        await asyncio.sleep(0.05)
        return result("shared")

    async def go():
        flight = SingleFlight()
        return await asyncio.gather(*(flight.run("k", loader) for _ in range(4)))

    out = run(go())
    assert len(calls) == 1 and all(o[0] == "shared" for o in out)


def test_a_failed_load_reaches_everyone_waiting_and_is_not_remembered():
    state = {"n": 0}

    async def loader():
        state["n"] += 1
        await asyncio.sleep(0.02)
        raise RuntimeError("boom")

    async def go():
        flight = SingleFlight()
        out = await asyncio.gather(*(flight.run("k", loader) for _ in range(3)), return_exceptions=True)
        assert all(isinstance(o, RuntimeError) for o in out) and state["n"] == 1
        with pytest.raises(RuntimeError):
            await flight.run("k", loader)  # the next call tries again
        assert state["n"] == 2
    run(go())


# ---- through `call` ----
def ctx(user="u1", token="tok"):
    return UserContext(token=token, user_id=user, org_id="o1", org_type="PARTNER", allowed_modules=set())


class Backend:
    def __init__(self, status=200):
        self.requests = []
        self.status = status

    def __call__(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "no"})
        return httpx.Response(200, json={"data": [{"order_id": "A", "mobile": "9876543210"}], "total": 1})


def do_call(backend, cache=None, flight=None, user="u1", token="tok", args=None, path="/orders/list", times=1,
            parallel=False, **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            config = {"configurable": {"user_ctx": ctx(user, token), "http": http, "cache": cache, "flight": flight}}
            one = lambda: call(config, path, args or {"limit": 5}, **kw)  # noqa: E731
            if parallel:
                return await asyncio.gather(*(one() for _ in range(times)))
            return [await one() for _ in range(times)]
    return run(go())


def test_a_repeated_read_goes_to_the_backend_once():
    backend, cache = Backend(), MemoryCache(60)
    first, second = do_call(backend, cache, times=2)
    assert len(backend.requests) == 1
    assert first[0] == second[0]
    assert "cached" not in first[1] and second[1]["cached"] is True
    assert second[1]["endpoint"] == "GET /orders/list" and second[1]["ok"] is True


def test_no_cache_or_ttl_zero_means_every_read_goes_out():
    for cache in (None, NullCache()):
        backend = Backend()
        do_call(backend, cache, times=2)
        assert len(backend.requests) == 2


def test_other_users_and_other_requests_do_not_share_entries():
    backend, cache = Backend(), MemoryCache(60)
    do_call(backend, cache)
    do_call(backend, cache, user="u2")                    # another user
    do_call(backend, cache, token="new-login")            # same user, new token
    do_call(backend, cache, args={"limit": 6})            # other arguments
    do_call(backend, cache, path="/invoices/list")        # other route
    do_call(backend, cache, fields=["order_id"])          # other field list
    assert len(backend.requests) == 6


def test_a_failure_is_not_cached():
    backend, cache = Backend(status=500), MemoryCache(60)
    do_call(backend, cache, times=2)
    assert len(backend.requests) == 2 and not cache.items


def test_the_cache_holds_the_slimmed_result_not_the_raw_reply():
    backend, cache = Backend(), MemoryCache(60)
    do_call(backend, cache, fields=["order_id"])
    stored = " ".join(raw for _, raw in cache.items.values())
    assert "9876543210" not in stored and "order_id" in stored


def test_a_user_with_no_id_is_never_cached():
    backend, cache = Backend(), MemoryCache(60)
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            config = {"configurable": {"user_ctx": ctx(user=None), "http": http, "cache": cache}}
            await call(config, "/orders/list", {})
            await call(config, "/orders/list", {})
    run(go())
    assert not cache.items


def test_parallel_identical_reads_make_one_backend_call():
    backend, cache = Backend(), MemoryCache(60)
    out = do_call(backend, cache, flight=SingleFlight(), times=4, parallel=True)
    assert len(backend.requests) == 1 and len({o[0] for o in out}) == 1


def test_enrich_functions_with_the_same_route_do_not_collide():
    backend, cache = Backend(), MemoryCache(60)
    def one(rows): return {"a": 1}
    def two(rows): return {"b": 2}
    first = do_call(backend, cache, enrich=one)[0]
    second = do_call(backend, cache, enrich=two)[0]
    assert len(backend.requests) == 2
    assert json.loads(first[0])["note"].get("a") == 1 and json.loads(second[0])["note"].get("b") == 2


def test_an_upload_clears_the_users_cached_reads():
    from tools.files.uploads import _upload
    cache = MemoryCache(60)
    run(cache.set(cache_key("u1", "tok", 1), result()))
    run(cache.set(cache_key("u2", "tok", 1), result()))
    config = {"configurable": {"user_ctx": ctx(), "cache": cache}}  # no http or store: the upload itself fails fast
    out = run(_upload(config, "products", "/p", "file", "f1", "zip", None))
    assert json.loads(out[0])["ok"] is False
    assert run(cache.get(cache_key("u1", "tok", 1))) is None
    assert run(cache.get(cache_key("u2", "tok", 1))) is not None

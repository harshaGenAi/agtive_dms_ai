"""Short-lived cache of tool results.

One question can make the same backend read twice (the model repeats a call), and the totals tools read 20 to 30
pages. Caching the finished tool result for under a minute saves those reads without changing what the model sees.

What is cached is the result a tool hands to the model, after it was slimmed and redacted, never the backend's raw
reply, so a phone number or PIN the backend should not have sent never lands in Redis.

Every key starts with the user id, so one user can never be served another's result. The token's hash is in the key
too: a new login starts with an empty cache. `clear_user` empties a user's entries (after an upload changed data).

Two stores with one interface: MemoryCache (this process) and RedisCache (shared by every worker, used when REDIS_URL
is set). A broken Redis is a cache miss, never an error. A TTL of 0 turns caching off.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable, Protocol

logger = logging.getLogger(__name__)

MAX_VALUE_BYTES = 1_000_000      # a result bigger than this is not cached
MAX_MEMORY_BYTES = 64_000_000    # the memory cache drops its oldest entries beyond this

Loaded = tuple[str, dict[str, Any]]  # (the tool's text for the model, its citation)


def cache_key(user_id: str, token: str, parts: Any, prefix: str = "agtive:ai:tool:") -> str:
    """{prefix}{user_id}:{token hash}:{hash of what was asked}. `parts` must be JSON-able."""
    asked = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:32]
    who = hashlib.sha256(token.encode()).hexdigest()[:12]
    return f"{prefix}{user_id}:{who}:{asked}"


class ToolCache(Protocol):
    ttl: int

    async def get(self, key: str) -> Loaded | None: ...

    async def set(self, key: str, value: Loaded) -> None: ...

    async def clear_user(self, user_id: str) -> None: ...

    async def close(self) -> None: ...


def _dump(value: Loaded) -> str | None:
    text = json.dumps([value[0], value[1]], default=str)
    return text if len(text) <= MAX_VALUE_BYTES else None


def _load(raw: str | None) -> Loaded | None:
    if not raw:
        return None
    try:
        text, source = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return (text, source) if isinstance(text, str) and isinstance(source, dict) else None


class NullCache:
    ttl = 0

    async def get(self, key: str) -> Loaded | None:
        return None

    async def set(self, key: str, value: Loaded) -> None:
        return None

    async def clear_user(self, user_id: str) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryCache:
    def __init__(self, ttl: int, max_bytes: int = MAX_MEMORY_BYTES, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl = ttl
        self.max_bytes = max_bytes
        self.clock = clock
        self.items: OrderedDict[str, tuple[float, str]] = OrderedDict()  # key -> (expires at, json)
        self.size = 0

    def _drop(self, key: str) -> None:
        _, raw = self.items.pop(key)
        self.size -= len(raw)

    async def get(self, key: str) -> Loaded | None:
        entry = self.items.get(key)
        if entry is None:
            return None
        if entry[0] <= self.clock():
            self._drop(key)
            return None
        self.items.move_to_end(key)
        return _load(entry[1])

    async def set(self, key: str, value: Loaded) -> None:
        raw = _dump(value)
        if raw is None:
            return
        if key in self.items:
            self._drop(key)
        self.items[key] = (self.clock() + self.ttl, raw)
        self.size += len(raw)
        while self.size > self.max_bytes and self.items:
            self._drop(next(iter(self.items)))

    async def clear_user(self, user_id: str) -> None:
        prefix = f"agtive:ai:tool:{user_id}:"
        for key in [k for k in self.items if k.startswith(prefix)]:
            self._drop(key)

    async def close(self) -> None:
        self.items.clear()
        self.size = 0


class RedisCache:
    def __init__(self, client: Any, ttl: int) -> None:
        self.client = client  # redis.asyncio.Redis created with decode_responses=True
        self.ttl = ttl

    async def get(self, key: str) -> Loaded | None:
        try:
            return _load(await self.client.get(key))
        except Exception:
            logger.warning("tool_cache_unavailable", extra={"op": "get"}, exc_info=True)
            return None

    async def set(self, key: str, value: Loaded) -> None:
        raw = _dump(value)
        if raw is None:
            return
        try:
            await self.client.set(key, raw, ex=self.ttl)
        except Exception:
            logger.warning("tool_cache_unavailable", extra={"op": "set"}, exc_info=True)

    async def clear_user(self, user_id: str) -> None:
        try:
            keys = [k async for k in self.client.scan_iter(match=f"agtive:ai:tool:{user_id}:*", count=200)]
            if keys:
                await self.client.delete(*keys)
        except Exception:
            logger.warning("tool_cache_unavailable", extra={"op": "clear"}, exc_info=True)

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            logger.debug("tool_cache_close_failed", exc_info=True)


class SingleFlight:
    """Two identical reads started together (parallel tool calls, or two chats of one user) make one backend call."""

    def __init__(self) -> None:
        self.running: dict[str, asyncio.Future] = {}

    async def run(self, key: str, loader: Callable[[], Awaitable[Loaded]]) -> Loaded:
        pending = self.running.get(key)
        if pending is not None:
            return await asyncio.shield(pending)
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self.running[key] = future
        try:
            result = await loader()
            future.set_result(result)
            return result
        except BaseException as e:
            future.set_exception(e)
            future.exception()  # mark it retrieved, so a lone caller does not log "never retrieved"
            raise
        finally:
            self.running.pop(key, None)


async def create_cache(redis_url: str, ttl: int) -> ToolCache:
    """NullCache when ttl is 0, RedisCache when REDIS_URL is set, else MemoryCache."""
    if ttl <= 0:
        logger.info("tool_cache=off")
        return NullCache()
    if not redis_url:
        logger.info("tool_cache=memory ttl=%ss", ttl)
        return MemoryCache(ttl)
    from redis import asyncio as aioredis

    client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                               health_check_interval=30)
    logger.info("tool_cache=redis ttl=%ss", ttl)
    return RedisCache(client, ttl)

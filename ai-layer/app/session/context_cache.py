"""Short-lived cache of the user context (the menu and profile calls made for every request).

`build_context` calls /auth/menu and /users/me before each chat turn. Keeping the finished context for a couple of
minutes saves those two backend calls on every request after the first. The price: a menu change (a revoked
permission) shows up after at most TOKEN_CONTEXT_CACHE_SECONDS. The backend still checks the token on every tool call.

The key is the SHA-256 of the token, never the token, so two tokens never share an entry and Redis never holds a
token. The stored value holds no token either. Only a complete result is cached (both calls succeeded); a failure
raises before anything is stored.

Two stores with one interface: MemoryContextCache (this process) and RedisContextCache (shared by every worker, used
when REDIS_URL is set). A broken Redis is a cache miss, never an error. A TTL of 0 turns caching off.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Callable, Protocol

logger = logging.getLogger(__name__)

MAX_MEMORY_ENTRIES = 5000
FIELDS = ("user_id", "org_id", "org_type", "role")


def context_key(token: str, prefix: str = "agtive:ai:ctx:") -> str:
    return prefix + hashlib.sha256(token.encode()).hexdigest()


def dump_context(ctx: Any) -> str:
    """The context as JSON, without the token."""
    data = {k: getattr(ctx, k) for k in FIELDS}
    data["allowed_modules"] = sorted(ctx.allowed_modules)
    return json.dumps(data)


def load_context(raw: str | None, token: str, factory: Callable[..., Any]) -> Any | None:
    """A context built from stored JSON with the caller's own token, or None if the entry is missing or damaged."""
    if not raw:
        return None
    try:
        data = json.loads(raw)
        modules = {str(m) for m in data["allowed_modules"]}
        values = {k: (str(data[k]) if data.get(k) is not None else None) for k in FIELDS}
    except (TypeError, ValueError, KeyError):
        return None
    return factory(token=token, allowed_modules=modules, **values)


class ContextCache(Protocol):
    ttl: int

    async def get(self, token: str) -> Any | None: ...

    async def set(self, token: str, ctx: Any) -> None: ...

    async def close(self) -> None: ...


class NullContextCache:
    ttl = 0

    async def get(self, token: str) -> Any | None:
        return None

    async def set(self, token: str, ctx: Any) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryContextCache:
    def __init__(self, ttl: int, max_entries: int = MAX_MEMORY_ENTRIES,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self.clock = clock
        self.items: OrderedDict[str, tuple[float, str]] = OrderedDict()  # key -> (expires at, json)

    async def get(self, token: str) -> Any | None:
        from app.session.context import UserContext

        key = context_key(token)
        entry = self.items.get(key)
        if entry is None:
            return None
        if entry[0] <= self.clock():
            del self.items[key]
            return None
        self.items.move_to_end(key)
        return load_context(entry[1], token, UserContext)

    async def set(self, token: str, ctx: Any) -> None:
        key = context_key(token)
        self.items[key] = (self.clock() + self.ttl, dump_context(ctx))
        self.items.move_to_end(key)
        while len(self.items) > self.max_entries:
            self.items.popitem(last=False)

    async def close(self) -> None:
        self.items.clear()


class RedisContextCache:
    def __init__(self, client: Any, ttl: int) -> None:
        self.client = client  # redis.asyncio.Redis created with decode_responses=True
        self.ttl = ttl

    async def get(self, token: str) -> Any | None:
        from app.session.context import UserContext

        try:
            return load_context(await self.client.get(context_key(token)), token, UserContext)
        except Exception:
            logger.warning("context_cache_unavailable", extra={"op": "get"}, exc_info=True)
            return None

    async def set(self, token: str, ctx: Any) -> None:
        try:
            await self.client.set(context_key(token), dump_context(ctx), ex=self.ttl)
        except Exception:
            logger.warning("context_cache_unavailable", extra={"op": "set"}, exc_info=True)

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            logger.debug("context_cache_close_failed", exc_info=True)


async def create_context_cache(redis_url: str, ttl: int) -> ContextCache:
    """NullContextCache when ttl is 0, RedisContextCache when REDIS_URL is set, else MemoryContextCache."""
    if ttl <= 0:
        logger.info("context_cache=off")
        return NullContextCache()
    if not redis_url:
        logger.info("context_cache=memory ttl=%ss", ttl)
        return MemoryContextCache(ttl)
    from redis import asyncio as aioredis

    client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                               health_check_interval=30)
    logger.info("context_cache=redis ttl=%ss", ttl)
    return RedisContextCache(client, ttl)

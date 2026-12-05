"""Idempotency-Key: a retried POST returns the first answer instead of doing the work again.

A client that times out and retries a chat question, an upload or an approval would otherwise pay for the LLM twice,
write a second history row, or upload a file twice. With an `Idempotency-Key` header the first request's answer is
kept for 24 hours and a retry with the same key gets it back, marked with `Idempotent-Replay: true`.

Rules:
- The key is scoped to the user and the route, so one user's key never meets another's.
- A retry while the first request is still running gets 409 (retry shortly). The same key with a different request
  body also gets 409: it is a client bug, and silently answering with the old result would hide it.
- Only 2xx answers are kept. An error releases the key, so the same key can be retried.
- Streaming routes (/chat/stream) are NOT covered: a stream cannot be replayed from a stored body.
- No header means no idempotency: the handler just runs.
- Redis down means the request just runs (fail open): the check is a convenience, never a reason to fail a chat.

Two stores with one interface: MemoryIdempotencyStore (this process) and RedisIdempotencyStore (shared by every
worker, used when REDIS_URL is set).

Wrap a route handler with `run_once`; see its docstring.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable, Literal, NamedTuple, Protocol

from fastapi import HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.responses import Response

logger = logging.getLogger(__name__)

HEADER = "Idempotency-Key"
REPLAY_HEADER = "Idempotent-Replay"
KEY_PATTERN = re.compile(r"^[A-Za-z0-9_.:\-]{1,128}$")
RUNNING_SECONDS = 180            # how long a started request blocks its key (if the worker dies, retries work after this)
MAX_BODY_BYTES = 1_000_000       # a bigger answer is not kept, and its key is released
MAX_MEMORY_ENTRIES = 10_000


class Begin(NamedTuple):
    state: Literal["new", "replay", "busy", "mismatch"]
    status: int = 0
    body: Any = None


class IdempotencyStore(Protocol):
    ttl: int

    async def begin(self, user_id: str, route: str, key: str, fingerprint: str) -> Begin:
        """Claim the key. "new": go ahead. "replay": the first answer. "busy": still running. "mismatch": other body."""
        ...

    async def finish(self, user_id: str, route: str, key: str, fingerprint: str, status: int, body: Any) -> None: ...

    async def release(self, user_id: str, route: str, key: str) -> None: ...

    async def close(self) -> None: ...


def store_key(user_id: str, route: str, key: str, prefix: str = "agtive:ai:idem:") -> str:
    """{prefix}{user}:{route hash}:{key}. The user id is hashed too, so an odd id can never change the key's shape."""
    who = hashlib.sha256(user_id.encode()).hexdigest()[:16]
    where = hashlib.sha256(route.encode()).hexdigest()[:12]
    return f"{prefix}{who}:{where}:{key}"


def _running(fingerprint: str) -> str:
    return json.dumps({"state": "running", "fp": fingerprint})


def _done(fingerprint: str, status: int, body: Any) -> str | None:
    raw = json.dumps({"state": "done", "fp": fingerprint, "status": status, "body": body}, default=str)
    return raw if len(raw) <= MAX_BODY_BYTES else None


def _decide(raw: str, fingerprint: str) -> Begin | None:
    """What a stored entry means for a new request with `fingerprint`. None when the entry is unreadable."""
    try:
        data = json.loads(raw)
        if data["fp"] != fingerprint:
            return Begin("mismatch")
        if data["state"] == "running":
            return Begin("busy")
        return Begin("replay", int(data["status"]), data["body"])
    except (TypeError, ValueError, KeyError):
        return None


class NullIdempotency:
    ttl = 0

    async def begin(self, user_id: str, route: str, key: str, fingerprint: str) -> Begin:
        return Begin("new")

    async def finish(self, user_id: str, route: str, key: str, fingerprint: str, status: int, body: Any) -> None:
        return None

    async def release(self, user_id: str, route: str, key: str) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryIdempotencyStore:
    def __init__(self, ttl: int, max_entries: int = MAX_MEMORY_ENTRIES,
                 running_seconds: int = RUNNING_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self.running_seconds = running_seconds
        self.clock = clock
        self.items: OrderedDict[str, tuple[float, str]] = OrderedDict()  # key -> (expires at, json)

    async def begin(self, user_id: str, route: str, key: str, fingerprint: str) -> Begin:
        k = store_key(user_id, route, key)
        entry = self.items.get(k)
        if entry is not None and entry[0] > self.clock():
            if (decided := _decide(entry[1], fingerprint)) is not None:
                return decided
        self.items[k] = (self.clock() + self.running_seconds, _running(fingerprint))  # no await since the check: atomic
        self.items.move_to_end(k)
        while len(self.items) > self.max_entries:
            self.items.popitem(last=False)
        return Begin("new")

    async def finish(self, user_id: str, route: str, key: str, fingerprint: str, status: int, body: Any) -> None:
        k = store_key(user_id, route, key)
        raw = _done(fingerprint, status, body)
        if raw is None:
            self.items.pop(k, None)
        else:
            self.items[k] = (self.clock() + self.ttl, raw)

    async def release(self, user_id: str, route: str, key: str) -> None:
        self.items.pop(store_key(user_id, route, key), None)

    async def close(self) -> None:
        self.items.clear()


class RedisIdempotencyStore:
    def __init__(self, client: Any, ttl: int, running_seconds: int = RUNNING_SECONDS) -> None:
        self.client = client  # redis.asyncio.Redis created with decode_responses=True
        self.ttl = ttl
        self.running_seconds = running_seconds

    async def begin(self, user_id: str, route: str, key: str, fingerprint: str) -> Begin:
        k = store_key(user_id, route, key)
        try:
            for _ in range(2):  # the entry may expire between the failed SET NX and the GET: try once more
                if await self.client.set(k, _running(fingerprint), nx=True, ex=self.running_seconds):
                    return Begin("new")
                raw = await self.client.get(k)
                if raw is None:
                    continue
                if (decided := _decide(raw, fingerprint)) is not None:
                    return decided
                await self.client.delete(k)  # unreadable entry: clear it and claim the key again
        except Exception:
            logger.warning("idempotency_unavailable", extra={"op": "begin"}, exc_info=True)
        return Begin("new")  # fail open

    async def finish(self, user_id: str, route: str, key: str, fingerprint: str, status: int, body: Any) -> None:
        k = store_key(user_id, route, key)
        try:
            raw = _done(fingerprint, status, body)
            if raw is None:
                await self.client.delete(k)
            else:
                await self.client.set(k, raw, ex=self.ttl)
        except Exception:
            logger.warning("idempotency_unavailable", extra={"op": "finish"}, exc_info=True)

    async def release(self, user_id: str, route: str, key: str) -> None:
        try:
            await self.client.delete(store_key(user_id, route, key))
        except Exception:
            logger.warning("idempotency_unavailable", extra={"op": "release"}, exc_info=True)

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            logger.debug("idempotency_close_failed", exc_info=True)


async def create_idempotency(redis_url: str, ttl: int) -> IdempotencyStore:
    """NullIdempotency when ttl is 0, RedisIdempotencyStore when REDIS_URL is set, else MemoryIdempotencyStore."""
    if ttl <= 0:
        logger.info("idempotency=off")
        return NullIdempotency()
    if not redis_url:
        logger.info("idempotency=memory ttl=%ss", ttl)
        return MemoryIdempotencyStore(ttl)
    from redis import asyncio as aioredis

    client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                               health_check_interval=30)
    logger.info("idempotency=redis ttl=%ss", ttl)
    return RedisIdempotencyStore(client, ttl)


def _answer(result: Any) -> tuple[int, Any] | None:
    """(status, JSON body) of a handler result worth keeping, or None (an error, or something that is not JSON)."""
    if isinstance(result, Response):
        if not 200 <= result.status_code < 300:
            return None
        try:
            return result.status_code, json.loads(bytes(result.body))
        except (AttributeError, TypeError, ValueError):
            return None
    try:
        return 200, jsonable_encoder(result)
    except Exception:
        return None


async def run_once(store: IdempotencyStore, request: Request, user_id: str | None, route: str, body_bytes: bytes,
                   handler: Callable[[], Awaitable[Any]]) -> Any:
    """Run `handler()` once per Idempotency-Key.

    `route` names the endpoint (include any id in its path, e.g. "POST /edits/{id}/approve"). `body_bytes` is the
    request body, hashed to catch a key reused for a different request (for /chat, pass `req.model_dump_json()`; for
    an upload, a hash of the file bytes is enough). `handler` takes no arguments and returns what the route returns
    (a model, a dict or a Response). Without the header, or without a signed-in user id, it just runs.

    A replay returns a JSONResponse with the first status and body plus `Idempotent-Replay: true`. A retry that
    arrives while the first is running, or with another body, raises 409. Errors from the handler pass through and
    release the key.
    """
    key = request.headers.get(HEADER)
    if key is None or not user_id or store.ttl <= 0:
        return await handler()
    if not KEY_PATTERN.match(key):
        raise HTTPException(400, f"{HEADER} must be 1 to 128 characters: letters, digits, and - _ . :")
    fingerprint = hashlib.sha256(body_bytes).hexdigest()
    begun = await store.begin(user_id, route, key, fingerprint)
    if begun.state == "replay":
        return JSONResponse(begun.body, status_code=begun.status, headers={REPLAY_HEADER: "true"})
    if begun.state == "busy":
        raise HTTPException(409, "The first request with this Idempotency-Key is still running. Retry in a moment.",
                            headers={"Retry-After": "2"})
    if begun.state == "mismatch":
        raise HTTPException(409, "This Idempotency-Key was already used for a different request.")
    try:
        result = await handler()
    except BaseException:
        await store.release(user_id, route, key)
        raise
    answer = _answer(result)
    if answer is None:
        await store.release(user_id, route, key)
    else:
        await store.finish(user_id, route, key, fingerprint, *answer)
    return result

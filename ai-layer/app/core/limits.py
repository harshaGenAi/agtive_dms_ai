"""Protection against overload: request rate limits and concurrency caps.

Rate limits stop one user (or one organisation) from sending a flood of chat requests. They count requests in a
fixed one-minute window, per user and per organisation. A request over the limit gets a 429 with a Retry-After header
that says how many seconds until the window resets. Two limiters with one interface: MemoryLimiter (this process) and
RedisLimiter (shared by every worker, used when REDIS_URL is set; INCR and EXPIRE go in one pipeline, so a counter
never lives without an expiry). A broken Redis lets the request through (a limiter must never take the chat down).

The Gate caps how much runs at once, per process: LLM calls (the model provider charges and throttles per call) and
backend reads (so one heavy question that fans out into many tool calls cannot flood the DMS backend, and one user
cannot take every slot). Waiting is bounded: after GATE_WAIT_SECONDS the caller gets GateBusy, which the tool turns
into a normal "busy, try again" failure. Nothing hangs.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable, Protocol

from fastapi import Depends, HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


class RateLimited(Exception):
    """Too many requests. `retry_after` is the whole seconds until the window resets; `scope` is "user" or "org"."""

    def __init__(self, retry_after: int, scope: str = "user") -> None:
        super().__init__(f"rate limited ({scope}), retry in {retry_after}s")
        self.retry_after = max(1, int(retry_after))
        self.scope = scope


class GateBusy(Exception):
    """No free slot within the wait time. The message is safe to show a user."""

    def __init__(self, what: str = "The system") -> None:
        super().__init__(f"{what} is busy right now. Please try again in a moment.")


# --- rate limits ---------------------------------------------------------------------------------
class Limiter(Protocol):
    async def check(self, user_id: str, org_id: str | None) -> None:
        """Count this request. Raises RateLimited when the user or the organisation is over the limit."""
        ...

    async def close(self) -> None: ...


def _window(now: float) -> tuple[int, int]:
    """(window number, seconds left in it)."""
    number = int(now // WINDOW_SECONDS)
    return number, max(1, math.ceil((number + 1) * WINDOW_SECONDS - now))


class NullLimiter:
    async def check(self, user_id: str, org_id: str | None) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryLimiter:
    def __init__(self, per_user: int, per_org: int, clock: Callable[[], float] = time.time) -> None:
        self.per_user = per_user
        self.per_org = per_org
        self.clock = clock
        self.counts: dict[str, int] = {}
        self.window = -1

    def _hit(self, key: str) -> int:
        number, _ = _window(self.clock())
        if number != self.window:  # a new minute: every old counter is dead, so the dict never grows past one window
            self.window, self.counts = number, {}
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def check(self, user_id: str, org_id: str | None) -> None:
        _, left = _window(self.clock())
        if self.per_user > 0 and self._hit(f"u:{user_id}") > self.per_user:
            raise RateLimited(left, "user")
        if self.per_org > 0 and org_id and self._hit(f"o:{org_id}") > self.per_org:
            raise RateLimited(left, "org")

    async def close(self) -> None:
        self.counts.clear()


class RedisLimiter:
    def __init__(self, client: Any, per_user: int, per_org: int, prefix: str = "agtive:ai:rate:",
                 clock: Callable[[], float] = time.time) -> None:
        self.client = client  # redis.asyncio.Redis created with decode_responses=True
        self.per_user = per_user
        self.per_org = per_org
        self.prefix = prefix
        self.clock = clock  # wall clock: every worker must agree on where a window starts

    async def _hit(self, kind: str, who: str, number: int) -> int:
        key = f"{self.prefix}{kind}:{who}:{number}"
        pipe = self.client.pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, WINDOW_SECONDS + 5)
        count, _ = await pipe.execute()
        return int(count)

    async def check(self, user_id: str, org_id: str | None) -> None:
        number, left = _window(self.clock())
        try:
            if self.per_user > 0 and await self._hit("u", user_id, number) > self.per_user:
                raise RateLimited(left, "user")
            if self.per_org > 0 and org_id and await self._hit("o", org_id, number) > self.per_org:
                raise RateLimited(left, "org")
        except RateLimited:
            raise
        except Exception:
            logger.warning("rate_limit_unavailable", exc_info=True)  # fail open

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            logger.debug("rate_limit_close_failed", exc_info=True)


async def create_limiter(redis_url: str, per_user: int | None = None, per_org: int | None = None) -> Limiter:
    """NullLimiter when both limits are 0, RedisLimiter when REDIS_URL is set, else MemoryLimiter."""
    per_user = settings.RATE_LIMIT_PER_USER_PER_MINUTE if per_user is None else per_user
    per_org = settings.RATE_LIMIT_PER_ORG_PER_MINUTE if per_org is None else per_org
    if per_user <= 0 and per_org <= 0:
        logger.info("rate_limit=off")
        return NullLimiter()
    if not redis_url:
        logger.info("rate_limit=memory user=%s/min org=%s/min", per_user, per_org)
        return MemoryLimiter(per_user, per_org)
    from redis import asyncio as aioredis

    client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                               health_check_interval=30)
    logger.info("rate_limit=redis user=%s/min org=%s/min", per_user, per_org)
    return RedisLimiter(client, per_user, per_org)


def rate_limit_dependency(limiter: Limiter | Callable[[], Limiter], context_dependency: Callable) -> Callable:
    """A FastAPI dependency that counts the request, then hands back the user context like `context_dependency`.

    Use it in place of `Depends(current_context)` on /chat and /chat/stream. `limiter` may be the limiter itself or a
    function that returns it (the limiter is created at startup, after the routes are declared).
    """
    async def dependency(ctx=Depends(context_dependency)):
        current = limiter if hasattr(limiter, "check") else limiter()
        who = ctx.user_id or hashlib.sha256(ctx.token.encode()).hexdigest()[:16]
        try:
            await current.check(who, ctx.org_id)
        except RateLimited as e:
            logger.info("rate_limited", extra={"scope": e.scope, "retry_after": e.retry_after})
            what = "Your organisation has" if e.scope == "org" else "You have"
            raise HTTPException(429, f"{what} sent too many requests. Please wait {e.retry_after} seconds and try again.",
                                headers={"Retry-After": str(e.retry_after)}) from None
        return ctx

    return dependency


# --- concurrency gate ----------------------------------------------------------------------------
class NullGate:
    """No caps: used when limits are off, in tests, and wherever no gate is configured."""

    @asynccontextmanager
    async def llm(self) -> AsyncIterator[None]:
        yield

    @asynccontextmanager
    async def backend(self, user_id: str | None) -> AsyncIterator[None]:
        yield


class Gate:
    def __init__(self, llm_calls: int = 0, backend_calls: int = 0, backend_per_user: int = 0,
                 wait_seconds: float = 20) -> None:
        self.wait = wait_seconds
        self.per_user = backend_per_user
        self.llm_sem = asyncio.Semaphore(llm_calls) if llm_calls > 0 else None
        self.backend_sem = asyncio.Semaphore(backend_calls) if backend_calls > 0 else None
        self.users: dict[str, list] = {}  # user id -> [semaphore, number of calls using or waiting for it]

    async def _acquire(self, sem: asyncio.Semaphore, what: str) -> None:
        try:
            await asyncio.wait_for(sem.acquire(), self.wait)
        except asyncio.TimeoutError:
            raise GateBusy(what) from None

    @asynccontextmanager
    async def llm(self) -> AsyncIterator[None]:
        if self.llm_sem is None:
            yield
            return
        await self._acquire(self.llm_sem, "The assistant")
        try:
            yield
        finally:
            self.llm_sem.release()

    @asynccontextmanager
    async def backend(self, user_id: str | None) -> AsyncIterator[None]:
        # The user's own cap comes first: a user waiting on it must not hold a global slot others could use.
        who = user_id or ""
        entry = None
        if self.per_user > 0:
            entry = self.users.setdefault(who, [asyncio.Semaphore(self.per_user), 0])
            entry[1] += 1
        got_user = got_global = False
        try:
            if entry is not None:
                await self._acquire(entry[0], "Your data connection")
                got_user = True
            if self.backend_sem is not None:
                await self._acquire(self.backend_sem, "The data service")
                got_global = True
            yield
        finally:
            if got_global:
                self.backend_sem.release()
            if entry is not None:
                if got_user:
                    entry[0].release()
                entry[1] -= 1
                if entry[1] <= 0:
                    self.users.pop(who, None)  # nobody using or waiting: forget the user, so the dict stays small


def create_gate(llm_calls: int | None = None, backend_calls: int | None = None, backend_per_user: int | None = None,
                wait_seconds: float | None = None) -> Gate | NullGate:
    """A Gate from the settings; NullGate when every cap is 0."""
    llm_calls = settings.MAX_CONCURRENT_LLM_CALLS if llm_calls is None else llm_calls
    backend_calls = settings.MAX_CONCURRENT_BACKEND_CALLS if backend_calls is None else backend_calls
    backend_per_user = (settings.MAX_CONCURRENT_BACKEND_CALLS_PER_USER if backend_per_user is None
                        else backend_per_user)
    wait = settings.GATE_WAIT_SECONDS if wait_seconds is None else wait_seconds
    if llm_calls <= 0 and backend_calls <= 0 and backend_per_user <= 0:
        logger.info("gate=off")
        return NullGate()
    logger.info("gate llm=%s backend=%s per_user=%s wait=%ss", llm_calls, backend_calls, backend_per_user, wait)
    return Gate(llm_calls, backend_calls, backend_per_user, wait)

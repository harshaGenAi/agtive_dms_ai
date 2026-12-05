"""Chat session store: the last few turns of each conversation.

Two stores with the same interface:
- MemoryStore: a dict in this process. The default; lost on restart, not shared between workers.
- RedisStore: survives restarts and is shared by every worker. Used when REDIS_URL is set.

A session is `{"user_id": ..., "turns": [{"role", "content"}, ...], "focus": {...}}`. `focus` is the small
period/entity note derived from the last answers (see app/chat/focus.py). Only the last `max_turns`
question/answer pairs are kept, and every key expires `ttl` seconds after its last use.

Redis layout (a session id is validated by the API, so it is safe in a key):
    {prefix}{sid}:owner   string  the user id that opened it (set once, SET NX)
    {prefix}{sid}:turns   list    one JSON turn per item, trimmed to the last 2 * max_turns
    {prefix}{sid}:focus   string  the focus as JSON (replaced on each turn that sets one)

Owner and turns are separate keys so that two requests of one session can append at the same time
without overwriting each other (RPUSH + LTRIM in one transaction, no read-modify-write).

If Redis is down the chat keeps working without memory of earlier turns: `open` returns an empty
session and `remember` logs and moves on. It never fails the user's question over history.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class SessionOwnerError(Exception):
    """The session id exists and belongs to another user."""


class SessionStore(Protocol):
    async def open(self, sid: str, user_id: str | None) -> dict[str, Any]: ...

    async def remember(self, sid: str, sess: dict[str, Any], question: str, answer: str,
                       focus: dict[str, Any] | None = None) -> None: ...

    async def seed(self, sid: str, sess: dict[str, Any], turns: list[dict[str, str]],
                   focus: dict[str, Any] | None = None) -> None: ...

    async def forget(self, sid: str) -> None: ...

    async def close(self) -> None: ...


def _pair(question: str, answer: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


class MemoryStore:
    def __init__(self, max_turns: int = 5) -> None:
        self.max_turns = max_turns
        self.data: dict[str, dict[str, Any]] = {}

    async def open(self, sid: str, user_id: str | None) -> dict[str, Any]:
        sess = self.data.setdefault(sid, {"user_id": user_id, "turns": [], "focus": {}})
        if sess["user_id"] != user_id:
            raise SessionOwnerError(sid)
        return sess

    async def remember(self, sid: str, sess: dict[str, Any], question: str, answer: str,
                       focus: dict[str, Any] | None = None) -> None:
        sess["turns"] += _pair(question, answer)
        sess["turns"] = sess["turns"][-2 * self.max_turns:]
        if focus is not None:
            sess["focus"] = focus

    async def seed(self, sid: str, sess: dict[str, Any], turns: list[dict[str, str]],
                   focus: dict[str, Any] | None = None) -> None:
        sess["turns"] = turns[-2 * self.max_turns:]
        if focus is not None:
            sess["focus"] = focus

    async def forget(self, sid: str) -> None:
        self.data.pop(sid, None)

    async def close(self) -> None:
        return None


class RedisStore:
    def __init__(self, client: Any, *, ttl: int, max_turns: int = 5, prefix: str = "agtive:ai:session:") -> None:
        self.client = client  # redis.asyncio.Redis created with decode_responses=True
        self.ttl = ttl
        self.max_turns = max_turns
        self.prefix = prefix

    def _keys(self, sid: str) -> tuple[str, str, str]:
        return f"{self.prefix}{sid}:owner", f"{self.prefix}{sid}:turns", f"{self.prefix}{sid}:focus"

    async def open(self, sid: str, user_id: str | None) -> dict[str, Any]:
        owner_key, turns_key, focus_key = self._keys(sid)
        who = user_id or ""
        try:
            created = await self.client.set(owner_key, who, nx=True, ex=self.ttl)
            if not created:
                owner = await self.client.get(owner_key)
                if owner is not None and owner != who:
                    raise SessionOwnerError(sid)
                if owner is None:  # it expired between the two calls: claim it again
                    await self.client.set(owner_key, who, ex=self.ttl)
            async with self.client.pipeline(transaction=True) as pipe:
                pipe.lrange(turns_key, 0, -1)
                pipe.get(focus_key)
                pipe.expire(owner_key, self.ttl)
                pipe.expire(turns_key, self.ttl)
                pipe.expire(focus_key, self.ttl)
                raw, raw_focus, *_ = await pipe.execute()
            return {"user_id": user_id, "turns": [t for t in map(self._load, raw) if t],
                    "focus": self._load_focus(raw_focus)}
        except SessionOwnerError:
            raise
        except Exception:  # Redis down or slow: answer without history rather than fail
            logger.warning("session_store_unavailable", extra={"op": "open"}, exc_info=True)
            return {"user_id": user_id, "turns": [], "focus": {}}

    @staticmethod
    def _load_focus(raw: str | None) -> dict[str, Any]:
        try:
            focus = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            return {}
        return focus if isinstance(focus, dict) else {}

    @staticmethod
    def _load(raw: str) -> dict[str, str] | None:
        try:
            turn = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return turn if isinstance(turn, dict) and "role" in turn and "content" in turn else None

    async def remember(self, sid: str, sess: dict[str, Any], question: str, answer: str,
                       focus: dict[str, Any] | None = None) -> None:
        owner_key, turns_key, focus_key = self._keys(sid)
        pair = _pair(question, answer)
        sess["turns"] = (sess["turns"] + pair)[-2 * self.max_turns:]  # keep this request's view current
        if focus is not None:
            sess["focus"] = focus
        try:
            async with self.client.pipeline(transaction=True) as pipe:
                pipe.rpush(turns_key, *(json.dumps(t) for t in pair))
                pipe.ltrim(turns_key, -2 * self.max_turns, -1)
                pipe.expire(turns_key, self.ttl)
                pipe.expire(owner_key, self.ttl)
                if focus is not None:
                    pipe.set(focus_key, json.dumps(focus), ex=self.ttl)
                else:
                    pipe.expire(focus_key, self.ttl)
                await pipe.execute()
        except Exception:
            logger.warning("session_store_unavailable", extra={"op": "remember"}, exc_info=True)

    async def seed(self, sid: str, sess: dict[str, Any], turns: list[dict[str, str]],
                   focus: dict[str, Any] | None = None) -> None:
        """Put turns (and the focus, if the database kept one) back into the fast copy (it expired or was lost)."""
        _, turns_key, focus_key = self._keys(sid)
        turns = turns[-2 * self.max_turns:]
        sess["turns"] = turns
        if focus is not None:
            sess["focus"] = focus
        if not turns:
            return
        try:
            async with self.client.pipeline(transaction=True) as pipe:
                pipe.delete(turns_key)
                pipe.rpush(turns_key, *(json.dumps(t) for t in turns))
                pipe.expire(turns_key, self.ttl)
                if focus is not None:
                    pipe.set(focus_key, json.dumps(focus), ex=self.ttl)
                await pipe.execute()
        except Exception:
            logger.warning("session_store_unavailable", extra={"op": "seed"}, exc_info=True)

    async def forget(self, sid: str) -> None:
        try:
            await self.client.delete(*self._keys(sid))
        except Exception:
            logger.warning("session_store_unavailable", extra={"op": "forget"}, exc_info=True)

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            logger.debug("redis_close_failed", exc_info=True)


async def create_store(url: str, *, ttl: int, max_turns: int, memory: MemoryStore) -> SessionStore:
    """RedisStore when `url` is set and reachable (or reachable later), else the in-memory store.

    A bad URL is a configuration error and is logged loudly; an unreachable server at startup is
    only a warning, because the store degrades per call and picks Redis up again when it returns.
    """
    if not url:
        logger.info("session_store=memory (REDIS_URL not set: sessions are lost on restart)")
        return memory
    from redis import asyncio as aioredis

    client = aioredis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                               health_check_interval=30)
    try:
        await client.ping()
        logger.info("session_store=redis")
    except Exception:
        logger.warning("session_store=redis but the server is not reachable now; chat runs without "
                       "history until it is", exc_info=True)
    return RedisStore(client, ttl=ttl, max_turns=max_turns)

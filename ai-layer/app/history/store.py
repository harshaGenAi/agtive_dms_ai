"""Conversation history and audit log.

HistoryStore keeps every chat in the database. The session store (memory or Redis) stays the fast copy the
model reads each turn; this is the permanent one. It gives the user a list of past chats, lets a chat continue
after the fast copy expired, and gives the owner of the system an audit trail.

Failures never reach the user's chat: every write logs `history_unavailable` and moves on, every read returns
an empty result. With no DATABASE_URL, NullHistory is used and the history routes answer 503.

Postgres: the schema is brought up to date at start-up by the Alembic migrations in ai-layer/migrations
(DB_AUTO_MIGRATE=false skips that when a release process runs `alembic upgrade head` itself). SQLite (tests): create_all.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool, StaticPool

from . import models_extra  # noqa: F401  (registers the feedback, report, preference and usage tables)
from app.core.config import settings
from .migrate import upgrade_to_head
from .retention import purge
from .models import audit_log, conversations, messages, metadata

logger = logging.getLogger(__name__)

TITLE_CHARS = 80


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _title(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= TITLE_CHARS else text[: TITLE_CHARS - 1].rstrip() + "…"


def _tools(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Tool names and success flags only: nothing the tool returned."""
    return [{"tool": s.get("tool"), "ok": bool(s.get("ok"))} for s in sources or [] if isinstance(s, dict)]


class NullHistory:
    """History is off (no DATABASE_URL): record nothing, return nothing."""

    enabled = False

    async def record_turn(self, **kwargs: Any) -> None:
        return None

    async def record_failure(self, **kwargs: Any) -> None:
        return None

    async def recent_turns(self, *args: Any, **kwargs: Any) -> list[dict[str, str]]:
        return []

    async def list_conversations(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return []

    async def get_conversation(self, *args: Any, **kwargs: Any) -> dict[str, Any] | None:
        return None

    async def delete_conversation(self, *args: Any, **kwargs: Any) -> bool:
        return False

    async def purge(self, *args: Any, **kwargs: Any) -> dict[str, int]:
        return {}

    async def close(self) -> None:
        return None


class HistoryStore:
    enabled = True

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def record_turn(self, *, ctx: Any, session_id: str, question: str, answer: str,
                          sources: list[dict[str, Any]] | None, files: int, duration_ms: int,
                          blocks: list[dict[str, Any]] | None = None) -> None:
        """One question and answer: the conversation row, both messages and the audit row, in one transaction."""
        try:
            async with self.engine.begin() as conn:
                owner = (await conn.execute(
                    select(conversations.c.user_id).where(conversations.c.id == session_id))).scalar_one_or_none()
                if owner is None:
                    await conn.execute(insert(conversations).values(
                        id=session_id, user_id=ctx.user_id, org_id=ctx.org_id, org_type=ctx.org_type,
                        title=_title(question), message_count=0))
                elif owner != ctx.user_id:  # the session stores refuse this earlier; never write into another's chat
                    logger.warning("history_owner_mismatch", extra={"user_id": ctx.user_id})
                    return
                await conn.execute(insert(messages), [
                    {"conversation_id": session_id, "role": "user", "content": question, "sources": None, "blocks": None},
                    {"conversation_id": session_id, "role": "assistant", "content": answer,
                     "sources": sources or None, "blocks": blocks or None},
                ])
                await conn.execute(update(conversations).where(conversations.c.id == session_id).values(
                    message_count=conversations.c.message_count + 2, updated_at=func.now()))
                await conn.execute(insert(audit_log).values(
                    user_id=ctx.user_id, org_id=ctx.org_id, org_type=ctx.org_type, role=ctx.role,
                    session_id=session_id, status="ok", question_chars=len(question), answer_chars=len(answer),
                    file_count=files, tool_count=len(sources or []), tools=_tools(sources), duration_ms=duration_ms))
        except Exception:
            logger.warning("history_unavailable", extra={"op": "record_turn"}, exc_info=True)

    async def record_failure(self, *, ctx: Any, session_id: str | None, question_chars: int, files: int,
                             error_status: int, duration_ms: int) -> None:
        try:
            async with self.engine.begin() as conn:
                await conn.execute(insert(audit_log).values(
                    user_id=ctx.user_id, org_id=ctx.org_id, org_type=ctx.org_type, role=ctx.role,
                    session_id=session_id, status="error", error_status=error_status, question_chars=question_chars,
                    file_count=files, duration_ms=duration_ms))
        except Exception:
            logger.warning("history_unavailable", extra={"op": "record_failure"}, exc_info=True)

    async def recent_turns(self, user_id: str | None, session_id: str, limit: int) -> list[dict[str, str]]:
        """The last `limit` messages of the user's own conversation, oldest first, as model turns."""
        try:
            async with self.engine.connect() as conn:
                rows = (await conn.execute(
                    select(messages.c.role, messages.c.content)
                    .join(conversations, conversations.c.id == messages.c.conversation_id)
                    .where(conversations.c.id == session_id, conversations.c.user_id == user_id)
                    .order_by(messages.c.id.desc()).limit(limit))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "recent_turns"}, exc_info=True)
            return []
        return [{"role": r.role, "content": r.content} for r in reversed(rows)]

    async def list_conversations(self, user_id: str | None, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        try:
            async with self.engine.connect() as conn:
                rows = (await conn.execute(
                    select(conversations).where(conversations.c.user_id == user_id)
                    .order_by(conversations.c.updated_at.desc(), conversations.c.id).limit(limit).offset(offset))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "list"}, exc_info=True)
            return []
        return [{"id": r.id, "title": r.title, "message_count": r.message_count,
                 "created_at": _iso(r.created_at), "updated_at": _iso(r.updated_at)} for r in rows]

    async def get_conversation(self, user_id: str | None, session_id: str) -> dict[str, Any] | None:
        """The user's own conversation with all its messages, or None (missing and someone else's look the same)."""
        try:
            async with self.engine.connect() as conn:
                conv = (await conn.execute(select(conversations).where(
                    conversations.c.id == session_id, conversations.c.user_id == user_id))).first()
                if conv is None:
                    return None
                rows = (await conn.execute(select(messages).where(messages.c.conversation_id == session_id)
                                           .order_by(messages.c.id))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "get"}, exc_info=True)
            return None
        return {"id": conv.id, "title": conv.title, "created_at": _iso(conv.created_at),
                "updated_at": _iso(conv.updated_at),
                "messages": [{"role": m.role, "content": m.content, "sources": m.sources, "blocks": m.blocks,
                              "created_at": _iso(m.created_at)} for m in rows]}

    async def delete_conversation(self, user_id: str | None, session_id: str) -> bool:
        """Delete the user's own conversation and its messages. The audit log keeps its rows (no text in them)."""
        try:
            async with self.engine.begin() as conn:
                owned = select(conversations.c.id).where(conversations.c.id == session_id,
                                                         conversations.c.user_id == user_id)
                await conn.execute(delete(messages).where(messages.c.conversation_id.in_(owned)))
                result = await conn.execute(delete(conversations).where(
                    conversations.c.id == session_id, conversations.c.user_id == user_id))
                return result.rowcount > 0
        except Exception:
            logger.warning("history_unavailable", extra={"op": "delete"}, exc_info=True)
            return False

    async def purge(self, history_days: int, log_days: int) -> dict[str, int]:
        """Delete what is older than the retention periods (0 keeps that kind). See app/history/retention.py."""
        return await purge(self.engine, history_days, log_days)

    async def close(self) -> None:
        try:
            await self.engine.dispose()
        except Exception:
            logger.debug("history_close_failed", exc_info=True)


def _async_url(url: str) -> str:
    """postgres:// and postgresql:// both mean the asyncpg driver here."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


async def create_history(url: str) -> HistoryStore | NullHistory:
    """HistoryStore when `url` is set, else NullHistory. An unreachable database at start-up is a warning:
    each call degrades on its own and the database is picked up again when it returns."""
    if not url:
        logger.info("history=off (DATABASE_URL not set: chats are not stored)")
        return NullHistory()
    url = _async_url(url)
    if ":memory:" in url:  # an in-memory SQLite database is per connection: share one
        engine = create_async_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    elif url.startswith("sqlite"):  # SQLite is for tests: no pooling, so no connection outlives its event loop
        engine = create_async_engine(url, poolclass=NullPool)
    else:
        engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            if url.startswith("sqlite"):  # tests: no migrations, just the tables
                await conn.run_sync(metadata.create_all)
            elif settings.DB_AUTO_MIGRATE:
                await conn.run_sync(upgrade_to_head)
        logger.info("history=database")
    except Exception:
        logger.warning("history=database but it is not reachable or the tables could not be created; "
                       "chats are not stored until it is", exc_info=True)
    return HistoryStore(engine)

"""Thumbs up or down on an answer, and the regression rows built from them.

One row per user and answer: a second vote replaces the first. Only the owner of the conversation can rate, and
every query is scoped by user_id. A database error is logged (`history_unavailable`) and degrades to an empty or
"unavailable" result. The reason is user text: stored as given, never logged.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from .models import conversations, messages
from .models_feedback import feedback

logger = logging.getLogger(__name__)

RATINGS = ("up", "down")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def message_at(conn: Any, user_id: str | None, session_id: str, index: int) -> tuple[Any, Any] | None:
    """(the message at `index` in the user's own conversation, the message just before it), or None.

    The index counts every message of the conversation in order, as GET /conversations/{id} lists them.
    Missing and someone else's conversation look the same.
    """
    owned = (await conn.execute(select(conversations.c.id).where(
        conversations.c.id == session_id, conversations.c.user_id == user_id))).first()
    if owned is None or index < 0:
        return None
    rows = (await conn.execute(select(messages).where(messages.c.conversation_id == session_id)
                               .order_by(messages.c.id).offset(max(index - 1, 0)).limit(2 if index else 1))).all()
    if index == 0:
        return (rows[0], None) if rows else None
    return (rows[1], rows[0]) if len(rows) == 2 else None


class FeedbackRepo:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def vote(self, user_id: str | None, session_id: str, message_index: int, rating: str,
                   reason: str | None) -> str:
        """Record or replace the vote. Returns "ok", "not_found" (no such own conversation or message),
        "not_an_answer" (the message is not an assistant message) or "unavailable" (database problem)."""
        try:
            async with self.engine.begin() as conn:
                found = await message_at(conn, user_id, session_id, message_index)
                if found is None:
                    return "not_found"
                message = found[0]
                if message.role != "assistant":
                    return "not_an_answer"
                existing = (await conn.execute(select(feedback.c.id).where(
                    feedback.c.user_id == user_id, feedback.c.message_id == message.id))).scalar_one_or_none()
                if existing is None:
                    await conn.execute(insert(feedback).values(
                        conversation_id=session_id, message_id=message.id, user_id=user_id, rating=rating,
                        reason=reason))
                else:
                    await conn.execute(update(feedback).where(feedback.c.id == existing).values(
                        rating=rating, reason=reason))
                return "ok"
        except Exception:
            logger.warning("history_unavailable", extra={"op": "feedback_vote"}, exc_info=True)
            return "unavailable"

    async def mine(self, user_id: str | None, session_id: str) -> list[dict[str, Any]]:
        """The user's votes in one of their own conversations: [{message_index, rating, reason, created_at}]."""
        try:
            async with self.engine.connect() as conn:
                owned = (await conn.execute(select(conversations.c.id).where(
                    conversations.c.id == session_id, conversations.c.user_id == user_id))).first()
                if owned is None:
                    return []
                ids = [r.id for r in (await conn.execute(select(messages.c.id).where(
                    messages.c.conversation_id == session_id).order_by(messages.c.id))).all()]
                rows = (await conn.execute(select(feedback).where(
                    feedback.c.user_id == user_id, feedback.c.conversation_id == session_id)
                    .order_by(feedback.c.message_id))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "feedback_mine"}, exc_info=True)
            return []
        index = {mid: i for i, mid in enumerate(ids)}
        return [{"message_index": index[r.message_id], "rating": r.rating, "reason": r.reason,
                 "created_at": _iso(r.created_at)} for r in rows if r.message_id in index]

    async def regression_rows(self, limit: int = 500, rating: str | None = None) -> list[dict[str, Any]]:
        """Rated answers across all users, newest first, for the regression question set (an operator tool).

        [{question, answer, tools, rating, reason}]; `tools` are the tool names in the answer's citations.
        No user id is returned.
        """
        query = (select(messages.c.id, messages.c.conversation_id, messages.c.content, messages.c.sources,
                        feedback.c.rating, feedback.c.reason)
                 .select_from(feedback.join(messages, feedback.c.message_id == messages.c.id))
                 .order_by(feedback.c.id.desc()).limit(limit))
        if rating is not None:
            query = query.where(feedback.c.rating == rating)
        try:
            async with self.engine.connect() as conn:
                rows = (await conn.execute(query)).all()
                asked = (await conn.execute(
                    select(messages.c.conversation_id, messages.c.id, messages.c.content)
                    .where(messages.c.role == "user",
                           messages.c.conversation_id.in_({r.conversation_id for r in rows}))
                    .order_by(messages.c.id))).all() if rows else []
        except Exception:
            logger.warning("history_unavailable", extra={"op": "feedback_export"}, exc_info=True)
            return []

        def question_before(row: Any) -> str:  # the latest user message before the answer, in the same chat
            earlier = [m.content for m in asked if m.conversation_id == row.conversation_id and m.id < row.id]
            return earlier[-1] if earlier else ""

        return [{"question": question_before(r), "answer": r.content,
                 "tools": [s["tool"] for s in r.sources or [] if isinstance(s, dict) and s.get("tool")],
                 "rating": r.rating, "reason": r.reason} for r in rows]

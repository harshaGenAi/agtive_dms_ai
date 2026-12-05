"""Saved reports: pin an answer and re-run it later with fresh data.

A report keeps the question, the answer as saved and the tool calls (name and arguments, from the citations of the
answer) to repeat. Re-running calls those tools again; no model is involved. Every query is scoped by user_id.
A database error is logged (`history_unavailable`) and degrades to an empty or "unavailable" result.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from .feedback import message_at
from .models_reports import saved_reports

logger = logging.getLogger(__name__)

MAX_CALLS = 8
MAX_REPORTS_PER_USER = 50


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def calls_from_sources(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The calls that can be repeated: citations that name a tool, carry its arguments and succeeded.
    Identical calls are kept once; at most MAX_CALLS."""
    calls: list[dict[str, Any]] = []
    for s in sources or []:
        if not (isinstance(s, dict) and s.get("tool") and isinstance(s.get("args"), dict) and s.get("ok") is True):
            continue
        call = {"tool": str(s["tool"]), "args": s["args"]}
        if call not in calls:
            calls.append(call)
    return calls[:MAX_CALLS]


def _view(row: Any, full: bool) -> dict[str, Any]:
    out = {"id": row.id, "title": row.title, "question": row.question, "tools": [c["tool"] for c in row.calls or []],
           "created_at": _iso(row.created_at), "last_run_at": _iso(row.last_run_at)}
    if full:
        out.update(answer=row.answer, calls=row.calls)
    return out


class ReportsRepo:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def create(self, user_id: str | None, session_id: str, message_index: int,
                     title: str) -> tuple[str, dict[str, Any] | None]:
        """Save the answer at `message_index` of the user's own conversation. Returns (status, report) with status
        "ok", "not_found", "not_an_answer", "not_rerunnable" (no call can be repeated), "too_many" or "unavailable"."""
        try:
            async with self.engine.begin() as conn:
                found = await message_at(conn, user_id, session_id, message_index)
                if found is None:
                    return "not_found", None
                message, asked = found
                if message.role != "assistant":
                    return "not_an_answer", None
                calls = calls_from_sources(message.sources)
                if not calls:
                    return "not_rerunnable", None
                count = (await conn.execute(select(func.count()).select_from(saved_reports).where(
                    saved_reports.c.user_id == user_id))).scalar()
                if count >= MAX_REPORTS_PER_USER:
                    return "too_many", None
                report_id = str(uuid.uuid4())
                await conn.execute(insert(saved_reports).values(
                    id=report_id, user_id=user_id, title=title, question=asked.content if asked else "",
                    calls=calls, answer=message.content))
                row = (await conn.execute(select(saved_reports).where(saved_reports.c.id == report_id))).one()
                return "ok", _view(row, True)
        except Exception:
            logger.warning("history_unavailable", extra={"op": "report_create"}, exc_info=True)
            return "unavailable", None

    async def list(self, user_id: str | None) -> list[dict[str, Any]]:
        try:
            async with self.engine.connect() as conn:
                rows = (await conn.execute(select(saved_reports).where(saved_reports.c.user_id == user_id)
                                           .order_by(saved_reports.c.created_at.desc(), saved_reports.c.id))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "report_list"}, exc_info=True)
            return []
        return [_view(r, False) for r in rows]

    async def get(self, user_id: str | None, report_id: str) -> dict[str, Any] | None:
        """The user's own report, or None (missing and someone else's look the same)."""
        try:
            async with self.engine.connect() as conn:
                row = (await conn.execute(select(saved_reports).where(
                    saved_reports.c.id == report_id, saved_reports.c.user_id == user_id))).first()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "report_get"}, exc_info=True)
            return None
        return _view(row, True) if row else None

    async def touch(self, user_id: str | None, report_id: str) -> None:
        """Stamp last_run_at."""
        try:
            async with self.engine.begin() as conn:
                await conn.execute(update(saved_reports).where(
                    saved_reports.c.id == report_id, saved_reports.c.user_id == user_id)
                    .values(last_run_at=datetime.now(timezone.utc)))
        except Exception:
            logger.warning("history_unavailable", extra={"op": "report_touch"}, exc_info=True)

    async def delete(self, user_id: str | None, report_id: str) -> bool:
        try:
            async with self.engine.begin() as conn:
                result = await conn.execute(delete(saved_reports).where(
                    saved_reports.c.id == report_id, saved_reports.c.user_id == user_id))
                return result.rowcount > 0
        except Exception:
            logger.warning("history_unavailable", extra={"op": "report_delete"}, exc_info=True)
            return False

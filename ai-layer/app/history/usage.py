"""Token usage and cost: one row per answered chat request, and the daily quota.

Counts and tool names only, never question or answer text. `record` never raises; reads degrade to zeros.
The quota fails open: if the database cannot be read the user is not blocked.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import settings

from .models_usage import usage_events

logger = logging.getLogger(__name__)

MAX_SUMMARY_DAYS = 90
TOP_TOOLS = 10


class QuotaExceeded(Exception):
    """The user has used up today's tokens. The caller answers 429."""

    def __init__(self, used: int, limit: int) -> None:
        super().__init__("Daily token quota reached")
        self.used = used
        self.limit = limit


def _int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _day_start(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).replace(hour=0, minute=0, second=0, microsecond=0)


def _empty() -> dict[str, int]:
    return {"requests": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0}


class UsageRepo:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def record(self, ctx: Any, session_id: str | None, usage: dict[str, Any] | None,
                     tools: list[dict[str, Any]] | None) -> None:
        """One chat request. `usage` is {model, input_tokens, output_tokens, total_tokens}; `tools` [{tool, ms}]."""
        usage = usage or {}
        tools = [{"tool": str(t.get("tool")), "ms": _int(t.get("ms"))} for t in tools or [] if isinstance(t, dict)]
        inp, out = _int(usage.get("input_tokens")), _int(usage.get("output_tokens"))
        total = _int(usage.get("total_tokens")) or inp + out
        try:
            async with self.engine.begin() as conn:
                await conn.execute(insert(usage_events).values(
                    ts=datetime.now(timezone.utc), user_id=ctx.user_id, org_id=ctx.org_id, org_type=ctx.org_type,
                    session_id=session_id, model=(str(usage["model"])[:128] if usage.get("model") else None),
                    input_tokens=inp, output_tokens=out, total_tokens=total, tool_count=len(tools), tools=tools))
        except Exception:
            logger.warning("history_unavailable", extra={"op": "usage_record"}, exc_info=True)

    async def tokens_today(self, user_id: str | None) -> int:
        """Tokens this user has used since 00:00 UTC (0 when unknown)."""
        try:
            async with self.engine.connect() as conn:
                return _int((await conn.execute(select(func.coalesce(func.sum(usage_events.c.total_tokens), 0)).where(
                    usage_events.c.user_id == user_id, usage_events.c.ts >= _day_start()))).scalar())
        except Exception:
            logger.warning("history_unavailable", extra={"op": "usage_today"}, exc_info=True)
            return 0

    async def check_quota(self, user_id: str | None, quota: int | None = None) -> None:
        """Raise QuotaExceeded when DAILY_TOKEN_QUOTA_PER_USER (0 = off) is used up. Call before the model runs."""
        limit = settings.DAILY_TOKEN_QUOTA_PER_USER if quota is None else quota
        if limit <= 0:
            return
        used = await self.tokens_today(user_id)
        if used >= limit:
            raise QuotaExceeded(used, limit)

    async def _window(self, conn: Any, user_id: str | None, since: datetime) -> dict[str, int]:
        row = (await conn.execute(select(
            func.count(usage_events.c.id).label("requests"),
            func.coalesce(func.sum(usage_events.c.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(usage_events.c.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(usage_events.c.total_tokens), 0).label("total_tokens"),
        ).where(usage_events.c.user_id == user_id, usage_events.c.ts >= since))).one()
        return {k: _int(getattr(row, k)) for k in _empty()}

    async def my_usage(self, user_id: str | None) -> dict[str, Any]:
        """The caller's totals today, over 7 days and over 30 days, and the tools used most."""
        now = datetime.now(timezone.utc)
        out: dict[str, Any] = {"today": _empty(), "last_7_days": _empty(), "last_30_days": _empty(),
                               "top_tools": [], "daily_token_quota": settings.DAILY_TOKEN_QUOTA_PER_USER}
        try:
            async with self.engine.connect() as conn:
                out["today"] = await self._window(conn, user_id, _day_start(now))
                out["last_7_days"] = await self._window(conn, user_id, now - timedelta(days=7))
                out["last_30_days"] = await self._window(conn, user_id, now - timedelta(days=30))
                rows = (await conn.execute(select(usage_events.c.tools).where(
                    usage_events.c.user_id == user_id, usage_events.c.ts >= now - timedelta(days=30)))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "usage_me"}, exc_info=True)
            return out
        out["top_tools"] = [{"tool": t["tool"], "calls": t["calls"]} for t in _tool_stats(rows)[:TOP_TOOLS]]
        return out

    async def summary(self, days: int = 7) -> dict[str, Any]:
        """Tokens and requests per day, per tool and per org type, over all users. Aggregates only: no user ids."""
        days = max(1, min(days, MAX_SUMMARY_DAYS))
        since = _day_start() - timedelta(days=days - 1)
        out: dict[str, Any] = {"days": days, "per_day": [], "per_tool": [], "per_org_type": []}
        measures = (func.count(usage_events.c.id).label("requests"),
                    func.coalesce(func.sum(usage_events.c.total_tokens), 0).label("total_tokens"))
        day = func.date(usage_events.c.ts)
        try:
            async with self.engine.connect() as conn:
                per_day = (await conn.execute(select(day.label("day"), *measures).where(usage_events.c.ts >= since)
                                              .group_by(day).order_by(day))).all()
                per_org = (await conn.execute(select(usage_events.c.org_type, *measures)
                                              .where(usage_events.c.ts >= since)
                                              .group_by(usage_events.c.org_type)
                                              .order_by(func.sum(usage_events.c.total_tokens).desc()))).all()
                tool_rows = (await conn.execute(select(usage_events.c.tools).where(usage_events.c.ts >= since))).all()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "usage_summary"}, exc_info=True)
            return out
        out["per_day"] = [{"day": str(r.day), "requests": _int(r.requests), "total_tokens": _int(r.total_tokens)}
                          for r in per_day]
        out["per_org_type"] = [{"org_type": r.org_type or "unknown", "requests": _int(r.requests),
                                "total_tokens": _int(r.total_tokens)} for r in per_org]
        out["per_tool"] = _tool_stats(tool_rows)
        return out


def _tool_stats(rows: list[Any]) -> list[dict[str, Any]]:
    """[{tool, calls, avg_ms}] from the `tools` JSON of many rows, most called first."""
    calls: dict[str, int] = defaultdict(int)
    millis: dict[str, int] = defaultdict(int)
    for row in rows:
        for t in row.tools or []:
            if isinstance(t, dict) and t.get("tool"):
                calls[t["tool"]] += 1
                millis[t["tool"]] += _int(t.get("ms"))
    return [{"tool": name, "calls": n, "avg_ms": millis[name] // n}
            for name, n in sorted(calls.items(), key=lambda kv: (-kv[1], kv[0]))]

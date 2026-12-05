"""GET /usage/me and GET /usage/summary: token usage (needs DATABASE_URL)."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.history.usage import MAX_SUMMARY_DAYS

ADMIN_ROLE = "super admin"


def make_router(current_context: Callable[..., Any]) -> APIRouter:
    router = APIRouter()

    def repo(request: Request):
        features = getattr(request.app.state, "features", None)
        if features is None:
            raise HTTPException(503, "Chat history is not configured")
        return features.usage

    @router.get("/usage/me")
    async def my_usage(request: Request, ctx=Depends(current_context)):
        """The caller's totals {requests, input_tokens, output_tokens, total_tokens} for today, last_7_days and
        last_30_days, the tools used most, and the daily token quota (0 = off)."""
        return await repo(request).my_usage(ctx.user_id)

    @router.get("/usage/summary")
    async def usage_summary(request: Request, days: int = Query(7, ge=1, le=MAX_SUMMARY_DAYS),
                            ctx=Depends(current_context)):
        """All users together, for role Super Admin only: per_day, per_tool and per_org_type. No user ids."""
        if (ctx.role or "").strip().lower() != ADMIN_ROLE:
            raise HTTPException(403, "Only a Super Admin can see the usage summary")
        return await repo(request).summary(days)

    return router

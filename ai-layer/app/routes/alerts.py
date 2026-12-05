"""Alert routes: GET /alerts, POST /alerts/{rule_id}/snooze, POST /alerts/{rule_id}/dismiss.

Alerts are worked out when asked, with the user's own token (see app/alerts/service.py). Snooze and dismiss are kept
per user in the database; without one they answer 503 and the alert list still works.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field

from app.alerts.service import evaluate_alerts, rule_applies
from app.alerts.state import AlertState

NO_DB = "Snoozing and dismissing alerts needs the database, which is not configured."


class SnoozeBody(BaseModel):
    days: int = Field(ge=1, le=30)


def _state(request: Request) -> AlertState | None:
    history = getattr(request.app.state, "history", None)
    engine = getattr(history, "engine", None)
    return AlertState(engine) if engine is not None and getattr(history, "enabled", False) else None


def make_router(current_context: Callable) -> APIRouter:
    router = APIRouter(tags=["alerts"])
    RuleId = Path(..., min_length=1, max_length=64, pattern=r"^[a-z_]+\.[a-z_]+$")

    @router.get("/alerts")
    async def list_alerts(request: Request, ctx: Any = Depends(current_context)) -> dict[str, Any]:
        st = request.app.state
        alerts, stats = await evaluate_alerts(ctx, getattr(st, "http", None), getattr(st, "cache", None),
                                              gate=getattr(st, "alert_gate", None), state=_state(request), with_stats=True)
        return {"items": alerts, **stats}

    async def hide(request: Request, ctx: Any, rule_id: str, snooze_days: int | None) -> dict[str, Any]:
        state = _state(request)
        if state is None:
            raise HTTPException(503, NO_DB)
        if not rule_applies(ctx, rule_id):  # an unknown rule, or one this user's portal never gets
            raise HTTPException(404, "No such alert.")
        until = (await state.snooze(ctx.user_id, rule_id, snooze_days) if snooze_days
                 else await state.dismiss(ctx.user_id, rule_id))
        if until is None:
            raise HTTPException(503, NO_DB)
        return {"rule_id": rule_id, "hidden_until": until.isoformat()}

    @router.post("/alerts/{rule_id}/snooze")
    async def snooze(body: SnoozeBody, request: Request, rule_id: str = RuleId,
                     ctx: Any = Depends(current_context)) -> dict[str, Any]:
        return await hide(request, ctx, rule_id, body.days)

    @router.post("/alerts/{rule_id}/dismiss")
    async def dismiss(request: Request, rule_id: str = RuleId, ctx: Any = Depends(current_context)) -> dict[str, Any]:
        return await hide(request, ctx, rule_id, None)

    return router

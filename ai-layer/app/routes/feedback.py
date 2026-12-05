"""POST /feedback and GET /feedback/mine: thumbs up or down on an answer (needs DATABASE_URL)."""
from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

SESSION_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,128}$"


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    message_index: int = Field(ge=0, le=100000)  # index of the assistant message among the conversation messages
    rating: Literal["up", "down"]
    reason: str | None = Field(default=None, max_length=500)


def make_router(current_context: Callable[..., Any]) -> APIRouter:
    router = APIRouter()

    def repo(request: Request):
        features = getattr(request.app.state, "features", None)
        if features is None:
            raise HTTPException(503, "Chat history is not configured")
        return features.feedback

    @router.post("/feedback")
    async def rate(req: FeedbackRequest, request: Request, ctx=Depends(current_context)):
        """Rate one assistant answer of the caller's own chat; a second vote replaces the first."""
        status = await repo(request).vote(ctx.user_id, req.session_id, req.message_index, req.rating, req.reason)
        if status == "not_found":
            raise HTTPException(404, "Conversation or message not found")
        if status == "not_an_answer":
            raise HTTPException(422, "Only an assistant answer can be rated")
        if status != "ok":
            raise HTTPException(503, "Feedback could not be saved")
        return {"saved": True, "message_index": req.message_index, "rating": req.rating}

    @router.get("/feedback/mine")
    async def my_feedback(request: Request, session_id: str = Query(pattern=SESSION_ID_PATTERN),
                          ctx=Depends(current_context)):
        """The caller's votes in one chat: {items: [{message_index, rating, reason, created_at}]}."""
        return {"items": await repo(request).mine(ctx.user_id, session_id)}

    return router

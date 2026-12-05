"""GET and PUT /preferences: language, default period and favourite questions (needs DATABASE_URL)."""
from __future__ import annotations

import unicodedata
from typing import Any, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, field_validator

from app.history.preferences import MAX_FAVOURITE_CHARS, MAX_FAVOURITES

Language = Literal["en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "or", "as", "ur"]
Period = Literal["today", "last_7_days", "last_30_days", "this_month", "last_month", "this_quarter", "this_year"]


class PreferencesUpdate(BaseModel):
    """Every field is optional: only the ones sent change."""
    model_config = ConfigDict(extra="forbid")
    language: Language | None = None
    default_period: Period | None = None
    favourite_questions: list[str] | None = None

    @field_validator("favourite_questions")
    @classmethod
    def _favourites(cls, items: list[str] | None) -> list[str] | None:
        if items is None:
            return None
        if len(items) > MAX_FAVOURITES:
            raise ValueError(f"at most {MAX_FAVOURITES} favourite questions")
        clean: list[str] = []
        for item in items:
            text = item.strip()
            if not 1 <= len(text) <= MAX_FAVOURITE_CHARS:
                raise ValueError(f"each question needs 1 to {MAX_FAVOURITE_CHARS} characters")
            if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co") for c in text):
                raise ValueError("questions are plain text with no control characters")
            if text not in clean:
                clean.append(text)
        return clean


def make_router(current_context: Callable[..., Any]) -> APIRouter:
    router = APIRouter()

    def repo(request: Request):
        features = getattr(request.app.state, "features", None)
        if features is None:
            raise HTTPException(503, "Chat history is not configured")
        return features.preferences

    @router.get("/preferences")
    async def get_preferences(request: Request, ctx=Depends(current_context)):
        """{language, default_period, favourite_questions}; the defaults when nothing is saved."""
        return await repo(request).get(ctx.user_id)

    @router.put("/preferences")
    async def put_preferences(req: PreferencesUpdate, request: Request, ctx=Depends(current_context)):
        """Partial update: send only what changes. Returns the whole preferences."""
        saved = await repo(request).update(ctx.user_id, req.model_dump(exclude_none=True))
        if saved is None:
            raise HTTPException(503, "Preferences could not be saved")
        return saved

    return router

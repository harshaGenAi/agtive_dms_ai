"""Per-user preferences: language, default period and favourite questions.

One row per user, created on the first save. Favourite questions are user text: stored as given, never logged.
A database error is logged (`history_unavailable`); a read then returns the defaults and a write returns None.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from .models_preferences import user_preferences

logger = logging.getLogger(__name__)

LANGUAGES = ("en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "or", "as", "ur")
PERIODS = ("today", "last_7_days", "last_30_days", "this_month", "last_month", "this_quarter", "this_year")
MAX_FAVOURITES = 10
MAX_FAVOURITE_CHARS = 200


def defaults() -> dict[str, Any]:
    return {"language": "en", "default_period": "this_month", "favourite_questions": []}


def _from_row(row: Any) -> dict[str, Any]:
    return {"language": row.language, "default_period": row.default_period,
            "favourite_questions": list(row.favourite_questions or [])}


class PreferencesRepo:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def get(self, user_id: str | None) -> dict[str, Any]:
        """The user's preferences, or the defaults when none are saved (or the database is down)."""
        try:
            async with self.engine.connect() as conn:
                row = (await conn.execute(select(user_preferences).where(
                    user_preferences.c.user_id == user_id))).first()
        except Exception:
            logger.warning("history_unavailable", extra={"op": "preferences_get"}, exc_info=True)
            return defaults()
        return _from_row(row) if row else defaults()

    async def update(self, user_id: str | None, changes: dict[str, Any]) -> dict[str, Any] | None:
        """Apply the given fields (a partial update) and return the whole result, or None on a database problem."""
        try:
            async with self.engine.begin() as conn:
                row = (await conn.execute(select(user_preferences).where(
                    user_preferences.c.user_id == user_id))).first()
                merged = _from_row(row) if row else defaults()
                merged.update({k: v for k, v in changes.items() if k in merged and v is not None})
                if row is None:
                    await conn.execute(insert(user_preferences).values(user_id=user_id, **merged))
                else:
                    await conn.execute(update(user_preferences).where(user_preferences.c.user_id == user_id)
                                       .values(**merged, updated_at=datetime.now(timezone.utc)))
                return merged
        except Exception:
            logger.warning("history_unavailable", extra={"op": "preferences_update"}, exc_info=True)
            return None

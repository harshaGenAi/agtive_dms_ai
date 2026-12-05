"""Per-user snoozes and dismissals of alert rules, in the database (table alert_state).

Owner-scoped: every statement is keyed by the caller's user id, so one user can never read or change another's.
A database error never reaches the alert list: `hidden` returns nothing hidden, and the write methods return False
(the route turns that into a 503).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.history.models_alerts import alert_state

logger = logging.getLogger(__name__)

DISMISS_DAYS = 7  # a dismissal is not forever: the condition may come back, and a dismissed rule would hide it


def _utc(value: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; they were stored as UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class AlertState:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def hidden(self, user_id: str | None, now: datetime | None = None) -> set[str]:
        """Rule ids this user has snoozed or dismissed and that are still hidden now."""
        if not user_id:
            return set()
        now = now or datetime.now(timezone.utc)
        try:
            async with self.engine.connect() as conn:
                rows = (await conn.execute(select(alert_state).where(alert_state.c.user_id == user_id))).all()
        except Exception:
            logger.warning("alert_state_unavailable", extra={"op": "hidden"}, exc_info=True)
            return set()
        out: set[str] = set()
        for r in rows:
            snoozed, dismissed = _utc(r.snoozed_until), _utc(r.dismissed_at)
            if (snoozed and snoozed > now) or (dismissed and dismissed + timedelta(days=DISMISS_DAYS) > now):
                out.add(r.rule_id)
        return out

    async def snooze(self, user_id: str, rule_id: str, days: int, now: datetime | None = None) -> datetime | None:
        """Hide the rule for `days`. Returns when it comes back, or None when the database failed."""
        until = (now or datetime.now(timezone.utc)) + timedelta(days=days)
        return until if await self._put(user_id, rule_id, snoozed_until=until) else None

    async def dismiss(self, user_id: str, rule_id: str, now: datetime | None = None) -> datetime | None:
        """Hide the rule for DISMISS_DAYS. Returns when it comes back, or None when the database failed."""
        at = now or datetime.now(timezone.utc)
        return at + timedelta(days=DISMISS_DAYS) if await self._put(user_id, rule_id, dismissed_at=at) else None

    async def _put(self, user_id: str, rule_id: str, **values: datetime) -> bool:
        """Upsert that works on Postgres and SQLite: update the row, insert it when there was none."""
        try:
            async with self.engine.begin() as conn:
                key = (alert_state.c.user_id == user_id) & (alert_state.c.rule_id == rule_id)
                done = await conn.execute(update(alert_state).where(key).values(**values))
                if not done.rowcount:
                    await conn.execute(insert(alert_state).values(user_id=user_id, rule_id=rule_id, **values))
            return True
        except Exception:
            logger.warning("alert_state_unavailable", extra={"op": "put"}, exc_info=True)
            return False

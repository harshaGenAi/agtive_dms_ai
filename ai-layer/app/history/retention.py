"""Retention: removes old rows so the history tables do not grow forever.

* A chat not touched for `history_days` goes, with its messages and the votes on them.
* Audit rows and usage events older than `log_days` go.
A period of 0 keeps that kind for ever. Deletes are explicit (not left to ON DELETE CASCADE) so SQLite behaves too.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from .models import audit_log, conversations, messages
from .models_feedback import feedback
from .models_usage import usage_events

logger = logging.getLogger(__name__)


async def purge(engine: AsyncEngine, history_days: int, log_days: int, now: datetime | None = None) -> dict[str, int]:
    """Delete rows past the retention periods. Returns how many of each were removed."""
    now = now or datetime.now(timezone.utc)
    removed = {"conversations": 0, "audit_log": 0, "usage_events": 0}
    try:
        async with engine.begin() as conn:
            if history_days > 0:
                old = select(conversations.c.id).where(conversations.c.updated_at < now - timedelta(days=history_days))
                await conn.execute(delete(feedback).where(feedback.c.conversation_id.in_(old)))
                await conn.execute(delete(messages).where(messages.c.conversation_id.in_(old)))
                removed["conversations"] = (await conn.execute(
                    delete(conversations).where(conversations.c.updated_at < now - timedelta(days=history_days)))).rowcount
            if log_days > 0:
                cutoff = now - timedelta(days=log_days)
                removed["audit_log"] = (await conn.execute(delete(audit_log).where(audit_log.c.ts < cutoff))).rowcount
                removed["usage_events"] = (await conn.execute(
                    delete(usage_events).where(usage_events.c.ts < cutoff))).rowcount
    except Exception:
        logger.warning("history_unavailable", extra={"op": "purge"}, exc_info=True)
        return {}
    if any(removed.values()):
        logger.info("retention_purged", extra=removed)
    return removed


async def run_forever(history: Any, history_days: int, log_days: int, every_hours: int) -> None:
    """Purge now and then every `every_hours`, until cancelled. Does nothing when both periods are 0."""
    if history_days <= 0 and log_days <= 0:
        return
    while True:
        await history.purge(history_days, log_days)
        await asyncio.sleep(max(1, every_hours) * 3600)

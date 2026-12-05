"""Tables for the alerts feature. Registered on the shared metadata (see models_extra.py).

alert_state  one row per user and alert rule: when the user snoozed it until, or dismissed it. Nothing about the
             alert's content is stored, only that the user does not want to see this rule for a while.
"""
from sqlalchemy import Column, DateTime, String, Table

from .models import metadata

alert_state = Table(
    "alert_state", metadata,
    Column("user_id", String(64), primary_key=True),
    Column("rule_id", String(64), primary_key=True),
    Column("snoozed_until", DateTime(timezone=True)),
    Column("dismissed_at", DateTime(timezone=True)),
)

"""Table for the preferences feature. Registered on the shared metadata (see models_extra.py).

user_preferences  one row per user, created on the first save
"""
from sqlalchemy import Column, DateTime, JSON, String, Table, func
from sqlalchemy.dialects.postgresql import JSONB

from .models import metadata

_json = JSON().with_variant(JSONB(), "postgresql")

user_preferences = Table(
    "user_preferences", metadata,
    Column("user_id", String(64), primary_key=True),
    Column("language", String(8), nullable=False),
    Column("default_period", String(32), nullable=False),
    Column("favourite_questions", _json, nullable=False),  # list of short texts
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

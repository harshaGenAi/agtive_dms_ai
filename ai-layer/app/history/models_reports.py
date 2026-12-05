"""Table for the saved-reports feature (a pinned answer that can be re-run). Registered on the shared metadata.

saved_reports  the question, the answer when saved, and the tool calls to repeat for fresh data
"""
from sqlalchemy import Column, DateTime, Index, JSON, String, Table, Text, func
from sqlalchemy.dialects.postgresql import JSONB

from .models import metadata

_json = JSON().with_variant(JSONB(), "postgresql")

saved_reports = Table(
    "saved_reports", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(64), nullable=False),
    Column("title", String(200), nullable=False),
    Column("question", Text, nullable=False),
    Column("calls", _json, nullable=False),  # [{"tool": name, "args": {...}}]
    Column("answer", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_run_at", DateTime(timezone=True)),
    Index("ix_saved_reports_user", "user_id", "created_at"),
)

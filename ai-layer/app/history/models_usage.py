"""Table for the usage feature (tokens and tool time per chat request). Registered on the shared metadata.

usage_events  one row per answered chat request. Counts and names only: no question or answer text.
"""
from sqlalchemy import BigInteger, Column, DateTime, Index, Integer, JSON, String, Table, func
from sqlalchemy.dialects.postgresql import JSONB

from .models import metadata

_json = JSON().with_variant(JSONB(), "postgresql")
_id = BigInteger().with_variant(Integer(), "sqlite")

usage_events = Table(
    "usage_events", metadata,
    Column("id", _id, primary_key=True, autoincrement=True),
    Column("ts", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("user_id", String(64)),
    Column("org_id", String(64)),
    Column("org_type", String(32)),
    Column("session_id", String(128)),
    Column("model", String(128)),
    Column("input_tokens", Integer, nullable=False, default=0),
    Column("output_tokens", Integer, nullable=False, default=0),
    Column("total_tokens", Integer, nullable=False, default=0),
    Column("tool_count", Integer, nullable=False, default=0),
    Column("tools", _json),  # [{"tool": name, "ms": int}]
    Index("ix_usage_user_ts", "user_id", "ts"),
    Index("ix_usage_ts", "ts"),
)

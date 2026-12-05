"""Tables. Written with SQLAlchemy Core so the same code runs on Postgres (production) and SQLite (tests).

conversations  one row per chat session; the id is the session id the client uses
messages       the user's question and the assistant's answer, with the citations of the answer
audit_log      one row per chat request: who, which tools ran, how long. No question or answer text.
"""
from sqlalchemy import (BigInteger, Column, DateTime, ForeignKey, Index, Integer, JSON, MetaData, String, Table, Text,
                        func)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

_json = JSON().with_variant(JSONB(), "postgresql")
_id = BigInteger().with_variant(Integer(), "sqlite")  # SQLite only auto-numbers a plain INTEGER key

conversations = Table(
    "conversations", metadata,
    Column("id", String(128), primary_key=True),
    Column("user_id", String(64), nullable=False),
    Column("org_id", String(64)),
    Column("org_type", String(32)),
    Column("title", String(200), nullable=False, default=""),
    Column("message_count", Integer, nullable=False, default=0),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_conversations_user_updated", "user_id", "updated_at"),
)

messages = Table(
    "messages", metadata,
    Column("id", _id, primary_key=True, autoincrement=True),
    Column("conversation_id", String(128), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
    Column("role", String(16), nullable=False),  # "user" or "assistant"
    Column("content", Text, nullable=False),
    Column("sources", _json),  # citations of an assistant answer
    Column("blocks", _json),  # tables and charts shown with an assistant answer (see app/chat/blocks.py)
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_messages_conversation", "conversation_id", "id"),
)

audit_log = Table(
    "audit_log", metadata,
    Column("id", _id, primary_key=True, autoincrement=True),
    Column("ts", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("user_id", String(64)),
    Column("org_id", String(64)),
    Column("org_type", String(32)),
    Column("role", String(64)),
    Column("session_id", String(128)),
    Column("status", String(16), nullable=False),  # "ok" or "error"
    Column("error_status", Integer),  # the HTTP status the user got, on an error
    Column("question_chars", Integer),
    Column("answer_chars", Integer),
    Column("file_count", Integer),
    Column("tool_count", Integer),
    Column("tools", _json),  # [{"tool": name, "ok": bool}, ...]
    Column("duration_ms", Integer),
    Index("ix_audit_user_ts", "user_id", "ts"),
    Index("ix_audit_ts", "ts"),
)

"""Table for the feedback feature (thumbs up or down per answer). Registered on the shared metadata (see models_extra.py).

feedback  one row per user and assistant message; a second vote replaces the first
"""
from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Table, UniqueConstraint, func

from .models import metadata

_id = BigInteger().with_variant(Integer(), "sqlite")

feedback = Table(
    "feedback", metadata,
    Column("id", _id, primary_key=True, autoincrement=True),
    Column("conversation_id", String(128), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
    Column("message_id", _id, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),  # the assistant message
    Column("user_id", String(64), nullable=False),
    Column("rating", String(8), nullable=False),  # "up" or "down"
    Column("reason", String(500)),  # free text from the user: never logged
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("user_id", "message_id", name="uq_feedback_user_message"),
)

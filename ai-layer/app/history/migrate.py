"""Brings the database schema up to date with the migrations in ai-layer/migrations (Alembic)."""
from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]


def upgrade_to_head(sync_connection) -> None:
    """Run every migration not yet applied. Call it through `await conn.run_sync(upgrade_to_head)`."""
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["connection"] = sync_connection
    command.upgrade(config, "head")

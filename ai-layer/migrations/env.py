"""Alembic environment. Two ways in:

* the app at start-up (app/history/migrate.py) hands over an open connection in config.attributes["connection"];
* the command line (`alembic upgrade head`) builds its own engine from DATABASE_URL.
"""
import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.history import models_extra  # noqa: F401  (registers every table on the shared metadata)
from app.history.models import metadata
from app.history.store import _async_url

config = context.config
target_metadata = metadata


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_with_own_engine() -> None:
    if not settings.DATABASE_URL:
        raise SystemExit("DATABASE_URL is not set")
    engine = create_async_engine(_async_url(settings.DATABASE_URL))
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(url=_async_url(settings.DATABASE_URL), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif (supplied := config.attributes.get("connection")) is not None:
    _run(supplied)
else:
    asyncio.run(_run_with_own_engine())

"""Tests never talk to the Redis or Postgres named in a developer's .env: they would read and leave state there
(rate limits, idempotency keys, history). A test that wants a database or Redis sets the URL itself."""
import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def no_real_services(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", "")
    monkeypatch.setattr(settings, "DATABASE_URL", "")

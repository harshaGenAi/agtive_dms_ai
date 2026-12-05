"""Preferences: defaults, partial update and validation. Own small app, SQLite file."""
import asyncio
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.history import create_history
from app.history.features import Features
from app.routes import preferences as preferences_routes
from app.session.context import UserContext

_db = {"url": ""}


@pytest.fixture(autouse=True)
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'history.db').as_posix()}"
        yield


def run(coro):
    return asyncio.run(coro)


def make_client(history):
    app = FastAPI()

    async def current_context(x_user: str = Header(default="u1")):
        return UserContext(token="t", user_id=x_user, org_id="o1", org_type="PARTNER", allowed_modules=set())

    app.state.features = Features.from_history(history)
    app.include_router(preferences_routes.make_router(current_context))
    return TestClient(app)


def client():
    return make_client(run(create_history(_db["url"])))


def put(c, body, user="u1"):
    return c.put("/preferences", json=body, headers={"X-User": user})


DEFAULTS = {"language": "en", "default_period": "this_month", "favourite_questions": []}


def test_defaults_when_nothing_is_saved():
    assert client().get("/preferences").json() == DEFAULTS


def test_partial_update_keeps_the_other_fields():
    c = client()
    assert put(c, {"language": "hi"}).json() == {**DEFAULTS, "language": "hi"}
    assert put(c, {"default_period": "last_month"}).json() == {**DEFAULTS, "language": "hi",
                                                              "default_period": "last_month"}
    got = put(c, {"favourite_questions": ["  Stock today?  ", "Stock today?", "Pending orders"]}).json()
    assert got["favourite_questions"] == ["Stock today?", "Pending orders"]
    assert c.get("/preferences").json() == got


def test_preferences_are_per_user():
    c = client()
    put(c, {"language": "ta"}, user="u1")
    assert c.get("/preferences", headers={"X-User": "u2"}).json() == DEFAULTS


@pytest.mark.parametrize("body", [
    {"language": "xx"}, {"default_period": "forever"}, {"favourite_questions": ["q"] * 11},
    {"favourite_questions": [""]}, {"favourite_questions": ["   "]}, {"favourite_questions": ["x" * 201]},
    {"favourite_questions": ["bad\x00text"]}, {"favourite_questions": ["two\nlines"]},
    {"favourite_questions": "not a list"}, {"unknown": 1},
])
def test_invalid_values_are_422(body):
    assert put(client(), body).status_code == 422


def test_ten_distinct_questions_and_200_chars_are_fine():
    c = client()
    questions = [f"question {i}" for i in range(10)]
    assert put(c, {"favourite_questions": questions}).json()["favourite_questions"] == questions
    assert put(c, {"favourite_questions": ["x" * 200]}).status_code == 200


def test_503_when_history_is_off():
    c = make_client(run(create_history("")))
    assert c.get("/preferences").status_code == 503
    assert put(c, {"language": "hi"}).status_code == 503


def test_a_broken_database_never_raises():
    async def go():
        h = await create_history(_db["url"])
        repo = Features.from_history(h).preferences
        async with h.engine.begin() as conn:
            await conn.execute(text("drop table user_preferences"))
        assert await repo.get("u1") == DEFAULTS
        assert await repo.update("u1", {"language": "hi"}) is None
    run(go())

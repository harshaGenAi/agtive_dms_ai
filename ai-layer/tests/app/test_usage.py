"""Usage and cost: recording, totals, the daily quota and the admin summary. Own small app, SQLite file."""
import asyncio
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import text, update

from app.history import create_history
from app.history.features import Features
from app.history.models_usage import usage_events
from app.history.usage import QuotaExceeded
from app.routes import usage as usage_routes
from app.session.context import UserContext

_db = {"url": ""}


@pytest.fixture(autouse=True)
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'history.db').as_posix()}"
        yield


def run(coro):
    return asyncio.run(coro)


def ctx(user="u1", org_type="PARTNER", role="Partner Admin"):
    return UserContext(token="t", user_id=user, org_id="o1", org_type=org_type, allowed_modules=set(), role=role)


def usage(inp=100, out=50, model="m1"):
    return {"model": model, "input_tokens": inp, "output_tokens": out, "total_tokens": inp + out}


def make_client(history):
    app = FastAPI()

    async def current_context(x_user: str = Header(default="u1"), x_role: str = Header(default="Partner Admin"),
                              x_org: str = Header(default="PARTNER")):
        return ctx(x_user, x_org, x_role)

    app.state.features = Features.from_history(history)
    app.include_router(usage_routes.make_router(current_context))
    return TestClient(app)


async def seeded():
    h = await create_history(_db["url"])
    repo = Features.from_history(h).usage
    await repo.record(ctx("u1"), "s1", usage(), [{"tool": "list_orders", "ms": 100}, {"tool": "get_order", "ms": 50}])
    await repo.record(ctx("u1"), "s1", usage(10, 5), [{"tool": "list_orders", "ms": 300}])
    await repo.record(ctx("u2", "DEALER"), "s2", usage(1000, 0), [])
    return h, repo


def test_totals_for_today_and_the_top_tools():
    async def go():
        h, repo = await seeded()
        assert await repo.tokens_today("u1") == 165
        mine = await repo.my_usage("u1")
        assert mine["today"] == {"requests": 2, "input_tokens": 110, "output_tokens": 55, "total_tokens": 165}
        assert mine["last_30_days"]["requests"] == 2
        assert mine["top_tools"] == [{"tool": "list_orders", "calls": 2}, {"tool": "get_order", "calls": 1}]
        async with h.engine.begin() as conn:  # push one event 10 days back
            await conn.execute(update(usage_events).where(usage_events.c.total_tokens == 15)
                               .values(ts=datetime.now(timezone.utc) - timedelta(days=10)))
        mine = await repo.my_usage("u1")
        assert (mine["today"]["requests"], mine["last_7_days"]["requests"], mine["last_30_days"]["requests"]) == (1, 1, 2)
    run(go())


def test_missing_total_is_the_sum_and_junk_is_tolerated():
    async def go():
        h = await create_history(_db["url"])
        repo = Features.from_history(h).usage
        await repo.record(ctx(), "s", {"input_tokens": 7, "output_tokens": "3"}, [{"tool": "t", "ms": "x"}, "junk"])
        await repo.record(ctx(), "s", None, None)
        assert await repo.tokens_today("u1") == 10
    run(go())


def test_quota_blocks_only_when_used_up():
    async def go():
        _, repo = await seeded()
        await repo.check_quota("u1", 0)  # off
        await repo.check_quota("u1", 166)  # 165 used: still room
        with pytest.raises(QuotaExceeded) as e:
            await repo.check_quota("u1", 165)
        assert (e.value.used, e.value.limit) == (165, 165)
        await repo.check_quota("nobody", 1)
    run(go())


def test_quota_reads_the_setting(monkeypatch):
    from app.core.config import settings
    async def go():
        _, repo = await seeded()
        await repo.check_quota("u1")  # default 0 = off
        monkeypatch.setattr(settings, "DAILY_TOKEN_QUOTA_PER_USER", 100)
        with pytest.raises(QuotaExceeded):
            await repo.check_quota("u1")
        await repo.check_quota("u3")
    run(go())


def test_me_route_is_scoped_to_the_caller():
    h, _ = run(seeded())
    c = make_client(h)
    body = c.get("/usage/me", headers={"X-User": "u2"}).json()
    assert body["today"]["total_tokens"] == 1000 and body["top_tools"] == []
    assert "daily_token_quota" in body
    assert c.get("/usage/me", headers={"X-User": "u9"}).json()["today"]["requests"] == 0


def test_summary_is_for_super_admin_only():
    h, _ = run(seeded())
    c = make_client(h)
    for role in ("Partner Admin", "super admin of nothing", ""):
        assert c.get("/usage/summary", headers={"X-Role": role}).status_code == 403
    body = c.get("/usage/summary?days=7", headers={"X-Role": "Super Admin"}).json()
    assert body["days"] == 7
    assert body["per_day"] == [{"day": datetime.now(timezone.utc).date().isoformat(), "requests": 3, "total_tokens": 1165}]
    assert body["per_org_type"] == [{"org_type": "DEALER", "requests": 1, "total_tokens": 1000},
                                    {"org_type": "PARTNER", "requests": 2, "total_tokens": 165}]
    assert body["per_tool"][0] == {"tool": "list_orders", "calls": 2, "avg_ms": 200}
    assert "u1" not in str(body)
    assert c.get("/usage/summary?days=0", headers={"X-Role": "Super Admin"}).status_code == 422
    assert c.get("/usage/summary?days=91", headers={"X-Role": "Super Admin"}).status_code == 422


def test_503_when_history_is_off():
    c = make_client(run(create_history("")))
    assert c.get("/usage/me").status_code == 503
    assert c.get("/usage/summary", headers={"X-Role": "Super Admin"}).status_code == 503


def test_a_broken_database_never_raises():
    async def go():
        h, repo = await seeded()
        async with h.engine.begin() as conn:
            await conn.execute(text("drop table usage_events"))
        await repo.record(ctx(), "s", usage(), [])
        assert await repo.tokens_today("u1") == 0
        await repo.check_quota("u1", 1)  # fails open
        assert (await repo.my_usage("u1"))["today"]["requests"] == 0
        assert (await repo.summary(7))["per_day"] == []
    run(go())

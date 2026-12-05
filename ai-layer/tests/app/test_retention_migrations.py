"""Retention (old rows are removed) and migrations (the baseline matches the models, adopts existing databases)."""
import asyncio
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, insert, select

from app.history import create_history
from app.history.models import audit_log, conversations, messages
from app.history.models_feedback import feedback
from app.history.models_usage import usage_events
from app.session.context import UserContext

ROOT = Path(__file__).resolve().parents[2]


def ctx():
    return UserContext(token="t", user_id="u1", org_id="o1", org_type="PARTNER", allowed_modules=set(), role="Partner Admin")


def test_purge_removes_old_chats_and_logs_and_keeps_recent_ones():
    async def go():
        with tempfile.TemporaryDirectory() as folder:
            store = await create_history(f"sqlite+aiosqlite:///{(Path(folder) / 'h.db').as_posix()}")
            for sid in ("old", "new"):
                await store.record_turn(ctx=ctx(), session_id=sid, question="q", answer="a", sources=None, files=0,
                                        duration_ms=1)
            long_ago = datetime.now(timezone.utc) - timedelta(days=100)
            async with store.engine.begin() as conn:
                await conn.execute(conversations.update().where(conversations.c.id == "old").values(updated_at=long_ago))
                await conn.execute(audit_log.update().where(audit_log.c.session_id == "old").values(ts=long_ago))
                await conn.execute(insert(usage_events).values(user_id="u1", ts=long_ago))
                mid = (await conn.execute(select(messages.c.id).where(messages.c.conversation_id == "old"))).first()[0]
                await conn.execute(insert(feedback).values(conversation_id="old", message_id=mid, user_id="u1", rating="up"))

            assert await store.purge(0, 0) == {"conversations": 0, "audit_log": 0, "usage_events": 0}  # 0 keeps everything
            assert (await store.purge(30, 0))["conversations"] == 1
            assert (await store.purge(0, 30)) == {"conversations": 0, "audit_log": 1, "usage_events": 1}
            async with store.engine.connect() as conn:
                assert (await conn.execute(select(conversations.c.id))).scalars().all() == ["new"]
                assert (await conn.execute(select(func.count()).select_from(messages))).scalar() == 2
                assert (await conn.execute(select(func.count()).select_from(feedback))).scalar() == 0
                assert (await conn.execute(select(func.count()).select_from(audit_log))).scalar() == 1
            await store.close()

    asyncio.run(go())


def test_purge_failure_is_swallowed():
    async def go():
        store = await create_history("sqlite+aiosqlite:///" + (ROOT / "no_such_folder" / "x.db").as_posix())
        assert await store.purge(1, 1) == {}
        await store.close()

    asyncio.run(go())


def test_baseline_migration_lists_every_table_in_the_models():
    from app.history import models_extra  # noqa: F401
    from app.history.models import metadata

    baseline = (ROOT / "migrations" / "versions" / "0001_baseline_schema.py").read_text(encoding="utf-8")
    created = set(re.findall(r"op\.create_table\('(\w+)'", baseline))
    assert created == set(metadata.tables), created ^ set(metadata.tables)


def test_there_is_a_single_migration_head():
    versions = (ROOT / "migrations" / "versions").glob("*.py")
    downs = {m.group(1) for f in versions if (m := re.search(r"down_revision = (?:'(\w+)'|None)", f.read_text(encoding="utf-8")))
             and m.group(1)}
    revisions = {re.search(r"revision = '(\w+)'", f.read_text(encoding="utf-8")).group(1)
                 for f in (ROOT / "migrations" / "versions").glob("*.py")}
    assert len(revisions - downs) == 1

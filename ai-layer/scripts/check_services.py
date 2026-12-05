"""Check the Redis and Postgres code against the real servers named in .env (REDIS_URL, DATABASE_URL).

Run it from the ai-layer folder: python scripts/check_services.py
It writes a few rows under random ids and deletes what it can; the tables are created if missing.
"""
import asyncio
import sys
from pathlib import Path
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.core.cache import MemoryCache, RedisCache, SingleFlight, cache_key, create_cache
from app.core.config import settings
from app.core.idempotency import create_idempotency
from app.core.limits import create_limiter
from app.history import create_history
from app.history.features import Features
from app.session.context import UserContext
from app.session.context_cache import create_context_cache
from app.session.store import MemoryStore, SessionOwnerError, create_store

OK, BAD = [], []


def check(name, cond, extra=""):
    (OK if cond else BAD).append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))


async def main():
    tag = uuid.uuid4().hex[:8]
    ctx = UserContext(token="tok-" + tag, user_id="u-" + tag, org_id="o1", org_type="PARTNER",
                      allowed_modules=set(), role="Partner Admin")
    other = UserContext(token="tok2-" + tag, user_id="u2-" + tag, org_id="o1", org_type="PARTNER",
                        allowed_modules=set(), role="Partner Admin")

    # ---- Redis ----
    store = await create_store(settings.REDIS_URL, ttl=60, max_turns=2, memory=MemoryStore())
    check("redis session store is a RedisStore", type(store).__name__ == "RedisStore")
    sid = "s-" + tag
    sess = await store.open(sid, ctx.user_id)
    await store.remember(sid, sess, "q1", "a1", focus={"period": {"date_from": "2026-10-01"}})
    await store.remember(sid, sess, "q2", "a2")
    await store.remember(sid, sess, "q3", "a3")
    again = await store.open(sid, ctx.user_id)
    check("session keeps only the last 2 pairs", [t["content"] for t in again["turns"]] == ["q2", "a2", "q3", "a3"], again)
    check("focus survives", again.get("focus", {}).get("period", {}).get("date_from") == "2026-10-01", again.get("focus"))
    try:
        await store.open(sid, other.user_id)
        check("other user refused", False)
    except SessionOwnerError:
        check("other user refused", True)
    client = store.client
    ttl = await client.ttl(f"agtive:ai:session:{sid}:turns")
    check("session keys have a ttl", 0 < ttl <= 60, ttl)
    await asyncio.gather(*(store.remember(sid, sess, f"c{i}", f"d{i}") for i in range(5)))
    check("concurrent appends all land (trimmed to 4)", await client.llen(f"agtive:ai:session:{sid}:turns") == 4)
    await store.forget(sid)
    check("forget removes the keys", not await client.exists(f"agtive:ai:session:{sid}:turns", f"agtive:ai:session:{sid}:owner"))

    cache = await create_cache(settings.REDIS_URL, 30)
    check("tool cache is a RedisCache", isinstance(cache, RedisCache))
    key = cache_key(ctx.user_id, ctx.token, ["/p", {"a": 1}])
    await cache.set(key, ("hello", {"ok": True}))
    check("tool cache round trip", (await cache.get(key)) == ("hello", {"ok": True}))
    await cache.set(cache_key(other.user_id, other.token, 1), ("x", {"ok": True}))
    await cache.clear_user(ctx.user_id)
    check("clear_user clears only that user", await cache.get(key) is None
          and await cache.get(cache_key(other.user_id, other.token, 1)) is not None)
    await cache.clear_user(other.user_id)

    limiter = await create_limiter(settings.REDIS_URL)
    check("limiter is redis", type(limiter).__name__ == "RedisLimiter", type(limiter).__name__)

    idem = await create_idempotency(settings.REDIS_URL, 60)
    check("idempotency is redis", "Redis" in type(idem).__name__, type(idem).__name__)
    cc = await create_context_cache(settings.REDIS_URL, 30)
    check("context cache is redis", "Redis" in type(cc).__name__, type(cc).__name__)

    # ---- Postgres ----
    history = await create_history(settings.DATABASE_URL)
    check("history store enabled", history.enabled)
    async with history.engine.connect() as conn:
        tables = {r[0] for r in (await conn.execute(text(
            "select table_name from information_schema.tables where table_schema='public'"))).all()}
    expected = {"conversations", "messages", "audit_log", "feedback", "saved_reports", "user_preferences",
                "usage_events", "alert_state"}
    check("all tables exist", expected <= tables, expected - tables)
    csid = "c-" + tag
    await history.record_turn(ctx=ctx, session_id=csid, question="How many orders?", answer="12 orders.",
                              sources=[{"tool": "list_orders", "ok": True, "args": {"limit": 5}}], files=0,
                              duration_ms=33, blocks=[{"type": "table", "title": "T"}])
    await history.record_turn(ctx=ctx, session_id=csid, question="And invoices?", answer="3.", sources=None,
                              files=0, duration_ms=10)
    conv = await history.get_conversation(ctx.user_id, csid)
    check("conversation stored with 4 messages", conv is not None and len(conv["messages"]) == 4, conv)
    check("jsonb sources and blocks round trip", conv["messages"][1]["sources"][0]["args"] == {"limit": 5}
          and conv["messages"][1]["blocks"][0]["type"] == "table")
    check("other user cannot read it", await history.get_conversation(other.user_id, csid) is None)
    check("listing shows it", [c["id"] for c in await history.list_conversations(ctx.user_id)] == [csid])
    check("recent_turns oldest first", [t["content"] for t in await history.recent_turns(ctx.user_id, csid, 3)]
          == ["12 orders.", "And invoices?", "3."])
    async with history.engine.connect() as conn:
        row = (await conn.execute(text("select tools, tool_count, status from audit_log where session_id=:s order by id limit 1"),
                                  {"s": csid})).one()
    check("audit row written", row.status == "ok" and row.tool_count == 1, row)

    features = Features.from_history(history)
    check("features exist", features is not None)
    prefs = await features.preferences.update(ctx.user_id, {"language": "hi", "favourite_questions": ["Open orders?"]})
    check("preferences saved", prefs is not None and (await features.preferences.get(ctx.user_id))["language"] == "hi", prefs)
    await features.usage.record(ctx, csid, {"model": "m", "input_tokens": 5, "output_tokens": 7, "total_tokens": 12},
                                [{"tool": "list_orders", "ms": 20}])
    check("usage counted today", await features.usage.tokens_today(ctx.user_id) == 12)
    check("owner delete works", await history.delete_conversation(ctx.user_id, csid) is True)

    # clean up what this check created
    async with history.engine.begin() as conn:
        for tbl in ("audit_log", "usage_events"):
            await conn.execute(text(f"delete from {tbl} where user_id=:u"), {"u": ctx.user_id})
        await conn.execute(text("delete from user_preferences where user_id=:u"), {"u": ctx.user_id})
    await history.close()
    await store.close()
    await cache.close()
    print(f"\n{len(OK)} passed, {len(BAD)} failed", BAD)


if __name__ == "__main__":
    asyncio.run(main())

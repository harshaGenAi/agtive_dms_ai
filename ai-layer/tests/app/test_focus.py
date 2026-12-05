"""Follow-up focus: derived from the model's tool arguments only, kept small, never contact data."""
import asyncio

import fakeredis
import pytest

from app.chat.focus import MAX_ENTITIES, derive_focus, focus_note
from app.session.store import MemoryStore, RedisStore


def src(args, ok=True, tool="t"):
    return {"tool": tool, "ok": ok, "args": args}


def test_last_period_and_entities_from_successful_calls():
    f = derive_focus(None, [src({"date_from": "2026-09-01", "date_to": "2026-09-30", "search": "Urea"}),
                            src({"date_from": "2026-10-01", "date_to": "2026-10-31", "dealer_id": "DLR-7"})])
    assert f["period"] == {"from": "2026-10-01", "to": "2026-10-31"}
    assert f["entities"] == [{"kind": "dealer", "value": "DLR-7"}, {"kind": "search", "value": "Urea"}]


def test_failed_calls_and_calls_without_args_are_ignored():
    assert derive_focus(None, [src({"search": "x"}, ok=False), {"tool": "t", "ok": True}]) == {}


def test_older_keys_are_kept_when_the_turn_sets_nothing_and_same_kind_is_replaced():
    first = derive_focus(None, [src({"date_from": "2026-10-01", "date_to": "2026-10-31", "product": "Urea"})])
    second = derive_focus(first, [src({"status": "PENDING"})])
    assert second == first
    third = derive_focus(second, [src({"product": "DAP"})])
    assert third["period"] == first["period"] and third["entities"] == [{"kind": "product", "value": "DAP"}]


def test_month_and_year_and_range_become_a_period():
    assert derive_focus(None, [src({"month": 2, "year": 2028})])["period"] == {"from": "2028-02-01", "to": "2028-02-29"}
    assert derive_focus(None, [src({"range": "last_month"})])["period"] == {"range": "last_month"}


def test_contact_like_search_text_is_never_kept():
    assert derive_focus(None, [src({"search": "9876543210"}), src({"search": "a@b.com"})]) == {}


def test_size_is_capped_and_values_are_plain_json():
    f = derive_focus(None, [src({"search": "x" * 500})])
    assert len(f["entities"][0]["value"]) == 80
    many = derive_focus(None, [src({"dealer_id": "d1", "retailer_id": "r1", "farmer_id": "f1", "partner_id": "p1", "order_id": "o1",
                                    "invoice_id": "i1", "campaign_id": "c1", "search": "s"})])
    assert len(many["entities"]) == MAX_ENTITIES
    import json
    assert json.loads(json.dumps(many)) == many


def test_bad_previous_is_tolerated():
    assert derive_focus({"period": "x", "entities": ["y", {"kind": "a"}]}, []) == {}
    assert derive_focus("junk", []) == {}  # type: ignore[arg-type]


def test_note_text():
    note = focus_note({"period": {"from": "2026-10-01", "to": "2026-10-31"}, "entities": [{"kind": "dealer", "value": "Ravi Agro"}]})
    assert note.startswith("Current focus from the last answers: period 2026-10-01 to 2026-10-31; dealer 'Ravi Agro'.")
    assert "'last month'" in note and "Do not repeat it unless relevant." in note
    assert focus_note({"period": {"range": "last_month"}}).startswith("Current focus from the last answers: period last month.")
    assert focus_note({}) == "" and focus_note(None) == ""


# --- the session stores keep it ----------------------------------------------------------------
def run(coro):
    return asyncio.run(coro)


@pytest.fixture(params=["memory", "redis"])
def store(request):
    if request.param == "memory":
        return MemoryStore(max_turns=2)
    return RedisStore(fakeredis.FakeAsyncRedis(decode_responses=True), ttl=60, max_turns=2)


FOCUS = {"period": {"from": "2026-10-01", "to": "2026-10-31"}, "entities": [{"kind": "dealer", "value": "Ravi Agro"}]}


def test_a_new_session_has_an_empty_focus_and_remember_saves_it(store):
    async def go():
        s = await store.open("a", "u1")
        assert s["focus"] == {}
        await store.remember("a", s, "q", "a", focus=FOCUS)
        assert s["focus"] == FOCUS
        return (await store.open("a", "u1"))["focus"]
    assert run(go()) == FOCUS


def test_remember_without_focus_keeps_the_old_one(store):
    async def go():
        s = await store.open("a", "u1")
        await store.remember("a", s, "q1", "a1", focus=FOCUS)
        await store.remember("a", s, "q2", "a2")
        return (await store.open("a", "u1"))["focus"]
    assert run(go()) == FOCUS


def test_seed_and_forget_handle_the_focus(store):
    async def go():
        s = await store.open("a", "u1")
        await store.seed("a", s, [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}], focus=FOCUS)
        assert (await store.open("a", "u1"))["focus"] == FOCUS
        await store.forget("a")
        return (await store.open("a", "u2"))["focus"]
    assert run(go()) == {}


def test_redis_focus_key_has_the_session_ttl_and_a_corrupt_value_is_ignored():
    async def go():
        client = fakeredis.FakeAsyncRedis(decode_responses=True)
        store = RedisStore(client, ttl=30)
        s = await store.open("a", "u1")
        await store.remember("a", s, "q", "a", focus=FOCUS)
        ttl = await client.ttl("agtive:ai:session:a:focus")
        await client.set("agtive:ai:session:a:focus", "not json")
        return ttl, (await store.open("a", "u1"))["focus"]
    ttl, focus = run(go())
    assert 0 < ttl <= 30 and focus == {}

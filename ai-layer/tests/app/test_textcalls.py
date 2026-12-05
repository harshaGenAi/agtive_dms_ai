"""Tool calls the model writes as text: they are run for real, never shown as the answer."""

import httpx

from app.chat.textcalls import looks_like_tool_call, recover_tool_calls, strip_markup
from tests.app.test_chat import run
from app.session.context import UserContext

# What the model really sent: no closing tags.
UNCLOSED = """<tool_call>
<function=get_my_farmer_order>
<parameter=order_id>
So-2026-00058


</tool_call>"""
CLOSED = ("Let me check.\n<tool_call><function=get_my_farmer_order><parameter=order_id>abc</parameter>"
          "</function></tool_call>")
ALLOWED = {"get_my_farmer_order", "track_my_farmer_order"}


def test_unclosed_markup_is_read_back():
    (call,) = recover_tool_calls(UNCLOSED, ALLOWED)
    assert call["name"] == "get_my_farmer_order" and call["args"] == {"order_id": "So-2026-00058"}


def test_closed_markup_and_preamble():
    (call,) = recover_tool_calls(CLOSED, ALLOWED)
    assert call["args"] == {"order_id": "abc"} and strip_markup(CLOSED) == "Let me check."


def test_several_calls_and_json_form():
    two = "<function=get_my_farmer_order><parameter=order_id>a</parameter></function>" \
          "<function=track_my_farmer_order><parameter=order_id>b</parameter></function>"
    assert [c["args"]["order_id"] for c in recover_tool_calls(two, ALLOWED)] == ["a", "b"]
    as_json = '<tool_call>{"name": "track_my_farmer_order", "arguments": {"order_id": "c"}}</tool_call>'
    assert recover_tool_calls(as_json, ALLOWED)[0]["args"] == {"order_id": "c"}


def test_unknown_tool_and_plain_text_are_ignored():
    assert recover_tool_calls("<function=drop_tables><parameter=x>1</parameter></function>", ALLOWED) == []
    assert not looks_like_tool_call("You have 7 orders.") and recover_tool_calls("You have 7 orders.", ALLOWED) == []


FARMER = UserContext(token="t", user_id="u1", org_id="u1", org_type="FARMER", allowed_modules=set(), role="Farmer")


def farmer_backend(request):
    path = request.url.path
    if path.endswith("/orders/list-orders"):
        return httpx.Response(200, json={"data": [{"order_id": "uuid-58", "order_number": "So-2026-00058"}], "total": 1})
    return httpx.Response(200, json={"data": {"order_id": "uuid-58", "order_status": "APPROVED"}})


def test_chat_runs_a_text_tool_call_and_answers_from_it():
    from langchain_core.messages import AIMessage
    seen = []
    res, _ = run(FARMER, [AIMessage(UNCLOSED), AIMessage("It is approved.")],
                 lambda r: seen.append(r.url.path) or farmer_backend(r))
    assert res["answer"] == "It is approved." and res["tool_calls"] == 1
    assert len(seen) == 1 and seen[0].endswith("/orders/get-order/So-2026-00058")


def test_chat_never_shows_unreadable_markup():
    from langchain_core.messages import AIMessage
    res, _ = run(FARMER, [AIMessage("<tool_call><function=drop_tables>"), AIMessage("")], farmer_backend)  # 2nd = the retry
    assert "<" not in res["answer"] and res["tool_calls"] == 0

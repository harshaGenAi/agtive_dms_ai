import asyncio
import json
from typing import Any

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from app.chat.engine import ChatEngine
from app.core.config import settings
from app.session.context import UserContext


class FakeChat(BaseChatModel):
    """Plays back scripted AIMessages and records what was bound and what it was sent."""

    replies: list[Any]
    bound: list[Any] = Field(default_factory=list)      # one entry per bind_tools call: (tool names, kwargs)
    received: list[Any] = Field(default_factory=list)   # messages seen on each call

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools, **kwargs):
        self.bound.append(([t.name for t in tools], kwargs))
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.received.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])


def ask_tools(*calls):
    return AIMessage(content="", tool_calls=[{"name": n, "args": a, "id": f"id{i}", "type": "tool_call"}
                                             for i, (n, a) in enumerate(calls)])


def ok_handler(request):
    return httpx.Response(200, json={"data": [], "total": 0})


def run(ctx, replies, handler=ok_handler, history=None):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            llm = FakeChat(replies=list(replies))
            res = await ChatEngine(llm, http).answer(ctx, history or [], "q")
            return res, llm
    return asyncio.run(go())


PARTNER_INDENT_ONLY = dict(token="t", org_id="PRT1", org_type="PARTNER", allowed_modules={"PRT005"})


def test_tool_user_cannot_use_is_refused_and_never_hits_backend():
    hits = []
    ctx = UserContext(**PARTNER_INDENT_ONLY)  # no PRT011, so no order tools
    res, llm = run(ctx, [ask_tools(("list_orders", {})), AIMessage("done")], lambda r: hits.append(r) or ok_handler(r))
    assert hits == [] and res["sources"][0]["ok"] is False
    assert "list_orders" not in llm.bound[0][0] and "list_indents" in llm.bound[0][0]


def test_allowed_tool_calls_backend_and_returns_sources():
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    res, _ = run(ctx, [ask_tools(("get_indent_summary", {})), AIMessage("done")])
    assert res["answer"] == "done" and res["tool_calls"] == 1
    assert res["sources"][0]["tool"] == "get_indent_summary"
    assert res["sources"][0]["endpoint"] == "GET /indents/indent-summary" and res["sources"][0]["ok"] is True


def test_tool_result_reaches_the_model_on_the_next_turn():
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    _, llm = run(ctx, [ask_tools(("get_indent_summary", {})), AIMessage("done")])
    last = llm.received[1][-1]
    assert last.type == "tool" and json.loads(last.content)["ok"] is True


def test_dealer_gets_no_partner_tools():
    ctx = UserContext(token="t", org_id="D1", org_type="DEALER", allowed_modules={"PRT005"})
    res, llm = run(ctx, [ask_tools(("list_indents", {})), AIMessage("done")])
    assert llm.bound == [] and res["sources"][0]["ok"] is False


def test_history_is_sent_to_the_model():
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    history = [{"role": "user", "content": "earlier q"}, {"role": "assistant", "content": "earlier a"}]
    _, llm = run(ctx, [AIMessage("done")], history=history)
    assert [m.type for m in llm.received[0]] == ["system", "human", "ai", "human"]


def test_empty_text_blocks_are_never_sent_back_to_the_api():
    """Regression: the model can emit an empty text block before a tool call; the API rejects empty
    text blocks on the follow-up request, and an empty final answer must not be returned (it would
    poison the stored session history)."""
    ctx = UserContext(token="t", org_id="PRT1", org_type="PARTNER", allowed_modules={"PRT011"})
    first = AIMessage(content=[{"type": "text", "text": ""}],
                      tool_calls=[{"name": "list_orders", "args": {}, "id": "i0", "type": "tool_call"}])
    res, llm = run(ctx, [first, AIMessage(content="   "), AIMessage(content="   ")])  # the second blank is the retry
    assistant = next(m for m in llm.received[1] if m.type == "ai")
    assert not any(isinstance(b, dict) and b.get("type") == "text" and not b["text"].strip() for b in assistant.content)
    assert res["answer"].strip()


def test_tool_calls_are_capped_but_the_tools_stay_declared(monkeypatch):
    monkeypatch.setattr(settings, "MAX_TOOL_CALLS", 1)
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    _, llm = run(ctx, [ask_tools(("get_indent_summary", {})), AIMessage("done")])
    assert llm.bound[0][1] == {}                                  # first turn: free to call tools
    assert llm.bound[1][1] == {"tool_choice": "none"}   # budget used up: must answer in text


def test_a_crashing_tool_does_not_take_the_chat_down(monkeypatch):
    from tools import REGISTRY
    tool = next(t for t in REGISTRY if t.name == "get_indent_summary")

    async def boom(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(type(tool), "ainvoke", lambda self, *a, **k: boom())
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    res, _ = run(ctx, [ask_tools(("get_indent_summary", {})), AIMessage("done")])
    assert res["answer"] == "done" and res["sources"][0]["ok"] is False


def test_dealer_is_bound_dealer_tools_and_they_run():
    ctx = UserContext(token="t", org_id="DLR1", org_type="DEALER", allowed_modules={"DLR004"})
    res, llm = run(ctx, [ask_tools(("list_my_indents", {"status": "Pending"}), ("list_indents", {})), AIMessage("done")])
    assert "list_my_indents" in llm.bound[0][0] and "list_indents" not in llm.bound[0][0]
    assert res["sources"][0]["ok"] is True and res["sources"][0]["endpoint"] == "GET /indents/list-indents"
    assert res["sources"][1]["ok"] is False  # a partner tool name is refused for a dealer


def test_stream_yields_tokens_then_done_and_matches_answer():
    ctx = UserContext(**PARTNER_INDENT_ONLY)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as http:
            llm = FakeChat(replies=[ask_tools(("get_indent_summary", {})), AIMessage("done")])
            return [e async for e in ChatEngine(llm, http).stream(ctx, [], "q")]
    events = asyncio.run(go())
    kinds = [e["type"] for e in events]
    assert kinds == ["tool", "token", "done"]
    assert events[0]["name"] == "get_indent_summary" and events[1]["text"] == "done"
    assert events[-1]["result"]["answer"] == "done" and events[-1]["result"]["tool_calls"] == 1


# --- follow-up suggestions ---------------------------------------------------------------------
BLOCK = "\n<followups>\n- Show pending?\n- Top items?\n</followups>"


def stream_events(ctx, replies):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as http:
            llm = FakeChat(replies=list(replies))
            return [e async for e in ChatEngine(llm, http).stream(ctx, [], "q")]
    return asyncio.run(go())


def test_followups_are_split_from_the_answer():
    res, _ = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage("42 orders." + BLOCK)])
    assert res["answer"] == "42 orders."
    assert res["followups"] == ["Show pending?", "Top items?"]


def test_answer_without_a_block_has_no_followups():
    res, _ = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage("42 orders.")])
    assert res["answer"] == "42 orders." and res["followups"] == []


def test_streamed_tokens_never_show_the_block():
    events = stream_events(UserContext(**PARTNER_INDENT_ONLY), [AIMessage("42 orders." + BLOCK)])
    shown = "".join(e["text"] for e in events if e["type"] == "token")
    assert shown == "42 orders." and "followups" not in shown and "<" not in shown
    assert events[-1]["result"]["followups"] == ["Show pending?", "Top items?"]


def test_unclosed_block_leaves_a_clean_answer_and_no_followups():
    res, _ = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage("42 orders.\n<followups>\n- Show pend")])
    assert res["answer"] == "42 orders." and res["followups"] == []


def test_block_only_reply_falls_back_to_the_empty_answer_message():
    from app.chat.engine import EMPTY_ANSWER
    res, _ = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage(BLOCK.strip())])
    assert res["answer"] == EMPTY_ANSWER


def test_only_the_final_answers_block_is_used_after_a_tool_call():
    res, _ = run(UserContext(**PARTNER_INDENT_ONLY),
                 [AIMessage(content="Checking...", tool_calls=[{"name": "get_indent_summary", "args": {},
                                                                  "id": "i0", "type": "tool_call"}]),
                  AIMessage("Done." + BLOCK)])
    assert res["answer"] == "Done." and res["followups"] == ["Show pending?", "Top items?"]


def test_a_model_that_ignores_tool_choice_none_is_stopped(monkeypatch):
    """Provider keeps asking for tools after the budget: the loop ends with a plain answer, no backend call."""
    monkeypatch.setattr(settings, "MAX_TOOL_CALLS", 1)
    hits = []
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    stubborn = [ask_tools(("get_indent_summary", {})) for _ in range(5)]
    res, llm = run(ctx, stubborn, lambda r: hits.append(r) or ok_handler(r))
    assert len(hits) == 1 and res["tool_calls"] == 1
    assert len(llm.received) == 2 and "look" in res["answer"].lower()


def test_parallel_tool_calls_cannot_overshoot_the_budget(monkeypatch):
    monkeypatch.setattr(settings, "MAX_TOOL_CALLS", 2)
    hits = []
    ctx = UserContext(**PARTNER_INDENT_ONLY)
    five = ask_tools(*[("get_indent_summary", {})] * 5)
    res, llm = run(ctx, [five, AIMessage("done")], lambda r: hits.append(r) or ok_handler(r))
    assert len(hits) == 2 and res["tool_calls"] == 2 and res["answer"] == "done"
    tool_msgs = [m for m in llm.received[1] if m.type == "tool"]
    assert len(tool_msgs) == 5  # every tool call still gets an answer, so the history stays valid


def test_an_empty_model_reply_is_retried_once():
    res, llm = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage(""), AIMessage("42 orders.")])
    assert res["answer"] == "42 orders." and len(llm.received) == 2


def test_two_empty_replies_give_the_fallback_message_not_a_loop():
    from app.chat.engine import EMPTY_ANSWER
    res, llm = run(UserContext(**PARTNER_INDENT_ONLY), [AIMessage(""), AIMessage("")])
    assert res["answer"] == EMPTY_ANSWER and len(llm.received) == 2


def test_the_model_is_built_without_an_output_limit(monkeypatch):
    import app.core.llm as llm_mod
    seen = {}
    monkeypatch.setattr(llm_mod, "init_chat_model", lambda *a, **k: seen.update(k) or object())
    llm_mod.create_llm()
    assert "max_tokens" not in seen and "max_completion_tokens" not in seen


def test_read_only_users_get_a_prompt_without_the_upload_rules():
    from app.chat.engine import READ_ONLY_PROMPT, SYSTEM_PROMPT, build_system_prompt
    ctx = UserContext(token="t", user_id="u", org_id="u", org_type="FARMER", allowed_modules=set(), role="Farmer")
    p = build_system_prompt(ctx, uploads=False)
    assert "upload" not in p.lower().replace("cannot create, change, approve, upload", "") and "file_id" not in p
    assert "Farmer user" in p and "Never add up" in p and "<followups>" in p     # the rest is kept
    assert "Attached files and uploads" in SYSTEM_PROMPT and "propose_edits" in SYSTEM_PROMPT
    assert len(READ_ONLY_PROMPT) < len(SYSTEM_PROMPT) * 0.6


def test_the_engine_picks_the_prompt_by_whether_the_user_has_file_tools():
    farmer = UserContext(token="t", user_id="u", org_id="u", org_type="FARMER", allowed_modules=set(), role="Farmer")
    partner = UserContext(token="t", user_id="p", org_id="PRT1", org_type="PARTNER", allowed_modules={"PRT003"}, role="Partner Admin")

    async def prompt_for(ctx):
        from app.files.store import FileStore
        async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as http:
            llm = FakeChat(replies=[AIMessage("ok")])
            await ChatEngine(llm, http, files=FileStore(ttl=1800, max_per_user=10)).answer(ctx, [], "q")
            return llm.received[0][0].content
    assert "Attached files and uploads" not in asyncio.run(prompt_for(farmer))
    assert "Attached files and uploads" in asyncio.run(prompt_for(partner))

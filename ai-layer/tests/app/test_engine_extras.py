"""Engine extras: blocks, usage, citation args, answer language, follow-up focus and the limits gate."""
import asyncio
import contextlib
from datetime import date

import httpx
from langchain_core.messages import AIMessage

from app.chat.engine import ChatEngine, build_system_prompt, language_name, language_rule
from app.core.config import settings
from app.session.context import UserContext
from tests.app.test_chat import PARTNER_INDENT_ONLY, FakeChat, ask_tools

CTX = UserContext(**PARTNER_INDENT_ONLY)
INDENTS = [{"request_id": f"R{i}", "business_name": f"Dealer {i}", "status": "PENDING", "requested_date": f"2026-10-0{i}",
            "estimated_value": 1000 * i} for i in range(1, 4)]


def handler(request):
    return httpx.Response(200, json={"data": INDENTS, "total": 3})


def run(replies, history=None, engine_kw=None, **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            llm = FakeChat(replies=list(replies))
            res = await ChatEngine(llm, http, **(engine_kw or {})).answer(CTX, history or [], "q", **kw)
            return res, llm
    return asyncio.run(go())


def with_usage(msg: AIMessage, inp, out, total=None) -> AIMessage:
    msg.usage_metadata = {"input_tokens": inp, "output_tokens": out, "total_tokens": total if total is not None else inp + out}
    return msg


# --- blocks ------------------------------------------------------------------------------------
def test_blocks_are_in_the_result_and_not_in_the_model_prompt():
    res, llm = run([ask_tools(("list_indents", {})), AIMessage("done")])
    assert [b["type"] for b in res["blocks"]] == ["table"] and res["blocks"][0]["total_rows"] == 3
    assert "request_id" not in [c["key"] for c in res["blocks"][0]["columns"]]
    sent = " ".join(str(m.content) for m in llm.received[1])
    assert '"blocks"' not in sent and '"columns"' not in sent


def test_a_broken_block_builder_never_breaks_the_answer(monkeypatch):
    import app.chat.engine as engine

    def boom(results):
        raise RuntimeError("bug")
    monkeypatch.setattr(engine, "build_blocks", boom)
    res, _ = run([ask_tools(("list_indents", {})), AIMessage("done")])
    assert res["answer"] == "done" and res["blocks"] == []


def test_no_tool_means_no_blocks():
    res, _ = run([AIMessage("hello")])
    assert res["blocks"] == []


def test_stream_done_event_carries_blocks_usage_and_focus():
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            llm = FakeChat(replies=[ask_tools(("list_indents", {"search": "Dealer 1"})), AIMessage("done")])
            return [e async for e in ChatEngine(llm, http).stream(CTX, [], "q")]
    done = asyncio.run(go())[-1]
    assert done["type"] == "done" and {"blocks", "usage", "focus", "sources"} <= set(done["result"])


# --- usage -------------------------------------------------------------------------------------
def test_usage_adds_up_every_model_call_and_times_each_tool():
    replies = [with_usage(ask_tools(("list_indents", {})), 100, 20), with_usage(AIMessage("done"), 150, 30, 190)]
    res, _ = run(replies)
    u = res["usage"]
    assert (u["model"], u["input_tokens"], u["output_tokens"], u["total_tokens"], u["llm_calls"]) == \
        (settings.LLM_MODEL, 250, 50, 310, 2)
    assert [t["tool"] for t in u["tool_ms"]] == ["list_indents"] and isinstance(u["tool_ms"][0]["ms"], int)


def test_missing_usage_counts_as_zero():
    res, _ = run([ask_tools(("list_indents", {})), AIMessage("done")])
    u = res["usage"]
    assert (u["input_tokens"], u["output_tokens"], u["total_tokens"], u["llm_calls"]) == (0, 0, 0, 2)


# --- args in citations -------------------------------------------------------------------------
def test_sources_carry_the_models_arguments_without_empty_values():
    res, _ = run([ask_tools(("list_indents", {"search": "Ravi", "date_from": "2026-10-01", "status": None, "date_to": ""})),
                  AIMessage("done")])
    assert res["sources"][0]["args"] == {"search": "Ravi", "date_from": "2026-10-01"}


def test_refused_call_has_args_too():
    res, _ = run([ask_tools(("no_such_tool", {"x": 1})), AIMessage("done")])
    assert res["sources"][0]["ok"] is False and res["sources"][0]["args"] == {"x": 1}


# --- language ----------------------------------------------------------------------------------
def test_language_name_and_unknown_codes():
    assert language_name("hi") == "Hindi" and language_name("TA") == "Tamil" and language_name("ur") == "Urdu"
    assert language_name("xx") is None and language_name(None) is None and language_name("") is None


def test_prompt_carries_the_language_instruction():
    p = build_system_prompt(CTX, language="hi")
    assert "in Hindi" in p and "names, codes, ids and numbers" in p.lower() and "kg or INR" in p
    assert "<followups>" in p  # the existing rules are intact


def test_prompt_without_language_follows_the_users_language():
    p = build_system_prompt(CTX)
    assert "language the user wrote" in p and "Hindi" not in p
    assert language_rule("zz") == language_rule(None)


def test_language_reaches_the_model():
    _, llm = run([AIMessage("namaste")], language="bn")
    assert "in Bengali" in llm.received[0][0].content


# --- focus -------------------------------------------------------------------------------------
def test_focus_is_derived_from_the_calls_and_returned():
    res, _ = run([ask_tools(("list_indents", {"search": "Ravi Agro", "date_from": "2026-10-01", "date_to": "2026-10-31"})),
                  AIMessage("done")])
    assert res["focus"] == {"period": {"from": "2026-10-01", "to": "2026-10-31"},
                            "entities": [{"kind": "search", "value": "Ravi Agro"}]}


def test_focus_note_reaches_the_model_inside_the_system_message():
    focus = {"period": {"from": "2026-10-01", "to": "2026-10-31"}, "entities": [{"kind": "dealer", "value": "Ravi Agro"}]}
    res, llm = run([AIMessage("ok")], focus=focus)
    system = llm.received[0][0]
    assert system.type == "system" and "period 2026-10-01 to 2026-10-31; dealer 'Ravi Agro'" in system.content
    assert [m.type for m in llm.received[0]] == ["system", "human"]
    assert res["focus"] == focus  # kept when the turn set nothing new


def test_no_focus_means_no_note():
    _, llm = run([AIMessage("ok")])
    assert "Current focus" not in llm.received[0][0].content


# --- gate --------------------------------------------------------------------------------------
class FakeGate:
    def __init__(self):
        self.events = []

    @contextlib.asynccontextmanager
    async def llm(self):
        self.events.append("enter")
        try:
            yield
        finally:
            self.events.append("exit")

    def backend(self, user_id):
        return contextlib.nullcontext()


def test_every_llm_call_runs_inside_the_gate_and_tools_get_it():
    gate = FakeGate()
    res, _ = run([ask_tools(("list_indents", {})), AIMessage("done")], engine_kw={"gate": gate})
    assert gate.events == ["enter", "exit", "enter", "exit"] and res["answer"] == "done"


def test_gate_is_in_the_tool_config(monkeypatch):
    import app.chat.engine as engine
    seen = {}
    real = engine.run_tool_call

    async def spy(tool_call, by_name, config, ctx):
        seen["gate"] = config["configurable"]["gate"]
        return await real(tool_call, by_name, config, ctx)
    monkeypatch.setattr(engine, "run_tool_call", spy)
    gate = FakeGate()
    run([ask_tools(("list_indents", {})), AIMessage("done")], engine_kw={"gate": gate})
    assert seen["gate"] is gate


def test_without_a_gate_nothing_changes():
    res, _ = run([AIMessage("hi")])
    assert res["answer"] == "hi"


def test_prompt_still_says_today():
    assert date.today().isoformat() in build_system_prompt(CTX)

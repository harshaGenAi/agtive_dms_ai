import asyncio
import json

import httpx
from langchain_core.messages import AIMessage
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.chat.engine import ChatEngine
from app.core.config import settings
from app.core.observability import Tracing, _mask
from app.session.context import UserContext
from tests.app.test_chat import FakeChat, ask_tools

CTX = UserContext(token="SECRET-BEARER-TOKEN", user_id="user-123", org_id="PRT1", org_type="PARTNER",
                  allowed_modules={"PRT005"})


def backend(request):
    return httpx.Response(200, json={"data": [{"id": 1, "mobile": "9876543210", "password_hash": "zzz"}], "total": 1})


def run(tracing):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            llm = FakeChat(replies=[ask_tools(("list_indents", {"status": "Pending"})), AIMessage("1 pending indent.")])
            return await ChatEngine(llm, http, tracing).answer(CTX, [], "how many pending indents?", session_id="sess-1")
    return asyncio.run(go())


def test_tracing_is_off_without_keys_and_the_chat_still_works(monkeypatch):
    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "")
    tracing = Tracing().start()
    assert not tracing.enabled
    assert run(tracing)["answer"] == "1 pending indent."
    tracing.stop()  # a no-op, must not raise


def test_mask_drops_secrets_and_masks_contacts():
    out = _mask(data={"name": "n", "password_hash": "x", "mobile": "9876543210", "rows": [{"api_token": "t"}]})
    assert out == {"name": "n", "mobile": "******3210", "rows": [{}]}
    assert _mask(data="plain text") == "plain text"


def test_one_trace_per_question_with_nested_calls_and_no_secrets(monkeypatch):
    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setattr(settings, "LANGFUSE_BASE_URL", "http://localhost:9")  # nothing is sent: spans go to memory
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracing = Tracing().start(tracer_provider=provider)
    try:
        assert tracing.enabled
        assert run(tracing)["answer"] == "1 pending indent."
        provider.force_flush()
        spans = exporter.get_finished_spans()
    finally:
        tracing.stop()

    assert len({s.context.trace_id for s in spans}) == 1, "model and tool calls must share one trace"
    root = next(s for s in spans if s.name == "chat")
    assert root.parent is None
    assert any(s.name == "list_indents" for s in spans), "the tool call is recorded"
    assert all(s.parent is not None for s in spans if s is not root)
    assert root.attributes["user.id"] == "user-123" and root.attributes["session.id"] == "sess-1"

    everything = json.dumps([dict(s.attributes) for s in spans], default=str)
    assert "SECRET-BEARER-TOKEN" not in everything   # the user's token is never traced
    assert "zzz" not in everything                   # redacted field
    assert "9876543210" not in everything            # raw mobile number

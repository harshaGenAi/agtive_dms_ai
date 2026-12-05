"""Langfuse tracing for the chat: one trace per question, with the model calls and tool calls nested
inside it.

Off unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set, and then the chat behaves exactly as
before. Tracing can never break a chat: setup problems are logged and tracing is switched off.

What is sent to Langfuse: the question, the model's messages and answers, the tool names and their
(already trimmed and redacted) results, token counts and timings. NOT sent: the user's bearer token
(it travels in the run config, which is never traced) or the LLM API key. Everything passes through
`_mask` first, which drops secret-looking fields and masks mobiles and emails. The user is identified
by their user id only, never by name or email.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from app.core.config import settings
from app.session.context import UserContext
from app.core.trimmer import redact

logger = logging.getLogger(__name__)


def _mask(*, data: Any, **kwargs: Any) -> Any:
    """Langfuse calls this on every input and output before it leaves the process."""
    return redact(data)


class _Run:
    """What the chat loop gets for one question: callbacks to pass to LangChain, and a way to record the answer."""

    def __init__(self, callbacks: list[Any] | None = None, span: Any = None):
        self.callbacks = callbacks or []
        self._span = span

    def set_output(self, answer: str, **metadata: Any) -> None:
        if self._span is not None:
            try:
                self._span.update(output=answer, metadata=metadata or None)
            except Exception:  # tracing must never break the chat
                logger.warning("tracing_update_failed")


class Tracing:
    def __init__(self) -> None:
        self.client: Any = None

    @property
    def enabled(self) -> bool:
        return self.client is not None

    def start(self, **client_overrides: Any) -> "Tracing":
        if not (settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY):
            logger.info("tracing_disabled", extra={"reason": "no Langfuse keys"})
            return self
        try:
            from langfuse import Langfuse

            self.client = Langfuse(
                public_key=settings.LANGFUSE_PUBLIC_KEY, secret_key=settings.LANGFUSE_SECRET_KEY,
                base_url=settings.LANGFUSE_BASE_URL, environment=settings.LANGFUSE_ENVIRONMENT,
                mask=_mask, **client_overrides,
            )
            logger.info("tracing_enabled", extra={"base_url": settings.LANGFUSE_BASE_URL})
        except Exception:
            logger.exception("tracing_setup_failed")
            self.client = None
        return self

    def stop(self) -> None:
        if self.client is not None:
            try:
                self.client.shutdown()  # flushes anything still queued
            except Exception:
                logger.warning("tracing_shutdown_failed")

    @contextmanager
    def trace(self, ctx: UserContext, session_id: str | None, question: str) -> Iterator[_Run]:
        """Wrap one question. Everything LangChain does inside, given `run.callbacks`, nests under it."""
        if self.client is None:
            yield _Run()
            return
        try:
            from langfuse import propagate_attributes
            from langfuse.langchain import CallbackHandler

            attrs = dict(
                user_id=ctx.user_id, session_id=session_id, tags=[(ctx.org_type or "unknown").lower()],
                metadata={"org_type": str(ctx.org_type or ""), "org_id": str(ctx.org_id or "")},
            )
            span_cm = self.client.start_as_current_observation(name="chat", as_type="span", input=question)
            attrs_cm = propagate_attributes(**attrs)
            handler = CallbackHandler(public_key=settings.LANGFUSE_PUBLIC_KEY)
        except Exception:
            logger.exception("tracing_trace_failed")
            yield _Run()
            return
        with span_cm as span, attrs_cm:
            yield _Run([handler], span)

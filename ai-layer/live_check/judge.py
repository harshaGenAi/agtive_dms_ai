"""An optional second opinion from a model (--judge). The facts check in checks.py decides the verdict; this only adds a
sentence for a person to read, so a model's mood never turns a PASS into a FAIL."""
from __future__ import annotations

from typing import Any

PROMPT = """You are checking an answer from an order-management assistant against the true facts.
Question: {question}
Facts that must be in a correct answer: {facts}
Assistant's answer: {answer}
Reply with one line: CORRECT, PARTLY or WRONG, a dash, and one short reason."""


async def second_opinion(question: str, facts: list[str], answer: str) -> str:
    """One line from the configured chat model. Never raises: a failure is reported as text."""
    try:
        from app.core.llm import create_llm       # the same model the chat service uses
        reply = await create_llm().ainvoke(PROMPT.format(question=question, facts="; ".join(facts) or "none", answer=answer[:3000]))
        return " ".join(str(reply.content).split())[:240]
    except Exception as e:                    # noqa: BLE001 - a judge failure must not stop the run
        return f"(no second opinion: {type(e).__name__})"


def fact_lines(facts: list[Any]) -> list[str]:
    return [f"{f.label}: {f.value if f.kind != 'text' else '/'.join(f.options)}" for f in facts]

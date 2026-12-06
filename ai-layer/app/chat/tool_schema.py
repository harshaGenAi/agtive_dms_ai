"""Smaller tool definitions for the model, with the same meaning.

Every model call carries the definition of every tool the user may use (about 20k tokens for a partner). Most of that
is boilerplate that pydantic writes for an optional argument:

    {"anyOf": [{"type": "string"}, {"type": "null"}], "default": null, "description": "..."}

An argument the model leaves out is simply not sent, so "string or null, default null" says nothing more than
{"type": "string", "description": "..."}. This module rewrites each tool's schema that way. The tools themselves are
untouched: they still validate and run with their own pydantic schema, and `by_name` in the engine still holds them.
"""
from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool

_cache: dict[str, StructuredTool] = {}


def _is_null(schema: Any) -> bool:
    return isinstance(schema, dict) and schema.get("type") == "null"


def compact_schema(schema: Any) -> Any:
    """The same JSON schema without the null alternatives and null defaults of optional arguments."""
    if isinstance(schema, list):
        return [compact_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: compact_schema(v) for k, v in schema.items() if not (k == "default" and v is None)}
    options = out.get("anyOf")
    if isinstance(options, list) and any(_is_null(o) for o in options):
        rest = [o for o in options if not _is_null(o)]
        if len(rest) == 1 and isinstance(rest[0], dict):
            del out["anyOf"]
            # the outer keys (description, ...) win over the inner schema's own
            return {**rest[0], **out}
        out["anyOf"] = rest
    return out


def compact_tool(tool: BaseTool) -> BaseTool:
    """A stand-in for `tool` that is bound to the model: same name and description, smaller argument schema.
    It is never run (the engine runs the real tool), so it has no function of its own."""
    cached = _cache.get(tool.name)
    if cached is not None and cached.description == tool.description:
        return cached
    function = convert_to_openai_tool(tool)["function"]
    stand_in = StructuredTool(
        name=tool.name, description=tool.description,
        args_schema=compact_schema(function.get("parameters") or {"type": "object", "properties": {}}),
        func=lambda **_: "", metadata=tool.metadata,
    )
    _cache[tool.name] = stand_in
    return stand_in

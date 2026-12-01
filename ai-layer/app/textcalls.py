"""Tool calls the model wrote as plain text instead of making them.

Some open models (Qwen on OpenRouter) now and then answer with their own tool-call markup as text:

    <tool_call>
    <function=get_my_farmer_order>
    <parameter=order_id>
    SO-2026-00058
    </parameter>
    </function>
    </tool_call>

or the JSON form  <tool_call>{"name": "...", "arguments": {...}}</tool_call>. The provider then reports no
tool call, so the markup would reach the user as the answer. `recover_tool_calls` reads it back into real
tool calls. The closing tags are optional, because the model often stops before writing them.
"""
from __future__ import annotations

import json
import re
from typing import Any, Collection

MARKER = "<tool_call>"
_ALT_MARKERS = ("<function=", "<tool_call")

_FUNCTION = re.compile(r"<function=([A-Za-z0-9_\-]+)>?")
_PARAMETER = re.compile(
    r"<parameter=([A-Za-z0-9_\-]+)>\s*(.*?)\s*(?=</parameter>|<parameter=|</function>|</tool_call>|<function=|\Z)",
    re.S)
_JSON_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*(?:</tool_call>|\Z)", re.S)


def looks_like_tool_call(text: str) -> bool:
    """True when `text` contains tool-call markup, whether or not it can be read."""
    return any(m in text for m in _ALT_MARKERS)


def strip_markup(text: str) -> str:
    """The text before the first piece of tool-call markup."""
    cuts = [i for i in (text.find(m) for m in _ALT_MARKERS) if i >= 0]
    return text[:min(cuts)].rstrip() if cuts else text.strip()


def _json_calls(text: str) -> list[tuple[str, dict[str, Any]]]:
    calls = []
    for raw in _JSON_CALL.findall(text):
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        args = obj.get("arguments", obj.get("parameters", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        if isinstance(obj.get("name"), str) and isinstance(args, dict):
            calls.append((obj["name"], args))
    return calls


def _xml_calls(text: str) -> list[tuple[str, dict[str, Any]]]:
    calls = []
    starts = list(_FUNCTION.finditer(text))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        args = {k: v for k, v in _PARAMETER.findall(text[m.end():end])}
        calls.append((m.group(1), args))
    return calls


def recover_tool_calls(text: str, allowed: Collection[str]) -> list[dict[str, Any]]:
    """LangChain-style tool calls found in `text`, only for tools in `allowed`. Empty when there are none."""
    found = _json_calls(text) or _xml_calls(text)
    return [{"name": name, "args": args, "id": f"text_call_{n}", "type": "tool_call"}
            for n, (name, args) in enumerate(found) if name in allowed]

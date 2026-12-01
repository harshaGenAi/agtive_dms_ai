"""Shrinks backend responses before the model sees them, and strips secrets."""
from __future__ import annotations

import re
from typing import Any

_SECRET_KEYS = re.compile(r"(password|hash|token|secret|otp|aadhaar|aadhar|pan_?number|account_?number|ifsc)", re.I)
_MASK_KEYS = re.compile(r"^(mobile|phone|email|contact_?number)$", re.I)


def _mask(value: Any) -> Any:
    s = str(value or "")
    if "@" in s:
        name, _, dom = s.partition("@")
        return f"{name[:1]}***@{dom}"
    return f"{'*' * max(len(s) - 4, 0)}{s[-4:]}" if s else s


def redact(obj: Any, mask_contacts: bool = True) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_KEYS.search(str(k)):
                continue
            out[k] = _mask(v) if mask_contacts and _MASK_KEYS.match(str(k)) else redact(v, mask_contacts)
        return out
    if isinstance(obj, list):
        return [redact(v, mask_contacts) for v in obj]
    return obj


def _project(item: Any, fields: list[Any]) -> Any:
    """Keep only `fields` of a row. An entry is a name, or (name, [sub-fields]) to also slim a nested list/dict."""
    if not isinstance(item, dict):
        return item
    out: dict[str, Any] = {}
    for f in fields:
        name, sub = (f, None) if isinstance(f, str) else f
        if name not in item:
            continue
        value = item[name]
        if sub and isinstance(value, list):
            value = [_project(v, sub) for v in value]
        elif sub and isinstance(value, dict):
            value = _project(value, sub)
        out[name] = value
    return out


def _rows_of(d: Any):
    if isinstance(d, list):
        return d, None
    if isinstance(d, dict):
        for key in ("items", "data", "rows", "results", "records"):
            if isinstance(d.get(key), list):
                return d[key], key
    return None, None


def trim(payload: Any, fields: list[Any] | None, max_rows: int, record: bool = False) -> tuple[Any, dict[str, Any]]:
    """Keep `fields` and at most `max_rows` rows. Returns (data, note).

    `record` says the response is one record, even if it has a key such as "items" (an order's lines) that
    would otherwise make it look like a list."""
    note: dict[str, Any] = {}
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    total = payload.get("total") if isinstance(payload, dict) else None

    rows, key = (None, None) if record else _rows_of(data)
    if rows is not None:
        if total is None and isinstance(data, dict):
            total = data.get("total")
        shown = rows[:max_rows]
        if fields:
            shown = [_project(r, fields) for r in shown]
        note = {"rows_shown": len(shown), "rows_total": total if total is not None else len(rows)}
        data = shown if key is None else {**{k: v for k, v in data.items() if k != key}, key: shown}
    elif fields and isinstance(data, dict):
        data = _project(data, fields)
    return redact(data), note

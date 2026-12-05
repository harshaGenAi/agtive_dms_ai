"""Tables and charts for an answer, built from tool output only (never from the model's text).

`build_blocks(results)` takes the parsed tool messages of one turn, `{"tool", "ok", "data", "note"}`, and
returns at most 3 blocks the web app can draw, most informative first:

    {"type": "table", "title", "columns": [{"key", "label", "kind"}], "rows": [{...}], "total_rows", "truncated"}
    {"type": "chart", "kind": "bar|line|pie", "title", "labels": [...], "series": [{"name", "values": [...]}], "unit"}

Tables come from list results (at least 2 rows and 2 columns). Charts come from the groupings the totals
tools already work out (by month, by status, top-N lists, trends, shares), so every figure is one the
tool computed: nothing is added up or estimated here. Ids, contact fields and secrets never appear (same key
rules as app/core/trimmer.py, plus address and PIN). A chart with fewer than 2 points or only zeros is skipped.
A bug here must never cost the user their answer: the engine treats any error as "no blocks".
"""
from __future__ import annotations

import math
import re
from typing import Any

MAX_BLOCKS = 3
MAX_ROWS = 25
MAX_COLUMNS = 6
MAX_BARS = 10
MAX_POINTS = 24
MAX_PIE = 6

_SECRET = re.compile(r"(password|hash|token|secret|otp|aadhaar|aadhar|pan_?number|account_?number|ifsc)", re.I)
_CONTACT = re.compile(r"(mobile|phone|email|address|pin_?code|delivery_pin|contact|^pin$)", re.I)
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}")
_ISO_MONTH = re.compile(r"^\d{4}-\d{2}$")
_MONEY = re.compile(r"(amount|value|price|cost|revenue|balance|limit|mrp|paid|outstanding|invoiced|credit|sales|spend|discount|tax|payout|commission)", re.I)
_PCT = re.compile(r"(_pct|percent|rate|share)", re.I)
_DATEKEY = re.compile(r"(date|_at$|_on$)", re.I)
_NOT_A_MEASURE = re.compile(r"(_pct|percent|rate|share|avg|average|growth|change|days|_id$|^id$|cancel|open|overdue|rank)", re.I)
_TIME_KEYS = ("month", "week", "day", "date", "period", "bucket")
_LABEL_KEYS = ("dealer", "product", "retailer", "retailer_name", "farmer", "name", "territory", "label", "category",
               "status", "bucket", "reason", "partner", "buyer", "campaign", "state", "type", "mode")
_MONEY_PREFERENCE = ("net_amount", "amount", "value", "sales_value", "invoiced", "outstanding", "approved_credit_limit",
                     "estimated_value", "net_value")
_COUNT_PREFERENCE = ("quantity", "orders", "count", "invoices", "returns", "units", "order_volume", "members")
_RANK = {"line": 0, "pie": 1, "table": 2, "bar": 3}


# --- small helpers -----------------------------------------------------------------------------
def _dropped(key: Any) -> bool:
    return bool(_SECRET.search(str(key)) or _CONTACT.search(str(key)))


def _is_id(key: str) -> bool:
    k = key.lower()
    return k == "id" or k.endswith(("_id", "_ids", "_uuid")) or "uuid" in k


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _label(key: str) -> str:
    text = re.sub(r"_pct$", " %", key).replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _text(value: Any, limit: int = 120) -> str:
    return str(value)[:limit]


def _rows_of(data: Any) -> list[Any] | None:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "data", "rows", "results", "records"):
            if isinstance(data.get(key), list):
                return data[key]
    return None


def _tool_title(tool: str) -> str:
    name = re.sub(r"^(get|list|search|find)_", "", tool).replace("_", " ").strip() or tool
    return name[:1].upper() + name[1:]


def _unit_of(key: str) -> str:
    if _MONEY.search(key) and not re.search(r"(quantity|units)", key, re.I):
        return "INR"
    return "qty" if re.search(r"(quantity|units)", key, re.I) else "count"


def _pick_measure(keys: list[str]) -> str | None:
    """The one figure worth charting among numeric keys: money first (in a fixed order), then counts."""
    for group in (_MONEY_PREFERENCE, _COUNT_PREFERENCE):
        for k in group:
            if k in keys:
                return k
    money = [k for k in keys if _MONEY.search(k)]
    return (money or keys or [None])[0]


# --- tables ------------------------------------------------------------------------------------
def _column_kind(key: str, values: list[Any]) -> str:
    if all(_number(v) for v in values):
        if _PCT.search(key):
            return "percent"
        return "money" if _MONEY.search(key) else "number"
    if _DATEKEY.search(key) or all(isinstance(v, str) and _ISO_DAY.match(v) for v in values):
        return "date"
    return "text"


def _column_rank(key: str, kind: str) -> int:
    if re.search(r"(number|code|name|title|^product$|^dealer$|^buyer$|^retailer$|^farmer$|^label$|^item$)", key, re.I):
        return 0
    if re.search(r"(status|state|priority|type|mode)", key, re.I):
        return 1
    return {"date": 2, "money": 3}.get(kind, 4)


def _cell(value: Any, kind: str) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if _number(value):
        return round(value, 2) if isinstance(value, float) else value
    if isinstance(value, str):
        return value[:10] if kind == "date" and _ISO_DAY.match(value) else _text(value)
    return None  # nested lists and objects are not table cells


def table_block(tool: str, data: Any, note: dict[str, Any] | None) -> dict[str, Any] | None:
    rows = [r for r in (_rows_of(data) or []) if isinstance(r, dict)]
    if len(rows) < 2:
        return None
    columns = []
    for key in rows[0]:
        if _dropped(key) or _is_id(str(key)):
            continue
        values = [r[key] for r in rows if r.get(key) is not None]
        if not values or any(isinstance(v, (dict, list)) for v in values) or any(isinstance(v, bool) for v in values):
            continue
        kind = _column_kind(str(key), values)
        columns.append((_column_rank(str(key), kind), len(columns), str(key), kind))
    chosen = sorted(columns)[:MAX_COLUMNS]
    if len(chosen) < 2:
        return None
    chosen.sort(key=lambda c: (c[0], c[1]))
    total = (note or {}).get("rows_total")
    total = total if isinstance(total, int) and total >= len(rows) else len(rows)
    shown = rows[:MAX_ROWS]
    return {"type": "table", "title": _tool_title(tool),
            "columns": [{"key": k, "label": _label(k), "kind": kind} for _, _, k, kind in chosen],
            "rows": [{k: _cell(r.get(k), kind) for _, _, k, kind in chosen} for r in shown],
            "total_rows": total, "truncated": total > len(shown)}


# --- charts ------------------------------------------------------------------------------------
def _chart(kind: str, title: str, labels: list[str], series: list[dict[str, Any]], unit: str) -> dict[str, Any] | None:
    """The block, or None when it would be pointless: under 2 points, or nothing but zeros."""
    if len(labels) < 2 or not any(v for s in series for v in s["values"]):
        return None
    return {"type": "chart", "kind": kind, "title": title, "labels": labels, "series": series, "unit": unit}


def _value(v: Any) -> float | int:
    return (round(v, 2) if isinstance(v, float) else v) if _number(v) else 0


def _title(prefix: str, measure: str, key: str, noun: str | None = None) -> str:
    if key.startswith("top"):
        title = f"Top {noun or 'items'} by {measure.lower()}"
    else:
        title = f"{measure} {key.replace('_', ' ')}"
    return f"{prefix[:1].upper() + prefix[1:]}: {title}" if prefix else title


def _is_time_list(label_key: str, rows: list[dict[str, Any]]) -> bool:
    if label_key not in _TIME_KEYS:
        return False
    if label_key != "bucket":
        return True
    return all(_ISO_DAY.match(str(r.get(label_key) or "")) for r in rows)  # an aging "bucket" is a category


def _from_list(key: str, rows: list[Any], prefix: str) -> tuple[int, dict[str, Any]] | None:
    rows = [r for r in rows if isinstance(r, dict)]
    if len(rows) < 2:
        return None
    first = rows[0]
    label_key = next((k for k in _TIME_KEYS if isinstance(first.get(k), str)), None)
    if label_key is None or not _is_time_list(label_key, rows):
        label_key = next((k for k in _LABEL_KEYS if isinstance(first.get(k), str)), None)
    if label_key is None:
        return None
    timed = _is_time_list(label_key, rows)
    numeric = [k for k, v in first.items() if k != label_key and _number(v) and not _NOT_A_MEASURE.search(k) and not _dropped(k)]
    # the count of orders is not drawn next to their value: one unit per chart
    money = [k for k in numeric if _unit_of(k) == "INR"]
    if timed and money:
        measures = sorted(money, key=lambda k: _MONEY_PREFERENCE.index(k) if k in _MONEY_PREFERENCE else 99)
        if set(measures) <= {"invoiced", "paid", "outstanding"}:
            measures = [m for m in ("invoiced", "paid", "outstanding") if m in measures]
        else:
            measures = measures[:1]  # several different money figures are not comparable on one axis
    else:
        measure = _pick_measure(numeric)
        measures = [measure] if measure else []
    if not measures:
        return None
    unit = _unit_of(measures[0])
    rows = rows[-MAX_POINTS:] if timed else rows[:MAX_BARS]
    labels = [_text(r.get(label_key) or "Unknown", 40) for r in rows]
    series = [{"name": _label(m), "values": [_value(r.get(m)) for r in rows]} for m in measures]
    noun = re.sub(r"_(name|id)$", "", label_key)
    noun = noun if noun.endswith("s") else noun + "s"
    title = _title(prefix, " / ".join(s["name"] for s in series), key, noun)
    block = _chart(("line" if len(rows) >= 3 else "bar") if timed else "bar", title, labels, series, unit)
    return ((0 if timed else _RANK["bar"]), block) if block else None  # a time series is the best chart whatever its kind


def _from_dict(key: str, data: dict[str, Any], prefix: str) -> tuple[int, dict[str, Any]] | None:
    if key == "stock":
        parts = [(n, data.get(k)) for n, k in (("Healthy", "healthy"), ("Low stock", "low_stock"), ("Out of stock", "out_of_stock"))]
        parts = [(n, v) for n, v in parts if _number(v)]
        block = _chart("pie", "Stock health", [n for n, _ in parts], [{"name": "SKUs", "values": [_value(v) for _, v in parts]}], "count")
        return (_RANK["pie"], block) if block and len(parts) >= 2 else None
    if not key.startswith("by_"):
        return None
    items = {str(k): v for k, v in data.items() if v is not None and not _dropped(k)}
    if len(items) < 2:
        return None
    if all(_number(v) for v in items.values()):
        measure, unit, values = "Count", "count", list(items.values())
        if "damage" in key or "units" in key:
            measure = "Units"
    elif all(isinstance(v, dict) for v in items.values()):
        keys = [k for k, v in next(iter(items.values())).items() if _number(v) and not _NOT_A_MEASURE.search(k)]
        picked = _pick_measure(keys)
        if picked is None:
            return None
        measure, unit, values = _label(picked), _unit_of(picked), [v.get(picked) for v in items.values()]
    else:
        return None
    labels = [_text(k, 40) for k in items]
    timed = "month" in key or all(_ISO_MONTH.match(k) for k in labels)
    if timed:
        labels, values = labels[-MAX_POINTS:], values[-MAX_POINTS:]
        kind = "line" if len(labels) >= 3 else "bar"
    elif len(labels) <= MAX_PIE and all(_number(v) and v >= 0 for v in values):
        kind = "pie"
    else:
        kind = "bar"
        pairs = sorted(zip(labels, values), key=lambda p: -(p[1] if _number(p[1]) else 0))[:MAX_BARS]
        labels, values = [p[0] for p in pairs], [p[1] for p in pairs]
    title = _title(prefix, measure, key)
    block = _chart(kind, title, labels, [{"name": measure, "values": [_value(v) for v in values]}], unit)
    return ((0 if timed else _RANK[kind]), block) if block else None


def _walk(data: dict[str, Any], prefix: str, depth: int, out: list[tuple[int, dict[str, Any]]]) -> None:
    for key, value in data.items():
        if _dropped(key) or key == "scope":
            continue
        found = None
        if isinstance(value, list):
            found = _from_list(str(key), value, prefix)
        elif isinstance(value, dict):
            found = _from_dict(str(key), value, prefix)
            if found is None and depth < 3:
                # received/issued invoices, onboarding, credit ...: the section name prefixes the title
                nested = prefix or ("" if str(key).startswith("by_") else str(key).replace("_", " "))
                _walk(value, nested, depth + 1, out)
        if found:
            out.append(found)


def charts_for(data: Any) -> list[tuple[int, dict[str, Any]]]:
    out: list[tuple[int, dict[str, Any]]] = []
    if isinstance(data, dict):
        _walk(data, "", 0, out)
    return out


# --- the entry point ---------------------------------------------------------------------------
def build_blocks(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Up to 3 blocks from the successful tool results of one turn, most informative first."""
    candidates: list[tuple[int, int, dict[str, Any]]] = []
    for result in results:
        if not isinstance(result, dict) or not result.get("ok") or result.get("data") is None:
            continue
        data, tool = result["data"], str(result.get("tool") or "")
        found = [(rank, block) for rank, block in charts_for(data)]
        table = table_block(tool, data, result.get("note") if isinstance(result.get("note"), dict) else None)
        if table:
            found.append((_RANK["table"], table))
        for rank, block in found:
            candidates.append((rank, len(candidates), block))
    blocks: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for _, _, block in sorted(candidates, key=lambda c: (c[0], c[1])):
        ident = (block["type"], block["title"])
        if ident in seen:
            continue
        seen.add(ident)
        blocks.append(block)
        if len(blocks) == MAX_BLOCKS:
            break
    return blocks

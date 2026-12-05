"""Reading every page of the orders customers placed at the retailer, and totals over them (RET002).

/orders/retailer-parent-orders is the only route that lists them. It answers {"data": {"data": [rows], "total": n,
"summary": {...}}} (a nested envelope), takes only search, status, skip and limit (at most 100), and has no date filter.
So a period, a buyer or a product question needs every page: read here, up to MAX_PAGES pages of 100, and the note says when
the cap is hit. Pure functions over rows already read; nothing here calls the backend except `scan_customer_orders`.
"""
from __future__ import annotations

import asyncio
import json
import math
from datetime import date
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import call
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct
from tools.partner.orders.scan import MAX_PAGES, PAGE, Scan
from tools.partner.orders.totals import _cancelled, _products, _tally
from tools.retailer.orders.metrics import CUSTOMER_SCAN_FIELDS, READY, buyer_of, sold_flags

PATH = "/orders/retailer-parent-orders"
_TOP_BUYERS = 10


def _unpack(result: tuple[str, dict[str, Any]]):
    """(rows, total, summary, source, failure) from one page. A reply with no rows is an empty page, not an error."""
    try:
        body = json.loads(result[0])
    except (ValueError, TypeError):
        return None, 0, None, {}, result
    if not isinstance(body, dict) or not body.get("ok"):
        return None, 0, None, {}, result
    data = body.get("data")
    rows = data.get("data") if isinstance(data, dict) else data
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    summary = data.get("summary") if isinstance(data, dict) and isinstance(data.get("summary"), dict) else None
    note = body.get("note") if isinstance(body.get("note"), dict) else {}
    try:
        total = int(note.get("rows_total") if note.get("rows_total") is not None else len(rows))
    except (TypeError, ValueError):
        total = len(rows)
    return rows, total, summary, body.get("source") or {}, None


async def scan_customer_orders(config: RunnableConfig, args: dict[str, Any], fields: list[Any] | None = None,
                               max_pages: int = MAX_PAGES):
    """Every page of the customer-order list for `args` (search, status), newest first.

    Returns (Scan, summary, None) or (None, None, failure). `summary` is the backend's own count by status."""
    fields = CUSTOMER_SCAN_FIELDS if fields is None else fields
    base = {k: v for k, v in args.items() if k not in ("skip", "limit") and v is not None}
    first = await call(config, PATH, {**base, "skip": 0, "limit": PAGE}, fields=fields)
    rows, total, summary, source, failure = _unpack(first)
    if failure:
        return None, None, failure
    rows = list(rows)
    pages = min(math.ceil(total / PAGE), max_pages)
    rest = await asyncio.gather(*(call(config, PATH, {**base, "skip": i * PAGE, "limit": PAGE}, fields=fields)
                                  for i in range(1, pages)))
    for result in rest:
        more, _, _, _, failure = _unpack(result)
        if failure:
            return None, None, failure
        rows.extend(more)
    return Scan(rows=rows, total=max(total, len(rows)), source=source), summary, None


def _buyers(rows: list[dict[str, Any]], today: date) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = buyer_of(row)
        g = groups.setdefault(name, {"buyer": name, "orders": 0, "net_amount": 0.0, "open": 0, "ready_for_pickup": 0,
                                     "cancelled": 0, "last_order_on": None})
        if _cancelled(row):
            g["cancelled"] += 1
            continue
        probe = dict(row)
        om._add_status_flags(probe, today)
        g["orders"] += 1
        g["net_amount"] = round(g["net_amount"] + _money(row.get("net_amount")), 2)
        g["open"] += probe["is_open"]
        g["ready_for_pickup"] += str(row.get("order_status")) == READY
        placed = _day(row.get("created_at"))
        if placed and (g["last_order_on"] is None or placed.isoformat() > g["last_order_on"]):
            g["last_order_on"] = placed.isoformat()
    ranked = sorted(groups.values(), key=lambda g: (-g["net_amount"], g["buyer"]))
    best = max(groups.values(), key=lambda g: (g["orders"], g["net_amount"]), default=None)
    return {"buyers": len(groups), "top_by_value": ranked[:_TOP_BUYERS],
            "most_orders": {"buyer": best["buyer"], "orders": best["orders"]} if best and best["orders"] else None}


def summarise_customer_orders(rows: list[dict[str, Any]], product: str | None = None, today: date | None = None) -> dict[str, Any]:
    """Everything the customer-order totals tool reports for one set of orders.

    sales             orders not cancelled: count, net amount, average, discount, tax; cancelled reported apart (partner rules)
    pickup            awaiting_my_approval (Sales Order Created), approved_not_invoiced, ready_for_pickup (with the oldest wait in
                      days and its value) and collected; the stages are what the customer flow goes through
    by_status, by_month, by_buyer_type, by_buyer (top 10), by_product (top 15 by quantity)
    """
    today = today or om._today()
    flags = []
    for r in rows:
        probe = dict(r)
        sold_flags(probe, today)
        om._add_status_flags(probe, today)
        flags.append(probe)
    live = [f for f in flags if not _cancelled(f)]
    ready = [f for f in flags if f["is_ready_for_pickup"]]
    waits = [f["days_waiting_for_pickup"] for f in ready if f["days_waiting_for_pickup"] is not None]
    awaiting = [f for f in flags if f["is_awaiting_my_approval"]]

    def money(items: list[dict[str, Any]]) -> float:
        return round(sum(_money(i.get("net_amount")) for i in items), 2)

    months: dict[str, dict[str, Any]] = {}
    by_status: dict[str, int] = {}
    by_type: dict[str, dict[str, Any]] = {}
    for f in flags:
        d = _day(f.get("created_at"))
        key = d.strftime("%Y-%m") if d else "unknown"
        m = months.setdefault(key, {"month": key, "orders": 0, "net_amount": 0.0, "cancelled": 0})
        by_status[str(f.get("order_status") or "Unknown")] = by_status.get(str(f.get("order_status") or "Unknown"), 0) + 1
        if _cancelled(f):
            m["cancelled"] += 1
            continue
        m["orders"] += 1
        m["net_amount"] = round(m["net_amount"] + _money(f.get("net_amount")), 2)
        t = by_type.setdefault(str(f["buyer_type"]), {"orders": 0, "net_amount": 0.0})
        t["orders"] += 1
        t["net_amount"] = round(t["net_amount"] + _money(f.get("net_amount")), 2)
    return {
        "sales": _tally(flags),
        "pickup": {
            "awaiting_my_approval": {"count": len(awaiting), "net_amount": money(awaiting)},
            "approved_not_invoiced": sum(1 for f in flags if str(f.get("order_status")) == "APPROVED"),
            "invoiced": sum(1 for f in flags if str(f.get("order_status")) == "Invoice"),
            "ready_for_pickup": {"count": len(ready), "net_amount": money(ready), "oldest_days_waiting": max(waits, default=None)},
            "collected": sum(1 for f in flags if f["is_collected"]),
            "collected_rate_pct": _pct(sum(1 for f in live if f["is_collected"]), len(live)),
        },
        "open_orders": sum(f["is_open"] for f in flags), "overdue_orders": sum(f["is_overdue"] for f in flags),
        "by_status": by_status, "by_month": [months[k] for k in sorted(months)], "by_buyer_type": by_type,
        "by_buyer": _buyers(rows, today),
        "by_product": _products([{**r} for r in rows], product),
    }

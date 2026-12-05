"""Reading every page of a retailer invoice or note list inside a tool (RET004).

Same job as tools/partner/order_scan.scan_orders, with one difference: it never raises on a reply that has no rows or no
note (the partner version indexes body["note"] and body["data"] directly). An unexpected shape reads as zero rows.
Reading is capped (MAX_PAGES of PAGE rows); the Scan says when the cap was hit.
"""
from __future__ import annotations

import asyncio
import json
import math
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import call
from tools.partner.orders.scan import MAX_PAGES, PAGE, Scan


def _rows(body: Any) -> list[dict[str, Any]]:
    data = body.get("data") if isinstance(body, dict) else None
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


async def scan_list(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any] | None = None,
                    max_pages: int | None = None):
    """(Scan, None), or (None, failure) where failure is the tool result of the first call that failed."""
    base = {k: v for k, v in args.items() if k not in ("skip", "limit")}
    first = await call(config, path, {**base, "skip": 0, "limit": PAGE}, fields=fields)
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    rows = _rows(body)
    note = body.get("note") if isinstance(body.get("note"), dict) else {}
    try:
        total = int(note.get("rows_total") or len(rows))
    except (TypeError, ValueError):
        total = len(rows)
    pages = min(math.ceil(total / PAGE), max_pages or MAX_PAGES)
    rest = await asyncio.gather(*(call(config, path, {**base, "skip": i * PAGE, "limit": PAGE}, fields=fields)
                                  for i in range(1, pages)))
    for result in rest:
        page = json.loads(result[0])
        if not page.get("ok"):
            return None, result
        rows.extend(_rows(page))
    return Scan(rows=rows, total=max(total, len(rows)), source=body.get("source") or {}), None

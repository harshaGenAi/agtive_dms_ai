"""Reading every page of an order list inside a tool.

The order routes return at most 100 rows a page, and the backend has no totals, no payment-terms or product
filter and no delivery-date filter. A question such as "how much did I sell this month" or "which dealer has the
most open orders" therefore needs all the matching orders, not one page. These helpers read the pages here, in
the tool, so the model gets the finished totals instead of rows to add up.

Reading is capped (MAX_PAGES pages of PAGE rows). When the cap is hit the result says so: the figures then cover
only the newest orders it read, and the tool note says how many of how many.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import call
from tools.partner.orders.metrics import PARTNER_ORDER_LIST_FIELDS

PAGE = 100
MAX_PAGES = 20

# What a scan needs from each order: the list fields, plus the delivery date.
SCAN_FIELDS: list[Any] = [*PARTNER_ORDER_LIST_FIELDS, ("delivery_details", ["delivered_at", "delivered_datetime"])]


@dataclass
class Scan:
    rows: list[dict[str, Any]]
    total: int                      # how many orders match
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self) -> dict[str, Any]:
        return {"scan": {"orders_read": len(self.rows), "orders_matching": self.total, "complete": self.complete,
                         **({} if self.complete else {"warning": f"only the newest {len(self.rows)} of {self.total} "
                                                               "orders were read, so the figures are partial"})}}


async def scan_orders(config: RunnableConfig, path: str, args: dict[str, Any],
                      fields: list[Any] | None = None, max_pages: int = MAX_PAGES):
    """Read every page of `path` (an order list route) for `args`, newest first.

    Returns (Scan, None), or (None, failure) where `failure` is the tool result of the first call that failed, ready
    to hand back to the model."""
    fields = SCAN_FIELDS if fields is None else fields
    base = {k: v for k, v in args.items() if k not in ("skip", "limit")}
    first = await call(config, path, {**base, "skip": 0, "limit": PAGE}, fields=fields)
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    total = int(body["note"].get("rows_total") or len(body["data"]))
    rows = list(body["data"])
    pages = min(math.ceil(total / PAGE), max_pages)
    rest = await asyncio.gather(*(call(config, path, {**base, "skip": i * PAGE, "limit": PAGE}, fields=fields)
                                  for i in range(1, pages)))
    for result in rest:
        page = json.loads(result[0])
        if not page.get("ok"):
            return None, result
        rows.extend(page["data"])
    return Scan(rows=rows, total=total, source=body["source"]), None

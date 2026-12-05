"""Reading every page of the farmer's QR scans inside a tool (the notification and ticket lists reuse
partner/order_scan.scan_orders, whose routes use skip and limit; the QR route pages with page and page_size and wraps its
rows as data.items, so it needs this small reader).

Reading is capped (MAX_PAGES pages of PAGE rows). When the cap is hit the result says so.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail, call
from tools.partner.orders.scan import scan_orders
from tools.farmer.account.metrics import qr_items_of

QR_PATH = "/products/qr/my-scans"
PAGE = 100
MAX_PAGES = 20


@dataclass
class QrScan:
    rows: list[dict[str, Any]]
    total: int
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self) -> dict[str, Any]:
        return {"scan": {"scans_read": len(self.rows), "scans_matching": self.total, "complete": self.complete,
                         **({} if self.complete else {"warning": f"only the newest {len(self.rows)} of {self.total} scans "
                                                               "were read, so the figures are partial"})}}


async def scan_qr_pages(config: RunnableConfig, status: str | None = None, max_pages: int | None = None):
    """Every scan matching `status`, newest first, as flat rows. Returns (QrScan, None) or (None, failure) where
    `failure` is the tool result of the first call that failed."""
    max_pages = max_pages or MAX_PAGES
    base: dict[str, Any] = {"status": status, "page_size": PAGE}
    first = await call(config, QR_PATH, {**base, "page": 1})
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    rows, total, pages = qr_items_of(body)
    total = total if total is not None else len(rows)
    wanted = min(pages if pages is not None else math.ceil(total / PAGE), max_pages)
    rest = await asyncio.gather(*(call(config, QR_PATH, {**base, "page": i}) for i in range(2, wanted + 1)))
    for result in rest:
        page = json.loads(result[0])
        if not page.get("ok"):
            return None, result
        rows.extend(qr_items_of(page)[0])
    return QrScan(rows=rows, total=total, source=body.get("source", {})), None


async def count_qr_scans(config: RunnableConfig, status: str) -> int | None:
    """The exact number of scans with one result, from the backend's own total (one row is read)."""
    got = await call(config, QR_PATH, dict(status=status, page=1, page_size=1))
    body = json.loads(got[0])
    if not body.get("ok"):
        return None
    return qr_items_of(body)[1]


async def scan_list(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any]):
    """partner/order_scan.scan_orders for a skip/limit list route, but a reply of an unexpected shape (no data, a text) comes
    back as a plain failure instead of an exception. Returns (Scan, None) or (None, failure)."""
    try:
        return await scan_orders(config, path, args, fields=fields)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None, _fail("The backend returned a reply this tool could not read.", {})

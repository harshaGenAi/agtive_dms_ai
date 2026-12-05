"""Reading every page of a list route for the sub-dealer tools, without ever raising on an odd reply.

scan_orders (partner/order_scan.py) raises on a reply with no rows, and keeps whatever the backend put in the list. This wrapper
(built on the retailer's safe_scan) turns a reply with no rows into an empty scan and keeps only the rows that are objects.
"""
from __future__ import annotations

from typing import Any

from ..retailer.retailer_support_metrics import safe_scan


async def scan_dicts(config, path: str, args: dict[str, Any], fields: list[Any] | None = None):
    scan, failure = await safe_scan(config, path, args, fields=fields)
    if scan is not None:
        scan.rows = [r for r in scan.rows if isinstance(r, dict)]
    return scan, failure

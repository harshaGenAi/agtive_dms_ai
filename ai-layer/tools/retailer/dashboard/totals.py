"""Reading every page of a skip/limit list inside a retailer tool (notifications, indents, catalog products).

Wraps partner/order_scan.scan_orders, which raises on a reply with no rows or of an odd shape: here that comes back as a plain
failure for the model instead. Reading is capped (order_scan.MAX_PAGES pages of 100 rows); the note says when the cap is hit.
"""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail
from tools.partner.orders.scan import scan_orders


async def scan_list(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any]):
    """Returns (Scan, None) or (None, failure)."""
    try:
        return await scan_orders(config, path, args, fields=fields)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None, _fail("The backend returned a reply this tool could not read.", {})


def scan_note(scan: Any, what: str) -> dict[str, Any]:
    return {"scan": {f"{what}_read": len(scan.rows), f"{what}_matching": scan.total, "complete": scan.complete,
                     **({} if scan.complete else {"warning": f"only the newest {len(scan.rows)} of {scan.total} {what} were read, "
                                                           "so the figures are partial"})}}

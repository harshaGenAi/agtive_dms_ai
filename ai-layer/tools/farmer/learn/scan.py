"""Reading every page of an activity list for the farmer learn tools.

partner/order_scan.scan_orders assumes a well-formed answer and raises on an odd one (for example "data": null). A tool
must never raise, so this wrapper turns that into the same kind of failure the model already gets for a bad backend answer.
"""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail
from tools.partner.orders.scan import scan_orders


async def safe_scan(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any] | None = None):
    """scan_orders, but an unexpected answer shape comes back as (None, failure) instead of an exception."""
    try:
        return await scan_orders(config, path, args, fields=fields)
    except (TypeError, ValueError, KeyError, AttributeError):
        return None, _fail("The backend returned an unexpected answer.", {"endpoint": f"GET {path}"})

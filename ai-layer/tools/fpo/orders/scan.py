"""Reading every page of an FPO list inside a tool, and naming the supplier of an order, invoice or indent (FPO-O).

The order and invoice routes never name the SELLER for an FPO caller: order_service/router.py fills seller_* only for a Retailer
(`include_seller_info=org_type == "RETAILER"`) and invoice_router.py only for RETAILER, SUB_DEALER and DEALER
(SELLER_INFO_ORG_TYPES). The indent routes do name it (`parent_name`, `parent_code`, `parent_type`: the Partner an FPO raised
the indent to, or the Dealer for an unverified FPO). Every FPO order carries `source_indent_id` (create_from_indent is the only way
one is made), so the supplier of an order is the supplier of its indent, and the supplier of an invoice is the supplier of its
order. This module reads those links; nothing is written.

A reply with no rows or of an odd shape reads as zero rows, not an exception (partner scan_orders raises on one). Reading is capped
(MAX_PAGES pages of PAGE rows); a Scan says when the cap was hit. If a link cannot be read the supplier stays empty and the note
says so, so a tool never fails because a name is missing.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail, call
from tools.partner.orders.scan import MAX_PAGES, PAGE, Scan
from tools.retailer.invoices.scan import scan_list

ORDERS = "/orders/list-orders"
INDENTS = "/indents/list-indents"
INDENT_NAME_FIELDS: list[Any] = ["indent_id", "parent_name", "parent_code", "parent_type"]
ORDER_LINK_FIELDS: list[Any] = ["order_id", "order_number", "source_indent_id", "parent_type"]

TIER = {"PARTNER": "Partner", "DEALER": "Dealer", "SUB_DEALER": "Sub-Dealer", "RETAILER": "Retailer"}


async def scan(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any] | None = None):
    """(Scan, None), or (None, failure). Never raises on a reply it cannot read."""
    clean = {k: v for k, v in args.items() if v is not None and v != ""}
    try:
        return await scan_list(config, path, clean, fields=fields)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None, _fail("The backend returned a reply this tool could not read.", {})


def scan_note(found: Scan, what: str) -> dict[str, Any]:
    return {"scan": {f"{what}_read": len(found.rows), f"{what}_matching": found.total, "complete": found.complete,
                     **({} if found.complete else {"warning": f"only the newest {len(found.rows)} of {found.total} {what} "
                                                            "were read, so the figures are partial"})}}


def supplier_of(entry: Any) -> dict[str, Any] | None:
    """{name, code, type} from an indent row (parent_*), or None when it names nothing."""
    if not isinstance(entry, dict) or not entry.get("parent_name"):
        return None
    tier = str(entry.get("parent_type") or "").upper()
    return {"name": entry.get("parent_name"), "code": entry.get("parent_code"), "type": TIER.get(tier, entry.get("parent_type"))}


def put_supplier(row: dict[str, Any], supplier: dict[str, Any] | None) -> None:
    row["supplier_name"] = supplier["name"] if supplier else None
    row["supplier_code"] = supplier["code"] if supplier else None
    if supplier and supplier.get("type"):
        row["supplier_type"] = supplier["type"]
    elif row.get("supplier_type") is None:
        tier = str(row.get("parent_type") or "").upper()
        row["supplier_type"] = TIER.get(tier, row.get("parent_type")) or None


async def indent_suppliers(config: RunnableConfig, search: str | None = None):
    """indent_id -> supplier, over every indent of the FPO (or the ones matching `search`). Returns (map, note)."""
    found, failure = await scan(config, INDENTS, {"search": search}, INDENT_NAME_FIELDS)
    if failure or found is None:
        return {}, {"supplier_names": "the supplier names could not be read, so they are left empty"}
    out = {str(r.get("indent_id")): supplier_of(r) for r in found.rows if isinstance(r, dict) and r.get("indent_id")}
    note = {} if found.complete else {"supplier_names": f"only {len(found.rows)} of {found.total} indents were read for supplier names"}
    return out, note


async def name_orders(config: RunnableConfig, rows: list[dict[str, Any]], search: str | None = None) -> dict[str, Any]:
    """supplier_name, supplier_code and supplier_type on each order row (from its source indent). Returns note entries."""
    rows = [r for r in rows if isinstance(r, dict)]
    if not any(r.get("source_indent_id") for r in rows):
        for r in rows:
            put_supplier(r, None)
        return {}
    suppliers, note = await indent_suppliers(config, search)
    for r in rows:
        put_supplier(r, suppliers.get(str(r.get("source_indent_id"))))
    return note


async def order_suppliers(config: RunnableConfig):
    """order_number -> supplier, over every order of the FPO. Returns (map, note). Two scans, one for the orders, one for the indents."""
    (orders, failure), (indents, note) = await asyncio.gather(
        scan(config, ORDERS, {}, ORDER_LINK_FIELDS), indent_suppliers(config))
    if failure or orders is None:
        return {}, {"supplier_names": "the supplier names could not be read, so they are left empty"}
    out = {str(r.get("order_number")): indents.get(str(r.get("source_indent_id")))
           for r in orders.rows if isinstance(r, dict) and r.get("order_number")}
    if not orders.complete:
        note = {**note, "supplier_names": f"only {len(orders.rows)} of {orders.total} orders were read for supplier names"}
    return out, note


async def supplier_of_order_number(config: RunnableConfig, order_number: Any):
    """The supplier of one order, found from its number. Returns (supplier or None)."""
    if not order_number:
        return None
    first = await call(config, ORDERS, dict(search=str(order_number), limit=5), fields=ORDER_LINK_FIELDS)
    try:
        body = json.loads(first[0])
    except (ValueError, TypeError):
        return None
    rows = body.get("data") if isinstance(body, dict) and body.get("ok") else None
    match = next((r for r in rows or [] if isinstance(r, dict) and str(r.get("order_number")) == str(order_number)), None)
    if not match or not match.get("source_indent_id"):
        return None
    suppliers, _ = await indent_suppliers(config, str(match["source_indent_id"]))
    return suppliers.get(str(match["source_indent_id"]))

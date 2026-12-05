"""Worked-out figures for the retailer's returns (RET008), built on the partner return helpers.

A retailer sees two kinds of return (returns_service/repository.py list(), the RETAILER branch):
  raised    requester_type RETAILER: goods the retailer sends back to its supplier (sub-dealer or dealer)
  received  requester_type FARMER / FPO: returns a customer raised to the retailer, which the retailer approves and then
            takes in at a handover (complete-return, only for farmer returns)

For a received return the backend row has no organisation name (a farmer has no dealer_master row, so `dealer_name` is empty);
the person is `created_by_name`. For a raised return `dealer_name` is the retailer itself and the supplier is `partner_name`.
`counterparty_name` is the other party either way (the supplier, or the customer). Names only, never a phone or email.

  direction                 raised | received
  counterparty_name         the supplier for a raised return, the customer's name for a received one
  awaiting_my_decision      received and still SUBMITTED (the retailer has to approve or reject)
  awaiting_my_handover      received, APPROVED but not COMPLETED (the customer still has to bring the goods in)
Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _person
from tools.partner.returns.metrics import (PARTNER_RETURN_DETAIL_FIELDS, PARTNER_RETURN_LIST_FIELDS, RETURN_FLAG_FIELDS,
                                      add_return_detail_figures, add_return_list_figures)
from tools.partner.returns.totals import RETURN_SCAN_FIELDS, summarise_returns

RAISED = "raised"
RECEIVED = "received"
RAISED_TYPES = ("RETAILER",)
EXTRA = ("partner_name", "partner_code", "parent_type", "direction", "counterparty_name", "awaiting_my_decision",
         "awaiting_my_handover")

RETAILER_RETURN_LIST_FIELDS: list[Any] = [*PARTNER_RETURN_LIST_FIELDS, *EXTRA]
RETAILER_RETURN_DETAIL_FIELDS: list[Any] = [*PARTNER_RETURN_DETAIL_FIELDS, *EXTRA]
# a scan also needs the supplier and the customer's name, and the approved_by/created_by names
RETAILER_RETURN_SCAN_FIELDS: list[Any] = [*RETURN_SCAN_FIELDS, "partner_name", "partner_code", "parent_type", "created_by_name"]
RETAILER_LIST_SCAN: list[Any] = [*[f for f in RETAILER_RETURN_LIST_FIELDS if f not in RETURN_FLAG_FIELDS],
                                 ("status_history", ["status", "changed_on"]), ("attachments", ["file_name"])]


def direction_of(row: dict[str, Any]) -> str:
    return RAISED if str(row.get("requester_type") or "").upper() in RAISED_TYPES else RECEIVED


def counterparty_of(row: dict[str, Any]) -> str | None:
    if direction_of(row) == RAISED:
        return row.get("partner_name") or None
    return _person(row.get("created_by_name")) or row.get("dealer_name") or None


def _tag(rows: list[Any]) -> list[dict[str, Any]]:
    good = [r for r in rows if isinstance(r, dict)]
    for r in good:
        r["direction"] = direction_of(r)
        r["counterparty_name"] = counterparty_of(r)
        # a person may arrive as an object with an email; only the name is kept
        for key in ("created_by_name", "approved_by_name"):
            if key in r:
                r[key] = _person(r.get(key))
    return good


def _after_flags(good: list[dict[str, Any]], note: dict[str, Any]) -> dict[str, Any]:
    for r in good:
        got = r["direction"] == RECEIVED
        r["awaiting_my_decision"] = bool(got and r.get("is_waiting_for_decision"))
        r["awaiting_my_handover"] = bool(got and str(r.get("status")) == "APPROVED")
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["by_direction"] = {d: sum(1 for r in good if r["direction"] == d) for d in (RAISED, RECEIVED)}
        totals["awaiting_my_decision"] = sum(r["awaiting_my_decision"] for r in good)
        totals["awaiting_my_handover"] = sum(r["awaiting_my_handover"] for r in good)
    return note


def add_retailer_return_list_figures(rows: list[Any]) -> dict[str, Any]:
    good = _tag(rows)
    return _after_flags(good, add_return_list_figures(rows))


def add_retailer_return_detail_figures(records: list[Any]) -> dict[str, Any]:
    good = _tag(records)
    return _after_flags(good, add_return_detail_figures(records) or {})


def split_returns(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """summarise_returns() for the returns the retailer raised and, apart, the ones it received. The by_dealer grouping is
    by counterparty (supplier or customer); it is also given as by_counterparty."""
    out: dict[str, Any] = {}
    for d in (RAISED, RECEIVED):
        part = []
        for r in rows:
            if isinstance(r, dict) and direction_of(r) == d:
                probe = dict(r)
                probe["dealer_name"] = counterparty_of(r)
                probe["dealer_code"] = probe.get("partner_code") if d == RAISED else None
                part.append(probe)
        res = summarise_returns(part, product=product)
        res["by_counterparty"] = res.pop("by_dealer")
        out[d] = res
    return out


# ---- the returnable-orders pair -----------------------------------------------------------------------------------
# /returns/orders: the retailer's own delivered purchase orders (requester_type RETAILER, dealer_id = own org) that have no
# active return, newest 20 only (repository default limit). Farmer orders placed at the retailer are never in it.
# Dropped: source_indent_id, indent_id, warehouse_id, item_id, sku_id (internal ids), batch warehouse_id.
_BATCH = ["batch_number", "expiry_date", "available_qty", "is_expired"]
RETURNABLE_ORDER_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at",
    ("items", ["product_name", "quantity", "dealer_price", ("batches", _BATCH), "batch_number", "is_expired"]),
    "item_count", "expired_item_count", "has_expired_batch", "expired_batch_count", "total_quantity",
]
RETURNABLE_ORDER_DETAIL_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "total_amount", "discount_amount", "gst_amount", "net_amount",
    ("items", ["product_name", "category", "quantity", "unit_price", "dealer_price", "amount", "available_qty",
               ("batches", _BATCH), "batch_number", "expiry_date", "is_expired", "total_value"]),
    "return_id", "return_number", "return_status", ("attachments", ["file_name", "uploaded_on"]),
    "item_count", "expired_item_count", "has_expired_batch", "expired_batch_count", "total_quantity", "has_return",
]


def _items(order: dict[str, Any]) -> list[dict[str, Any]]:
    return [i for i in (order.get("items") or []) if isinstance(i, dict)]


def _order_flags(order: dict[str, Any]) -> None:
    items = _items(order)
    batches = [b for i in items for b in (i.get("batches") or []) if isinstance(b, dict)]
    order.update(
        item_count=len(items), expired_item_count=sum(1 for i in items if i.get("is_expired")),
        has_expired_batch=any(b.get("is_expired") for b in batches),
        expired_batch_count=sum(1 for b in batches if b.get("is_expired")),
        total_quantity=round(sum(float(i.get("quantity") or 0) for i in items if isinstance(i.get("quantity"), (int, float))), 2),
    )


def add_returnable_order_figures(rows: list[Any]) -> dict[str, Any]:
    orders = [r for r in rows if isinstance(r, dict)]
    for o in orders:
        _order_flags(o)
    return {"page_totals": {
        "scope": "the retailer's delivered purchase orders with no active return; the backend returns only the newest 20",
        "orders": len(orders), "with_expired_batch": sum(1 for o in orders if o["has_expired_batch"]),
        "expired_batches": sum(o["expired_batch_count"] for o in orders)}}


def add_returnable_order_detail_figures(records: list[Any]) -> dict[str, Any]:
    order = next((r for r in records if isinstance(r, dict)), None)
    if order is not None:
        _order_flags(order)
        order["has_return"] = bool(order.get("return_id"))
    return {}

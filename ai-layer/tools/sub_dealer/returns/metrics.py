"""Worked-out figures for the sub-dealer's returns (SDL011), built on the partner return helpers.

A sub-dealer sees two kinds of return (returns_service/repository.py list(), the SUB_DEALER branch):
  raised    requester_type SUB_DEALER: goods the sub-dealer sends back to its dealer (or partner)
  received  requester_type RETAILER (or FARMER): returns raised to the sub-dealer, which it approves or rejects

For a raised return `dealer_name` is the sub-dealer itself and the supplier is `partner_name`; for a received one `dealer_name`
is the retailer that raised it. `counterparty_name` is the other party either way. Names only, never a phone or email.

  direction                 raised | received
  counterparty_name         the supplier for a raised return, the retailer for a received one
  awaiting_my_decision      received and still SUBMITTED (the sub-dealer has to approve or reject)
Free text (remarks, rejection reason, history remarks) is masked for phone numbers, emails and ID numbers: a person writes it.
Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _person
from tools.partner.returns.metrics import (PARTNER_RETURN_DETAIL_FIELDS, PARTNER_RETURN_LIST_FIELDS, RETURN_FLAG_FIELDS,
                                      add_return_detail_figures, add_return_list_figures)
from tools.partner.returns.totals import RETURN_SCAN_FIELDS, summarise_returns
from tools.partner.support.metrics import clean_text

RAISED = "raised"
RECEIVED = "received"
OWN_TYPE = "SUB_DEALER"
EXTRA = ("partner_name", "partner_code", "parent_type", "direction", "counterparty_name", "awaiting_my_decision")

SUB_DEALER_RETURN_LIST_FIELDS: list[Any] = [*PARTNER_RETURN_LIST_FIELDS, *EXTRA]
SUB_DEALER_RETURN_DETAIL_FIELDS: list[Any] = [*PARTNER_RETURN_DETAIL_FIELDS, *EXTRA]
SUB_DEALER_RETURN_SCAN_FIELDS: list[Any] = [*RETURN_SCAN_FIELDS, "partner_name", "partner_code", "parent_type", "created_by_name"]
SUB_DEALER_LIST_SCAN: list[Any] = [*[f for f in SUB_DEALER_RETURN_LIST_FIELDS if f not in RETURN_FLAG_FIELDS],
                                   ("status_history", ["status", "changed_on"]), ("attachments", ["file_name"])]


def direction_of(row: dict[str, Any]) -> str:
    return RAISED if str(row.get("requester_type") or "").upper() == OWN_TYPE else RECEIVED


def counterparty_of(row: dict[str, Any]) -> str | None:
    if direction_of(row) == RAISED:
        return row.get("partner_name") or None
    return row.get("dealer_name") or _person(row.get("created_by_name")) or None


def _mask(row: dict[str, Any], keys: tuple[str, ...]) -> None:
    for key in keys:
        if key in row:
            row[key] = clean_text(row.get(key))[0]


def _tag(rows: Any) -> list[dict[str, Any]]:
    good = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    for r in good:
        r["direction"] = direction_of(r)
        r["counterparty_name"] = counterparty_of(r)
        # a person may arrive as an object with an email; only the name is kept
        for key in ("created_by_name", "approved_by_name"):
            if key in r:
                r[key] = _person(r.get(key))
        _mask(r, ("remarks", "rejection_reason"))
        for part in ("items", "status_history"):
            for child in r.get(part) or []:
                if isinstance(child, dict):
                    _mask(child, ("remarks",))
                    if "changed_by_name" in child:
                        child["changed_by_name"] = _person(child.get("changed_by_name"))
                    if "uploaded_by_name" in child:
                        child["uploaded_by_name"] = _person(child.get("uploaded_by_name"))
        for child in r.get("attachments") or []:
            if isinstance(child, dict) and "uploaded_by_name" in child:
                child["uploaded_by_name"] = _person(child.get("uploaded_by_name"))
    return good


def _after_flags(good: list[dict[str, Any]], note: dict[str, Any]) -> dict[str, Any]:
    for r in good:
        r["awaiting_my_decision"] = bool(r["direction"] == RECEIVED and r.get("is_waiting_for_decision"))
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["by_direction"] = {d: sum(1 for r in good if r["direction"] == d) for d in (RAISED, RECEIVED)}
        totals["awaiting_my_decision"] = sum(r["awaiting_my_decision"] for r in good)
    return note


def add_sub_dealer_return_list_figures(rows: list[Any]) -> dict[str, Any]:
    good = _tag(rows)
    return _after_flags(good, add_return_list_figures(rows))


def add_sub_dealer_return_detail_figures(records: list[Any]) -> dict[str, Any]:
    good = _tag(records)
    return _after_flags(good, add_return_detail_figures(records) or {})


def split_returns(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """summarise_returns() for the returns the sub-dealer raised and, apart, the ones it received. The by_dealer grouping is
    by counterparty (supplier or retailer); it is given as by_counterparty."""
    out: dict[str, Any] = {}
    for d in (RAISED, RECEIVED):
        part = []
        for r in rows:
            if isinstance(r, dict) and direction_of(r) == d:
                probe = dict(r)
                probe["dealer_name"] = counterparty_of(r)
                probe["dealer_code"] = probe.get("partner_code") if d == RAISED else probe.get("dealer_code")
                part.append(probe)
        res = summarise_returns(part, product=product)
        res["by_counterparty"] = res.pop("by_dealer")
        out[d] = res
    return out


# ---- the returnable-orders pair -----------------------------------------------------------------------------------
# /returns/orders: the sub-dealer's own delivered purchase orders (requester_type SUB_DEALER, dealer_id = own org) with no
# active return, newest 20 only (repository default limit). Orders retailers placed at the sub-dealer are never in it.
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
    orders = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    for o in orders:
        _order_flags(o)
    return {"page_totals": {
        "scope": "the sub-dealer's delivered purchase orders with no active return; the backend returns only the newest 20",
        "orders": len(orders), "with_expired_batch": sum(1 for o in orders if o["has_expired_batch"]),
        "expired_batches": sum(o["expired_batch_count"] for o in orders)}}


def add_returnable_order_detail_figures(records: list[Any]) -> dict[str, Any]:
    order = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if order is not None:
        _order_flags(order)
        order["has_return"] = bool(order.get("return_id"))
    return {}

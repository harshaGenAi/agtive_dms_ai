"""Worked-out figures for the retailer's orders (RET002), built on the partner order helpers.

A retailer sits in the middle of two flows (order_service/repository.py, org_type RETAILER):

  bought   the orders it PLACED with its supplier (dealer, sub-dealer or partner): requester_type RETAILER, dealer_id = the
           retailer. /orders/list-orders, /orders/order-summary and the analytics route return ONLY these.
  sold     the orders farmers (and influencers, and walk-in customers of a manual order) placed AT the retailer: parent_type
           RETAILER, partner_id = the retailer. Only /orders/retailer-parent-orders lists them (scoped to the caller since
           the repository fix; the old tool docstring said it was unscoped). get-order and tracking accept both, because
           _check_ownership lets the buyer or the seller see an order. The delivery is a PICKUP: Sales Order Created,
           APPROVED, Invoice, Ready for Pickup, Collected (or CANCELLED).

`direction` says which way a row goes. Nothing here calls the backend.

Privacy: farmer_mobile, a walk-in's phone (the backend writes it into `dealer_code` for a CUSTOMER order), dealer_info
(mobile, email, GST, address, and `dealer_otp`, the delivery PIN) and delivered_address are never kept.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _person
from tools.partner.orders.metrics import PARTNER_ORDER_DETAIL_FIELDS as _PARTNER_DETAIL
from tools.partner.orders.metrics import TRACKING_DERIVED_FIELDS

BOUGHT = "bought"
SOLD = "sold"
READY = "Ready for Pickup"
AWAITING = "Sales Order Created"
COLLECTED_STATUSES = ("Collected", "Delivered", "Order Closed")

BUYER_TYPES = {"FARMER": "Farmer", "INFLUENCER": "Influencer", "CUSTOMER": "Walk-in customer", "FPO": "FPO",
               "RETAILER": "Retailer", "DEALER": "Dealer", "SUB_DEALER": "Sub-dealer"}

# Status as the retailer reads it, for each way an order goes.
BOUGHT_LABELS = {
    "Sales Order Created": "Waiting for the supplier to approve", "APPROVED": "Approved by the supplier", "Invoice": "Invoiced",
    "Dispatched": "Dispatched", "In Transit": "In transit", "Delivered": "Delivered", "Order Closed": "Completed",
    "CANCELLED": "Cancelled", "Ready for Pickup": "Ready for pickup", "Collected": "Collected",
}
SOLD_LABELS = {
    "Sales Order Created": "Waiting for my approval", "APPROVED": "Approved by me", "Invoice": "Invoiced",
    "Ready for Pickup": "Ready for the customer to collect", "Collected": "Collected by the customer", "Order Closed": "Completed",
    "CANCELLED": "Cancelled", "Dispatched": "Dispatched", "In Transit": "In transit", "Delivered": "Delivered",
}

BOUGHT_FLAG_FIELDS = ("direction", "status_label")
SOLD_FLAG_FIELDS = ("direction", "status_label", "buyer_name", "buyer_type", "is_awaiting_my_approval",
                    "is_ready_for_pickup", "days_waiting_for_pickup", "is_collected")

_LINE = ["product_name", "category", "ordered_qty", "dispatched_qty", "delivered_qty", "shortage_qty", "unit_price",
         "discount_percent", "amount"]
_MONEY = ["total_amount", "discount_amount", "coupon_discount", "points_discount", "total_discount", "tax_amount",
          "net_amount", "total_products", "total_quantity"]

# ---- bought: the retailer's own purchase orders -----------------------------------------------------

RETAILER_PURCHASE_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at", "expected_delivery_date",
    "priority", "requester_type", "parent_type", "source_indent_id", "seller_name", "seller_code", "seller_type",
    "territory", "payment_terms", *_MONEY, "isShortDispatched", "invoice_id", "invoice_number", ("items", _LINE),
    *om.DERIVED_FIELDS, *BOUGHT_FLAG_FIELDS,
]
PURCHASE_SCAN_FIELDS: list[Any] = [f for f in RETAILER_PURCHASE_LIST_FIELDS
                                   if f not in (*om.DERIVED_FIELDS, *BOUGHT_FLAG_FIELDS)] + [
    ("delivery_details", ["delivered_at", "delivered_datetime"])]


def direction_of(row: dict[str, Any]) -> str:
    return BOUGHT if str(row.get("requester_type") or "").upper() == "RETAILER" else SOLD


def _label(row: dict[str, Any], direction: str) -> str | None:
    status = str(row.get("order_status") or "")
    return (BOUGHT_LABELS if direction == BOUGHT else SOLD_LABELS).get(status, status or None)


def add_purchase_figures(rows: list[Any]) -> dict[str, Any]:
    """Direction and the status label on each purchase, the partner flags, and the page totals (with by_supplier)."""
    for r in rows:
        if isinstance(r, dict):
            r["direction"] = BOUGHT
            r["status_label"] = _label(r, BOUGHT)
    note = om.add_order_figures(rows) or {}
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        by: dict[str, int] = {}
        for r in rows:
            if isinstance(r, dict):
                k = str(r.get("seller_name") or "Unknown")
                by[k] = by.get(k, 0) + 1
        totals["by_supplier"] = dict(sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:10])
    return note


# ---- sold: orders customers placed at the retailer ----------------------------------------------------

CUSTOMER_ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at", "expected_delivery_date",
    "requester_type", "payment_terms", *_MONEY, "coupon_code", "invoice_id", "invoice_number", ("items", _LINE),
    *om.DERIVED_FIELDS, *SOLD_FLAG_FIELDS,
]
# What a scan reads: the backend's own fields (the worked-out ones are added afterwards) plus the names it works from.
CUSTOMER_SCAN_FIELDS: list[Any] = [
    *[f for f in CUSTOMER_ORDER_LIST_FIELDS if f not in (*om.DERIVED_FIELDS, *SOLD_FLAG_FIELDS)],
    "dealer_name", "farmer_name", "fpo_name", ("delivery_details", ["delivered_at", "delivered_datetime"])]


def buyer_of(row: dict[str, Any]) -> str:
    """The customer's name. The backend puts a farmer's name in farmer_name and dealer_name; for a walk-in, dealer_name is the
    customer's name. Never the phone (a walk-in's phone arrives in dealer_code, which is not read here)."""
    return str(_person(row.get("farmer_name")) or _person(row.get("dealer_name")) or _person(row.get("fpo_name")) or "Unknown")


def sold_flags(row: dict[str, Any], today) -> None:
    status = str(row.get("order_status") or "")
    updated = _day(row.get("updated_at"))
    row["direction"] = SOLD
    row["status_label"] = _label(row, SOLD)
    row["buyer_name"] = buyer_of(row)
    row["buyer_type"] = BUYER_TYPES.get(str(row.get("requester_type") or "").upper(), row.get("requester_type"))
    row["is_awaiting_my_approval"] = status == AWAITING
    row["is_ready_for_pickup"] = status == READY
    row["days_waiting_for_pickup"] = (today - updated).days if status == READY and updated else None
    row["is_collected"] = status in COLLECTED_STATUSES


def add_customer_order_figures(rows: list[Any]) -> dict[str, Any]:
    note = om.add_order_figures(rows) or {}
    today = om._today()
    orders = [r for r in rows if isinstance(r, dict)]
    for r in orders:
        sold_flags(r, today)
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        types: dict[str, int] = {}
        for r in orders:
            types[str(r["buyer_type"])] = types.get(str(r["buyer_type"]), 0) + 1
        waits = [r["days_waiting_for_pickup"] for r in orders if r["days_waiting_for_pickup"] is not None]
        totals.update(awaiting_my_approval=sum(r["is_awaiting_my_approval"] for r in orders),
                      ready_for_pickup=sum(r["is_ready_for_pickup"] for r in orders), oldest_pickup_wait_days=max(waits, default=None),
                      collected=sum(r["is_collected"] for r in orders), by_buyer_type=types)
    return note


# ---- one order (either way) -------------------------------------------------------------------------

_DETAIL_DROP = {"source_indent_id", "partner_id", "dealer_id", "dealer_code", "dealer_name", "dealer_territory",
                "dealer_credit_period", "farmer_id", "farmer_code", "farmer_name", "fpo_id", "fpo_code", "fpo_name",
                "fpo_contact_person", "closed_by", "dealer_info", "dispatch_warehouse_info", "delivery_details"}
RETAILER_ORDER_DETAIL_FIELDS: list[Any] = [
    *[f for f in _PARTNER_DETAIL if (f if isinstance(f, str) else f[0]) not in _DETAIL_DROP],
    "source_indent_id", "seller_name", "seller_code", "seller_type", "buyer_name", "buyer_type", "pickup_warehouse",
    ("delivery_details", ["delivered_datetime", "delivered_at", "delivery_status", "delivery_performance", "received_by",
                          "auto_cancelled_at", "auto_cancel_reason"]),
    "coupon_code", *SOLD_FLAG_FIELDS,
]


def add_retailer_detail_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    om.add_order_detail_figures(records)
    direction = direction_of(record)
    today = om._today()
    if direction == SOLD:
        sold_flags(record, today)
    else:
        record["direction"] = BOUGHT
        record["status_label"] = _label(record, BOUGHT)
        record["buyer_name"] = None
    warehouse = record.get("dispatch_warehouse_info") if isinstance(record.get("dispatch_warehouse_info"), dict) else {}
    record["pickup_warehouse"] = warehouse.get("name")
    return {}


# ---- tracking ---------------------------------------------------------------------------------------

RETAILER_ORDER_TRACKING_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "is_terminal", "created_at", "updated_at", "closed_at",
    ("status_history", ["timestamp", "status", "label", "note", "days_in_status"]),
    *TRACKING_DERIVED_FIELDS, "direction", "status_label", "is_awaiting_my_approval", "is_ready_for_pickup",
    "approved_on", "days_to_approve", "ready_for_pickup_on", "collected_on", "days_to_collect", "days_waiting_for_pickup",
]


def _first_day(history: list[dict[str, Any]], *statuses: str):
    days = [d for d in (_day(h.get("timestamp")) for h in history if str(h.get("status")) in statuses) if d]
    return min(days) if days else None


def add_retailer_tracking_figures(records: list[Any]) -> dict[str, Any]:
    """The partner tracking figures, the direction, and for orders customers placed the pickup steps.

    The tracking reply has no requester_type. dealer_info is the BUYER's own record: for an order the retailer placed it is the
    retailer (dealer_type RETAILER); for a customer's order it is empty (the buyer is a farmer or walk-in, not a dealer row).
    direction: bought when dealer_info says RETAILER, otherwise sold.
    approved_on / days_to_approve        first APPROVED or Invoice entry, and days from placing the order
    ready_for_pickup_on                  the day it was marked ready
    collected_on / days_to_collect       the day it was collected, and days from ready to collected
    days_waiting_for_pickup              days it has been ready and not yet collected
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    info = record.get("dealer_info") if isinstance(record.get("dealer_info"), dict) else {}
    om.add_tracking_figures(records)
    direction = BOUGHT if str(info.get("dealer_type") or "").upper() == "RETAILER" else SOLD
    status = str(record.get("order_status") or "")
    record["direction"] = direction
    record["status_label"] = _label(record, direction)
    record["current_label"] = record["status_label"]
    if direction == SOLD:
        history = [h for h in (record.get("status_history") or []) if isinstance(h, dict)]
        placed = _day(record.get("created_at"))
        approved, ready, collected = (_first_day(history, *s) for s in (("APPROVED", "Invoice"), (READY,), ("Collected",)))
        today = om._today()
        record.update(
            is_awaiting_my_approval=status == AWAITING, is_ready_for_pickup=status == READY,
            approved_on=approved.isoformat() if approved else None,
            days_to_approve=(approved - placed).days if approved and placed else None,
            ready_for_pickup_on=ready.isoformat() if ready else None,
            collected_on=collected.isoformat() if collected else None,
            days_to_collect=(collected - ready).days if collected and ready else None,
            days_waiting_for_pickup=(today - ready).days if status == READY and ready else None)
    return {}


def add_retailer_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = om.add_summary_figures(records) or {}
    note["scope"] = ("the orders the retailer PLACED with its supplier only; orders customers placed at the retailer are in "
                     "data.customer_orders and in list_retailer_customer_orders")
    return note


# ---- totals -------------------------------------------------------------------------------------------

def purchase_rows_named(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The partner grouping names the 'dealer' from dealer_name (the retailer itself, for a purchase); name the supplier."""
    return [{**r, "dealer_name": r.get("seller_name"), "dealer_id": r.get("seller_code")} for r in rows]

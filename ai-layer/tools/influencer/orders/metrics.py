"""What the influencer order tools return, and the figures worked out for them.

An influencer's orders (order_service /orders/influencer/order-history) are B2C: either placed on behalf of a farmer
(requester_type FARMER, ordered_by = the influencer) or the influencer's own purchases (requester_type INFLUENCER). Both are
bought from a retailer or partner (`partner_id`) and picked up in person, so the pickup figures of the farmer helpers apply
(farmer_orders_metrics.py): is_ready_for_pickup, days_waiting_for_pickup, is_collected. Reused, not copied.

What differs from the farmer portal: the row names the farmer the order was for (name and farmer code only, never the
mobile that the backend also sends as `farmer_mobile`), and `placed_for` tells the two kinds apart. For an own purchase the
backend fills the farmer fields with the influencer's own details, so they are emptied here.
Every field left out is listed in tasks/2026-12-04/influencer-orders-inforders/. Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.farmer.orders import metrics as fm
from tools.partner.orders import metrics as om

OWN = "INFLUENCER"

_LINE = ["product_name", "category", "ordered_qty", "delivered_qty", "unit_price", "discount_percent", "amount"]

EXTRA_FIELDS = ("placed_for", "farmer_id", "farmer_name", "farmer_code")

INFLUENCER_ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at", "expected_delivery_date",
    "payment_terms", "total_amount", "product_discount", "coupon_discount", "coupon_code", "points_discount",
    "total_discount", "tax_amount", "net_amount", "total_products", "total_quantity", "invoice_number",
    ("items", _LINE),
    *om.DERIVED_FIELDS, *fm.FARMER_FLAG_FIELDS, *EXTRA_FIELDS,
]

# What the scan (totals, product filter) reads: the backend's own fields plus partner_id and the farmer, before the figures.
INFLUENCER_ORDER_SCAN_FIELDS: list[Any] = [
    *[f for f in INFLUENCER_ORDER_LIST_FIELDS if f not in (*om.DERIVED_FIELDS, *fm.FARMER_FLAG_FIELDS, "placed_for", "farmer_code")],
    "requester_type", "partner_id", "farmer_code", "farmer_id", ("delivery_details", ["delivered_at", "delivered_datetime"])]

INFLUENCER_ORDER_TRACKING_FIELDS: list[Any] = fm.FARMER_ORDER_TRACKING_FIELDS


def _own(row: dict[str, Any]) -> bool:
    return str(row.get("requester_type") or "").upper() == OWN


def _who(row: dict[str, Any]) -> None:
    """placed_for, and the farmer fields (name and code only). An own purchase has no farmer. In place."""
    if _own(row):
        row.update(placed_for="self", farmer_id=None, farmer_name=None, farmer_code=None)
    else:
        row["placed_for"] = "farmer"
        row["farmer_name"] = _name(row.get("farmer_name"))


def _name(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    return text or None


def add_influencer_order_figures(rows: list[Any]) -> dict[str, Any]:
    """The farmer order figures (flags, pickup, discounts) on each order, placed_for, and this page's totals for the tool note."""
    rows[:] = [r for r in rows if isinstance(r, dict)]
    note = fm.add_farmer_order_figures(rows) or {}
    for r in rows:
        _who(r)
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals.update(placed_for_farmers=sum(r["placed_for"] == "farmer" for r in rows),
                      own_purchases=sum(r["placed_for"] == "self" for r in rows))
    return note


def add_influencer_tracking_figures(records: list[Any]) -> dict[str, Any]:
    return fm.add_farmer_tracking_figures(records)

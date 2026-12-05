"""What the farmer order, invoice and return tools return, and the figures worked out for them.

Built on the partner helpers (tools/partner/order_metrics.py, invoice_metrics.py, return_metrics.py): the flags, the
page totals and the delivery arithmetic are the same. What is different for a FARMER (order_service/router.py and
repository.py, org_type FARMER):

  * the farmer is always the BUYER and the seller is a retailer, so there is no direction; every row is a purchase
  * the order's dealer_name, farmer_name and farmer_code are the farmer's OWN name (the buyer), and farmer_mobile is the
    farmer's own phone: all left out. The seller is only a retailer id (`partner_id`, shown here as `retailer_id`); the
    list routes never name it for a farmer (only the Retailer portal gets seller_*), so the tools look the name up from
    one order per retailer (retailer_name). get-order and tracking name it in dealer_info, kept here as name and code only
  * the delivery is a PICKUP: Sales Order Created, APPROVED, Invoice, Ready for Pickup, Collected (or CANCELLED). There is
    no dispatch or transit step, so is_ready_for_pickup and days_waiting_for_pickup are added
  * a farmer pays up front and has no credit line: the invoice's credit_summary is always empty and left out
Every field left out is listed in tasks/2026-12-04/farmer-orders-frmorders/. Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.returns import metrics as rm
from tools.partner.orders.metrics import _day, _money

READY = "Ready for Pickup"
COLLECTED_STATUSES = ("Collected", "Delivered", "Order Closed")

# What the farmer sees for each status. APPROVED comes first in the real flow (the seller approves), then the retailer's
# invoice step; the backend's own `steps` list has them the other way round, so it is not used (see FO3).
STATUS_LABELS = {
    "Sales Order Created": "Request submitted", "APPROVED": "Approved by the seller", "Invoice": "Invoiced (approved by retailer)",
    "Ready for Pickup": "Ready for pickup", "Collected": "Collected", "Order Closed": "Completed", "CANCELLED": "Cancelled",
    "Dispatched": "Packed", "In Transit": "Out for delivery", "Delivered": "Delivered",
}

FARMER_FLAG_FIELDS = ("status_label", "retailer_id", "is_ready_for_pickup", "days_waiting_for_pickup", "is_collected")

# ---- orders ----------------------------------------------------------------------------------------

_LINE = ["product_name", "category", "ordered_qty", "delivered_qty", "unit_price", "discount_percent", "amount"]

FARMER_ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at", "expected_delivery_date",
    "payment_terms", "total_amount", "product_discount", "coupon_discount", "coupon_code", "points_discount",
    "total_discount", "tax_amount", "net_amount", "total_products", "total_quantity", "invoice_id", "invoice_number",
    ("items", _LINE),
    *om.DERIVED_FIELDS, *FARMER_FLAG_FIELDS,
]

# The scan (totals, filters that read every page) reads the backend's own fields only (the worked-out ones are added
# afterwards), plus partner_id for the retailer and the pickup day.
FARMER_ORDER_SCAN_FIELDS: list[Any] = [
    *[f for f in FARMER_ORDER_LIST_FIELDS if f not in (*om.DERIVED_FIELDS, *FARMER_FLAG_FIELDS)], "partner_id",
    ("delivery_details", ["delivered_at", "delivered_datetime"])]

FARMER_ORDER_DETAIL_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "order_type", "retailer_id", "retailer_name", "retailer_code",
    "pickup_warehouse", "expected_delivery_date", "payment_terms", "total_amount", "subtotal_amount",
    "product_discount", "coupon_discount", "coupon_code", "coupon_source", "points_discount", "total_discount",
    "tax_amount", "net_amount", "total_products", "total_quantity", "isShortDispatched", "invoice_id", "invoice_number",
    "closed_at", "created_at", "updated_at",
    ("invoice_details", ["invoice_date", "due_date", "invoice_type"]),
    ("delivery_details", ["delivered_at", "delivered_datetime", "delivery_status", "delivery_performance",
                          "auto_cancelled_at", "auto_cancel_reason"]),
    ("items", ["product_name", "sku_code", "category", "uom", "sales_qty", "sales_uom_name", "ordered_qty",
               "dispatched_qty", "delivered_qty", "shortage_qty", "unit_price", "discount_percent", "discount_total",
               "amount", "gst_rate", "gst_amount", "points_applied", "condition"]),
    *om.DERIVED_FIELDS, *om.DETAIL_DERIVED_FIELDS, *FARMER_FLAG_FIELDS,
]

FARMER_ORDER_TRACKING_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "is_terminal", "created_at", "updated_at", "closed_at",
    "retailer_name", "retailer_code",
    ("status_history", ["timestamp", "status", "label", "note", "days_in_status"]),
    *om.TRACKING_DERIVED_FIELDS,
    "status_label", "is_ready_for_pickup", "days_waiting_for_pickup", "approved_on", "days_to_approve",
    "ready_for_pickup_on", "collected_on", "days_to_collect",
]


def _flags(row: dict[str, Any], today) -> None:
    """The pickup figures of one order (needs order_status, partner_id, updated_at). In place."""
    status = str(row.get("order_status") or "")
    ready = status == READY
    updated = _day(row.get("updated_at"))
    row["status_label"] = STATUS_LABELS.get(status, status or None)
    row["retailer_id"] = row.get("partner_id")
    row["is_ready_for_pickup"] = ready
    row["days_waiting_for_pickup"] = (today - updated).days if ready and updated else None
    row["is_collected"] = status in COLLECTED_STATUSES


def add_farmer_order_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each order and this page's totals for the tool note: the partner figures plus the pickup and savings ones."""
    note = om.add_order_figures(rows) or {}
    today = om._today()
    orders = [r for r in rows if isinstance(r, dict)]
    for r in orders:
        _flags(r, today)
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals.update(
            ready_for_pickup=sum(1 for r in orders if r["is_ready_for_pickup"]),
            collected=sum(1 for r in orders if r["is_collected"]),
            total_discount=round(sum(_money(r.get("total_discount")) for r in orders), 2),
            coupon_discount=round(sum(_money(r.get("coupon_discount")) for r in orders), 2),
            points_discount=round(sum(_money(r.get("points_discount")) for r in orders), 2),
        )
    return note


def add_farmer_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The partner detail figures, the pickup flags, and the retailer's name (name and code only) from dealer_info."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    om.add_order_detail_figures(records)
    _flags(record, om._today())
    info = record.get("dealer_info") if isinstance(record.get("dealer_info"), dict) else {}
    warehouse = record.get("dispatch_warehouse_info") if isinstance(record.get("dispatch_warehouse_info"), dict) else {}
    record.update(retailer_name=info.get("name"), retailer_code=info.get("dealer_code"), pickup_warehouse=warehouse.get("name"))
    return {}


def _first_day(history: list[dict[str, Any]], *statuses: str):
    days = [d for d in (_day(h.get("timestamp")) for h in history if str(h.get("status")) in statuses) if d]
    return min(days) if days else None


def add_farmer_tracking_figures(records: list[Any]) -> dict[str, Any]:
    """The partner tracking figures, plus when the seller approved, when it was ready and when the farmer collected.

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
    history = [h for h in (record.get("status_history") or []) if isinstance(h, dict)]
    placed = _day(record.get("created_at"))
    approved, ready, collected = (_first_day(history, *s) for s in (("APPROVED", "Invoice"), (READY,), ("Collected",)))
    status = str(record.get("order_status") or "")
    today = om._today()
    record.update(
        retailer_name=info.get("name"), retailer_code=info.get("dealer_code"),
        status_label=STATUS_LABELS.get(status, status or None), is_ready_for_pickup=status == READY,
        approved_on=approved.isoformat() if approved else None,
        days_to_approve=(approved - placed).days if approved and placed else None,
        ready_for_pickup_on=ready.isoformat() if ready else None,
        collected_on=collected.isoformat() if collected else None,
        days_to_collect=(collected - ready).days if collected and ready else None,
        days_waiting_for_pickup=(today - ready).days if status == READY and ready else None,
    )
    record["current_label"] = STATUS_LABELS.get(status, record.get("current_label"))
    return {}


def add_farmer_summary_figures(records: list[Any]) -> dict[str, Any]:
    """The partner summary figures, with the status names worded for a farmer's pickup flow."""
    note = om.add_summary_figures(records) or {}
    note["status_names"] = {**om.SUMMARY_STATUS_NAMES, "sales_order": "Sales Order Created (request submitted)",
                            "invoice": "Invoice (the retailer has invoiced it)", "dispatch": "Dispatched (not used for pickup orders)",
                            "in_transit": "In Transit (not used for pickup orders)", "collected": "Collected by the farmer"}
    return note


# ---- invoices --------------------------------------------------------------------------------------

_INVOICE_COMMON = ["invoice_id", "invoice_number", "order_id", "order_number", "invoice_date", "due_date", "payment_terms",
                   "subtotal_amount", "discount_amount", "tax_amount", "total_amount", "paid_amount", "credited_amount",
                   "settled_amount", "balance_amount", "status", "status_label"]

FARMER_INVOICE_LIST_FIELDS: list[Any] = [*_INVOICE_COMMON, "is_overdue", "payment_method", "created_at", *pm.INVOICE_FLAG_FIELDS]

FARMER_INVOICE_DETAIL_FIELDS: list[Any] = [
    *[f for f in _INVOICE_COMMON if f != "order_id"],
    ("items", pm._ITEM_KEPT), ("payments", pm._PAYMENT_KEPT), ("credit_notes", ["credit_note_number", "amount", "applied_at"]),
    *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]

# by-order returns the list shape, with the lines and payments.
FARMER_INVOICE_BY_ORDER_FIELDS: list[Any] = [
    *FARMER_INVOICE_LIST_FIELDS[:-len(pm.INVOICE_FLAG_FIELDS)],
    ("items", ["product_name", "category", *pm._ITEM_KEPT[1:]]), ("payments", pm._PAYMENT_KEPT),
    *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]

FARMER_INVOICE_SCAN_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_number", "invoice_date", "due_date", "subtotal_amount", "discount_amount",
    "tax_amount", "total_amount", "paid_amount", "credited_amount", "settled_amount", "balance_amount", "status",
    "status_label", ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"]),
]

# For the filters that read every invoice and judge the flags here.
FARMER_INVOICE_LIST_SCAN: list[Any] = [
    *[f for f in FARMER_INVOICE_LIST_FIELDS if f not in pm.INVOICE_FLAG_FIELDS],
    ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"]),
]


def add_farmer_invoice_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_summary_figures(records)
    note["scope"] = "the farmer's own invoices only; there is no received or issued split for a farmer"
    return note


# ---- returns ---------------------------------------------------------------------------------------

_RETURN_COMMON = ["return_id", "return_number", "return_reason", "return_mode", "status", "retailer_name", "order_id",
                  "invoice_id", "total_quantity", "total_amount", "total_products", "remarks", "rejection_reason",
                  "approved_by_name", "approved_on", "created_on"]

FARMER_RETURN_LIST_FIELDS: list[Any] = [*_RETURN_COMMON, ("items", rm._ITEM_KEPT), *rm.RETURN_FLAG_FIELDS]

FARMER_RETURN_DETAIL_FIELDS: list[Any] = [
    *_RETURN_COMMON,
    ("items", ["product_name", "item_code", "category_name", "pack_size", *rm._ITEM_KEPT[2:], "remarks"]),
    ("status_history", ["status", "remarks", "changed_on"]),
    ("attachments", ["file_name", "uploaded_on"]),
    ("credit_note", ["credit_note_number", "total_amount", "status", "status_label"]),
    *rm.RETURN_FLAG_FIELDS, *rm.RETURN_DETAIL_EXTRA_FIELDS,
]

FARMER_RETURN_SCAN_FIELDS: list[Any] = [
    "return_id", "return_number", "return_reason", "return_mode", "status", "partner_name", "order_id", "total_quantity",
    "total_amount", "approved_on", "created_on",
    ("items", ["product_name", "category_name", "quantity", "total_amount", "damage_severity"]),
    ("status_history", ["status", "changed_on"]), ("attachments", ["file_name"]),
]

FARMER_RETURN_LIST_SCAN: list[Any] = [
    *[f for f in FARMER_RETURN_LIST_FIELDS if f not in (*rm.RETURN_FLAG_FIELDS, "retailer_name")], "partner_name",
    ("status_history", ["status", "changed_on"]), ("attachments", ["file_name"]),
]


def _name_retailer(rows: list[Any]) -> None:
    for r in rows:
        if isinstance(r, dict):
            r["retailer_name"] = r.get("partner_name")


def add_farmer_return_list_figures(rows: list[Any]) -> dict[str, Any]:
    _name_retailer(rows)
    return rm.add_return_list_figures(rows)


def add_farmer_return_detail_figures(records: list[Any]) -> dict[str, Any]:
    _name_retailer(records)
    return rm.add_return_detail_figures(records)

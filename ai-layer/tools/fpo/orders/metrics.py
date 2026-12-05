"""What the FPO order, invoice and indent tools return, and the figures worked out for them (FPO-O).

Built on the partner helpers (tools/partner/order_metrics.py, invoice_metrics.py, indent_metrics.py) and the retailer indent helpers:
the flags, page totals and delivery arithmetic are the same. What is different for an FPO (order_service/router.py and repository.py,
invoice_router.py, indent_service/router.py and repository.py, org_type FPO), checked field by field:

  * the FPO is always the BUYER. Orders are scoped to dealer_id = the FPO's own user_id and requester_type FPO, invoices the same,
    indents to dealer_id = the FPO's user_id and requester_type FPO. An FPO is not a seller (MANUAL_ORDER_SELLER_TYPES stops at
    Partner..Retailer), so no order of a farmer or member is ever placed AT an FPO and nothing the FPO sold appears. So there is no
    "sold" side: `direction` is always bought (orders, indents) or received (invoices), and the other party is the SUPPLIER.
  * the supplier is a Partner (a verified FPO) or a Dealer (an unverified one): order.parent_type / invoice.parent_type, and for an
    indent parent_type, parent_id, parent_name, parent_code. The order and invoice routes never name it for an FPO (seller_* is filled
    only for a Retailer / Sub-Dealer / Dealer); the indent routes do. So supplier_name, supplier_code and supplier_type are looked up
    from the order's source indent (fpo_orders_scan.py) and an invoice's supplier from its order.
  * the order's dealer_name, farmer_name, farmer_code, fpo_name, fpo_code, fpo_contact_person, farmer_mobile, contact_person_mobile
    and dealer_info are the FPO's OWN details (the buyer): left out. The same for the invoice's dealer_name, dealer_code,
    dealer_mobile, gst_number and billing_address and the indent's dealer_name, dealer_code, dealer_info and delivery_address.
  * the delivery SHIPS to the FPO (dispatch, in transit, delivered, confirmed with the FPO's own PIN, then closed). The pickup steps
    (Ready for Pickup, Collected) are refused for an FPO order, so there is no pickup figure. The backend's tracking `steps` list for
    an FPO has no APPROVED step and calls the invoice step "Approved by Retailer", so it is not used (status_history is).
  * an FPO pays on the invoice with no credit line: credit_summary is always empty, and payment_terms, territory and order_type are
    never set for an FPO order (create_from_indent copies the indent's, which create_fpo_indent_from_cart never fills).
  * an FPO indent is raised from the cart (create_fpo_indent_from_cart), with no stock check; the supplier approves, partly approves
    or sends back changed quantities (Pending Dealer Response: waiting on the FPO); the FPO may cancel until the supplier approves
    (Pending, Pending Dealer Response, Modified). Approval makes an order at once; the indent moves to Completed when every order
    from it is received in full (IndentRepository.complete_if_fulfilled).
  * get-indent shows the supplier's stock (available_qty) to an FPO (only a Retailer is spared), and parent_info and
    dispatch_warehouse_info carry another organisation's contact card: only names are kept.
Every field left out is listed in tasks/2026-12-04/fpo-orders-fpoorders/. Nothing here calls the backend.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import INDENT_FLAG_FIELDS
from tools.partner.indents.metrics import add_indent_summary_figures as _base_indent_summary
from tools.partner.orders.metrics import TRACKING_DERIVED_FIELDS, _day, _money, _person, _pct
from tools.retailer.indents.metrics import add_retailer_flags
from tools.fpo.orders.scan import TIER, put_supplier

BOUGHT = "bought"
RECEIVED = "received"
ON_THE_WAY = ("Dispatched", "In Transit")
RECEIVED_STATUSES = ("Delivered", "Order Closed", "Collected")

# Status as the FPO reads it.
LABELS = {
    "Sales Order Created": "Waiting for the supplier to approve", "APPROVED": "Approved by the supplier",
    "Invoice": "Invoiced by the supplier", "Dispatched": "Dispatched by the supplier", "In Transit": "On the way to me",
    "Delivered": "Delivered", "Order Closed": "Completed", "CANCELLED": "Cancelled",
    "Ready for Pickup": "Ready for pickup", "Collected": "Collected",
}
SUPPLIER_FIELDS = ("supplier_name", "supplier_code", "supplier_type")
ORDER_FLAG_FIELDS = ("direction", "status_label", "goods_on_the_way", "is_received", "is_waiting_for_supplier")

_LINE = ["product_name", "category", "sales_qty", "sales_uom_name", "ordered_qty", "dispatched_qty", "delivered_qty",
         "shortage_qty", "unit_price", "discount_percent", "amount"]
_MONEY = ["total_amount", "discount_amount", "coupon_discount", "points_discount", "total_discount", "tax_amount",
          "net_amount", "total_products", "total_quantity"]


def _row_list(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _label(row: dict[str, Any]) -> str | None:
    status = str(row.get("order_status") or "")
    return LABELS.get(status, status or None)


def order_flags(row: dict[str, Any]) -> None:
    status = str(row.get("order_status") or "")
    row["direction"] = BOUGHT
    row["status_label"] = _label(row)
    row["goods_on_the_way"] = status in ON_THE_WAY
    row["is_received"] = status in RECEIVED_STATUSES
    row["is_waiting_for_supplier"] = status == "Sales Order Created"
    supplier_defaults(row)


def supplier_defaults(row: dict[str, Any]) -> None:
    """Supplier fields on a row nobody named: empty name and code, and the tier from parent_type when the row carries it."""
    if "supplier_name" not in row:
        put_supplier(row, None)
    elif row.get("supplier_type") is None and row.get("parent_type"):
        row["supplier_type"] = TIER.get(str(row["parent_type"]).upper(), row["parent_type"])


# ---- orders: the list -------------------------------------------------------------------------------

FPO_ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at", "expected_delivery_date",
    "priority", "source_indent_id", *_MONEY, "isShortDispatched", "invoice_id", "invoice_number", ("items", _LINE),
    *SUPPLIER_FIELDS, *om.DERIVED_FIELDS, *ORDER_FLAG_FIELDS,
]
_NOT_RAW = (*om.DERIVED_FIELDS, *ORDER_FLAG_FIELDS, *SUPPLIER_FIELDS)
# What a scan or a first read takes from the backend: the list fields without the worked-out ones, plus what the supplier is found from.
FPO_ORDER_SCAN_FIELDS: list[Any] = [f for f in FPO_ORDER_LIST_FIELDS if f not in _NOT_RAW] + [
    "parent_type", ("delivery_details", ["delivered_at", "delivered_datetime"])]


def add_order_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Direction, status label and the received/on-the-way flags on each order, the partner flags, and the page totals (with by_supplier)."""
    orders = _row_list(rows)
    for r in orders:
        order_flags(r)
    note = om.add_order_figures(orders) or {}
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        by: dict[str, int] = {}
        for r in orders:
            k = str(r.get("supplier_name") or "Unknown")
            by[k] = by.get(k, 0) + 1
        totals["by_supplier"] = dict(sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:10])
        totals["on_the_way"] = sum(r["goods_on_the_way"] for r in orders)
        totals["waiting_for_supplier"] = sum(r["is_waiting_for_supplier"] for r in orders)
        totals["received"] = sum(r["is_received"] for r in orders)
    return note


# ---- orders: history (completed) --------------------------------------------------------------------

FPO_ORDER_HISTORY_FIELDS: list[Any] = [
    *[f for f in FPO_ORDER_LIST_FIELDS if f not in om.DERIVED_FIELDS],
    ("delivery_details", ["delivery_status", "delivery_performance"]), *om.HISTORY_DERIVED_FIELDS,
]
FPO_ORDER_HISTORY_READ_FIELDS: list[Any] = [
    *[f for f in FPO_ORDER_HISTORY_FIELDS if f not in (*om.HISTORY_DERIVED_FIELDS, *ORDER_FLAG_FIELDS, *SUPPLIER_FIELDS)],
    "parent_type", ("delivery_details", ["delivered_at", "delivered_datetime", "delivery_status", "delivery_performance"])]


def add_order_history_figures(rows: list[Any]) -> dict[str, Any]:
    orders = _row_list(rows)
    for r in orders:
        order_flags(r)
    note = om.add_history_figures(orders) or {}
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        by: dict[str, int] = {}
        for r in orders:
            k = str(r.get("supplier_name") or "Unknown")
            by[k] = by.get(k, 0) + 1
        totals["by_supplier"] = dict(sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:10])
    return note


# ---- orders: one order ------------------------------------------------------------------------------

FPO_ORDER_DETAIL_FIELDS: list[Any] = [
    "order_id", "order_number", "source_indent_id", "order_status", "priority", "expected_delivery_date",
    "total_amount", "subtotal_amount", "discount_amount", "product_discount", "coupon_discount", "coupon_code",
    "points_discount", "total_discount", "tax_amount", "net_amount", "total_products", "total_quantity", "isShortDispatched",
    "invoice_id", "invoice_number", "closed_at", "created_at", "updated_at",
    ("invoice_details", ["invoice_date", "due_date", "invoice_type", "invoice_created_at"]),
    ("dispatch_details", ["dispatch_datetime", "dispatched_from", "lr_number", "transport_partner", "vehicle_number", "dispatched_at"]),
    ("delivery_details", ["delivered_datetime", "delivered_at", "delivery_status", "delivery_performance", "received_by",
                          "auto_cancelled_at", "auto_cancel_reason"]),
    "dispatched_from_warehouse",
    ("items", ["product_name", "sku_code", "category", "uom", "sales_qty", "sales_uom_name", "ordered_qty", "dispatched_qty",
               "delivered_qty", "shortage_qty", "unit_price", "discount_percent", "discount_total", "amount", "gst_rate",
               "gst_amount", "condition"]),
    *SUPPLIER_FIELDS, *om.DERIVED_FIELDS, *om.DETAIL_DERIVED_FIELDS, *ORDER_FLAG_FIELDS,
]
FPO_ORDER_DETAIL_READ_FIELDS: list[Any] = [
    f for f in FPO_ORDER_DETAIL_FIELDS
    if (f if isinstance(f, str) else f[0]) not in (*om.DERIVED_FIELDS, *om.DETAIL_DERIVED_FIELDS, *ORDER_FLAG_FIELDS, *SUPPLIER_FIELDS,
                                                  "dispatched_from_warehouse")] + [
    "parent_type", ("dispatch_warehouse_info", ["name"])]


def add_order_detail_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in _row_list(records)), None)
    if record is None:
        return {}
    om.add_order_detail_figures([record])
    order_flags(record)
    warehouse = record.get("dispatch_warehouse_info") if isinstance(record.get("dispatch_warehouse_info"), dict) else {}
    record["dispatched_from_warehouse"] = warehouse.get("name")
    delivery = record.get("delivery_details")
    if isinstance(delivery, dict) and "received_by" in delivery:
        delivery["received_by"] = _person(delivery.get("received_by"))
    return {}


# ---- orders: summary and tracking -------------------------------------------------------------------

def add_order_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = om.add_summary_figures(records) or {}
    note["scope"] = ("the orders the FPO placed with its supplier (a Partner or Dealer) only; an FPO sells no orders, so there is "
                     "no other side. The goods ship to the FPO (dispatched, in transit, delivered), so collected stays 0")
    return note


FPO_ORDER_TRACKING_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "is_terminal", "created_at", "updated_at", "closed_at",
    ("status_history", ["timestamp", "status", "label", "note", "days_in_status"]),
    *TRACKING_DERIVED_FIELDS, *ORDER_FLAG_FIELDS, *SUPPLIER_FIELDS,
    "dispatched_on", "in_transit_on", "delivered_on", "days_to_dispatch", "days_in_transit",
]
FPO_ORDER_TRACKING_READ_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "is_terminal", "created_at", "updated_at", "closed_at",
    ("status_history", ["timestamp", "status", "label", "note"])]


def _first_day(history: list[dict[str, Any]], *statuses: str):
    days = [d for d in (_day(h.get("timestamp")) for h in history if str(h.get("status")) in statuses) if d]
    return min(days) if days else None


def add_order_tracking_figures(records: list[Any]) -> dict[str, Any]:
    """The partner tracking figures with the FPO's labels, and when each shipping step happened.

    dispatched_on / in_transit_on / delivered_on   the first history entry for that status (a day)
    days_to_dispatch       days from placing the order to dispatch
    days_in_transit        days from dispatch to delivery (or to today while it is still on the way)
    """
    record = next((r for r in _row_list(records)), None)
    if record is None:
        return {}
    history = _row_list(record.get("status_history"))
    for h in history:                 # the backend labels the invoice step "Approved by Retailer"; say what it is for an FPO
        h["label"] = LABELS.get(str(h.get("status")), h.get("label"))
    om.add_tracking_figures([record])
    order_flags(record)
    record["current_label"] = record["status_label"]
    placed = _day(record.get("created_at"))
    dispatched, transit, delivered = (_first_day(history, *s) for s in (("Dispatched",), ("In Transit",), ("Delivered", "Order Closed")))
    today = om._today()
    end = delivered or (today if record["goods_on_the_way"] else None)
    record.update(
        dispatched_on=dispatched.isoformat() if dispatched else None, in_transit_on=transit.isoformat() if transit else None,
        delivered_on=delivered.isoformat() if delivered else None,
        days_to_dispatch=(dispatched - placed).days if dispatched and placed else None,
        days_in_transit=(end - dispatched).days if dispatched and end else None)
    return {"steps_note": "the backend's own steps list is not shown: it has no Approved step and calls the invoice step 'Approved by Retailer'"}


# ---- invoices ---------------------------------------------------------------------------------------

_COMMON = ["invoice_id", "invoice_number", "order_number", "invoice_date", "due_date", "subtotal_amount", "discount_amount",
           "tax_amount", "total_amount", "paid_amount", "credited_amount", "settled_amount", "balance_amount", "status", "status_label"]
INVOICE_EXTRA = ("direction", *SUPPLIER_FIELDS)

FPO_INVOICE_LIST_FIELDS: list[Any] = [
    *_COMMON[:2], "order_id", *_COMMON[2:], "is_overdue", "payment_method", "created_at", *INVOICE_EXTRA, *pm.INVOICE_FLAG_FIELDS,
]
FPO_INVOICE_DETAIL_FIELDS: list[Any] = [
    *_COMMON, ("items", pm._ITEM_KEPT), ("payments", ["payment_date", "amount_paid", "payment_mode", "reference_number"]),
    ("credit_notes", ["credit_note_number", "amount", "applied_at"]),
    *INVOICE_EXTRA, "i_owe_this", *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]
_INV_NOT_RAW = (*pm.INVOICE_FLAG_FIELDS, *INVOICE_EXTRA)
FPO_INVOICE_SCAN_FIELDS: list[Any] = [
    *[f for f in FPO_INVOICE_LIST_FIELDS if f not in _INV_NOT_RAW], "parent_type",
    ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"])]
FPO_INVOICE_DETAIL_READ_FIELDS: list[Any] = [f for f in FPO_INVOICE_DETAIL_FIELDS if (f if isinstance(f, str) else f[0]) not in
                                             (*_INV_NOT_RAW, *pm.INVOICE_DETAIL_EXTRA_FIELDS, "i_owe_this")] + ["parent_type"]


def invoice_flags(row: dict[str, Any]) -> None:
    row["direction"] = RECEIVED
    supplier_defaults(row)


def add_invoice_list_figures(rows: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_list_figures(rows)
    invoices = _row_list(rows)
    for r in invoices:
        invoice_flags(r)
    totals = note["page_totals"]
    by: dict[str, dict[str, Any]] = {}
    for r in invoices:
        if not r.get("is_unpaid"):
            continue
        g = by.setdefault(str(r.get("supplier_name") or "Unknown"), {"invoices": 0, "outstanding": 0.0})
        g["invoices"] += 1
        g["outstanding"] = round(g["outstanding"] + _money(r.get("balance_amount")), 2)
    totals["outstanding_by_supplier"] = dict(sorted(by.items(), key=lambda kv: (-kv[1]["outstanding"], kv[0]))[:10])
    totals["direction_note"] = "every invoice here was raised to the FPO by its supplier (received): a balance is what the FPO owes"
    return note


def add_invoice_detail_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_invoice_detail_figures(records)
    record = next((r for r in _row_list(records)), None)
    if record is not None:
        invoice_flags(record)
        record["i_owe_this"] = bool(record.get("is_unpaid"))
    return {}


def add_invoice_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_summary_figures(records)
    note["scope"] = ("counts cover the invoices the FPO's suppliers raised to it (what it owes). An FPO raises no invoices and has "
                     "no credit line, so there is no credit figure")
    return note


def prepare_invoice_rows(rows: list[dict[str, Any]]) -> None:
    """Direction and supplier on each scanned invoice, and dealer_name pointed at the supplier so the partner grouping reads it."""
    for r in rows:
        invoice_flags(r)
        r["dealer_name"], r["dealer_code"] = r.get("supplier_name") or "Unknown", r.get("supplier_code")


# ---- indents ----------------------------------------------------------------------------------------

STATUSES = ("Pending", "Modified", "Pending Dealer Response", "Partially Approved", "Approved", "Rejected", "Cancelled", "Completed")
CANCELLABLE = ("Pending", "Pending Dealer Response", "Modified")
_SELF = ("dealer_id", "dealer_name", "dealer_code", "requester_type")      # the FPO itself on its own indents
FPO_INDENT_FLAG_FIELDS = (*INDENT_FLAG_FIELDS, "waiting_on_me", "can_cancel", "direction")
_ITEM_LIST = ["product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount"]
FPO_INDENT_LIST_FIELDS: list[Any] = [
    "indent_id", "status", "priority", "expected_delivery_date", "total_qty", "subtotal", "gst_total", "grand_total",
    "discount_amount", "remarks", "total_products", "sale_order_id", "order_id", "created_at", "updated_at", "approved_date",
    "rejected_date", ("items", _ITEM_LIST), *SUPPLIER_FIELDS, *FPO_INDENT_FLAG_FIELDS,
]
FPO_INDENT_SCAN_FIELDS: list[Any] = [
    f for f in FPO_INDENT_LIST_FIELDS if f not in (*FPO_INDENT_FLAG_FIELDS, *SUPPLIER_FIELDS, "remarks", "subtotal", "gst_total",
                                                  "approved_date", "rejected_date")
] + ["parent_name", "parent_code", "parent_type"]
FPO_INDENT_DETAIL_FIELDS: list[Any] = [
    f for f in FPO_INDENT_LIST_FIELDS if not isinstance(f, tuple)
] + [("items", [*_ITEM_LIST, "gst_rate", "gst_amount", "dealer_price"])]
FPO_INDENT_DETAIL_READ_FIELDS: list[Any] = [
    f for f in FPO_INDENT_DETAIL_FIELDS if (f if isinstance(f, str) else f[0]) not in (*FPO_INDENT_FLAG_FIELDS, *SUPPLIER_FIELDS)
] + ["parent_name", "parent_code", "parent_type"]
FPO_INDENT_LIST_READ_FIELDS: list[Any] = [
    f for f in FPO_INDENT_LIST_FIELDS if (f if isinstance(f, str) else f[0]) not in (*FPO_INDENT_FLAG_FIELDS, *SUPPLIER_FIELDS)
] + ["parent_name", "parent_code", "parent_type"]


def indent_flags(row: dict[str, Any], today: date) -> None:
    """The partner flags, waiting_on rewritten from the FPO's side (Supplier or Me), waiting_on_me, can_cancel and direction."""
    add_retailer_flags(row, today)
    status = str(row.get("status") or "")
    row["can_cancel"] = status in CANCELLABLE
    row["direction"] = BOUGHT
    tier = str(row.get("parent_type") or "").upper()
    row["supplier_name"], row["supplier_code"] = row.get("parent_name"), row.get("parent_code")
    row["supplier_type"] = TIER.get(tier, row.get("parent_type")) or None


def add_indent_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    indents = _row_list(rows)
    by_status: dict[str, int] = {}
    by_supplier: dict[str, int] = {}
    value = open_value = 0.0
    open_count = on_me = awaiting_order = 0
    for r in indents:
        indent_flags(r, today)
        by_status[str(r.get("status") or "Unknown")] = by_status.get(str(r.get("status") or "Unknown"), 0) + 1
        k = str(r.get("supplier_name") or "Unknown")
        by_supplier[k] = by_supplier.get(k, 0) + 1
        value += _money(r.get("grand_total"))
        if r["is_open"]:
            open_count += 1
            open_value += _money(r.get("grand_total"))
        on_me += r["waiting_on_me"]
        awaiting_order += r["awaiting_order"]
    return {"page_totals": {
        "scope": "only the indents on this page, not every match; use rows_total for the full count, or get_my_fpo_indent_totals",
        "indents": len(indents), "grand_total": round(value, 2), "open": open_count, "open_value": round(open_value, 2),
        "waiting_on_me": on_me, "approved_without_order": awaiting_order, "by_status": by_status,
        "by_supplier": dict(sorted(by_supplier.items(), key=lambda kv: (-kv[1], kv[0]))[:10])}}


def add_indent_detail_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in _row_list(records)), None)
    if record is None:
        return {}
    indent_flags(record, om._today())
    return {"stock_note": "the supplier's stock is not shown: whether the supplier can fulfil the indent is not answered here"}


def add_indent_summary_figures(records: list[Any]) -> dict[str, Any]:
    """The partner groupings named for the FPO: awaiting_supplier (Pending + Modified) and awaiting_me (Pending Dealer Response)."""
    note = _base_indent_summary(records) or {}
    record = next((r for r in _row_list(records)), None)
    if record is not None:
        record["awaiting_supplier"] = record.pop("awaiting_partner", None)
        record["awaiting_me"] = record.pop("awaiting_dealer", None)
        record["cancellable"] = sum(int(_money(record.get(k))) for k in ("pending", "pending_dealer_response", "modified"))
    note["waiting"] = ("Pending and Modified wait for the supplier (Modified: the FPO accepted the supplier's changed quantities); "
                       "Pending Dealer Response waits for the FPO (awaiting_me). The FPO can cancel an indent until the supplier "
                       "approves it (cancellable). Completed means every order from the indent was received in full")
    return note


def pct(part: float, whole: float) -> float | None:
    return _pct(part, whole)

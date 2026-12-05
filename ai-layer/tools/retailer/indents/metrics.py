"""What the retailer indent tools return, and the figures worked out for them (RET007).

A retailer is a pure requester: every indent it can see is one it raised to its supplier (a dealer or a sub-dealer, the
"parent"). The backend scopes list, summary, audit and analytics to `dealer_id = the retailer and requester_type = RETAILER`, and
get-indent to the requester or the addressed approver. Differences from the dealer module (tools/dealer/dealer_indent_metrics.py):

  - one direction only, so no direction or raised-to-me figures; the other side is called the supplier;
  - the requester fields on a row (dealer_id, dealer_name, dealer_code, requester_type) are the retailer itself, so they are dropped;
  - get-indent hides the supplier's stock from a retailer (available_qty is always empty), so there is no stock check;
  - the credit on /my-parents is the RETAILER's own credit, repeated on every supplier row.

  waiting_on       "Supplier" while Pending or Modified (the supplier has to act), "Me" for Pending Dealer Response (the supplier
                   changed the quantities and the retailer has to accept or answer), empty once decided
  waiting_on_me    the retailer has to act

The arithmetic is the partner helper's (tools/partner/indent_metrics.py). Every helper tolerates a missing or odd shape.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.dealer.indents.metrics import add_partner_product_figures
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import (INDENT_FLAG_FIELDS, PARTNER_INDENT_DETAIL_FIELDS, PARTNER_INDENT_LIST_FIELDS, add_indent_flags,
                                      add_indent_summary_figures, summarise_indents)
from tools.partner.orders.metrics import _money, _pct

STATUSES = ("Pending", "Modified", "Pending Dealer Response", "Partially Approved", "Approved", "Rejected", "Cancelled", "Completed")
_SELF = ("dealer_id", "dealer_name", "dealer_code", "requester_type")      # the retailer itself on its own rows
_SUPPLIER = ["parent_id", "parent_name", "parent_code", "parent_type"]
RETAILER_FLAG_FIELDS = (*INDENT_FLAG_FIELDS, "waiting_on_me")

_LIST = [f for f in PARTNER_INDENT_LIST_FIELDS if f not in _SELF and f not in INDENT_FLAG_FIELDS]
RETAILER_INDENT_LIST_FIELDS: list[Any] = [*_LIST, *_SUPPLIER, *RETAILER_FLAG_FIELDS]
RETAILER_SCAN_FIELDS: list[Any] = [f for f in RETAILER_INDENT_LIST_FIELDS if f not in RETAILER_FLAG_FIELDS and f not in
                                   ("remarks", "shipment_type", "split_order", "subtotal", "gst_total", "approved_date", "rejected_date")]

_ITEM_DETAIL = ["product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount",
                "gst_rate", "gst_amount", "dealer_price"]
# the retailer's own card keeps the credit figures and no contact detail
_CARD = ["dealer_code", "name", "approved_credit_limit", "outstanding_amount", "available_credit"]
RETAILER_INDENT_DETAIL_FIELDS: list[Any] = [
    *[f for f in PARTNER_INDENT_DETAIL_FIELDS if not isinstance(f, tuple) and f not in _SELF and f not in INDENT_FLAG_FIELDS
      and f not in ("lines_short_of_stock", "short_units", "can_fulfil_from_stock")],
    ("items", _ITEM_DETAIL), ("dealer_info", _CARD), ("parent_info", ["name", "dealer_code", "partner_code"]),
    ("ship_to_info", ["dealer_code", "name", "dealer_type"]), ("warehouse_info", ["name"]),
    *_SUPPLIER, *RETAILER_FLAG_FIELDS,
]


def add_retailer_flags(row: dict[str, Any], today: date) -> None:
    """The partner flags, then waiting_on rewritten from the retailer's side and waiting_on_me."""
    add_indent_flags(row, today)
    status = str(row.get("status") or "")
    acts = status == "Pending Dealer Response"
    row["waiting_on_me"] = bool(row["is_open"] and acts)
    row["waiting_on"] = ("Me" if acts else "Supplier") if row["is_open"] else None


def add_retailer_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each indent, and this page's totals for the tool note."""
    today = om._today()
    indents = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    by_status: dict[str, int] = {}
    value = open_value = 0.0
    open_count = on_me = awaiting_order = 0
    for r in indents:
        add_retailer_flags(r, today)
        by_status[str(r.get("status") or "Unknown")] = by_status.get(str(r.get("status") or "Unknown"), 0) + 1
        value += _money(r.get("grand_total"))
        if r["is_open"]:
            open_count += 1
            open_value += _money(r.get("grand_total"))
        on_me += r["waiting_on_me"]
        awaiting_order += r["awaiting_order"]
    return {"page_totals": {
        "scope": "only the indents on this page, not every match; use rows_total for the full count, or get_retailer_indent_totals",
        "indents": len(indents), "grand_total": round(value, 2), "open": open_count, "open_value": round(open_value, 2),
        "waiting_on_me": on_me, "approved_without_order": awaiting_order, "by_status": by_status}}


def add_retailer_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The flags. The supplier's stock is hidden from a retailer by the backend, so there is no stock check."""
    record = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if record is None:
        return {}
    add_retailer_flags(record, om._today())
    return {"stock_note": "the backend hides the supplier's stock from a retailer, so whether the supplier can fulfil the indent is not known"}


def add_retailer_summary_figures(records: list[Any]) -> dict[str, Any]:
    """The partner summary groupings, named for the retailer: awaiting_supplier (Pending + Modified) and awaiting_me."""
    note = add_indent_summary_figures(records)
    record = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if record is not None:
        record["awaiting_supplier"] = record.pop("awaiting_partner", None)
        record["awaiting_me"] = record.pop("awaiting_dealer", None)
    if "waiting" in note:
        note["waiting"] = ("Pending and Modified wait for the supplier (Modified: the retailer accepted the supplier's counter-offer); "
                           "Pending Dealer Response waits for the retailer (awaiting_me)")
    return note


def summarise_retailer_indents(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The partner indent totals for the retailer's indents, grouped by the supplier it raised them to (by_supplier)."""
    rows = [r for r in rows if isinstance(r, dict)]
    mapped = [{**r, "dealer_name": r.get("parent_name") or "Unknown", "dealer_code": r.get("parent_code")} for r in rows]
    s = summarise_indents(mapped, product)
    s["by_supplier"] = s.pop("by_dealer")
    op = s["open"]
    op["waiting_on_supplier"] = op.pop("waiting_on_partner")
    op["waiting_on_me"] = op.pop("waiting_on_dealer")
    if isinstance(op.get("oldest"), dict):
        op["oldest"]["supplier"] = op["oldest"].pop("dealer", None)
    for g in s["by_supplier"].get("top_by_indents", []):
        g["supplier"] = g.pop("dealer", None)
        g["supplier_code"] = g.pop("dealer_code", None)
    for key in ("most_indents", "most_value", "most_open", "most_rejected", "longest_open"):
        if isinstance(s["by_supplier"].get(key), dict):
            s["by_supplier"][key]["supplier"] = s["by_supplier"][key].pop("dealer")
    s["by_supplier"]["suppliers"] = s["by_supplier"].pop("dealers")
    return s


# ---- suppliers (the approvers) and their products ------------------------------------------------------

PARENT_FIELDS: list[Any] = ["parent_id", "parent_type", "name", "dealer_code", "city", "state", "my_credit_limit", "my_credit_available",
                            "my_credit_used", "my_credit_used_pct"]


def add_parent_figures(rows: list[Any]) -> dict[str, Any]:
    """The backend repeats the retailer's OWN credit on every supplier row (requester_*): renamed my_credit_*, plus the part used
    (limit less credit left) and its share."""
    items = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    for r in items:
        limit, left = r.get("requester_approved_credit_limit"), r.get("requester_available_credit")
        r["my_credit_limit"], r["my_credit_available"] = limit, left
        if limit is None or left is None:
            r["my_credit_used"] = r["my_credit_used_pct"] = None
        else:
            used = max(_money(limit) - _money(left), 0.0)
            r["my_credit_used"], r["my_credit_used_pct"] = round(used, 2), _pct(used, _money(limit))
    return {"credit_note": "the credit is the retailer's own limit (the same on every row), not a limit per supplier",
            "page_totals": {"suppliers": len(items)}}


PARENT_PRODUCT_FIELDS: list[Any] = ["sku_id", "sku_code", "product_name", "category", "uom", "sale_uom_name", "pack_size", "mrp",
                                    "dealer_price", "discount_percentage", "min_order_qty", "gst_percentage", "available_qty",
                                    "in_stock", "priced", "margin_pct"]


def add_parent_product_figures(rows: list[Any]) -> dict[str, Any]:
    """The dealer helper's in_stock and margin_pct (what the retailer earns selling at the MRP: (mrp - my price) / mrp), and `priced`
    (an unpriced product is listed so the retailer can ask for a price, but cannot be indented)."""
    items = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    note = add_partner_product_figures(items)
    for r in items:
        r["priced"] = r.get("dealer_price") is not None
    note["page_totals"]["unpriced"] = sum(1 for r in items if not r["priced"])
    return note

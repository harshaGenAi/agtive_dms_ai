"""What the dealer indent tools return, and the figures worked out for them (DLR004).

A dealer is on both sides of an indent: it raises indents to its partner ("raised by me") and its sub-dealers, retailers and
FPOs raise indents to it ("raised to me"). The partner helpers in tools/partner/indent_metrics.py hold the field lists and the
arithmetic; this file adds what the two directions need:

  direction        "Raised by me" (requester_type DEALER) or "Raised to me" (anyone else)
  counterparty     the other side: the partner I raised it to, or the requester who raised it to me
  waiting_on       "Me", or the other side: "Partner" (raised by me) / "Requester" (raised to me)
  waiting_on_me    I have to act. Raised to me: Pending or Modified. Raised by me: Pending Dealer Response (the partner
                   counter-offered and I have to answer)
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import (INDENT_FLAG_FIELDS, PARTNER_INDENT_DETAIL_FIELDS, PARTNER_INDENT_LIST_FIELDS, add_indent_detail_figures,
                                      add_indent_flags, summarise_indents)
from tools.partner.orders.metrics import _money, _pct

RAISED_BY_ME, RAISED_TO_ME = "Raised by me", "Raised to me"
DIRECTION_FIELDS = ("direction", "counterparty", "waiting_on_me")
# Dealer-side narrowing values of the backend's requester_type input.
DIRECTION_TO_REQUESTER = {RAISED_BY_ME: "DEALER", RAISED_TO_ME: "REQUESTED"}


def direction_of(row: dict[str, Any]) -> str:
    return RAISED_BY_ME if str(row.get("requester_type") or "").upper() == "DEALER" else RAISED_TO_ME


def add_dealer_flags(row: dict[str, Any], today: date) -> None:
    """The partner flags, then the direction figures. waiting_on is rewritten from the dealer's side."""
    add_indent_flags(row, today)
    mine = direction_of(row) == RAISED_BY_ME
    status = str(row.get("status") or "")
    acts = status == "Pending Dealer Response" if mine else status in ("Pending", "Modified")
    other = "Partner" if mine else "Requester"
    row["direction"] = direction_of(row)
    row["counterparty"] = (row.get("parent_name") if mine else row.get("dealer_name")) or None
    row["waiting_on_me"] = bool(row["is_open"] and acts)
    row["waiting_on"] = ("Me" if acts else other) if row["is_open"] else None


_LIST_EXTRA = ["parent_name", "parent_code", "parent_type"]
DEALER_INDENT_LIST_FIELDS: list[Any] = [*PARTNER_INDENT_LIST_FIELDS, *_LIST_EXTRA, *DIRECTION_FIELDS]
DEALER_SCAN_FIELDS: list[Any] = [f for f in DEALER_INDENT_LIST_FIELDS if f not in (*INDENT_FLAG_FIELDS, *DIRECTION_FIELDS)]

# Contact details (mobile, email) are left out of the requester card on purpose.
_CARD = ["dealer_code", "name", "dealer_type", "approved_credit_limit", "outstanding_amount", "available_credit"]
DEALER_INDENT_DETAIL_FIELDS: list[Any] = [
    *[f for f in PARTNER_INDENT_DETAIL_FIELDS if not (isinstance(f, tuple) and f[0] == "dealer_info")],
    *_LIST_EXTRA, ("dealer_info", _CARD), ("parent_info", ["name", "dealer_code", "partner_code"]), *DIRECTION_FIELDS,
]


def add_dealer_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each indent, and this page's totals for the tool note."""
    today = om._today()
    indents = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    by_direction = {RAISED_BY_ME: 0, RAISED_TO_ME: 0}
    value = open_value = 0.0
    open_count = on_me = awaiting_order = 0
    for r in indents:
        add_dealer_flags(r, today)
        by_status[str(r.get("status") or "Unknown")] = by_status.get(str(r.get("status") or "Unknown"), 0) + 1
        by_direction[r["direction"]] += 1
        value += _money(r.get("grand_total"))
        if r["is_open"]:
            open_count += 1
            open_value += _money(r.get("grand_total"))
        on_me += r["waiting_on_me"]
        awaiting_order += r["awaiting_order"]
    return {"page_totals": {
        "scope": "only the indents on this page, not every match; use rows_total for the full count",
        "indents": len(indents), "grand_total": round(value, 2), "open": open_count, "open_value": round(open_value, 2),
        "waiting_on_me": on_me, "approved_without_order": awaiting_order, "by_direction": by_direction, "by_status": by_status}}


def add_dealer_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The partner detail figures (stock check, lines, quantities) plus the direction figures."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_indent_detail_figures([record])
    add_dealer_flags(record, om._today())
    return {"stock_note": "available_qty on each line is the approver's stock: my partner's when I raised it, my own when it was raised to me"}


# ---- the headline counts, split by direction ----------------------------------------------------------

STATUSES = ("Pending", "Modified", "Pending Dealer Response", "Partially Approved", "Approved", "Rejected", "Cancelled", "Completed")


def direction_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts by status for each direction, from every indent read, and how many wait for me."""
    today = om._today()
    out: dict[str, Any] = {d: {"indents": 0, "value": 0.0, "by_status": {}} for d in (RAISED_BY_ME, RAISED_TO_ME)}
    on_me, oldest = 0, None
    for r in rows:
        probe = dict(r)
        add_dealer_flags(probe, today)
        d = out[probe["direction"]]
        d["indents"] += 1
        d["value"] = round(d["value"] + _money(probe.get("grand_total")), 2)
        status = str(probe.get("status") or "Unknown")
        d["by_status"][status] = d["by_status"].get(status, 0) + 1
        if probe["waiting_on_me"]:
            on_me += 1
            days = probe["days_open"] or 0
            if oldest is None or days > oldest["days_open"]:
                oldest = {"indent_id": probe.get("indent_id"), "counterparty": probe["counterparty"], "days_open": days}
    out["waiting_on_me"] = {"count": on_me, "oldest": oldest}
    return out


# ---- totals over every indent ------------------------------------------------------------------------

def summarise_dealer_indents(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The partner indent totals, once for each direction. For the indents I raised the grouping is by the partner I raised
    them to (so by_dealer reads as by partner); for those raised to me it is by who raised them."""
    mine, theirs = [], []
    for r in rows:
        if direction_of(r) == RAISED_BY_ME:
            mine.append({**r, "dealer_name": r.get("parent_name") or "Unknown", "dealer_code": r.get("parent_code")})
        else:
            theirs.append(r)
    out: dict[str, Any] = {}
    for key, part in (("raised_by_me", mine), ("raised_to_me", theirs)):
        s = summarise_indents(part, product)
        s["by_counterparty"] = s.pop("by_dealer")
        out[key] = s
    today = om._today()
    wait = []
    for r in rows:
        probe = dict(r)
        add_dealer_flags(probe, today)
        if probe["waiting_on_me"]:
            wait.append(probe)
    out["waiting_on_me"] = {"count": len(wait), "value": round(sum(_money(r.get("grand_total")) for r in wait), 2),
                            "raised_to_me": sum(1 for r in wait if r["direction"] == RAISED_TO_ME),
                            "raised_by_me": sum(1 for r in wait if r["direction"] == RAISED_BY_ME),
                            "oldest_days": max((r["days_open"] or 0 for r in wait), default=None)}
    return out


# ---- partners (credit) ---------------------------------------------------------------------------------

PARTNER_FIELDS: list[Any] = ["partner_id", "partner_code", "name", "city", "state", "approved_credit_limit", "available_credit",
                             "credit_used", "credit_used_pct"]


def add_partner_figures(rows: list[Any]) -> dict[str, Any]:
    """credit_used = limit less credit left (the backend never sends the outstanding amount here), credit_used_pct its share."""
    for r in rows:
        if not isinstance(r, dict):
            continue
        limit, left = r.get("approved_credit_limit"), r.get("available_credit")
        if limit is None or left is None:
            r["credit_used"] = r["credit_used_pct"] = None
        else:
            used = max(_money(limit) - _money(left), 0.0)
            r["credit_used"], r["credit_used_pct"] = round(used, 2), _pct(used, _money(limit))
    return {}


PARTNER_PRODUCT_FIELDS: list[Any] = ["sku_id", "sku_code", "product_name", "category", "uom", "sale_uom_name", "pack_size", "mrp", "dealer_price",
                                     "discount_percentage", "min_order_qty", "gst_percentage", "available_qty", "in_stock", "margin_pct"]


def add_partner_product_figures(rows: list[Any]) -> dict[str, Any]:
    """in_stock (the partner has stock), margin_pct (what I earn selling at the MRP: (mrp - my price) / mrp)."""
    items = [r for r in rows if isinstance(r, dict)]
    for r in items:
        qty = r.get("available_qty")
        r["in_stock"] = None if qty is None else _money(qty) > 0
        mrp, price = r.get("mrp"), r.get("dealer_price")
        r["margin_pct"] = _pct(_money(mrp) - _money(price), _money(mrp)) if mrp and price else None
    return {"page_totals": {"products": len(items), "in_stock": sum(1 for r in items if r["in_stock"]),
                            "out_of_stock": sum(1 for r in items if r["in_stock"] is False)}}


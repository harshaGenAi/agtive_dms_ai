"""What the sub-dealer indent tools return, and the figures worked out for them (SDL009).

A sub-dealer is on both sides of an indent (indent_service/repository.py `list`, `_scope_conditions`):

  Raised by me   requester_type SUB_DEALER, dealer_id = the sub-dealer; raised UP to its parent (a dealer, or a partner on an old record)
  Raised to me   requester_type RETAILER, parent_type SUB_DEALER, parent_id = the sub-dealer; raised DOWN to it by its retailers

The field lists and the arithmetic are the partner and dealer helpers' (tools/partner/indent_metrics.py,
tools/dealer/dealer_indent_metrics.py). The dealer helpers decide the direction from requester_type == "DEALER", which is wrong here, so
the direction figures are rebuilt in this file. Every helper tolerates a missing or odd shape and leaves the row alone.

  direction        "Raised by me" or "Raised to me"
  counterparty     the other side: the parent I raised it to, or the retailer who raised it to me
  waiting_on       "Me", or the other side: "Parent" (raised by me) or "Retailer" (raised to me); empty once decided
  waiting_on_me    I have to act. Raised to me: Pending or Modified. Raised by me: Pending Dealer Response (the parent counter-offered)
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.dealer.indents.metrics import (DEALER_INDENT_DETAIL_FIELDS, DEALER_INDENT_LIST_FIELDS, DEALER_SCAN_FIELDS, STATUSES,
                                            add_partner_product_figures)
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import add_indent_detail_figures, add_indent_flags, summarise_indents
from tools.partner.orders.metrics import _money, _pct
from tools.partner.support.metrics import clean_text

RAISED_BY_ME, RAISED_TO_ME = "Raised by me", "Raised to me"
# requester_type values of /indents/list-indents for a SUB_DEALER (the backend accepts only these two; any other falls back to both)
DIRECTION_TO_REQUESTER = {RAISED_BY_ME: "SUB_DEALER", RAISED_TO_ME: "RETAILER"}
# the requester's own id is an internal key: the name and code say who it is, so it is left out
SD_INDENT_LIST_FIELDS: list[Any] = [f for f in DEALER_INDENT_LIST_FIELDS if f != "dealer_id"]
SD_SCAN_FIELDS: list[Any] = [f for f in DEALER_SCAN_FIELDS if f != "dealer_id"]
SD_INDENT_DETAIL_FIELDS: list[Any] = [f for f in DEALER_INDENT_DETAIL_FIELDS if f != "dealer_id"]
STATUS_CHOICES = STATUSES
REMARK_LIMIT = 300


def direction_of(row: dict[str, Any]) -> str:
    return RAISED_BY_ME if str(row.get("requester_type") or "").upper() == "SUB_DEALER" else RAISED_TO_ME


def _sane(row: dict[str, Any]) -> None:
    """The partner helpers read `items` as a list of lines; an odd reply (a number, text) becomes no lines instead of raising."""
    if not isinstance(row.get("items"), list):
        row["items"] = []


def add_sd_flags(row: dict[str, Any], today: date) -> None:
    """The partner flags, then the direction figures. waiting_on is rewritten from the sub-dealer's side."""
    _sane(row)
    add_indent_flags(row, today)
    mine = direction_of(row) == RAISED_BY_ME
    status = str(row.get("status") or "")
    acts = status == "Pending Dealer Response" if mine else status in ("Pending", "Modified")
    other = "Parent" if mine else "Retailer"
    row["direction"] = direction_of(row)
    row["counterparty"] = (row.get("parent_name") if mine else row.get("dealer_name")) or None
    row["waiting_on_me"] = bool(row["is_open"] and acts)
    row["waiting_on"] = ("Me" if acts else other) if row["is_open"] else None


def _mask_remarks(row: dict[str, Any]) -> None:
    """remarks is free text and can hold a phone number or an email: mask it and cut it."""
    if row.get("remarks"):
        row["remarks"], _ = clean_text(row["remarks"], REMARK_LIMIT)


def _dicts(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def add_sd_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each indent, and this page's totals for the tool note."""
    today = om._today()
    indents = _dicts(rows)
    by_status: dict[str, int] = {}
    by_direction = {RAISED_BY_ME: 0, RAISED_TO_ME: 0}
    value = open_value = 0.0
    open_count = on_me = awaiting_order = 0
    for r in indents:
        add_sd_flags(r, today)
        _mask_remarks(r)
        key = str(r.get("status") or "Unknown")
        by_status[key] = by_status.get(key, 0) + 1
        by_direction[r["direction"]] += 1
        value += _money(r.get("grand_total"))
        if r["is_open"]:
            open_count += 1
            open_value += _money(r.get("grand_total"))
        on_me += r["waiting_on_me"]
        awaiting_order += r["awaiting_order"]
    return {"page_totals": {
        "scope": "only the indents on this page, not every match; use rows_total for the full count, or get_sub_dealer_indent_totals",
        "indents": len(indents), "grand_total": round(value, 2), "open": open_count, "open_value": round(open_value, 2),
        "waiting_on_me": on_me, "approved_without_order": awaiting_order, "by_direction": by_direction, "by_status": by_status}}


def add_sd_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The partner detail figures (lines, quantities, stock check) plus the direction figures."""
    record = next(iter(_dicts(records)), None)
    if record is None:
        return {}
    _sane(record)
    add_indent_detail_figures([record])
    add_sd_flags(record, om._today())
    _mask_remarks(record)
    return {"stock_note": "available_qty on each line is the approver's stock: my parent's when I raised it, my own when a retailer raised it to me"}


# ---- the headline counts, split by direction ----------------------------------------------------------

def direction_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts by status for each direction, from every indent read, and how many wait for me."""
    today = om._today()
    out: dict[str, Any] = {d: {"indents": 0, "value": 0.0, "by_status": {}} for d in (RAISED_BY_ME, RAISED_TO_ME)}
    on_me, oldest = 0, None
    for r in _dicts(rows):
        probe = dict(r)
        add_sd_flags(probe, today)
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

def summarise_sd_indents(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The partner indent totals, once for each direction. For the indents I raised the grouping is by the parent I raised them to
    (by_dealer reads as by parent); for those raised to me it is by the retailer who raised them."""
    mine, theirs = [], []
    for r in _dicts(rows):
        _sane(r)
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
    for r in _dicts(rows):
        probe = dict(r)
        add_sd_flags(probe, today)
        if probe["waiting_on_me"]:
            wait.append(probe)
    out["waiting_on_me"] = {"count": len(wait), "value": round(sum(_money(r.get("grand_total")) for r in wait), 2),
                            "raised_to_me": sum(1 for r in wait if r["direction"] == RAISED_TO_ME),
                            "raised_by_me": sum(1 for r in wait if r["direction"] == RAISED_BY_ME),
                            "oldest_days": max((r["days_open"] or 0 for r in wait), default=None)}
    return out


# ---- the audit log -------------------------------------------------------------------------------------

def mask_audit_text(rows: list[Any]) -> None:
    """The audit description is free text (it carries the reject reason): mask and cut it after the figures were read from it."""
    for r in _dicts(rows):
        if r.get("description"):
            r["description"], _ = clean_text(r["description"], 300)
        if r.get("reject_reason"):
            r["reject_reason"], _ = clean_text(r["reject_reason"], 300)


# ---- parents (the approvers) and their products --------------------------------------------------------

PARENT_FIELDS: list[Any] = ["parent_id", "parent_type", "name", "dealer_code", "city", "state", "my_credit_limit", "my_credit_available",
                            "my_credit_used", "my_credit_used_pct"]


def add_parent_figures(rows: list[Any]) -> dict[str, Any]:
    """The backend repeats the sub-dealer's OWN credit on every parent row (requester_*): renamed my_credit_*, plus the part used
    (limit less credit left) and its share. The credit is one limit for the sub-dealer, not a limit per parent."""
    items = _dicts(rows)
    for r in items:
        limit, left = r.get("requester_approved_credit_limit"), r.get("requester_available_credit")
        r["my_credit_limit"], r["my_credit_available"] = limit, left
        if limit is None or left is None:
            r["my_credit_used"] = r["my_credit_used_pct"] = None
        else:
            used = max(_money(limit) - _money(left), 0.0)
            r["my_credit_used"], r["my_credit_used_pct"] = round(used, 2), _pct(used, _money(limit))
    return {"credit_note": "the credit is the sub-dealer's own limit (the same on every row), not a limit per parent",
            "page_totals": {"parents": len(items)}}


PARENT_PRODUCT_FIELDS: list[Any] = ["sku_id", "sku_code", "product_name", "category", "uom", "sale_uom_name", "pack_size", "mrp",
                                    "dealer_price", "discount_percentage", "min_order_qty", "gst_percentage", "available_qty",
                                    "in_stock", "priced", "margin_pct"]


def add_parent_product_figures(rows: list[Any]) -> dict[str, Any]:
    """in_stock and margin_pct (what the sub-dealer earns selling at the MRP: (mrp - my price) / mrp), and `priced` (an unpriced
    product is listed so the sub-dealer can ask for a price, but cannot be indented)."""
    items = _dicts(rows)
    note = add_partner_product_figures(items)
    for r in items:
        r["priced"] = r.get("dealer_price") is not None
    note["page_totals"]["unpriced"] = sum(1 for r in items if not r["priced"])
    return note

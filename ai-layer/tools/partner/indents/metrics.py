"""What the partner indent tools return, and the figures worked out for them (PRT005, indents).

Same idea as order_metrics.py and invoice_metrics.py: the backend sends many fields per indent, so each tool keeps the
ones a question needs and adds a few ready-made ones. Every field left out is listed in
tasks/2026-12-01/partner-indent-stock-prt005/, so it can be added back when it is really needed.

Words used here:
  open          not yet decided: Pending, Pending Dealer Response, Modified or Draft
  decided       Approved, Partially Approved, Rejected, Cancelled or Completed
  waiting on    Pending and Modified wait for the partner (Modified is a dealer who accepted the partner's counter-offer);
                Pending Dealer Response waits for the dealer
  today         the India calendar day
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

APPROVED_STATUSES = ("Approved", "Partially Approved", "Completed")
DECIDED_STATUSES = (*APPROVED_STATUSES, "Rejected", "Cancelled")
PARTNER_WAITING = ("Pending", "Modified")
STATUS_KEYS = {"pending": "Pending", "partially_approved": "Partially Approved", "pending_dealer_response": "Pending Dealer Response",
               "approved": "Approved", "rejected": "Rejected", "modified": "Modified", "cancelled": "Cancelled", "completed": "Completed"}
AGING_BUCKETS = ("0-7 Days", "7-15 Days", "15-30 Days", "30+ Days")      # the backend's own names for pending indent aging

INDENT_FLAG_FIELDS = ("is_open", "waiting_on", "days_open", "days_since_update", "days_to_decide", "order_raised", "awaiting_order",
                      "is_past_expected_date", "qty_requested", "qty_approved", "approved_qty_pct")
INDENT_DETAIL_EXTRA_FIELDS = ("lines_short_of_stock", "short_units", "can_fulfil_from_stock")

_ITEM_LIST = ["product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount"]
_ITEM_DETAIL = [*_ITEM_LIST, "gst_rate", "gst_amount", "dealer_price", "available_qty"]


def is_open(status: Any) -> bool:
    return str(status or "") not in DECIDED_STATUSES


def aging_bucket(days: int) -> str:
    if days < 7:
        return AGING_BUCKETS[0]
    if days < 15:
        return AGING_BUCKETS[1]
    if days < 30:
        return AGING_BUCKETS[2]
    return AGING_BUCKETS[3]


def add_indent_flags(row: dict[str, Any], today: date) -> None:
    """The INDENT_FLAG_FIELDS of one indent, set in place.

    is_open               not yet decided
    waiting_on            Partner, Dealer, or empty once it is decided
    days_open             days since it was raised (open indents only)
    days_since_update     days since it last changed
    days_to_decide        days from raised to its last change, for approved or rejected indents (the last change is the
                          decision unless the indent moved on, so this is approximate for Completed ones)
    order_raised          an order was created from it
    awaiting_order        approved (fully or partly) and no order yet
    is_past_expected_date open and past the expected delivery date
    qty_requested/approved  sums over the lines; approved_qty_pct is the second as a share of the first
    """
    status = str(row.get("status") or "")
    opened = is_open(status)
    created, updated, expected = _day(row.get("created_at")), _day(row.get("updated_at")), _day(row.get("expected_delivery_date"))
    items = [i for i in (row.get("items") or []) if isinstance(i, dict)]
    requested = sum(_money(i.get("requested_qty")) for i in items)
    approved = sum(_money(i.get("approved_qty")) for i in items)
    has_order = bool(row.get("sale_order_id") or row.get("order_id"))
    approvedish = status in APPROVED_STATUSES
    row.update(
        is_open=opened,
        waiting_on="Partner" if status in PARTNER_WAITING else ("Dealer" if status == "Pending Dealer Response" else None),
        days_open=(today - created).days if opened and created else None,
        days_since_update=(today - updated).days if updated else None,
        days_to_decide=(updated - created).days if updated and created and status in (*APPROVED_STATUSES[:2], "Rejected") else None,
        order_raised=has_order, awaiting_order=bool(approvedish and not has_order),
        is_past_expected_date=bool(opened and expected and expected < today),
        qty_requested=round(requested, 3), qty_approved=round(approved, 3),
        approved_qty_pct=_pct(approved, requested) if approvedish and requested else None,
    )


# ---- get_indent_summary ----------------------------------------------------------------------------

def add_indent_summary_figures(records: list[Any]) -> dict[str, Any]:
    """Groupings the backend's nine counts leave for the model to work out.

    awaiting_partner      Pending + Modified: the partner has to act
    awaiting_dealer       Pending Dealer Response: the dealer has to act
    open_indents          awaiting_partner + awaiting_dealer
    approved_total        Approved + Partially Approved + Completed
    decided               approved_total + Rejected
    approval_rate_pct     approved_total as a share of decided (cancelled indents are not decisions)
    rejection_rate_pct    Rejected as a share of decided
    not_in_a_bucket       total less the nine counts: indents in a status the summary has no count for (a Draft, say)
    status_share_pct      each of the nine counts as a share of total
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    count = lambda k: int(_money(record.get(k)))
    total = count("total")
    approved = count("approved") + count("partially_approved") + count("completed")
    decided = approved + count("rejected")
    record.update(
        awaiting_partner=count("pending") + count("modified"), awaiting_dealer=count("pending_dealer_response"),
        open_indents=count("pending") + count("modified") + count("pending_dealer_response"),
        approved_total=approved, decided=decided,
        approval_rate_pct=_pct(approved, decided), rejection_rate_pct=_pct(count("rejected"), decided),
        not_in_a_bucket=max(total - sum(count(k) for k in STATUS_KEYS), 0),
        status_share_pct={k: _pct(count(k), total) for k in STATUS_KEYS},
    )
    return {"status_names": STATUS_KEYS,
            "waiting": "Pending and Modified wait for the partner (Modified: the dealer accepted the partner's counter-offer); "
                       "Pending Dealer Response waits for the dealer"}


# ---- list_indents ----------------------------------------------------------------------------------

PARTNER_INDENT_LIST_FIELDS: list[Any] = [
    "indent_id", "dealer_id", "dealer_name", "dealer_code", "requester_type", "status", "priority", "expected_delivery_date",
    "territory", "total_qty", "subtotal", "gst_total", "grand_total", "discount_amount", "shipment_type", "split_order", "remarks",
    "total_products", "sale_order_id", "order_id", "created_at", "updated_at", "approved_date", "rejected_date",
    ("items", _ITEM_LIST),
    *INDENT_FLAG_FIELDS,
]


def add_indent_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each indent, and this page's totals for the tool note."""
    today = om._today()
    indents = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    by_priority: dict[str, int] = {}
    total = open_value = 0.0
    open_count = awaiting_order = 0
    for row in indents:
        add_indent_flags(row, today)
        by_status[str(row.get("status") or "Unknown")] = by_status.get(str(row.get("status") or "Unknown"), 0) + 1
        by_priority[str(row.get("priority") or "Not set")] = by_priority.get(str(row.get("priority") or "Not set"), 0) + 1
        total += _money(row.get("grand_total"))
        if row["is_open"]:
            open_count += 1
            open_value += _money(row.get("grand_total"))
        awaiting_order += row["awaiting_order"]
    return {"page_totals": {
        "scope": "only the indents on this page, not every match; use rows_total for the full count",
        "indents": len(indents), "grand_total": round(total, 2), "open": open_count, "open_value": round(open_value, 2),
        "approved_without_order": awaiting_order, "by_status": by_status, "by_priority": by_priority,
    }}


# ---- get_indent ------------------------------------------------------------------------------------

PARTNER_INDENT_DETAIL_FIELDS: list[Any] = [
    "indent_id", "dealer_id", "dealer_name", "dealer_code", "requester_type", "status", "priority", "expected_delivery_date",
    "territory", "total_qty", "subtotal", "gst_total", "grand_total", "discount_amount", "shipment_type", "split_order", "remarks",
    "total_products", "sale_order_id", "order_id", "created_at", "updated_at", "approved_date", "rejected_date",
    ("items", _ITEM_DETAIL),
    ("dealer_info", ["dealer_code", "name", "dealer_type", "contact_person", "mobile", "email", "approved_credit_limit",
                     "outstanding_amount", "available_credit"]),
    ("ship_to_info", ["dealer_code", "name", "dealer_type"]),
    ("warehouse_info", ["name", "location_id"]),
    *INDENT_FLAG_FIELDS, *INDENT_DETAIL_EXTRA_FIELDS,
]


def add_indent_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The flags, and a check of the approver's stock against what the lines ask for.

    lines_short_of_stock   lines whose available_qty (the parent's stock) is below the requested quantity
    short_units            how many units are missing across those lines
    can_fulfil_from_stock  every line is covered; empty when the stock figures are missing
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_indent_flags(record, om._today())
    items = [i for i in (record.get("items") or []) if isinstance(i, dict)]
    known = [i for i in items if i.get("available_qty") is not None]
    short = [i for i in known if _money(i.get("available_qty")) < _money(i.get("requested_qty"))]
    record.update(
        lines_short_of_stock=len(short) if known else None,
        short_units=round(sum(_money(i.get("requested_qty")) - _money(i.get("available_qty")) for i in short), 3) if known else None,
        can_fulfil_from_stock=(not short) if known else None,
    )
    return {}


# ---- analytics, built here (the backend route is for dealers, sub-dealers and retailers only) ----------

_TOP_DEALERS = 10
_TOP_PRODUCTS = 15

# Every field a scan needs from each indent.
INDENT_SCAN_FIELDS: list[Any] = [
    "indent_id", "dealer_id", "dealer_name", "dealer_code", "status", "priority", "expected_delivery_date", "territory", "total_qty",
    "grand_total", "discount_amount", "sale_order_id", "order_id", "created_at", "updated_at",
    ("items", ["product_name", "category", "requested_qty", "approved_qty", "total_amount"]),
]


def summarise_indents(rows: list[dict[str, Any]], product: str | None = None, today: date | None = None) -> dict[str, Any]:
    """Everything the indent analytics tool reports for one set of indents."""
    today = today or om._today()
    flagged = []
    for r in rows:
        probe = dict(r)
        add_indent_flags(probe, today)
        flagged.append(probe)

    by_status: dict[str, dict[str, Any]] = {}
    by_month: dict[str, dict[str, Any]] = {}
    groups: dict[str, dict[str, Any]] = {}
    aging = {b: 0 for b in AGING_BUCKETS}
    to_decide: list[int] = []
    products: dict[str, dict[str, Any]] = {}
    oldest = None
    for r in flagged:
        status = str(r.get("status") or "Unknown")
        s = by_status.setdefault(status, {"count": 0, "value": 0.0})
        s["count"] += 1
        s["value"] = round(s["value"] + _money(r.get("grand_total")), 2)
        created = _day(r.get("created_at"))
        key = created.strftime("%Y-%m") if created else "unknown"
        m = by_month.setdefault(key, {"month": key, "indents": 0, "value": 0.0, "approved": 0, "rejected": 0})
        m["indents"] += 1
        m["value"] = round(m["value"] + _money(r.get("grand_total")), 2)
        m["approved"] += status in APPROVED_STATUSES
        m["rejected"] += status == "Rejected"
        name = str(r.get("dealer_name") or "Unknown")
        g = groups.setdefault(name, {"dealer": name, "dealer_code": r.get("dealer_code"), "indents": 0, "value": 0.0, "open": 0,
                                     "approved": 0, "rejected": 0, "oldest_open_days": None})
        g["indents"] += 1
        g["value"] = round(g["value"] + _money(r.get("grand_total")), 2)
        g["approved"] += status in APPROVED_STATUSES
        g["rejected"] += status == "Rejected"
        if r["is_open"]:
            g["open"] += 1
            g["oldest_open_days"] = max(g["oldest_open_days"] or 0, r["days_open"] or 0)
            aging[aging_bucket(r["days_open"] or 0)] += 1
            if oldest is None or (r["days_open"] or 0) > oldest["days_open"]:
                oldest = {"indent_id": r.get("indent_id"), "dealer": name, "days_open": r["days_open"] or 0}
        if r["days_to_decide"] is not None:
            to_decide.append(r["days_to_decide"])
        for it in r.get("items") or []:
            if not isinstance(it, dict):
                continue
            pname = str(it.get("product_name") or "Unknown")
            p = products.setdefault(pname, {"product": pname, "requested_qty": 0.0, "approved_qty": 0.0, "value": 0.0, "indents": 0})
            p["requested_qty"] = round(p["requested_qty"] + _money(it.get("requested_qty")), 3)
            p["approved_qty"] = round(p["approved_qty"] + _money(it.get("approved_qty")), 3)
            p["value"] = round(p["value"] + _money(it.get("total_amount")), 2)
            p["indents"] += 1

    approved_total = sum(1 for r in flagged if str(r.get("status")) in APPROVED_STATUSES)
    rejected = sum(1 for r in flagged if str(r.get("status")) == "Rejected")
    value = sum(_money(r.get("grand_total")) for r in flagged)
    open_rows = [r for r in flagged if r["is_open"]]
    awaiting = [r for r in flagged if r["awaiting_order"]]
    ranked_products = sorted(products.values(), key=lambda p: (-p["requested_qty"], p["product"]))
    ranked_dealers = sorted(groups.values(), key=lambda g: (-g["indents"], g["dealer"]))

    def most(key: str) -> dict[str, Any] | None:
        best = max(groups.values(), key=lambda g: (g[key] or 0, g["indents"]), default=None)
        return {"dealer": best["dealer"], key: best[key]} if best and best[key] else None

    out = {
        "indents": {
            "count": len(flagged), "value": round(value, 2), "avg_value": round(value / len(flagged), 2) if flagged else None,
            "requested_qty": round(sum(_money(r.get("total_qty")) for r in flagged), 3),
            "approval_rate_pct": _pct(approved_total, approved_total + rejected), "rejection_rate_pct": _pct(rejected, approved_total + rejected),
            "avg_days_to_decide": round(sum(to_decide) / len(to_decide), 1) if to_decide else None,
        },
        "open": {"count": len(open_rows), "value": round(sum(_money(r.get("grand_total")) for r in open_rows), 2),
                 "waiting_on_partner": sum(1 for r in open_rows if r["waiting_on"] == "Partner"),
                 "waiting_on_dealer": sum(1 for r in open_rows if r["waiting_on"] == "Dealer"),
                 "past_expected_date": sum(1 for r in open_rows if r["is_past_expected_date"]), "oldest": oldest},
        "approved_without_order": {"count": len(awaiting), "value": round(sum(_money(r.get("grand_total")) for r in awaiting), 2)},
        "pending_aging": [{"bucket": b, "count": aging[b]} for b in AGING_BUCKETS],
        "by_status": by_status, "by_month": [by_month[k] for k in sorted(by_month)],
        "by_dealer": {"dealers": len(groups), "top_by_indents": ranked_dealers[:_TOP_DEALERS], "most_indents": most("indents"),
                      "most_value": most("value"), "most_open": most("open"), "most_rejected": most("rejected"),
                      "longest_open": most("oldest_open_days")},
        "by_product": {"products": len(products), "top_by_requested_qty": ranked_products[:_TOP_PRODUCTS]},
    }
    if product:
        needle = product.strip().lower()
        out["by_product"]["matching"] = [p for p in ranked_products if needle in p["product"].lower()]
    return out


def compare(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How one period moved against another. A change is empty, not 0, when the earlier value is zero."""
    def move(now: Any, before: Any) -> dict[str, Any]:
        change = None if not before or now is None else round((now - before) * 100 / before, 1)
        return {"now": now, "before": before, "change_pct": change}

    return {"indents": move(current["indents"]["count"], earlier["indents"]["count"]),
            "value": move(current["indents"]["value"], earlier["indents"]["value"]),
            "open": move(current["open"]["count"], earlier["open"]["count"]),
            "approval_rate_pct": move(current["indents"]["approval_rate_pct"], earlier["indents"]["approval_rate_pct"])}


# ---- the indent audit log --------------------------------------------------------------------------

_INDENT_NUMBER = re.compile(r"\bIND-\d{4}-\d+\b", re.IGNORECASE)
_REASON = re.compile(r"\s-\sreason:\s*(.+)$", re.IGNORECASE | re.DOTALL)

INDENT_AUDIT_FIELDS: list[Any] = [
    "log_id", "entity_id", "action", "action_label", "description", "performed_by", "performed_by_role", "created_at",
    "indent_number", "reject_reason", "created_on", "days_ago",
]


def add_indent_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """The indent number, the rejection reason and the date on each entry, and this page's counts for the note.

    indent_number    read from the entry (its entity_id is the indent id, which is already readable)
    reject_reason    the reason a rejection was given, read from the description
    created_on       the day it happened (India date), days_ago how long ago
    """
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    indents: set[str] = set()
    for row in entries:
        happened = _day(row.get("created_at"))
        text = str(row.get("description") or "")
        match = _INDENT_NUMBER.search(str(row.get("entity_id") or "")) or _INDENT_NUMBER.search(text)
        reason = _REASON.search(text) if str(row.get("action")) == "REJECT" else None
        row["performed_by"] = _person(row.get("performed_by")) or "-"
        row["indent_number"] = match.group(0).upper() if match else None
        row["reject_reason"] = reason.group(1).strip() if reason else None
        row["created_on"] = happened.isoformat() if happened else None
        row["days_ago"] = (today - happened).days if happened else None
        if row["indent_number"]:
            indents.add(row["indent_number"])
        for counts, key in ((by_action, row.get("action_label") or row.get("action")),
                            (by_person, None if row["performed_by"] == "-" else row["performed_by"])):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "indents_touched": len(indents), "by_action": _top(by_action), "by_person": _top(by_person),
    }}

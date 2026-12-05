"""What the partner purchase-return tools return, and the figures worked out for them (PRT008).

Same idea as order_metrics.py and invoice_metrics.py: the backend sends 38 fields per return (with the whole status history
and every attachment), so each tool keeps the fields a question needs and adds a few ready-made ones. Every field a tool
leaves out is listed in tasks/2026-12-01/partner-returns-prt008/, so it can be added back when it is really needed.

Rules used here:
  waiting      status SUBMITTED: raised by a dealer, not yet approved or rejected
  open         DRAFT, SUBMITTED or APPROVED (not yet completed, rejected or cancelled)
  counted      SUBMITTED, APPROVED or COMPLETED. A DRAFT is not yet a return, a REJECTED or CANCELLED one never went
               through; totals count only the first three and report the rest apart
  today        the India calendar day
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

COUNTED = ("SUBMITTED", "APPROVED", "COMPLETED")
_OPEN = ("DRAFT", "SUBMITTED", "APPROVED")
_SEVERITY = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

# ---- one return -------------------------------------------------------------------------------------

RETURN_FLAG_FIELDS = ("is_open", "is_waiting_for_decision", "days_since_raised", "days_waiting", "decision", "decided_on",
                      "days_to_decision", "item_count", "attachment_count", "has_evidence")
RETURN_DETAIL_EXTRA_FIELDS = ("submitted_on", "current_status_since", "days_in_current_status", "highest_damage_severity",
                              "damage_types", "batch_count", "has_credit_note")

_ITEM_KEPT = ["product_name", "category_name", "batch_number", "expiry_date", "quantity", "unit_price", "total_amount",
              "damage_type", "damage_severity"]

PARTNER_RETURN_LIST_FIELDS: list[Any] = [
    "return_id", "return_number", "return_reason", "return_mode", "status", "requester_type", "dealer_name", "dealer_code",
    "dealer_type", "order_id", "invoice_id", "total_quantity", "total_amount", "total_products", "remarks", "rejection_reason",
    "approved_by_name", "approved_on", "created_by_name", "created_on",
    ("items", _ITEM_KEPT),
    *RETURN_FLAG_FIELDS,
]

PARTNER_RETURN_DETAIL_FIELDS: list[Any] = [
    "return_id", "return_number", "return_reason", "return_mode", "status", "requester_type", "dealer_name", "dealer_code",
    "dealer_type", "order_id", "invoice_id", "total_quantity", "total_amount", "total_products", "remarks", "rejection_reason",
    "approved_by_name", "approved_on", "created_by_name", "created_on",
    ("items", ["product_name", "item_code", "category_name", "pack_size", *_ITEM_KEPT[2:], "remarks"]),
    ("status_history", ["status", "remarks", "changed_by_name", "changed_on"]),
    ("attachments", ["file_name", "uploaded_by_name", "uploaded_on"]),
    ("credit_note", ["credit_note_number", "total_amount", "status", "status_label"]),
    *RETURN_FLAG_FIELDS, *RETURN_DETAIL_EXTRA_FIELDS,
]


def _list_of(row: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [x for x in (row.get(key) or []) if isinstance(x, dict)]


def _history_day(history: list[dict[str, Any]], status: str):
    """When the return last reached `status`, from its status history."""
    days = [_day(h.get("changed_on")) for h in history if str(h.get("status")) == status]
    days = [d for d in days if d]
    return max(days) if days else None


def add_return_flags(row: dict[str, Any], today) -> None:
    """The RETURN_FLAG_FIELDS of one return, set in place. Needs status, created_on, approved_on, status_history, items and
    attachments.

    is_open / is_waiting_for_decision   not completed, rejected or cancelled / status SUBMITTED
    days_since_raised                   days since it was submitted (created, for a return with no history)
    days_waiting                        the same, for returns still waiting for a decision
    decision / decided_on               APPROVED or REJECTED, and the day (empty while waiting)
    days_to_decision                    submitted to approved or rejected
    item_count, attachment_count, has_evidence
    """
    status = str(row.get("status") or "")
    history = _list_of(row, "status_history")
    created = _day(row.get("created_on"))
    submitted = _history_day(history, "SUBMITTED") or created
    decision = "APPROVED" if status in ("APPROVED", "COMPLETED") else "REJECTED" if status == "REJECTED" else None
    decided = None
    if decision == "APPROVED":
        decided = _day(row.get("approved_on")) or _history_day(history, "APPROVED")
    elif decision == "REJECTED":
        decided = _history_day(history, "REJECTED")
    waiting = status == "SUBMITTED"
    attachments = _list_of(row, "attachments")
    row.update(
        is_open=status in _OPEN, is_waiting_for_decision=waiting,
        days_since_raised=(today - submitted).days if submitted else None,
        days_waiting=(today - submitted).days if waiting and submitted else None,
        decision=decision, decided_on=decided.isoformat() if decided else None,
        days_to_decision=(decided - submitted).days if decided and submitted else None,
        item_count=len(_list_of(row, "items")), attachment_count=len(attachments), has_evidence=bool(attachments),
    )


def _by(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = out.setdefault(str(r.get(key) or "Unknown"), {"returns": 0, "value": 0.0})
        g["returns"] += 1
        g["value"] = round(g["value"] + _money(r.get("total_amount")), 2)
    return out


def add_return_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each return, and this page's totals for the tool note."""
    today = om._today()
    returns = [r for r in rows if isinstance(r, dict)]
    for r in returns:
        add_return_flags(r, today)
    waiting = [r for r in returns if r["is_waiting_for_decision"]]
    return {"page_totals": {
        "scope": "only the returns on this page, not every match; use rows_total for the full count",
        "returns": len(returns), "units": round(sum(_money(r.get("total_quantity")) for r in returns), 2),
        "value": round(sum(_money(r.get("total_amount")) for r in returns), 2),
        "waiting_for_decision": len(waiting), "waiting_value": round(sum(_money(r.get("total_amount")) for r in waiting), 2),
        "oldest_waiting_days": max((r["days_waiting"] for r in waiting if r["days_waiting"] is not None), default=None),
        "by_status": _by(returns, "status"), "by_reason": _by(returns, "return_reason"),
    }}


def add_return_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Flags plus the history and item figures on one return.

    submitted_on, current_status_since, days_in_current_status   from the status history
    highest_damage_severity (LOW to CRITICAL), damage_types, batch_count   from the items
    has_credit_note   a credit note is already tied to the return
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    today = om._today()
    add_return_flags(record, today)
    history = _list_of(record, "status_history")
    stamps = [d for d in (_day(h.get("changed_on")) for h in history) if d]
    since = max(stamps) if stamps else _day(record.get("created_on"))
    submitted = _history_day(history, "SUBMITTED") or _day(record.get("created_on"))
    items = _list_of(record, "items")
    severities = [str(i.get("damage_severity")).upper() for i in items if i.get("damage_severity")]
    record.update(
        submitted_on=submitted.isoformat() if submitted else None,
        current_status_since=since.isoformat() if since else None,
        days_in_current_status=(today - since).days if since else None,
        highest_damage_severity=max(severities, key=lambda s: _SEVERITY.index(s) if s in _SEVERITY else -1) if severities else None,
        damage_types=sorted({str(i["damage_type"]) for i in items if i.get("damage_type")}),
        batch_count=len({str(i["batch_number"]) for i in items if i.get("batch_number")}),
        has_credit_note=isinstance(record.get("credit_note"), dict),
    )
    return {}


# ---- the audit trail -------------------------------------------------------------------------------------

_ACTION_LABELS = {
    "SAVED_DRAFT": "Saved as draft", "SUBMITTED": "Submitted", "APPROVED": "Approved", "REJECTED": "Rejected",
    "COMPLETED": "Completed", "ATTACHMENT_UPLOADED": "Evidence uploaded", "INVENTORY_DEDUCTED": "Stock deducted",
    "INVENTORY_RECEIVED": "Stock received", "REPLACEMENT_ORDER_CREATED": "Replacement order created",
}
RETURN_AUDIT_FIELDS: list[Any] = [
    "return_id", "return_number", "action_type", "action_label", "from_status", "to_status", "product_name", "batch_number",
    "quantity", "from_warehouse_name", "to_warehouse_name", "remarks", "performed_by_name", "entity_type", "created_at",
    "created_on", "days_ago",
]
# One return's trail has no return_id and no return_number on its rows.
RETURN_TRAIL_FIELDS: list[Any] = [f for f in RETURN_AUDIT_FIELDS if f not in ("return_id", "return_number")]


def add_return_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """A readable action, the date and the person's name on each entry, and this page's counts for the note.

    action_label   what the action means ("Stock deducted")
    created_on     the day it happened (India date), days_ago how long ago
    performed_by_name  the name only: the deployed backend may send an object with an email, which never reaches the model
    """
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_tier: dict[str, int] = {}
    returns: set[str] = set()
    units_out = units_in = 0.0
    for row in entries:
        happened = _day(row.get("created_at"))
        action = str(row.get("action_type") or "")
        row["performed_by_name"] = _person(row.get("performed_by_name")) or "-"
        row["action_label"] = _ACTION_LABELS.get(action, action.replace("_", " ").capitalize() if action else None)
        row["created_on"] = happened.isoformat() if happened else None
        row["days_ago"] = (today - happened).days if happened else None
        for counts, key in ((by_action, row["action_label"]), (by_person, None if row["performed_by_name"] == "-" else row["performed_by_name"]),
                            (by_tier, row.get("entity_type"))):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
        if row.get("return_number"):
            returns.add(str(row["return_number"]))
        if action == "INVENTORY_DEDUCTED":
            units_out += _money(row.get("quantity"))
        elif action == "INVENTORY_RECEIVED":
            units_in += _money(row.get("quantity"))
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "returns_touched": len(returns), "by_action": _top(by_action), "by_person": _top(by_person),
        "by_tier": _top(by_tier), "units_deducted": round(units_out, 2), "units_received": round(units_in, 2),
    }}


# ---- category coverage -------------------------------------------------------------------------------------

CATEGORY_COVERAGE_FIELDS: list[Any] = [
    "rank", "category", "returned_qty", "sold_qty", "coverage_pct", "returns_amount", "sales_amount", "return_value_pct",
    "share_of_returned_qty_pct",
]


def add_category_coverage_figures(rows: list[Any]) -> dict[str, Any]:
    """Rank, the value rate and each category's share of everything returned, in place; totals for the tool note.

    rank                       1 is the highest coverage_pct (units returned over units sold)
    return_value_pct           returns_amount over sales_amount
    share_of_returned_qty_pct  the category's share of all units returned
    """
    cats = [r for r in rows if isinstance(r, dict)]
    returned = sum(_money(c.get("returned_qty")) for c in cats)
    sold = sum(_money(c.get("sold_qty")) for c in cats)
    ret_amount = sum(_money(c.get("returns_amount")) for c in cats)
    sales_amount = sum(_money(c.get("sales_amount")) for c in cats)
    for i, c in enumerate(sorted(cats, key=lambda c: -_money(c.get("coverage_pct"))), start=1):
        c["rank"] = i
    for c in cats:
        c["category"] = c.get("category") or "Uncategorised"
        c["return_value_pct"] = _pct(_money(c.get("returns_amount")), _money(c.get("sales_amount")))
        c["share_of_returned_qty_pct"] = _pct(_money(c.get("returned_qty")), returned)
    top = max(cats, key=lambda c: _money(c.get("coverage_pct")), default=None)
    return {"totals": {
        "categories": len(cats), "returned_qty": round(returned, 2), "sold_qty": round(sold, 2),
        "overall_return_rate_pct": _pct(returned, sold), "overall_value_rate_pct": _pct(ret_amount, sales_amount),
        "highest_category": {"category": top["category"], "coverage_pct": top.get("coverage_pct")} if top else None,
        "basis": "units returned over units sold per category, over all time; it counts every return including drafts, "
                 "rejected and cancelled ones, and sales include cancelled orders",
    }}

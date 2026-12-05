"""What the partner invoice, credit-note and debit-note tools return, and the figures worked out for them (PRT004).

Same idea as order_metrics.py: the backend sends many fields per row, so each tool keeps the ones a question needs and
adds a few ready-made ones. The model then reads "is_past_due" and "days_overdue" instead of comparing dates, and reads
the page totals instead of adding up rows. Every field a tool leaves out is listed in
tasks/2026-12-01/partner-invoices-prt004/, so it can be added back when it is really needed.

Rules used here:
  unpaid      the invoice still has a balance to collect (balance_amount above zero)
  past due    unpaid and past its due date. The backend flips `status` to over_due once a day at 00:15, so an invoice can
              be past due all day while its status still says issue; the due date is the truth, not the status
  today       the India calendar day
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

# ---- shared pieces ---------------------------------------------------------------------------------

_PAYMENT_KEPT = ["payment_date", "amount_paid", "payment_mode", "reference_number", "remarks"]
_ITEM_KEPT = ["product_name", "hsn_code", "uom", "ordered_qty", "billedQty", "unit_price", "amount", "line_total",
              "gst_rate", "gst_amount"]

# Computed for every invoice row or invoice detail.
INVOICE_FLAG_FIELDS = ("is_unpaid", "is_past_due", "days_overdue", "days_to_due", "aging_bucket", "paid_pct",
                       "payment_count", "last_payment_on", "payment_modes", "days_to_pay")
# Computed only where the lines are present (the single invoice).
INVOICE_DETAIL_EXTRA_FIELDS = ("qty_ordered", "qty_billed", "has_short_billing", "line_count")


def aging_bucket(days_overdue: int) -> str:
    """How far past due: the same four steps the backend's own aging chart uses, but measured from the due date."""
    if days_overdue <= 30:
        return "1-30 days"
    if days_overdue <= 60:
        return "31-60 days"
    if days_overdue <= 90:
        return "61-90 days"
    return "90+ days"


def _payment_day(payment: dict[str, Any]):
    return _day(payment.get("payment_date")) or _day(payment.get("created_at"))


def add_invoice_flags(row: dict[str, Any], today) -> None:
    """The INVOICE_FLAG_FIELDS of one invoice, set in place. Needs total, balance, settled, dates and `payments`."""
    total, balance = _money(row.get("total_amount")), _money(row.get("balance_amount"))
    unpaid = balance > 0.005
    due, invoiced = _day(row.get("due_date")), _day(row.get("invoice_date"))
    past_due = bool(unpaid and due and due < today)
    payments = [p for p in (row.get("payments") or []) if isinstance(p, dict)]
    days = [d for d in (_payment_day(p) for p in payments) if d]
    last = max(days) if days else None
    settled = _money(row.get("settled_amount")) or (_money(row.get("paid_amount")) + _money(row.get("credited_amount")))
    row.update(
        is_unpaid=unpaid, is_past_due=past_due,
        days_overdue=(today - due).days if past_due else None,
        days_to_due=(due - today).days if unpaid and due and not past_due else None,
        aging_bucket=aging_bucket((today - due).days) if past_due else ("Not yet due" if unpaid else None),
        paid_pct=_pct(settled, total),
        payment_count=len(payments), last_payment_on=last.isoformat() if last else None,
        payment_modes=sorted({str(p.get("payment_mode")) for p in payments if p.get("payment_mode")}),
        days_to_pay=(last - invoiced).days if (not unpaid and last and invoiced) else None,
    )


# ---- get_invoice_summary ---------------------------------------------------------------------------

def add_invoice_summary_figures(records: list[Any]) -> dict[str, Any]:
    """Counts the backend summary leaves for the model to add up.

    unpaid            issue + partial_paid + over_due: invoices still to collect
    paid_pct          paid invoices as a share of all
    overdue_pct       invoices the backend has flagged overdue, as a share of all
    status_share_pct  each status as a share of all
    The money is not here (the summary has only total_paid); get_invoice_totals has it.
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    count = lambda k: int(_money(record.get(k)))
    total = count("total")
    record["unpaid"] = count("issue") + count("partial_paid") + count("over_due")
    record["paid_pct"] = _pct(count("paid"), total)
    record["overdue_pct"] = _pct(count("over_due"), total)
    record["status_share_pct"] = {k: _pct(count(k), total) for k in ("issue", "paid", "partial_paid", "over_due")}
    return {"status_names": {"issue": "Issued (nothing paid yet)", "paid": "Paid", "partial_paid": "Partially Paid",
                             "over_due": "Overdue (the backend flags it once a day, at 00:15)"},
            "money": "total_paid is cash received; amounts outstanding and overdue are in get_invoice_totals"}


# ---- list_invoices ---------------------------------------------------------------------------------

PARTNER_INVOICE_LIST_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_id", "order_number", "dealer_name", "dealer_code", "requester_type",
    "invoice_date", "due_date", "payment_terms", "subtotal_amount", "discount_amount", "tax_amount", "total_amount",
    "paid_amount", "credited_amount", "settled_amount", "balance_amount", "status", "status_label", "is_overdue",
    "payment_method", "created_at",
    *INVOICE_FLAG_FIELDS,
]


def add_invoice_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each invoice, and this page's totals for the tool note."""
    today = om._today()
    invoices = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    total = outstanding = overdue_amount = 0.0
    past_due = unflagged = 0
    for row in invoices:
        add_invoice_flags(row, today)
        status = str(row.get("status_label") or row.get("status") or "Unknown")
        by_status[status] = by_status.get(status, 0) + 1
        total += _money(row.get("total_amount"))
        if row["is_unpaid"]:
            outstanding += _money(row.get("balance_amount"))
        if row["is_past_due"]:
            past_due += 1
            overdue_amount += _money(row.get("balance_amount"))
            unflagged += str(row.get("status")) != "over_due"
    return {"page_totals": {
        "scope": "only the invoices on this page, not every match; use rows_total for the full count",
        "invoices": len(invoices), "total_amount": round(total, 2), "outstanding": round(outstanding, 2),
        "past_due": past_due, "past_due_amount": round(overdue_amount, 2),
        "past_due_but_not_flagged_overdue": unflagged, "by_status": by_status,
    }}


# ---- get_invoice and get_invoice_by_order ---------------------------------------------------------------

PARTNER_INVOICE_DETAIL_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_number", "dealer_name", "dealer_code", "requester_type", "invoice_date",
    "due_date", "payment_terms", "subtotal_amount", "discount_amount", "tax_amount", "total_amount", "paid_amount",
    "credited_amount", "settled_amount", "balance_amount", "status", "status_label",
    ("credit_summary", ["overall_credit_limit", "outstanding_amount", "available_credit", "utilization_pct"]),
    ("items", _ITEM_KEPT),
    ("payments", _PAYMENT_KEPT),
    ("credit_notes", ["credit_note_number", "amount", "applied_at"]),
    *INVOICE_FLAG_FIELDS, *INVOICE_DETAIL_EXTRA_FIELDS,
]

# by-order returns the list shape (not the detail allow-list): it has the order id and no credit notes list.
PARTNER_INVOICE_BY_ORDER_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_id", "order_number", "dealer_name", "dealer_code", "requester_type",
    "invoice_date", "due_date", "payment_terms", "subtotal_amount", "discount_amount", "tax_amount", "total_amount",
    "paid_amount", "credited_amount", "settled_amount", "balance_amount", "status", "status_label", "is_overdue",
    "payment_method", "created_at",
    ("credit_summary", ["overall_credit_limit", "outstanding_amount", "available_credit", "utilization_pct"]),
    ("items", ["product_name", "category", *_ITEM_KEPT[1:]]),
    ("payments", _PAYMENT_KEPT),
    *INVOICE_FLAG_FIELDS, *INVOICE_DETAIL_EXTRA_FIELDS,
]


def add_invoice_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Flags, and the quantity figures from the lines, on one invoice.

    qty_ordered / qty_billed   sums over the lines (a missing quantity counts as 0)
    has_short_billing          fewer units were billed than ordered (the order was dispatched short)
    line_count                 number of lines
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_invoice_flags(record, om._today())
    items = [i for i in (record.get("items") or []) if isinstance(i, dict)]
    ordered = sum(_money(i.get("ordered_qty")) for i in items)
    billed = sum(_money(i.get("billedQty")) for i in items)
    record.update(qty_ordered=round(ordered, 2), qty_billed=round(billed, 2),
                  has_short_billing=bool(ordered and billed < ordered - 1e-9), line_count=len(items))
    return {}


# ---- analytics -------------------------------------------------------------------------------------

_ANALYTICS_DEFAULT_DAYS = 30
_DEALER_ROW = ["dealer_id", "dealer_name", "dealer_code", "outstanding_amount", "invoice_count", "share_of_listed_pct", "rank"]

PARTNER_INVOICE_ANALYTICS_FIELDS: list[Any] = [
    "period",
    ("summary", ["total_invoiced_value", "paid_amount", "pending_amount", "overdue_amount", "credited_amount",
                 "collection_rate", "outstanding_amount"]),
    ("invoice_status", ["paid", "pending", "overdue", "credited"]),
    ("invoice_trend", ["month", "invoiced_value"]),
    "invoice_trend_summary",
    ("outstanding_aging", ["bucket", "outstanding_amount", "share_pct"]),
    "outstanding_aging_summary",
    ("dealer_outstanding", _DEALER_ROW),
    "dealer_outstanding_totals",
    ("receivables_vs_payables", ["receivables", "payables", "receivables_pct", "payables_pct", "net_position"]),
]

INVOICE_ANALYTICS_DEFINITIONS = {
    "period": "the invoice date range of summary and invoice_status; the trend (last 6 months), aging, dealer outstanding "
              "and receivables are always as of today",
    "pending_amount": "balance of invoices the backend flags issue or partial_paid, not yet flagged overdue",
    "overdue_amount": "balance of invoices the backend has flagged overdue (it flags once a day, so an invoice just past "
                      "its due date may still be in pending_amount)",
    "outstanding_amount": "pending_amount + overdue_amount",
    "credited_amount": "settled by credit notes, not cash",
    "collection_rate": "cash paid as a share of total invoiced; credit notes are not counted as collected",
    "aging": "days past the due date, unpaid invoices only",
}


def _period(date_from: Any, date_to: Any) -> dict[str, Any]:
    from datetime import timedelta
    end = _day(date_to) or om._today()
    start = _day(date_from) or end - timedelta(days=_ANALYTICS_DEFAULT_DAYS - 1)
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "days": (end - start).days + 1,
            "basis": "as asked" if (date_from or date_to) else f"last {_ANALYTICS_DEFAULT_DAYS} days, no dates were given"}


def add_invoice_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    """The period, an outstanding total, and the totals and shares the backend leaves to the reader, in place."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    record["period"] = _period(date_from, date_to)

    summary = record.get("summary")
    if isinstance(summary, dict):
        summary["outstanding_amount"] = round(_money(summary.get("pending_amount")) + _money(summary.get("overdue_amount")), 2)

    months = [m for m in (record.get("invoice_trend") or []) if isinstance(m, dict)]
    if months:
        values = [_money(m.get("invoiced_value")) for m in months]
        best = max(range(len(months)), key=values.__getitem__)
        last, before = values[-1], values[-2] if len(values) > 1 else None
        record["invoice_trend_summary"] = {
            "months": len(months), "total_invoiced": round(sum(values), 2), "avg_per_month": round(sum(values) / len(values), 2),
            "best_month": {"month": months[best].get("month"), "invoiced_value": values[best]},
            "last_month_change_pct": None if not before else round((last - before) * 100 / before, 1),
        }

    buckets = [b for b in (record.get("outstanding_aging") or []) if isinstance(b, dict)]
    total_out = sum(_money(b.get("outstanding_amount")) for b in buckets)
    for b in buckets:
        b["share_pct"] = _pct(_money(b.get("outstanding_amount")), total_out)
    if buckets:
        record["outstanding_aging_summary"] = {
            "total_outstanding": round(total_out, 2),
            "over_60_days": round(sum(_money(b.get("outstanding_amount")) for b in buckets[2:]), 2),
        }

    dealers = [d for d in (record.get("dealer_outstanding") or []) if isinstance(d, dict)]
    listed = sum(_money(d.get("outstanding_amount")) for d in dealers)
    for i, d in enumerate(dealers, start=1):
        d["rank"], d["share_of_listed_pct"] = i, _pct(_money(d.get("outstanding_amount")), listed)
    record["dealer_outstanding_totals"] = {"dealers": len(dealers), "outstanding_amount": round(listed, 2),
                                           "invoices": sum(int(_money(d.get("invoice_count"))) for d in dealers)}
    return {"definitions": INVOICE_ANALYTICS_DEFINITIONS}


# ---- credit notes ----------------------------------------------------------------------------------

CREDIT_NOTE_FLAG_FIELDS = ("is_available", "days_since_issued", "days_to_apply", "item_count")

PARTNER_CREDIT_NOTE_FIELDS: list[Any] = [
    "credit_note_id", "credit_note_number", "return_id", "return_number", "invoice_id", "invoice_number", "dealer_name",
    "dealer_code", "issuer_name", "reason", "subtotal_amount", "tax_amount", "total_amount", "status", "status_label",
    "issued_at", "applied_at", "redeemed_invoice_number", "remarks",
    ("items", ["product_name", "quantity", "unit_price", "gst_percentage", "gst_amount", "total_amount"]),
    *CREDIT_NOTE_FLAG_FIELDS,
]


def add_credit_note_flags(note: dict[str, Any], today) -> None:
    """is_available       Issued and not yet spent on an invoice or cancelled
    days_since_issued     days from issue to today
    days_to_apply         days from issue to being applied (applied notes only)
    item_count            number of lines"""
    issued, applied = _day(note.get("issued_at")), _day(note.get("applied_at"))
    note.update(
        is_available=str(note.get("status")) == "Issued",
        days_since_issued=(today - issued).days if issued else None,
        days_to_apply=(applied - issued).days if issued and applied else None,
        item_count=len([i for i in (note.get("items") or []) if isinstance(i, dict)]),
    )


def _by_status(rows: list[dict[str, Any]], key: str = "status") -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = out.setdefault(str(r.get(key) or "Unknown"), {"count": 0, "value": 0.0})
        g["count"] += 1
        g["value"] = round(g["value"] + _money(r.get("total_amount")), 2)
    return out


def add_credit_note_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        add_credit_note_flags(n, today)
    return {"page_totals": {
        "scope": "only the credit notes on this page, not every match; use rows_total for the full count",
        "credit_notes": len(notes), "total_value": round(sum(_money(n.get("total_amount")) for n in notes), 2),
        "available_value": round(sum(_money(n.get("total_amount")) for n in notes if n["is_available"]), 2),
        "by_status": _by_status(notes),
    }}


def add_credit_note_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_credit_note_flags(record, om._today())
    return {}


def complete_credit_note_summary(summary: dict[str, Any], notes: list[dict[str, Any]]) -> None:
    """The backend summary is two numbers over every note, cancelled ones included. Add the split by status, read from the
    notes themselves.

    by_status          count and value per status (Issued, Applied, Cancelled)
    active_count/value everything that is not cancelled
    available_value    Issued notes: credit the dealer has not spent yet
    """
    by = _by_status(notes)
    active = [n for n in notes if str(n.get("status")) != "Cancelled"]
    summary.update(
        by_status=by, active_count=len(active), active_value=round(sum(_money(n.get("total_amount")) for n in active), 2),
        available_value=by.get("Issued", {}).get("value", 0.0), available_count=by.get("Issued", {}).get("count", 0),
    )


# ---- debit notes -----------------------------------------------------------------------------------

DEBIT_NOTE_FLAG_FIELDS = ("is_unpaid", "days_since_issued", "days_outstanding", "paid_pct", "payment_count",
                          "last_payment_on", "payment_modes")

PARTNER_DEBIT_NOTE_LIST_FIELDS: list[Any] = [
    "debit_note_id", "debit_note_number", "invoice_id", "invoice_number", "dealer_name", "dealer_code", "issuer_name",
    "reason", "particulars", "subtotal_amount", "tax_amount", "total_amount", "paid_amount", "balance_amount", "status",
    "status_label", "issued_at", "remarks",
    *DEBIT_NOTE_FLAG_FIELDS,
]

PARTNER_DEBIT_NOTE_FIELDS: list[Any] = [
    *PARTNER_DEBIT_NOTE_LIST_FIELDS[:-len(DEBIT_NOTE_FLAG_FIELDS)],
    ("payments", _PAYMENT_KEPT),
    *DEBIT_NOTE_FLAG_FIELDS,
]


def add_debit_note_flags(note: dict[str, Any], today) -> None:
    """is_unpaid         a balance is still owed
    days_since_issued    days from issue to today
    days_outstanding     the same, for unpaid notes only
    paid_pct             paid as a share of the total
    payment_count, last_payment_on, payment_modes   from the payments"""
    issued = _day(note.get("issued_at")) or _day(note.get("created_at"))
    unpaid = _money(note.get("balance_amount")) > 0.005 and str(note.get("status")) != "Paid"
    payments = [p for p in (note.get("payments") or []) if isinstance(p, dict)]
    days = [d for d in (_payment_day(p) for p in payments) if d]
    note.update(
        is_unpaid=unpaid, days_since_issued=(today - issued).days if issued else None,
        days_outstanding=(today - issued).days if unpaid and issued else None,
        paid_pct=_pct(_money(note.get("paid_amount")), _money(note.get("total_amount"))),
        payment_count=len(payments), last_payment_on=max(days).isoformat() if days else None,
        payment_modes=sorted({str(p.get("payment_mode")) for p in payments if p.get("payment_mode")}),
    )


def add_debit_note_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        add_debit_note_flags(n, today)
    return {"page_totals": {
        "scope": "only the debit notes on this page, not every match; use rows_total for the full count",
        "debit_notes": len(notes), "total_value": round(sum(_money(n.get("total_amount")) for n in notes), 2),
        "paid": round(sum(_money(n.get("paid_amount")) for n in notes), 2),
        "outstanding": round(sum(_money(n.get("balance_amount")) for n in notes if n["is_unpaid"]), 2),
        "by_status": _by_status(notes),
    }}


def add_debit_note_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_debit_note_flags(record, om._today())
    return {}


def complete_debit_note_summary(summary: dict[str, Any], notes: list[dict[str, Any]]) -> None:
    """Split the two-number summary by status (Issued, Partially Paid, Paid) and add what is still owed."""
    by = _by_status(notes)
    owed = [n for n in notes if _money(n.get("balance_amount")) > 0.005 and str(n.get("status")) != "Paid"]
    summary.update(
        by_status=by, unpaid_count=len(owed), outstanding_value=round(sum(_money(n.get("balance_amount")) for n in owed), 2),
        paid_value=round(sum(_money(n.get("paid_amount")) for n in notes), 2),
    )


# ---- the financial audit log -----------------------------------------------------------------------

_DOCUMENT_NUMBER = re.compile(r"\b(?:INV|CN|DN)-\d{4}-\d+\b", re.IGNORECASE)

INVOICE_AUDIT_FIELDS: list[Any] = [
    "log_id", "entity_type_label", "entity_id", "action", "action_label", "description", "amount", "performed_by",
    "performed_by_role", "created_at", "document_number", "created_on", "days_ago",
]


def add_invoice_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """The document number and the date on each entry, and this page's counts for the note.

    document_number   the invoice, credit note or debit note number, read from the description
    created_on        the day it happened (India date), days_ago how long ago
    """
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_person: dict[str, int] = {}
    paid_count, paid_total = 0, 0.0
    for row in entries:
        happened = _day(row.get("created_at"))
        match = _DOCUMENT_NUMBER.search(str(row.get("description") or ""))
        row["performed_by"] = _person(row.get("performed_by")) or "-"
        row["document_number"] = match.group(0).upper() if match else None
        row["created_on"] = happened.isoformat() if happened else None
        row["days_ago"] = (today - happened).days if happened else None
        for counts, key in ((by_action, row.get("action_label") or row.get("action")), (by_type, row.get("entity_type_label")),
                            (by_person, None if row["performed_by"] == "-" else row["performed_by"])):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
        if row.get("action") == "PAYMENT_RECORDED":
            paid_count += 1
            paid_total += _money(row.get("amount"))
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "by_action": _top(by_action), "by_document_type": _top(by_type), "by_person": _top(by_person),
        "payments_recorded": paid_count, "payments_recorded_amount": round(paid_total, 2),
    }}


# ---- credit notes that can pay an invoice ----------------------------------------------------------------

AVAILABLE_CREDIT_NOTE_FIELDS: list[Any] = [
    "credit_note_id", "credit_note_number", "total_amount", "issued_at", "reason", "can_apply", "days_since_issued",
]


def add_available_credit_note_figures(rows: list[Any]) -> dict[str, Any]:
    """days_since_issued on each note, and how much of the credit could pay the invoice in whole."""
    today = om._today()
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        issued = _day(n.get("issued_at"))
        n["days_since_issued"] = (today - issued).days if issued else None
    usable = [n for n in notes if n.get("can_apply")]
    return {"totals": {"notes": len(notes), "usable_notes": len(usable),
                       "usable_value": round(sum(_money(n.get("total_amount")) for n in usable), 2),
                       "note": "each note is spent whole, so can_apply is false when it is more than the invoice balance"}}

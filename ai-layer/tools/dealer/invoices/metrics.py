"""What the dealer invoice, credit-note and debit-note tools return, and the figures worked out for them (DLR009).

Built on the partner helpers (tools/partner/invoice_metrics.py): the flags (unpaid, past due, days overdue, ageing, paid
share, payments), the note flags and the status splits are the same arithmetic. What is new here is the DIRECTION.

A dealer is on both sides of the book:
  received   documents its partner raised to the dealer: the dealer is the buyer, so a balance on them is what the
             dealer OWES (payable)
  issued     documents the dealer raised to its sub-dealers: the dealer is the seller, so a balance is what the
             dealer is OWED (receivable)
The backend does not say which way a row goes. It is read from the document: parent_type DEALER means the dealer issued
it, anything else means the dealer received it. `counterparty_name` / `counterparty_code` then name the OTHER side (the
partner for received, the sub-dealer for issued), because dealer_name is always the buyer, which for a received row is
the dealer itself. Every field left out is listed in tasks/2026-12-01/dealer-invoices-dlr009/.
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _money

_MINE = "DEALER"


def direction_of(row: dict[str, Any], fallback: str = "received") -> str:
    """issued when the dealer is the issuer (parent_type DEALER). A row with no parent_type (the debit notes filtered
    by invoice come back without it) takes `fallback`, the view the tool asked the backend for."""
    parent = str(row.get("parent_type") or "").upper()
    return fallback if not parent else ("issued" if parent == _MINE else "received")


def add_direction(row: dict[str, Any], fallback: str = "received") -> None:
    """direction, counterparty_name, counterparty_code on one invoice, credit note or debit note, in place.

    Invoices name the seller in seller_name/seller_code (the detail route: in seller_info); notes name the issuer in
    issuer_name/issuer_code. The buyer is dealer_name/dealer_code."""
    d = direction_of(row, fallback)
    if d == "issued":
        name, code = row.get("dealer_name"), row.get("dealer_code")
    else:
        info = row.get("seller_info") if isinstance(row.get("seller_info"), dict) else {}
        name = row.get("seller_name") or row.get("issuer_name") or info.get("name")
        code = (row.get("seller_code") or row.get("issuer_code") or info.get("dealer_code")
                or info.get("partner_code"))
    row.update(direction=d, counterparty_name=name, counterparty_code=code)


DIRECTION_FIELDS = ("direction", "counterparty_name", "counterparty_code")


def _by_direction(rows: list[dict[str, Any]], money_key: str, only_unpaid: bool) -> dict[str, Any]:
    out = {"received": {"count": 0, "value": 0.0}, "issued": {"count": 0, "value": 0.0}}
    for r in rows:
        if only_unpaid and not r.get("is_unpaid"):
            continue
        g = out[r["direction"]]
        g["count"] += 1
        g["value"] = round(g["value"] + _money(r.get(money_key)), 2)
    return out


# ---- invoices -------------------------------------------------------------------------------------
_COMMON = ["invoice_id", "invoice_number", "order_number", "invoice_date", "due_date", "payment_terms", "subtotal_amount",
           "discount_amount", "tax_amount", "total_amount", "paid_amount", "credited_amount", "settled_amount",
           "balance_amount", "status", "status_label"]

DEALER_INVOICE_LIST_FIELDS: list[Any] = [
    *_COMMON[:2], "order_id", *_COMMON[2:], "is_overdue", "payment_method", "created_at",
    *DIRECTION_FIELDS, *pm.INVOICE_FLAG_FIELDS,
]

DEALER_INVOICE_DETAIL_FIELDS: list[Any] = [
    *_COMMON,
    ("seller_info", ["name", "dealer_code", "partner_code"]),
    ("credit_summary", ["overall_credit_limit", "outstanding_amount", "available_credit", "utilization_pct"]),
    ("items", pm._ITEM_KEPT), ("payments", pm._PAYMENT_KEPT),
    ("credit_notes", ["credit_note_number", "amount", "applied_at"]),
    *DIRECTION_FIELDS, "i_owe_this", "owed_to_me", *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]

DEALER_INVOICE_BY_ORDER_FIELDS: list[Any] = [
    *DEALER_INVOICE_LIST_FIELDS[:-len(pm.INVOICE_FLAG_FIELDS)],
    ("credit_summary", ["overall_credit_limit", "outstanding_amount", "available_credit", "utilization_pct"]),
    ("items", ["product_name", "category", *pm._ITEM_KEPT[1:]]), ("payments", pm._PAYMENT_KEPT),
    "i_owe_this", "owed_to_me", *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]


def add_dealer_invoice_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Partner flags and page totals, plus the direction and what the dealer owes / is owed on this page."""
    note = pm.add_invoice_list_figures(rows)
    invoices = [r for r in rows if isinstance(r, dict)]
    for r in invoices:
        add_direction(r)
    totals = note["page_totals"]
    totals["by_direction"] = _by_direction(invoices, "total_amount", False)
    totals["outstanding_by_direction"] = _by_direction(invoices, "balance_amount", True)
    totals["direction_note"] = "received = I owe my partner; issued = my sub-dealers owe me"
    return note


def add_dealer_invoice_detail_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_invoice_detail_figures(records)
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_direction(record)
        record["i_owe_this"] = bool(record["direction"] == "received" and record.get("is_unpaid"))
        record["owed_to_me"] = bool(record["direction"] == "issued" and record.get("is_unpaid"))
    return {}


def add_dealer_invoice_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_summary_figures(records)
    note["scope"] = "counts follow the view asked for; with no view they cover received and issued together"
    return note


# ---- totals ---------------------------------------------------------------------------------------
DEALER_INVOICE_SCAN_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_number", "dealer_name", "dealer_code", "seller_name", "seller_code",
    "parent_type", "requester_type", "invoice_date", "due_date", "subtotal_amount", "discount_amount", "tax_amount",
    "total_amount", "paid_amount", "credited_amount", "settled_amount", "balance_amount", "status", "status_label",
    ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"]),
]


def prepare_scan_rows(rows: list[dict[str, Any]]) -> None:
    """Give each scanned invoice its direction and point dealer_name at the counterparty, so the by-party grouping in
    summarise_invoices (which reads dealer_name) groups by the partner or the sub-dealer, not by the dealer itself."""
    for r in rows:
        add_direction(r)
        r["dealer_name"], r["dealer_code"] = r["counterparty_name"], r["counterparty_code"]


# ---- credit and debit notes -----------------------------------------------------------------------
DEALER_CREDIT_NOTE_FIELDS: list[Any] = [
    "credit_note_id", "credit_note_number", "return_id", "return_number", "invoice_id", "invoice_number", "reason",
    "subtotal_amount", "tax_amount", "total_amount", "status", "status_label", "issued_at", "applied_at",
    "redeemed_invoice_number", "remarks",
    ("items", ["product_name", "quantity", "unit_price", "gst_percentage", "gst_amount", "total_amount"]),
    *DIRECTION_FIELDS, *pm.CREDIT_NOTE_FLAG_FIELDS,
]

DEALER_DEBIT_NOTE_LIST_FIELDS: list[Any] = [
    "debit_note_id", "debit_note_number", "invoice_id", "invoice_number", "reason", "particulars", "subtotal_amount",
    "tax_amount", "total_amount", "paid_amount", "balance_amount", "status", "status_label", "issued_at", "remarks",
    *DIRECTION_FIELDS, *pm.DEBIT_NOTE_FLAG_FIELDS,
]
DEALER_DEBIT_NOTE_FIELDS: list[Any] = [
    *DEALER_DEBIT_NOTE_LIST_FIELDS[:-len(pm.DEBIT_NOTE_FLAG_FIELDS)], ("payments", pm._PAYMENT_KEPT),
    *pm.DEBIT_NOTE_FLAG_FIELDS,
]


def _note_page(note: dict[str, Any], rows: list[Any], money_key: str, fallback: str) -> dict[str, Any]:
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        add_direction(n, fallback)
    note["page_totals"]["by_direction"] = _by_direction(notes, money_key, False)
    return note


def add_dealer_credit_note_list_figures(rows: list[Any], fallback: str = "received") -> dict[str, Any]:
    return _note_page(pm.add_credit_note_list_figures(rows), rows, "total_amount", fallback)


def add_dealer_credit_note_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_credit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r)
    return {}


def add_dealer_debit_note_list_figures(rows: list[Any], fallback: str = "received") -> dict[str, Any]:
    return _note_page(pm.add_debit_note_list_figures(rows), rows, "total_amount", fallback)


def add_dealer_debit_note_figures(records: list[Any], fallback: str = "received") -> dict[str, Any]:
    pm.add_debit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r, fallback)
    return {}


# What a scan of the notes needs (status split only).
DEALER_CREDIT_NOTE_SCAN_FIELDS: list[Any] = ["credit_note_number", "status", "total_amount", "issued_at", "applied_at"]
DEALER_DEBIT_NOTE_SCAN_FIELDS: list[Any] = ["debit_note_number", "status", "total_amount", "paid_amount", "balance_amount",
                                            "issued_at"]

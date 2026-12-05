"""What the retailer invoice, credit-note and debit-note tools return, and the figures worked out for them (RET004).

Built on the partner helpers (tools/partner/invoice_metrics.py): flags, note flags and status splits are the same
arithmetic. What is retailer-specific is the DIRECTION.

A retailer is a buyer from its parent (a dealer, a sub-dealer or a partner) and a seller to farmers:
  received   documents its parent raised to the retailer: a balance is what the retailer OWES. These are the only
             documents the list and summary routes return for a retailer (invoice_repository._scope_query, the
             credit-note and debit-note services: the retailer is always the receiver there; `view` is ignored)
  issued     documents the retailer raised itself (parent_type RETAILER, to a farmer). They are NOT in any list or
             summary; they can only be reached by id or by order, and their money is in the invoice analytics
The backend does not say which way a row goes; parent_type RETAILER means issued. `counterparty_name` is then the OTHER
side: the seller for received (seller_name on a list row, seller_info on the detail, issuer_name on a note) and the buyer
(dealer_name) for issued. Every field left out is listed in tasks/2026-12-04/retailer-invoices-ret004/.
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _money

_MINE = "RETAILER"
_TIER = {"PARTNER": "Partner", "DEALER": "Dealer", "SUB_DEALER": "Sub-Dealer", "RETAILER": "Retailer"}

DIRECTION_FIELDS = ("direction", "counterparty_name", "counterparty_code", "counterparty_type")


def direction_of(row: dict[str, Any], fallback: str = "received") -> str:
    parent = str(row.get("parent_type") or "").upper()
    return fallback if not parent else ("issued" if parent == _MINE else "received")


def add_direction(row: dict[str, Any], fallback: str = "received") -> None:
    """direction, counterparty_name, counterparty_code, counterparty_type on one invoice or note, in place."""
    d = direction_of(row, fallback)
    if d == "issued":
        name, code, tier = row.get("dealer_name"), row.get("dealer_code"), row.get("requester_type")
    else:
        info = row.get("seller_info") if isinstance(row.get("seller_info"), dict) else {}
        name = row.get("seller_name") or row.get("issuer_name") or info.get("name")
        code = (row.get("seller_code") or row.get("issuer_code") or info.get("dealer_code") or info.get("partner_code"))
        tier = row.get("parent_type") or row.get("seller_type")
    tier = str(tier).upper() if tier else None
    row.update(direction=d, counterparty_name=name, counterparty_code=code, counterparty_type=_TIER.get(tier, tier))


# ---- invoices -------------------------------------------------------------------------------------
_COMMON = ["invoice_id", "invoice_number", "order_number", "invoice_date", "due_date", "payment_terms", "subtotal_amount",
           "discount_amount", "tax_amount", "total_amount", "paid_amount", "credited_amount", "settled_amount",
           "balance_amount", "status", "status_label"]

RETAILER_INVOICE_LIST_FIELDS: list[Any] = [
    *_COMMON[:2], "order_id", *_COMMON[2:], "is_overdue", "payment_method", "created_at",
    *DIRECTION_FIELDS, *pm.INVOICE_FLAG_FIELDS,
]
_CREDIT_SUMMARY = ("credit_summary", ["overall_credit_limit", "outstanding_amount", "available_credit", "utilization_pct"])

RETAILER_INVOICE_DETAIL_FIELDS: list[Any] = [
    *_COMMON, "requester_type", "parent_type",
    ("seller_info", ["name", "dealer_code", "partner_code"]), _CREDIT_SUMMARY,
    ("items", pm._ITEM_KEPT), ("payments", pm._PAYMENT_KEPT),
    ("credit_notes", ["credit_note_number", "amount", "applied_at"]),
    *DIRECTION_FIELDS, "i_owe_this", "owed_to_me", *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]

RETAILER_INVOICE_BY_ORDER_FIELDS: list[Any] = [
    *RETAILER_INVOICE_LIST_FIELDS[:-len(pm.INVOICE_FLAG_FIELDS)], "seller_name", "seller_code", _CREDIT_SUMMARY,
    ("items", ["product_name", "category", *pm._ITEM_KEPT[1:]]), ("payments", pm._PAYMENT_KEPT),
    "i_owe_this", "owed_to_me", *pm.INVOICE_FLAG_FIELDS, *pm.INVOICE_DETAIL_EXTRA_FIELDS,
]

# The list route fields a scan reads: list fields without the computed ones, plus the identity fields and the payments.
_COMPUTED = (*pm.INVOICE_FLAG_FIELDS, *DIRECTION_FIELDS)
RETAILER_INVOICE_SCAN_FIELDS: list[Any] = [
    *[f for f in RETAILER_INVOICE_LIST_FIELDS if f not in _COMPUTED],
    "dealer_name", "dealer_code", "seller_name", "seller_code", "seller_type", "parent_type", "requester_type",
    ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"]),
]


def _by_direction(rows: list[dict[str, Any]], money_key: str, only_unpaid: bool) -> dict[str, Any]:
    out = {"received": {"count": 0, "value": 0.0}, "issued": {"count": 0, "value": 0.0}}
    for r in rows:
        if only_unpaid and not r.get("is_unpaid"):
            continue
        g = out[r["direction"]]
        g["count"] += 1
        g["value"] = round(g["value"] + _money(r.get(money_key)), 2)
    return out


def add_invoice_list_figures(rows: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_list_figures(rows)
    invoices = [r for r in rows if isinstance(r, dict)]
    for r in invoices:
        add_direction(r)
    totals = note["page_totals"]
    totals["by_direction"] = _by_direction(invoices, "total_amount", False)
    totals["outstanding_by_direction"] = _by_direction(invoices, "balance_amount", True)
    totals["direction_note"] = ("received = I owe my supplier; the list only holds received invoices (what I raised to "
                                "farmers is in get_retailer_invoice_analytics)")
    return note


def add_invoice_detail_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_invoice_detail_figures(records)
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_direction(record)
        record["i_owe_this"] = bool(record["direction"] == "received" and record.get("is_unpaid"))
        record["owed_to_me"] = bool(record["direction"] == "issued" and record.get("is_unpaid"))
    return {}


def add_invoice_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = pm.add_invoice_summary_figures(records)
    note["scope"] = ("counts cover the invoices my supplier raised to me (what I owe). Invoices I raised to farmers are "
                     "not counted here; see get_retailer_invoice_analytics")
    return note


def prepare_scan_rows(rows: list[dict[str, Any]]) -> None:
    """Direction on each scanned invoice, and dealer_name pointed at the counterparty so partner grouping reads it."""
    for r in rows:
        add_direction(r)
        r["dealer_name"], r["dealer_code"] = r["counterparty_name"], r["counterparty_code"]


# ---- credit and debit notes -----------------------------------------------------------------------
RETAILER_CREDIT_NOTE_FIELDS: list[Any] = [
    "credit_note_id", "credit_note_number", "return_id", "return_number", "invoice_id", "invoice_number", "reason",
    "subtotal_amount", "tax_amount", "total_amount", "status", "status_label", "issued_at", "applied_at",
    "redeemed_invoice_number", "remarks", "parent_type", "requester_type",
    ("items", ["product_name", "quantity", "unit_price", "gst_percentage", "gst_amount", "total_amount"]),
    *DIRECTION_FIELDS, *pm.CREDIT_NOTE_FLAG_FIELDS,
]
RETAILER_DEBIT_NOTE_LIST_FIELDS: list[Any] = [
    "debit_note_id", "debit_note_number", "invoice_id", "invoice_number", "reason", "particulars", "subtotal_amount",
    "tax_amount", "total_amount", "paid_amount", "balance_amount", "status", "status_label", "issued_at", "remarks",
    *DIRECTION_FIELDS, *pm.DEBIT_NOTE_FLAG_FIELDS,
]
RETAILER_DEBIT_NOTE_FIELDS: list[Any] = [
    *RETAILER_DEBIT_NOTE_LIST_FIELDS[:-len(pm.DEBIT_NOTE_FLAG_FIELDS)], ("payments", pm._PAYMENT_KEPT),
    *pm.DEBIT_NOTE_FLAG_FIELDS,
]


def _note_page(note: dict[str, Any], rows: list[Any], money_key: str) -> dict[str, Any]:
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        add_direction(n)
    note["page_totals"]["by_direction"] = _by_direction(notes, money_key, False)
    return note


def add_credit_note_list_figures(rows: list[Any]) -> dict[str, Any]:
    return _note_page(pm.add_credit_note_list_figures(rows), rows, "total_amount")


def add_credit_note_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_credit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r)
    return {}


def add_debit_note_list_figures(rows: list[Any]) -> dict[str, Any]:
    return _note_page(pm.add_debit_note_list_figures(rows), rows, "total_amount")


def add_debit_note_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_debit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r)
    return {}


RETAILER_CREDIT_NOTE_SCAN_FIELDS: list[Any] = ["credit_note_number", "status", "total_amount", "issued_at", "applied_at"]
RETAILER_DEBIT_NOTE_SCAN_FIELDS: list[Any] = ["debit_note_number", "status", "total_amount", "paid_amount",
                                              "balance_amount", "issued_at"]
CN_SEARCH_FIELDS: list[Any] = [*[f for f in RETAILER_CREDIT_NOTE_FIELDS if f not in (*pm.CREDIT_NOTE_FLAG_FIELDS, *DIRECTION_FIELDS)],
                               "issuer_name", "issuer_code"]
DN_SEARCH_FIELDS: list[Any] = [*[f for f in RETAILER_DEBIT_NOTE_LIST_FIELDS if f not in (*pm.DEBIT_NOTE_FLAG_FIELDS, *DIRECTION_FIELDS)],
                               "parent_type", "issuer_name", "issuer_code", ("payments", ["payment_date", "created_at", "payment_mode"])]

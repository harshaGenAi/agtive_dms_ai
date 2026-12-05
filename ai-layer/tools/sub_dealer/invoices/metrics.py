"""What the sub-dealer invoice, credit-note and debit-note tools return, and the figures worked out for them (SDL008).

Same book as the dealer's (tools/dealer/dealer_invoice_metrics.py, which reuses the partner arithmetic), one tier down. The
field lists are imported from there; only the DIRECTION is redone, because the dealer module hard-codes who "mine" is.

A sub-dealer is on both sides of the book (invoice_repository.py:_scope_query):
  received   documents its parent (a dealer, or a partner) raised to the sub-dealer: a balance is what the sub-dealer OWES
  issued     documents the sub-dealer raised to its retailers (parent_type SUB_DEALER): a balance is what it is OWED
The backend does not say which way a row goes. It is read from the document: parent_type SUB_DEALER means the sub-dealer
issued it. `counterparty_name` / `counterparty_code` name the OTHER side (the supplier for received, the retailer for
issued), because dealer_name is always the buyer, which for a received row is the sub-dealer itself.
Every field left out is listed in tasks/2026-12-04/sub_dealer-invoices-sdl008/. Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.dealer.invoices import metrics as dm
from tools.partner.invoices import metrics as pm
from tools.partner.invoices.totals import compare, summarise_invoices
from tools.partner.employees.metrics import scrub_text
from tools.partner.orders.metrics import _money

_MINE = "SUB_DEALER"
DIRECTIONS = ("received", "issued")
DIRECTION_FIELDS = dm.DIRECTION_FIELDS

INVOICE_LIST_FIELDS = dm.DEALER_INVOICE_LIST_FIELDS
INVOICE_DETAIL_FIELDS = dm.DEALER_INVOICE_DETAIL_FIELDS
INVOICE_BY_ORDER_FIELDS = dm.DEALER_INVOICE_BY_ORDER_FIELDS
INVOICE_SCAN_FIELDS = dm.DEALER_INVOICE_SCAN_FIELDS
CREDIT_NOTE_FIELDS = dm.DEALER_CREDIT_NOTE_FIELDS
DEBIT_NOTE_LIST_FIELDS = dm.DEALER_DEBIT_NOTE_LIST_FIELDS
DEBIT_NOTE_FIELDS = dm.DEALER_DEBIT_NOTE_FIELDS
CREDIT_NOTE_SCAN_FIELDS = dm.DEALER_CREDIT_NOTE_SCAN_FIELDS
DEBIT_NOTE_SCAN_FIELDS = dm.DEALER_DEBIT_NOTE_SCAN_FIELDS


def direction_of(row: dict[str, Any], fallback: str = "received") -> str:
    """issued when the sub-dealer is the issuer (parent_type SUB_DEALER). A row with no parent_type (the debit notes
    filtered by invoice come back without it) takes `fallback`, the view the tool asked the backend for."""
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
        code = row.get("seller_code") or row.get("issuer_code") or info.get("dealer_code") or info.get("partner_code")
    row.update(direction=d, counterparty_name=name, counterparty_code=code)
    scrub_free_text(row)


_FREE_TEXT = ("reason", "remarks", "particulars")


def scrub_free_text(row: dict[str, Any]) -> None:
    """Mask any email, phone number, PAN or GST number typed into a reason, remark or particulars (of the document or of one
    of its payments). The trimmer masks only keys named mobile, phone, email or contact_number, so free text is done here."""
    for key in _FREE_TEXT:
        if row.get(key) is not None:
            row[key] = scrub_text(row[key])
    for p in row.get("payments") or []:
        if isinstance(p, dict) and p.get("remarks") is not None:
            p["remarks"] = scrub_text(p["remarks"])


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
def add_invoice_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Partner flags and page totals, plus the direction and what the sub-dealer owes / is owed on this page."""
    note = pm.add_invoice_list_figures(rows)
    invoices = [r for r in rows if isinstance(r, dict)]
    for r in invoices:
        add_direction(r)
    totals = note["page_totals"]
    totals["by_direction"] = _by_direction(invoices, "total_amount", False)
    totals["outstanding_by_direction"] = _by_direction(invoices, "balance_amount", True)
    totals["direction_note"] = "received = I owe my supplier; issued = my retailers owe me"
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
    note["scope"] = "counts follow the view asked for; with no view they cover received and issued together"
    return note


def prepare_scan_rows(rows: list[dict[str, Any]]) -> None:
    """Give each scanned invoice its direction and point dealer_name at the counterparty, so the by-party grouping in
    summarise_invoices (which reads dealer_name) groups by the supplier or the retailer, not by the sub-dealer itself."""
    for r in rows:
        add_direction(r)
        r["dealer_name"], r["dealer_code"] = r["counterparty_name"], r["counterparty_code"]


def summarise_invoices_by_side(rows: list[dict[str, Any]], view: str | None) -> dict[str, Any]:
    """One summary per direction present. `by_dealer` of the partner summary is renamed by_counterparty."""
    prepare_scan_rows(rows)
    out: dict[str, Any] = {}
    for d in DIRECTIONS:
        if view and view != d:
            continue
        s = summarise_invoices([r for r in rows if r["direction"] == d])
        s["by_counterparty"] = s.pop("by_dealer")
        out[d] = s
    return out


def position(summary: dict[str, Any]) -> dict[str, Any]:
    """What the sub-dealer owes its supplier and is owed by its retailers, from the two summaries."""
    owe = summary.get("received", {}).get("unpaid", {}).get("outstanding")
    owed = summary.get("issued", {}).get("unpaid", {}).get("outstanding")
    out: dict[str, Any] = {"i_owe_my_supplier": owe, "my_retailers_owe_me": owed}
    if owe is not None and owed is not None:
        out["net_receivable"] = round(owed - owe, 2)
    out["i_owe_past_due"] = summary.get("received", {}).get("past_due", {}).get("amount")
    out["owed_to_me_past_due"] = summary.get("issued", {}).get("past_due", {}).get("amount")
    return out


def compare_sides(now: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    return {d: compare(now[d], before[d]) for d in now if d in before}


# ---- credit and debit notes -----------------------------------------------------------------------
def _note_page(note: dict[str, Any], rows: list[Any], money_key: str, fallback: str) -> dict[str, Any]:
    notes = [r for r in rows if isinstance(r, dict)]
    for n in notes:
        add_direction(n, fallback)
    note["page_totals"]["by_direction"] = _by_direction(notes, money_key, False)
    return note


def add_credit_note_list_figures(rows: list[Any], fallback: str = "received") -> dict[str, Any]:
    return _note_page(pm.add_credit_note_list_figures(rows), rows, "total_amount", fallback)


def add_credit_note_figures(records: list[Any]) -> dict[str, Any]:
    pm.add_credit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r)
    return {}


def add_debit_note_list_figures(rows: list[Any], fallback: str = "received") -> dict[str, Any]:
    return _note_page(pm.add_debit_note_list_figures(rows), rows, "total_amount", fallback)


def add_debit_note_figures(records: list[Any], fallback: str = "received") -> dict[str, Any]:
    pm.add_debit_note_figures(records)
    for r in records:
        if isinstance(r, dict):
            add_direction(r, fallback)
    return {}


def add_available_credit_note_figures(rows: list[Any]) -> dict[str, Any]:
    """The partner figures (days_since_issued, usable totals), with the free-text reason masked."""
    for r in rows:
        if isinstance(r, dict) and r.get("reason") is not None:
            r["reason"] = scrub_text(r["reason"])
    return pm.add_available_credit_note_figures(rows)

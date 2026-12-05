"""Totals over ALL of the retailer's received invoices, and the retailer's money position (RET004).

Reuses the partner arithmetic (tools/partner/invoice_totals.py: summarise_invoices, compare). Only received invoices can be
read (what the retailer owes its supplier), so one summary is produced, with `by_dealer` renamed by_counterparty. What the
retailer is owed by farmers is not in any list; it comes from the invoice analytics (receivables).
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.invoices.totals import compare, summarise_invoices
from tools.partner.orders.metrics import _money
from tools.retailer.invoices.metrics import prepare_scan_rows


def summarise_retailer_invoices(rows: list[dict[str, Any]]) -> dict[str, Any]:
    prepare_scan_rows(rows)
    s = summarise_invoices(rows)
    s["by_counterparty"] = s.pop("by_dealer")
    return s


def compare_periods(now: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    return compare(now, before)


def note_totals(credit_notes: list[dict[str, Any]], debit_notes: list[dict[str, Any]]) -> dict[str, Any]:
    cn, dn = {}, {}
    pm.complete_credit_note_summary(cn, credit_notes)
    pm.complete_debit_note_summary(dn, debit_notes)
    return {"credit": cn, "debit": dn}


def position(invoices: dict[str, Any], notes: dict[str, Any], receivables: Any) -> dict[str, Any]:
    """What the retailer owes (invoices + unpaid debit notes), the unspent credit, and what farmers owe it."""
    inv_out = invoices["unpaid"]["outstanding"]
    dn_out = notes["debit"].get("outstanding_value", 0.0)
    credit = notes["credit"].get("available_value", 0.0)
    owe = round(inv_out + dn_out, 2)
    out = {
        "i_owe": {"invoices_outstanding": inv_out, "invoices_past_due": invoices["past_due"]["amount"],
                  "debit_notes_outstanding": dn_out, "total_payable": owe},
        "unspent_credit_notes": {"count": notes["credit"].get("available_count", 0), "value": credit,
                                 "note": "each credit note is spent whole against one invoice by the issuer"},
        "payable_after_unspent_credit": round(max(owe - credit, 0.0), 2),
        "owed_to_me_by_farmers": None if receivables is None else _money(receivables),
    }
    return out

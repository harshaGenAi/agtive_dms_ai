"""Totals over ALL of the dealer's invoices, split by direction (what the invoice routes cannot return on their own).

Reuses the partner arithmetic (tools/partner/invoice_totals.py: summarise_invoices, compare). The dealer's book has two
sides, so the same summary is worked out for the received invoices (the dealer OWES) and the issued ones (the dealer is
OWED), and the overall one is left out when it would add the two together into a meaningless net figure.
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices.totals import compare, summarise_invoices
from tools.dealer.invoices.metrics import prepare_scan_rows

DIRECTIONS = ("received", "issued")


def summarise_dealer_invoices(rows: list[dict[str, Any]], view: str | None) -> dict[str, Any]:
    """One summary per direction present. With a view the rows are already one direction. `by_dealer` of the partner
    summary is renamed by_counterparty: the partner for received, the sub-dealers for issued."""
    prepare_scan_rows(rows)
    out: dict[str, Any] = {}
    for d in DIRECTIONS:
        part = [r for r in rows if r["direction"] == d]
        if view and view != d:
            continue
        s = summarise_invoices(part)
        s["by_counterparty"] = s.pop("by_dealer")
        out[d] = s
    return out


def position(summary: dict[str, Any]) -> dict[str, Any]:
    """What the dealer owes its partner and is owed by its sub-dealers, from the two summaries (when both are present)."""
    owe = summary.get("received", {}).get("unpaid", {}).get("outstanding")
    owed = summary.get("issued", {}).get("unpaid", {}).get("outstanding")
    out: dict[str, Any] = {"i_owe_my_partner": owe, "my_sub_dealers_owe_me": owed}
    if owe is not None and owed is not None:
        out["net_receivable"] = round(owed - owe, 2)
    owe_pd = summary.get("received", {}).get("past_due", {}).get("amount")
    owed_pd = summary.get("issued", {}).get("past_due", {}).get("amount")
    out["i_owe_past_due"], out["owed_to_me_past_due"] = owe_pd, owed_pd
    return out


def compare_directions(now: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    return {d: compare(now[d], before[d]) for d in now if d in before}

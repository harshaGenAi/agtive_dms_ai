"""Worked-out figures for the retailer report tools (RET005): order, invoice and indent analytics.

All three backend routes scope by the caller's own org, but not in the same direction (read from the backend):
  orders    /orders/analytics         the orders the retailer PLACED with its supplier (dealer_id = itself, requester
                                      RETAILER; OrderRepository._order_scope_conditions). Sales to farmers are not in it
  invoices  /orders/invoices/analytics the invoices the retailer RAISED (parent_type RETAILER, partner_id = itself;
                                      InvoiceRepository._analytics_scope_conditions): its sales to farmers. The invoices its
                                      supplier raised to it (what it owes) are not in it. payables is the unpaid debit notes
  indents   /indents/analytics        the indents the retailer RAISED to its supplier (strictly the requester side)
The order and invoice figures reuse the partner arithmetic (tools/partner/order_metrics.py, invoice_metrics.py). The indent
analytics had none, so its figures are worked out here. Every helper tolerates a missing or odd shape.
"""
from __future__ import annotations

from typing import Any

from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _money, _pct

# ---- orders (purchases) -----------------------------------------------------------------------------
ORDER_ANALYTICS_FIELDS: list[Any] = om.PARTNER_ORDER_ANALYTICS_FIELDS


def add_order_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = om.add_analytics_figures(records, date_from, date_to)
    note["scope"] = ("the orders the retailer placed with its supplier (purchases). Orders farmers placed with the retailer "
                     "are not in any figure here")
    note["definitions"] = {**note.get("definitions", {}),
                           "indent_vs_order": "indent value the retailer raised against order value it placed in the same weeks"}
    return note


# ---- invoices (sales to farmers) --------------------------------------------------------------------
_CUSTOMER_ROW = [f for f in pm._DEALER_ROW if f != "dealer_id"]
INVOICE_ANALYTICS_FIELDS: list[Any] = [
    ("customer_outstanding", _CUSTOMER_ROW) if isinstance(f, tuple) and f[0] == "dealer_outstanding"
    else "customer_outstanding_totals" if f == "dealer_outstanding_totals"
    else ("receivables_vs_payables", [*f[1], "i_am_owed_by_buyers", "i_owe_on_debit_notes"])
    if isinstance(f, tuple) and f[0] == "receivables_vs_payables" else f
    for f in pm.PARTNER_INVOICE_ANALYTICS_FIELDS]


def add_invoice_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = pm.add_invoice_analytics_figures(records, date_from, date_to)
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        for old, new in (("dealer_outstanding", "customer_outstanding"),
                         ("dealer_outstanding_totals", "customer_outstanding_totals")):
            if old in record:
                record[new] = record.pop(old)
        rvp = record.get("receivables_vs_payables")
        if isinstance(rvp, dict):
            rvp["i_am_owed_by_buyers"] = _money(rvp.get("receivables"))
            rvp["i_owe_on_debit_notes"] = _money(rvp.get("payables"))
    note["definitions"] = {
        **note.get("definitions", {}),
        "scope": "invoices the retailer RAISED to its buyers (farmers). The invoices its supplier raised to the retailer, "
                 "which it owes, are not in any figure here",
        "customer_outstanding": "the retailer's own buyers owing the most (names only)",
        "receivables_vs_payables": "receivables = unpaid balance of the invoices the retailer raised; payables = unpaid debit "
                                   "notes the retailer received (NOT the invoices it owes its supplier)",
    }
    note["owed_to_supplier"] = "for what I owe my supplier use get_retailer_invoice_totals or get_retailer_account_position"
    return note


# ---- indents ----------------------------------------------------------------------------------------
_PRODUCT_FIELDS = ["rank", "product_name", "quantity", "qty_share_pct"]
INDENT_ANALYTICS_FIELDS: list[Any] = [
    "period",
    ("summary", ["total_indents", "total_indents_change_pct", "pending_indents", "pending_indents_change_pct",
                 "approved_indents", "approved_indents_change_pct", "rejected_indents", "rejected_indents_change_pct",
                 "indent_conversion_rate", "indent_conversion_rate_change_pct", "avg_indents_per_day", "pending_pct",
                 "rejected_pct"]),
    ("indent_status_share", ["approved", "pending", "rejected"]),
    ("indent_trend", ["week_start", "indent_value", "order_value", "order_to_indent_pct"]),
    "indent_trend_summary",
    "indent_vs_order_totals",
    ("top_indented_products", _PRODUCT_FIELDS),
    "top_indented_products_totals",
    ("pending_indent_aging", ["bucket", "count", "share_pct"]),
    "pending_indent_aging_summary",
]

INDENT_DEFINITIONS = {
    "scope": "the indents the retailer RAISED to its supplier, never indents raised to it",
    "indent_conversion_rate": "approved (Approved or Completed) indents as a share of all indents in the period. It is not "
                              "a count of indents that turned into orders",
    "change_pct": "against the period of the same length just before; 0.0 can mean no change or none before",
    "indent_vs_order": "indent value raised against order value placed in the same weeks: two separate totals, not a trace of "
                       "which indent became which order",
    "pending_indent_aging": "pending indents (not yet approved or rejected) by days since raised, as of today, whatever the period",
    "top_products": "ranked by quantity; shares are of the listed products only",
}


def add_indent_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    period = om._period(date_from, date_to)
    record["period"] = period

    summary = record.get("summary")
    if isinstance(summary, dict):
        total = _money(summary.get("total_indents"))
        summary["avg_indents_per_day"] = round(total / period["days"], 1)
        summary["pending_pct"] = _pct(_money(summary.get("pending_indents")), total)
        summary["rejected_pct"] = _pct(_money(summary.get("rejected_indents")), total)

    weeks = [w for w in (record.get("indent_trend") or []) if isinstance(w, dict)]
    for w in weeks:
        w["order_to_indent_pct"] = _pct(_money(w.get("order_value")), _money(w.get("indent_value")))
    if weeks:
        values = [_money(w.get("indent_value")) for w in weeks]
        best = max(range(len(weeks)), key=values.__getitem__)
        record["indent_trend_summary"] = {
            "weeks": len(weeks), "total_indent_value": round(sum(values), 2),
            "avg_per_week": round(sum(values) / len(weeks), 2),
            "busiest_week": {"week_start": weeks[best].get("week_start"), "indent_value": values[best]},
            "weeks_with_no_indents": sum(1 for v in values if not v),
        }
        indent_total = sum(values)
        order_total = sum(_money(w.get("order_value")) for w in weeks)
        record["indent_vs_order_totals"] = {"indent_value": round(indent_total, 2), "order_value": round(order_total, 2),
                                            "order_to_indent_pct": _pct(order_total, indent_total)}

    products = [p for p in (record.get("top_indented_products") or []) if isinstance(p, dict)]
    qty_total = sum(_money(p.get("quantity")) for p in products)
    for i, p in enumerate(products, start=1):
        p["rank"], p["qty_share_pct"] = i, _pct(_money(p.get("quantity")), qty_total)
    record["top_indented_products_totals"] = {"products": len(products), "quantity": round(qty_total, 2)}

    buckets = [b for b in (record.get("pending_indent_aging") or []) if isinstance(b, dict)]
    pending = sum(int(_money(b.get("count"))) for b in buckets)
    for b in buckets:
        b["share_pct"] = _pct(_money(b.get("count")), pending)
    if buckets:
        older = [b for b in buckets if str(b.get("bucket")) == "30+ Days"]
        record["pending_indent_aging_summary"] = {
            "pending_indents": pending, "older_than_30_days": int(_money(older[0].get("count"))) if older else None,
            "oldest_bucket_with_indents": next((b.get("bucket") for b in reversed(buckets) if _money(b.get("count"))), None)}
    return {"definitions": INDENT_DEFINITIONS}


# ---- the overview -----------------------------------------------------------------------------------
def pick(data: Any, *path: str) -> Any:
    for key in path:
        data = data.get(key) if isinstance(data, dict) else None
    return data

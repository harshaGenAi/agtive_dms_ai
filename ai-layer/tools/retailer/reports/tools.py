"""Retailer reports (RET005): the self-scoped analytics routes of the order, invoice and indent services.

Each route scopes by the caller's own org (order_service/router.py:_resolve_order_analytics_scope,
invoice_router.py:_resolve_invoice_analytics_scope, indent_service/router.py:_resolve_indent_analytics_scope), but not in the
same direction, and the tool descriptions say so:
  orders    the orders the retailer PLACED with its supplier (purchases)
  invoices  the invoices the retailer RAISED to its buyers (sales to farmers); what it owes its supplier is in RET004
  indents   the indents the retailer RAISED to its supplier
The figures are worked out in retailer_reports_metrics.py (reusing the partner order and invoice arithmetic). No role
restriction in the backend.

Not exposed: the Partner-only /reports/partner/* routes (PARTNER_ONLY, reports_service/router.py:21), the dealer_id
drill-down, category, risk-bucket, territory and geography filters (approver or network filters, a retailer has no
children), the analytics export routes (binary files) and the per-dealer / per-partner analytics routes that take an id from
the caller with no ownership check (order_service/router.py). The fields left out, and why, are in
tasks/2026-12-04/retailer-reports-ret005/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Num, call, package_result, retailer_tool
from tools.retailer.reports import metrics as rm

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_order_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Order analytics for the orders the retailer PLACED with its supplier (purchases), with the dates it covers in `period`:
    summary (orders, pending, completed, cancelled, completion rate, purchase returns, each against the period before),
    weekly trend with the busiest week, status mix, indent value against order value, top ordered products and most returned
    products (each with rank, average price and share). Orders farmers placed with the retailer are not included. With no
    dates it covers the last 30 days. Use for "how have my orders trended" or "what do I buy most". For a plain list use
    list_retailer_orders."""
    return await call(config, "/orders/analytics", dict(date_from=date_from, date_to=date_to,
                                                        top_products_limit=top_products_limit),
                      fields=rm.ORDER_ANALYTICS_FIELDS, record=True,
                      enrich=lambda rows: rm.add_order_analytics_figures(rows, date_from, date_to))


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_invoice_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many buyers to list in customer_outstanding, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Invoice analytics for the invoices the retailer RAISED to its buyers (its SALES to farmers), with the dates it covers
    in `period`: summary (invoiced, paid, pending, overdue, credited, collection rate and outstanding), the last six months'
    invoiced value with a summary, the status mix by amount, outstanding by age with shares, the buyers owing most
    (customer_outstanding, with rank and share) and receivables against payables. The invoices my supplier raised to me (what
    I owe) are NOT in any figure; payables here are only the unpaid debit notes I received. With no dates the summary covers
    the last 30 days; the trend, ageing, buyer outstanding and receivables are as of today. Use for "how much do farmers owe
    me" or "what is my collection rate". For what I owe my supplier use get_retailer_invoice_totals or
    get_retailer_account_position. For counts use get_retailer_invoice_summary."""
    return await call(config, "/orders/invoices/analytics", dict(
            date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit),
            fields=rm.INVOICE_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: rm.add_invoice_analytics_figures(rows, date_from, date_to))


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Indent analytics for the indents the retailer RAISED to its supplier, with the dates it covers in `period`: summary
    (total, pending, approved, rejected, conversion rate, each against the period before, plus per-day average and pending
    and rejected shares), the weekly indent value against order value with a summary and totals, the status share, the top
    indented products (rank and share) and the aging of pending indents with shares and how many are older than 30 days.
    With no dates it covers the last 30 days; the aging is as of today. Use for "how are my indents trending", "which
    products do I indent most" or "how old are my pending indents". For a plain list use list_retailer_indents."""
    return await call(config, "/indents/analytics", dict(date_from=date_from, date_to=date_to,
                                                         top_products_limit=top_products_limit),
                      fields=rm.INDENT_ANALYTICS_FIELDS, record=True,
                      enrich=lambda rows: rm.add_indent_analytics_figures(rows, date_from, date_to))


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_business_overview(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """One-page overview of the retailer's business for a period (last 30 days with no dates), from the three analytics at
    once: purchases (orders placed with my supplier: count, pending, completed, completion rate, returns), sales to farmers
    (invoiced, collected, collection rate, outstanding and overdue), receivables against payables, and indents (total,
    pending, approved, conversion rate, pending older than 30 days), each with the change against the period before where the
    backend gives one. A section the backend could not answer is empty and named in the note. Use for "how is my business
    doing" or "give me a summary of this month". For detail use get_retailer_order_analytics, get_retailer_invoice_analytics
    and get_retailer_indent_analytics; for what I owe my supplier use get_retailer_account_position."""
    args = dict(date_from=date_from, date_to=date_to)
    sections: dict[str, Any] = {}
    failed: dict[str, str] = {}
    source: dict[str, Any] = {}
    for name, path, fields, enrich in (
            ("orders", "/orders/analytics", rm.ORDER_ANALYTICS_FIELDS, rm.add_order_analytics_figures),
            ("invoices", "/orders/invoices/analytics", rm.INVOICE_ANALYTICS_FIELDS, rm.add_invoice_analytics_figures),
            ("indents", "/indents/analytics", rm.INDENT_ANALYTICS_FIELDS, rm.add_indent_analytics_figures)):
        reply = await call(config, path, args, fields=fields, record=True,
                           enrich=lambda rows, f=enrich: f(rows, date_from, date_to))
        body = json.loads(reply[0])
        source = source or body.get("source") or {}
        if body.get("ok") and isinstance(body.get("data"), dict):
            sections[name] = body["data"]
        else:
            failed[name] = str(body.get("error") or "no data")
    o, i, n = sections.get("orders"), sections.get("invoices"), sections.get("indents")
    data = {
        "period": rm.pick(o or i or n, "period"),
        "purchases": None if o is None else {
            **{k: rm.pick(o, "summary", k) for k in ("total_orders", "total_orders_change_pct", "pending_orders",
                                                     "completed_orders", "cancelled_orders", "order_conversion_rate",
                                                     "purchase_returns_count", "purchase_returns_value")},
            "top_product": _first(o, "top_ordered_products")},
        "sales_to_farmers": None if i is None else {
            **{k: rm.pick(i, "summary", k) for k in ("total_invoiced_value", "paid_amount", "outstanding_amount",
                                                     "overdue_amount", "credited_amount", "collection_rate")},
            "biggest_debtor": _first(i, "customer_outstanding", "dealer_name")},
        "receivables_vs_payables": None if i is None else rm.pick(i, "receivables_vs_payables"),
        "indents": None if n is None else {
            **{k: rm.pick(n, "summary", k) for k in ("total_indents", "total_indents_change_pct", "pending_indents",
                                                     "approved_indents", "rejected_indents", "indent_conversion_rate")},
            "pending_older_than_30_days": rm.pick(n, "pending_indent_aging_summary", "older_than_30_days")},
    }
    note: dict[str, Any] = {"scope": "purchases = orders I placed; sales_to_farmers = invoices I raised; indents = indents I raised",
                            "owed_to_supplier": "not here: use get_retailer_account_position"}
    if failed:
        note["unavailable"] = failed
    return package_result({"data": data}, source, record=True, note=note)


def _first(record: Any, key: str, field: str = "product_name") -> Any:
    rows = record.get(key) if isinstance(record, dict) else None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    return row.get(field) if row else None

"""Sub-Dealer reports and analytics (SDL005): the self-scoped analytics routes of the order, invoice, indent and inventory
services.

The four routes scope by the login, but not in the same direction, and the tool descriptions say so (see
sub_dealer_reports_metrics.py, which also holds the worked-out figures):
  orders     bought AND sold together (what I placed with my parent plus what my retailers placed with me)
  invoices   the invoices I RAISED to my retailers; what I owe my parent is in SDL008
  indents    the indents I RAISED to my parent
  inventory  my own warehouses AND those of the retailers beneath me

Roles: the inventory route lists "Sub-Dealer Admin" and "Sub-Dealer" (INVENTORY_ANALYTICS_ROLES, inventory_routers.py:38); the
order, invoice and indent routes only check the org type, so both Sub-Dealer roles are listed for all of them.

Not exposed: the `dealer_id` / `entity_id` drill-down filters (approver drill-down, not confirmed to belong to the caller's
network); the zone, division and state geography filters (partner filters); /analytics/export routes (downloads); /reports/partner/*
(Partner only, reports_service/router.py:23) and the admin analytics router (admin roles). The fields left out, and why, are in
tasks/2026-12-04/sub_dealer-reports-sdl005/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Num, Text, call, package_result, sub_dealer_tool
from tools.sub_dealer.reports import metrics as rm

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_order_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only this product category id") = None,
    territory: Text("Free-text territory match") = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Order analytics for a period, with the dates it covers in `period`: summary (orders, pending, completed, cancelled,
    completion rate, purchase returns, each against the period before), weekly trend with the busiest week, status mix, indent
    value against order value, top ordered products and most returned products (each with rank, average price and share). It
    mixes bought and sold orders as the backend does (the orders I placed with my parent and the ones my retailers placed with
    me), so it cannot say what I buy against what I sell; for that split use get_sub_dealer_order_totals. With no dates it
    covers the last 30 days. Use for "how have my orders trended" or "which products are ordered most". For a plain list use
    list_sub_dealer_orders."""
    return await call(config, "/orders/analytics", dict(
            date_from=date_from, date_to=date_to, category_id=category_id, territory=territory,
            top_products_limit=top_products_limit),
            fields=rm.ORDER_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: rm.add_order_analytics_figures(rows, date_from, date_to))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_invoice_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many retailers to list in customer_outstanding, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Invoice analytics for the invoices the sub-dealer RAISED to its retailers (its sales), with the dates it covers in
    `period`: summary (invoiced, paid, pending, overdue, credited, collection rate and outstanding), the last six months'
    invoiced value with a summary, the status mix by amount, outstanding by age with shares, the retailers owing most
    (customer_outstanding, with rank and share) and receivables against payables. The invoices my parent raised to me (what I
    owe) are NOT in any figure; payables here are only the unpaid debit notes I received. With no dates the summary covers the
    last 30 days; the trend, ageing, retailer outstanding and receivables are as of today. Use for "how much do my retailers
    owe me" or "what is my collection rate". For what I owe my parent use get_sub_dealer_invoice_totals with view received. For
    counts use get_sub_dealer_invoice_summary."""
    return await call(config, "/orders/invoices/analytics", dict(
            date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit),
            fields=rm.INVOICE_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: rm.add_invoice_analytics_figures(rows, date_from, date_to))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    territory: Text("Free-text territory match") = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Indent analytics for the indents the sub-dealer RAISED to its parent, with the dates it covers in `period`: summary
    (total, pending, approved, rejected, conversion rate, each against the period before, plus per-day average and pending and
    rejected shares), the weekly indent value against order value with a summary and totals, the status share, the top indented
    products (rank and share) and the aging of pending indents with shares and how many are older than 30 days. With no dates it
    covers the last 30 days; the aging is as of today. Use for "how are my indents trending", "which products do I indent most"
    or "how old are my pending indents". For a plain list use list_sub_dealer_indents."""
    return await call(config, "/indents/analytics", dict(
            date_from=date_from, date_to=date_to, territory=territory, top_products_limit=top_products_limit),
            fields=rm.INDENT_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: rm.add_indent_analytics_figures(rows, date_from, date_to))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_inventory_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only this product category id") = None,
    fast_moving_limit: Num("How many fast movers to list, 1 to 50 (default 5)", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow movers to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Inventory analytics, with the dates in `period`: summary (stock value, SKUs, low and out of stock, turnover and turnover
    in days, each against the period before), fast and slow moving products (ranked), stock availability, stock value by
    category (with shares and the largest) and stock aging by value. CAUTION: the figures cover the sub-dealer's own warehouses
    AND those of every retailer beneath it, not only its own stock (use get_sub_dealer_stock_report for that). Stock figures
    are a snapshot of today, or as of date_to; turnover and movers use the dates (the last 30 days with none). Use for "which
    products move slowly" or "what is my stock turnover". For current quantities use get_sub_dealer_stock_report."""
    return await call(config, "/inventories/analytics", dict(
            date_from=date_from, date_to=date_to, category_id=category_id, fast_moving_limit=fast_moving_limit,
            slow_moving_limit=slow_moving_limit),
            fields=rm.INVENTORY_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: rm.add_inventory_analytics_figures(rows, date_from, date_to))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_business_overview(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """One-page overview of the sub-dealer's business for a period (last 30 days with no dates), from the four analytics at
    once: orders (bought and sold together: count, pending, completed, completion rate, returns), sales to retailers (invoiced,
    collected, collection rate, outstanding and overdue), receivables against payables, indents (total, pending, approved,
    conversion rate, pending older than 30 days) and stock (value, SKUs, low and out of stock, turnover, slowest and fastest
    product; the stock covers retailers beneath me too), each with the change against the period before where the backend gives
    one. A section the backend could not answer is empty and named in the note. Use for "how is my business doing" or "give me
    a summary of this month". For detail use the matching analytics tool; for what I owe my parent use
    get_sub_dealer_invoice_totals."""
    args = dict(date_from=date_from, date_to=date_to)
    sections: dict[str, Any] = {}
    failed: dict[str, str] = {}
    source: dict[str, Any] = {}
    for name, path, fields, enrich, extra in (
            ("orders", "/orders/analytics", rm.ORDER_ANALYTICS_FIELDS, rm.add_order_analytics_figures, {}),
            ("invoices", "/orders/invoices/analytics", rm.INVOICE_ANALYTICS_FIELDS, rm.add_invoice_analytics_figures, {}),
            ("indents", "/indents/analytics", rm.INDENT_ANALYTICS_FIELDS, rm.add_indent_analytics_figures, {}),
            ("inventory", "/inventories/analytics", rm.INVENTORY_ANALYTICS_FIELDS, rm.add_inventory_analytics_figures, {})):
        reply = await call(config, path, {**args, **extra}, fields=fields, record=True,
                           enrich=lambda rows, f=enrich: f(rows, date_from, date_to))
        body = json.loads(reply[0])
        source = source or body.get("source") or {}
        if body.get("ok") and isinstance(body.get("data"), dict):
            sections[name] = body["data"]
        else:
            failed[name] = str(body.get("error") or "no data")
    data = rm.overview(sections)
    note: dict[str, Any] = {
        "scope": "orders = bought and sold together; sales_to_retailers = invoices I raised; indents = indents I raised; stock = my "
                 "warehouses and my retailers'",
        "owed_to_parent": "not here: use get_sub_dealer_invoice_totals with view received"}
    if failed:
        note["unavailable"] = failed
    return package_result({"data": data}, source, record=True, note=note)

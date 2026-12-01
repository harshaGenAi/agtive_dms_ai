"""Retailer reports (RET005): the self-scoped analytics routes of the order, invoice and indent services.

Each route scopes by the caller's own org (order_service/router.py:_resolve_order_analytics_scope,
invoice_router.py:_resolve_invoice_analytics_scope, indent_service/router.py:_resolve_indent_analytics_scope).
No role restriction in the backend.

Not exposed: the Partner-only /reports/partner/* routes (PARTNER_ONLY, reports_service/router.py:21),
the dealer_id drill-down and geography filters (they belong to approvers with children), the
analytics export routes (binary) and the per-dealer / per-partner analytics routes that take an id
from the caller with no ownership check (order_service/router.py:329-352).
"""
from langchain_core.runnables import RunnableConfig

from .._base import DateFrom, DateTo, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_order_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns order analytics for a period: summary totals, order trend, status mix, indent to order conversion, top ordered products and purchase returns. Use for "how have my orders trended" or "what do I buy most". Without dates it covers the last 30 days. For a plain list use list_retailer_orders."""
    return await call(config, "/orders/analytics", dict(date_from=date_from, date_to=date_to))


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_invoice_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns invoice analytics for a period: summary, invoice trend, status split, outstanding ageing, outstanding per supplier and receivables versus payables. Use for "how much have I paid versus owe" or "ageing of my dues". Without dates it covers the last 30 days. For single invoices use list_retailer_invoices."""
    return await call(config, "/orders/invoices/analytics", dict(date_from=date_from, date_to=date_to))


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_indent_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns indent analytics for a period: summary, indent trend, status share, top indented products and pending indent ageing. Use for "how are my indents trending" or "how old are my pending indents". Without dates it covers the last 30 days. For a plain list use list_retailer_indents."""
    return await call(config, "/indents/analytics", dict(date_from=date_from, date_to=date_to))

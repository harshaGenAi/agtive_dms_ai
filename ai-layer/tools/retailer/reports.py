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
    """Order analytics for the retailer for a period: totals, order trend, status mix, indent to
    order conversion and top products. Without dates it covers the last 30 days."""
    return await call(config, "/orders/analytics", locals())


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_invoice_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Invoice analytics for the retailer for a period: billed, paid, outstanding, overdue and
    ageing. Without dates it covers the last 30 days."""
    return await call(config, "/orders/invoices/analytics", locals())


@retailer_tool(module="RET005", roles=ROLES)
async def get_retailer_indent_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Indent analytics for the retailer for a period: volumes, values, indent versus order trend,
    status share, top indented products and pending ageing. Without dates it covers the last 30 days."""
    return await call(config, "/indents/analytics", locals())

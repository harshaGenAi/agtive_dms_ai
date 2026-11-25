"""FPO orders, invoices and indents: order_service/router.py, invoice_router.py, indent_service/router.py.

For an FPO caller these routes switch the scope to the login's own user_id (order._org / invoice._org /
indent._org), so an FPO sees only its own orders, invoices and indents. Role: "Fpo".

Not exposed: reorder, cancel and every write; export routes (files); order/invoice analytics
exports; audit-logs routes; the dealer/partner-only routes (retailer-parent-orders, my-products,
analytics drill-downs); the dealer_id/territory filters (not meaningful for an FPO); invoice
by-order and summary (covered by the invoice list); indent analytics (Dealer/Sub-Dealer/Retailer only).
"""
from langchain_core.runnables import RunnableConfig

from .._base import DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_summary(config: RunnableConfig):
    """Counts of the signed-in FPO's own orders by status."""
    return await call(config, "/orders/order-summary")


@fpo_tool(roles=ROLES)
async def list_my_fpo_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    status: Text("Order status, e.g. Sales Order Created, Invoice, Dispatched, In Transit, Delivered, Order Closed") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the signed-in FPO's own orders by status or date."""
    return await call(config, "/orders/list-orders", locals())


@fpo_tool(roles=ROLES)
async def list_my_fpo_order_history(
    config: RunnableConfig,
    search: Text("Order number") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The FPO's completed orders (delivered or closed)."""
    return await call(config, "/orders/order-history", locals())


@fpo_tool(roles=ROLES)
async def get_my_fpo_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Full detail of one of the FPO's own orders: items, amounts, supplier and status. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Delivery tracking timeline of one of the FPO's own orders. Needs the order id."""
    return await call(config, "/orders/tracking/{order_id}", locals())


@fpo_tool(roles=ROLES)
async def list_my_fpo_invoices(
    config: RunnableConfig,
    status: Text("Invoice status: issue, paid, partial_paid or over_due") = None,
    search: Text("Invoice number") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the invoices issued to the signed-in FPO, by status or date."""
    return await call(config, "/orders/invoices/list", locals())


@fpo_tool(roles=ROLES)
async def get_my_fpo_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_fpo_invoices")):
    """One invoice of the FPO with payment history. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent_summary(config: RunnableConfig):
    """Counts of the purchase indents (requests to buy) the signed-in FPO raised, by status."""
    return await call(config, "/indents/indent-summary")


@fpo_tool(roles=ROLES)
async def list_my_fpo_indents(
    config: RunnableConfig,
    search: Text("Indent id") = None,
    status: Text("Pending, Approved, Rejected, Modified, Partially Approved or Pending Dealer Response") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the purchase indents the signed-in FPO raised to its partner or dealer."""
    return await call(config, "/indents/list-indents", locals())


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_my_fpo_indents")):
    """Full detail of one of the FPO's own indents with items. Needs the indent id."""
    return await call(config, "/indents/get-indent/{indent_id}", locals())

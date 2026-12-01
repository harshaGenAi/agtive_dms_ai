"""FPO orders, invoices and indents: order_service/router.py, invoice_router.py, indent_service/router.py.

For an FPO caller these routes switch the scope to the login's own user_id (order._org / invoice._org /
indent._org), so an FPO sees only its own orders, invoices and indents. Role: "Fpo".

Not exposed: reorder, cancel and every write; export routes (files); order/invoice analytics
exports; audit-logs routes; the dealer/partner-only routes (retailer-parent-orders, my-products,
analytics drill-downs); the dealer_id/territory filters (not meaningful for an FPO); invoice
by-order and summary (covered by the invoice list); indent analytics (Dealer/Sub-Dealer/Retailer only).
"""
from langchain_core.runnables import RunnableConfig

from .._base import ORDER_LIST_FIELDS, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_summary(config: RunnableConfig):
    """Counts of the signed-in FPO's own orders by status (sales order, invoice, dispatch, in transit, delivered, closed) plus total value. Use for "how many orders are in transit". For the order rows use list_my_fpo_orders."""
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
    """The signed-in FPO's own orders: order number, status and amounts. Use for "my orders this month" or "orders in transit". Filter by status, date range or order number. Returns one page with the total. For only completed orders use list_my_fpo_order_history."""
    return await call(config, "/orders/list-orders", dict(
            search=search, status=status, date_from=date_from, date_to=date_to, sort_dir=sort_dir, skip=skip,
            limit=limit), fields=ORDER_LIST_FIELDS)


@fpo_tool(roles=ROLES)
async def list_my_fpo_order_history(
    config: RunnableConfig,
    search: Text("Order number") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The FPO's completed orders (delivered or closed): order number, status and amounts. Use for "my past orders". Filter by order number or date range. For orders still in progress use list_my_fpo_orders."""
    return await call(config, "/orders/order-history", dict(
            search=search, date_from=date_from, date_to=date_to, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_my_fpo_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Full detail of one of the FPO's own orders: items, amounts, supplier and status. Needs the order id from list_my_fpo_orders. For delivery progress use get_my_fpo_order_tracking."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id))


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Delivery tracking of one of the FPO's own orders: current step, steps, status history and supplier info. Use for "where is my order". Needs the order id from list_my_fpo_orders. For items and amounts use get_my_fpo_order."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id))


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
    """The invoices issued to the signed-in FPO: invoice number, order number, supplier name, amount and status. Use for "my unpaid invoices". Filter by status (issue, paid, partial_paid, over_due), number or date. Returns one page with the total."""
    return await call(config, "/orders/invoices/list", dict(
            status=status, search=search, date_from=date_from, date_to=date_to, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_my_fpo_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_fpo_invoices")):
    """One invoice of the FPO with supplier, GST number, billing address, credit summary and payment history. Needs the invoice id from list_my_fpo_invoices."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id))


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent_summary(config: RunnableConfig):
    """Counts of the purchase indents (requests to buy) the signed-in FPO raised, by status: pending, approved, rejected, modified, cancelled and completed. Use for "how many indents are pending". For the indent rows use list_my_fpo_indents."""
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
    """The purchase indents the signed-in FPO raised to its partner or dealer: indent id, dealer, status and date. Use for "my pending indents". Filter by status, indent id or date range. Returns one page with the total. For only counts use get_my_fpo_indent_summary."""
    return await call(config, "/indents/list-indents", dict(
            search=search, status=status, date_from=date_from, date_to=date_to, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_my_fpo_indents")):
    """Full detail of one of the FPO's own indents: dealer, partner, status and the requested items. Use for "what is in my indent". Needs the indent id from list_my_fpo_indents."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id))

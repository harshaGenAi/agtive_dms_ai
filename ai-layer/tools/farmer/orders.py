"""Farmer orders, invoices and returns: what the farmer bought from retailers.

Routes: order_service/router.py (/orders/order-summary, list-orders, get-order, tracking) and
invoice_router.py (/orders/invoices/...), returns_service/router.py (/returns/list-returns, get-return).
For org_type FARMER every one of these replaces org_id with the caller's own user_id (the order's
dealer_id is the farmer's user_id) and get/tracking re-check ownership, so a farmer sees only their own.
The dealer_id filter and sort_by are not offered to the model.

Not exposed: checkout/cancel/reorder/return-create (writes), exports and PDF downloads, order audit-logs
(network-wide), order analytics, cancellation reasons (create-form picker), return pickers
(/returns/warehouses, /returns/products, /returns/orders) and influencer-only /orders/influencer/...
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, farmer_tool

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def get_my_farmer_order_summary(config: RunnableConfig):
    """Counts of the farmer's own orders by status (created, approved, ready for pickup, collected, cancelled, closed)."""
    return await call(config, "/orders/order-summary")


@farmer_tool(roles=ROLES)
async def list_my_farmer_orders(
    config: RunnableConfig,
    search: Text("Order number or product text") = None,
    status: Text("Order status, e.g. Sales Order Created, Invoice, Ready for Pickup, Collected, Order Closed") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The farmer's own orders with status, retailer, amount and items. Use for "what did I order" or "my pending orders"."""
    return await call(config, "/orders/list-orders", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """Full detail of one of the farmer's own orders: items, prices, retailer and invoice. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@farmer_tool(roles=ROLES)
async def track_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """Status timeline of one of the farmer's own orders (submitted, approved, ready for pickup, collected). Use for "where is my order"."""
    return await call(config, "/orders/tracking/{order_id}", locals())


@farmer_tool(roles=ROLES)
async def list_my_farmer_invoices(
    config: RunnableConfig,
    status: Text("Invoice status: issue, paid, partial_paid, over_due") = None,
    search: Text("Invoice number") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The invoices issued to the farmer for their orders, with totals and paid amount."""
    return await call(config, "/orders/invoices/list", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_farmer_invoices")):
    """One of the farmer's own invoices with items and payment history. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@farmer_tool(roles=ROLES)
async def list_my_farmer_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The product returns the farmer has raised, with status."""
    return await call(config, "/returns/list-returns", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_farmer_returns")):
    """Detail of one of the farmer's own returns with items and status history."""
    return await call(config, "/returns/get-return/{return_id}", locals())

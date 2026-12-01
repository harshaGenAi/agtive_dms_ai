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

from .._base import (ORDER_LIST_FIELDS, Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call,
                     farmer_tool)

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def get_my_farmer_order_summary(config: RunnableConfig):
    """Counts of the farmer's own orders by status, with the total number of orders and their total value. The backend only has counters for Sales Order Created, Invoice, Dispatched, In Transit, Delivered, Order Closed and Collected, so orders that are APPROVED, Ready for Pickup or CANCELLED are in the total but in no status counter, and the value includes cancelled orders. Use for a quick count of orders; for a status that has no counter, filter list_my_farmer_orders by status."""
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
    """The farmer's own orders, newest first: order number, date, status, retailer, items, quantity and net amount. Use for "what did I order", "my pending orders" or "orders from last month"; filter by status, date, or order number or product text. Returns one page (at most 100 rows shown, with the total), so use get_my_farmer_order_summary for counts and totals."""
    return await call(config, "/orders/list-orders", dict(
            search=search, status=status, date_from=date_from, date_to=date_to, sort_dir=sort_dir, skip=skip,
            limit=limit), fields=ORDER_LIST_FIELDS)


@farmer_tool(roles=ROLES)
async def get_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """Everything about one of the farmer's own orders: items with quantity and price, discounts (product, coupon, reward points), GST, net amount, retailer, status, and the invoice if one was issued. Use when the farmer names an order or after list_my_farmer_orders. Needs the order id (the order_id field from list_my_farmer_orders, not the order number). For the step-by-step progress use track_my_farmer_order."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id))


@farmer_tool(roles=ROLES)
async def track_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """The progress of one of the farmer's own orders: each step (submitted, approved, ready for pickup, collected) with which are done and which is current, the status history, and whether the order is finished. Use for "where is my order" or "has it been approved". Needs the order id (the order_id field from list_my_farmer_orders, not the order number). For prices and items use get_my_farmer_order."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id))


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
    """The invoices issued to the farmer for their orders: invoice number, date, total, amount paid and status (issue, paid, partial_paid, over_due). Use for "my unpaid invoices" or "what do I owe"; filter by status, invoice number or date."""
    return await call(config, "/orders/invoices/list", dict(
            status=status, search=search, date_from=date_from, date_to=date_to, sort_dir=sort_dir, skip=skip,
            limit=limit))


@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_farmer_invoices")):
    """One of the farmer's own invoices in full: items, totals, tax and payment history. Use after list_my_farmer_invoices. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id))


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
    """The product returns the farmer has raised: return number, date, reason (expired, damaged, other) and status. Use for "my returns" or "was my return approved"; filter by status, reason, return number or date."""
    return await call(config, "/returns/list-returns", dict(
            search=search, status=status, return_reason=return_reason, date_from=date_from, date_to=date_to,
            skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def get_my_farmer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_farmer_returns")):
    """One of the farmer's own returns in full: items, reason, status and the history of status changes. Use after list_my_farmer_returns. Needs the return id."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id))

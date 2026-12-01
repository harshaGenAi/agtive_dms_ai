"""Retailer orders (RET002): order_service/router.py. The backend scopes by the caller's org.

For a retailer the order list, summary, detail and tracking cover the orders it PLACED with its
parent (purchases): the backend filters on dealer_id = own org and requester_type RETAILER, and
get-order and tracking check ownership (service._check_ownership).

Not exposed: /orders/retailer-parent-orders (lists orders across all retailers with no org filter,
order_service/router.py:639), the dealer_id drill-down filter, order-history (list-orders with a
status already covers it), reorder/cancel/approve/dispatch and other state changes (writes),
export (binary) and the audit-log route (network-wide). /orders/my-products (own stock) is in
catalog.py.
"""
from langchain_core.runnables import RunnableConfig

from .._base import ORDER_LIST_FIELDS, Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_summary(config: RunnableConfig):
    """Returns counts of the retailer's own purchase orders by status: total, sales order, invoice, dispatch, in transit, delivered, order closed and collected, plus total value. Use for "how many orders are in transit". To see the orders themselves use list_retailer_orders."""
    return await call(config, "/orders/order-summary")


@retailer_tool(module="RET002", roles=ROLES)
async def list_retailer_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status exactly as shown in get_retailer_order_summary") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the orders the retailer placed with its supplier: order number, status, amounts and dates, one page with the total. Use to find orders by status, priority, territory or date, for example "my orders not yet delivered". For counts use get_retailer_order_summary; for one order use get_retailer_order."""
    return await call(config, "/orders/list-orders", dict(
            search=search, territory=territory, status=status, priority=priority, date_from=date_from,
            date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit), fields=ORDER_LIST_FIELDS)


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """Returns the full detail of one of the retailer's orders: items, status, amounts and supplier. Use for "what is in order X". Needs the order id from list_retailer_orders. For delivery progress use get_retailer_order_tracking; for its invoice use get_retailer_invoice_by_order."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id))


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """Returns the delivery tracking of one of the retailer's orders: current step, the steps (created, invoiced, dispatched, in transit, delivered) and status history. Use for "where is my order". Needs the order id from list_retailer_orders. For the items and amounts use get_retailer_order."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id))

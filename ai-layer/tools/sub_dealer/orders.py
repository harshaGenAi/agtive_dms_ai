"""Sub-Dealer orders and deliveries (SDL003): order_service/router.py. Scoped by org in the backend.

A sub-dealer is on both sides: orders it placed with its parent (requester_type SUB_DEALER) and orders
its retailers placed with it (parent_type SUB_DEALER); the backend ORs both (order_service/
repository.py:1206) and has no `view` filter. Roles: no role check on these GET routes, so both
Sub-Dealer roles are listed.

The `dealer_id` drill-down filter is not exposed (meant for approvers; the analytics versions do not
confirm the dealer belongs to the caller's network).

Not exposed: /orders/retailer-parent-orders (lists orders across organisations); /orders/{partner,
dealer}/{id}/analytics (login-only with a caller-supplied id); /orders/my-products entity_id override
(the inventory tool takes the caller's own stock only); /orders/audit-logs; /orders/cancellation-reasons
(only feeds the cancel form); /order-history (same data as list with status filters); /export and
/analytics/export (downloads); all PUT/POST routes (approve, dispatch, deliver, cancel, create).
Order analytics is under Reports (SDL005).
"""
from langchain_core.runnables import RunnableConfig

from .._base import ORDER_LIST_FIELDS, Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_summary(config: RunnableConfig):
    """Counts of the sub-dealer's orders by status (sales order created, invoice, dispatched, in
    transit, delivered, order closed) plus total value, for orders placed with its parent and
    received from its retailers. Use for "how many orders are in transit". To see the orders use
    list_sub_dealer_orders."""
    return await call(config, "/orders/order-summary")


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def list_sub_dealer_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status exactly as shown in get_sub_dealer_order_summary") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's orders, placed with its parent and received from its retailers, with order
    number, status, priority and date. Use for "orders waiting for delivery" or "my orders last
    week". Filter by status, priority, territory or dates. For counts use
    get_sub_dealer_order_summary."""
    return await call(config, "/orders/list-orders", dict(
            search=search, territory=territory, status=status, priority=priority, date_from=date_from,
            date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit), fields=ORDER_LIST_FIELDS)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Full detail of one order: items, status and amounts. Needs the order id from
    list_sub_dealer_orders. Use for "show order X". For delivery progress use
    get_sub_dealer_order_tracking; for its invoice use get_sub_dealer_invoice_by_order."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id))


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Delivery tracking for one order: current step, steps (created, invoiced, dispatched, in transit,
    delivered) and status history with dates. Needs the order id from list_sub_dealer_orders. Use
    for "where is my order X". For items and amounts use get_sub_dealer_order."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id))

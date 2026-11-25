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

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_summary(config: RunnableConfig):
    """Counts of the sub-dealer's orders by status (for example Sales Order Created, Invoice,
    Dispatched, In Transit, Delivered, Order Closed), both orders it placed with its parent and
    orders its retailers placed with it."""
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
    """List the sub-dealer's orders (placed with its parent and received from its retailers) with
    filters. Use to find orders by status, priority or date range, for example orders still waiting
    for dispatch or delivery."""
    return await call(config, "/orders/list-orders", locals())


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Full detail of one order: items, status and amounts. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Delivery tracking steps for one order (created, invoiced, dispatched, in transit,
    delivered). Needs the order id."""
    return await call(config, "/orders/tracking/{order_id}", locals())

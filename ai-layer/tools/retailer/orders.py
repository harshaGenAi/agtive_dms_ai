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

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_summary(config: RunnableConfig):
    """Counts of the retailer's own purchase orders by status (for example Sales Order Created,
    Invoice, Dispatched, In Transit, Delivered, Order Closed)."""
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
    """List the orders the retailer placed with its supplier, with filters. Use to find orders by
    status, priority or date, for example orders not yet delivered."""
    return await call(config, "/orders/list-orders", locals())


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """Full detail of one of the retailer's orders: items, status, amounts and supplier. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """Delivery tracking steps for one of the retailer's orders (created, invoiced, dispatched,
    in transit, delivered). Needs the order id."""
    return await call(config, "/orders/tracking/{order_id}", locals())

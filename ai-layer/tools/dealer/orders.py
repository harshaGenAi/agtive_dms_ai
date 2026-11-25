"""Dealer orders and deliveries (DLR006): order_service/router.py. Scoped by org in the backend.

The `dealer_id` drill-down filter is not exposed: it is meant for approvers, and doc 18 notes
the analytics versions do not confirm the dealer belongs to the caller's network.
Not exposed: /orders/retailer-parent-orders (lists orders across organisations, doc 21).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, dealer_tool


@dealer_tool(module="DLR006")
async def get_my_order_summary(config: RunnableConfig):
    """Counts of the dealer's orders by status (for example Sales Order Created, Invoice,
    Dispatched, In Transit, Delivered, Order Closed)."""
    return await call(config, "/orders/order-summary")


@dealer_tool(module="DLR006")
async def list_my_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status exactly as shown in get_my_order_summary") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealer's orders with filters. Use to find orders by status, priority or date
    range, for example orders still waiting for dispatch or delivery."""
    return await call(config, "/orders/list-orders", locals())


@dealer_tool(module="DLR006")
async def get_my_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_orders")):
    """Full detail of one order: items, status and amounts. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@dealer_tool(module="DLR006")
async def get_my_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_my_orders")):
    """Delivery tracking steps for one order (created, invoiced, dispatched, in transit,
    delivered). Needs the order id."""
    return await call(config, "/orders/tracking/{order_id}", locals())


@dealer_tool(module="DLR010")
async def get_my_order_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Order analytics for the dealer for a period: totals, trend and status mix."""
    return await call(config, "/orders/analytics", locals())

"""Order management (PRT011): order_service/router.py. Scoped by org in the backend.

Not exposed: /orders/retailer-parent-orders (lists orders across organisations, doc 21);
/orders/dealer/{dealer_id}/analytics and /orders/partner/{partner_id}/analytics (login-only, caller-supplied
id, no ownership check); /orders/my-products (stock picker for the customer-order form, takes an
entity_id with no ownership check); /orders/cancellation-reasons (static list feeding the cancel write);
write routes, exports, B2C/farmer/influencer routes (other portals).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, partner_tool


@partner_tool(module="PRT011")
async def get_order_summary(config: RunnableConfig):
    """Counts of orders by status (for example Sales Order Created, Invoice, In Transit,
    Delivered, Order Closed)."""
    return await call(config, "/orders/order-summary")


@partner_tool(module="PRT011")
async def list_orders(
    config: RunnableConfig,
    search: Text("Order number or dealer name") = None,
    dealer_id: Text("Only orders for this dealer id") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status exactly as shown in get_order_summary") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List orders with filters. Use to find orders by status, dealer, territory, priority
    or date range."""
    return await call(config, "/orders/list-orders", locals())


@partner_tool(module="PRT011")
async def get_order(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Full detail of one order: items, dealer, status and amounts. Needs the order id."""
    return await call(config, "/orders/get-order/{order_id}", locals())


@partner_tool(module="PRT011")
async def get_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Delivery tracking steps for one order (created, invoiced, dispatched, in transit,
    delivered). Needs the order id."""
    return await call(config, "/orders/tracking/{order_id}", locals())


@partner_tool(module="PRT009")
async def get_order_analytics(
    config: RunnableConfig,
    dealer_id: Text("Only this dealer's orders") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Order analytics for the partner's network: totals, trend, status mix and top dealers
    for a period. Use dealer_id to drill into one dealer."""
    return await call(config, "/orders/analytics", locals())


@partner_tool(module="PRT011")
async def list_order_history(
    config: RunnableConfig,
    search: Text("Order number or dealer name") = None,
    dealer_id: Text("Only completed orders for this dealer id") = None,
    territory: Text("Territory name") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List completed orders (Delivered, Collected, Order Closed), i.e. order history, for the
    partner's network. Use for "what was delivered last month"."""
    return await call(config, "/orders/order-history", locals())


@partner_tool(module="PRT011")
async def list_order_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "APPROVE", "DISPATCH", "IN_TRANSIT", "READY_FOR_PICKUP",
                   "COLLECT", "DELIVER", "CLOSE", "CANCEL") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of order events (placed, approved, dispatched, delivered, cancelled and so on)
    for the partner's own network: who did what and when."""
    return await call(config, "/orders/audit-logs", locals())

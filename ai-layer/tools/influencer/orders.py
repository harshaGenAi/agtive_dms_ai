"""Influencer orders: order_service/router.py, the /orders/influencer/... GET routes.

Both call _require_influencer and read by the caller's own user_id (list_orders_placed_by,
get_order_for_influencer), so only orders the influencer placed are visible. Orders attributed to
the influencer's referral links are in campaigns.py (list_influencer_campaign_orders).

Not exposed: cart, checkout, reorder and cancel routes (writes), and the generic /orders/* routes
(for an influencer they scope by user id, which does not match how influencer orders are stored).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def list_influencer_placed_orders(
    config: RunnableConfig,
    farmer_id: Text("Only this farmer's orders: farmer user id from list_influencer_farmers") = None,
    status: Text("completed (default), processing, all, or an exact order status") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Orders the influencer placed, for a farmer on their roster or for themselves."""
    return await call(config, "/orders/influencer/order-history", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_placed_order_tracking(
    config: RunnableConfig, order_id: Required("Order id as shown in list_influencer_placed_orders"),
):
    """The tracking timeline of one order the influencer placed. Needs the order id."""
    return await call(config, "/orders/influencer/tracking/{order_id}", locals())

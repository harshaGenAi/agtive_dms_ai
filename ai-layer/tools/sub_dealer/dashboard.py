"""Sub-Dealer dashboard (SDL001): dealer_service/router.py and the notification feed.

The {org_id} in these paths is the logged-in sub-dealer's own id, filled from the login. The
dashboard route only lets a dealer-tier user open its own id (or an admin), and /performance checks
only that you are logged in (dealer_service/router.py:1404), so the id must never come from the model.
Open to both Sub-Dealer roles (no role check in the backend).

Not exposed: mark-read / read-all / dismiss notification routes (writes); the per-source
/activities/dealer/notifications feed (the unified /notifications feed covers it).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Num, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def get_sub_dealer_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
    child_id: Text("Only this retailer under the sub-dealer") = None,
    state: Text("Only this state") = None,
    territory_id: Num("Only this territory id") = None,
    indent_limit: Num("How many pending indent requests to include, 1 to 50", ge=1, le=50) = None,
):
    """The sub-dealer's own dashboard in one call: KPIs, sales and order trend, stock health,
    receivables ageing and pending indent requests from its retailers. Use for broad questions like
    "how is my business doing" or "what needs attention". For one specific list use the dedicated
    tool."""
    return await call(config, "/dealers/{org_id}/dashboard-overview", dict(
            period=period, child_id=child_id, state=state, territory_id=territory_id, indent_limit=indent_limit))


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def get_sub_dealer_performance(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7, 30, 90 or 365", ge=7, le=365) = None,
):
    """The sub-dealer's own performance for a period: total sales, total indents, deliveries today,
    satisfaction, sales chart and product trends. Use for "how were my sales this month". For a
    broader overview use get_sub_dealer_dashboard; for detailed order analysis use
    get_sub_dealer_order_analytics."""
    return await call(config, "/dealers/{org_id}/performance", dict(period=period))


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def list_sub_dealer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread notifications") = None,
    source: Choice("Where the notification came from", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The signed-in user's own notifications with title, message, source (order, indent, activity,
    campaign), read status and date. Use for "what is new" or "any unread notifications". Filter by
    read or unread and by source. Returns one page with the total."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))

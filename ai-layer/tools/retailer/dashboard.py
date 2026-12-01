"""Retailer dashboard (RET001): dealer_service/router.py and common/notification_router.py.

The {org_id} in the dashboard path is the logged-in retailer's own id, filled from the login. The
backend lets a retailer open only its own dashboard (admins or self), and the id never comes from
the model anyway. The notification feed is scoped to the logged-in user by the backend.

Not exposed: /dealers/{id}/performance (login-only check with a caller-supplied id and no ownership
check, dealer-detail view), the child/state/territory dashboard filters (a retailer has no children),
the notification mark-as-read/read-all/dismiss routes (writes) and /unread-count (the list already
answers it). Notifications have no menu module, so they follow the portal and role only.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Num, Skip, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET001", roles=ROLES)
async def get_retailer_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
    indent_limit: Num("How many pending indents to include, 1 to 50", ge=1, le=50) = None,
):
    """Returns the retailer's own dashboard in one call: KPIs, average order value, sales and order trend, stock health, receivables ageing and pending indents. Use for broad questions like "how is my shop doing" or "what needs my attention". For one specific list or count use the matching summary or list tool instead."""
    return await call(config, "/dealers/{org_id}/dashboard-overview", dict(period=period, indent_limit=indent_limit))


@retailer_tool(module=None, roles=ROLES)
async def list_retailer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Choice("Notification source", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the logged-in user's notifications: source, type, title, message, read flag and created date, one page with the total. Use for "do I have any new notifications" or "what changed on my orders". Filter by unread or read and by source (order, indent, campaign, activity)."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))

"""Influencer notifications: influencer_service/routers/notification_router.py and the unified feed
in common/notification_router.py. Both are keyed on the caller's user_id; the influencer one also
requires org_type INFLUENCER.

Not exposed: mark-as-read and dismiss (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Skip, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def list_influencer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = read only, false = unread only") = None,
    source: Choice("Category", "CAMPAIGN", "PAYOUT", "COMMISSION", "ONBOARDING", "ORDER_REFERRAL", "ORDER_BEHALF") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the influencer's notifications about campaigns, payouts, commissions, onboarding and orders, with title, body, category, date and read state. Use for "any new notifications" or "payout alerts". Filter by read state or category. For only a count use get_influencer_unread_notification_count."""
    return await call(config, "/influencer/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_unread_notification_count(config: RunnableConfig):
    """Returns how many unread notifications the influencer has, as a single number. Use for "do I have new notifications" or "how many unread". To read the notifications themselves use list_influencer_notifications."""
    return await call(config, "/influencer/notifications/unread-count")


@influencer_tool(roles=ROLES)
async def list_influencer_all_notifications(
    config: RunnableConfig,
    is_read: Flag("true = read only, false = unread only") = None,
    source: Choice("Source", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the influencer's combined notification feed across campaigns, orders, indents and activities, with source, type, title, message, read state and date. Use for "all my alerts". For payout or commission alerts use list_influencer_notifications instead."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))

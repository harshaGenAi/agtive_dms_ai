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
    """The influencer's notifications about campaigns, payouts, commissions, onboarding and orders."""
    return await call(config, "/influencer/notifications/", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_unread_notification_count(config: RunnableConfig):
    """How many unread notifications the influencer has."""
    return await call(config, "/influencer/notifications/unread-count")


@influencer_tool(roles=ROLES)
async def list_influencer_all_notifications(
    config: RunnableConfig,
    is_read: Flag("true = read only, false = unread only") = None,
    source: Choice("Source", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The influencer's combined notification feed across campaigns, orders and activities."""
    return await call(config, "/notifications/", locals())

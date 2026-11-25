"""Influencers, seen by the Super Admin: influencer_service /admin/influencers*, /admin/influencer-activity/*,
plus campaign_service /campaigns/admin/* and /wallet/admin/transactions.

These are platform-wide: no ownership filter, any influencer id works (the routes are Super Admin /
Admin only). Not exposed: the CSV/Excel/PDF export and every write route.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, Text, call, super_admin_tool

InfluencerId = Required("Influencer id (UUID) from admin_list_influencers")


@super_admin_tool()
async def admin_list_influencers(
    config: RunnableConfig, search: Text("Name, email or mobile") = None,
    status: Choice("Status", "active", "inactive", "pending", "rejected") = None,
    period: Choice("Onboarded in", "this_week", "this_month") = None,
    state: Text("State, partial match") = None, city: Text("City, partial match") = None,
    include_deleted: Flag("Include deactivated influencers") = None,
    sort_by: Text("Sort field, e.g. name, status, state") = None, sort_dir: Choice("Sort direction", "asc", "desc") = None,
    skip: Skip = None, limit: Limit = None,
):
    """All influencers on the platform with status and onboarding state."""
    return await call(config, "/admin/influencers", locals())


@super_admin_tool()
async def admin_get_influencer_summary(config: RunnableConfig):
    """Influencer dashboard numbers: total, active, pending and earnings."""
    return await call(config, "/admin/influencers/summary")


@super_admin_tool()
async def admin_get_influencer_profile(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's profile, documents, bank details, KYC and account status."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/profile", locals())


@super_admin_tool()
async def admin_get_influencer_financials(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's wallet balance, pending commission and payouts in transit or settled."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/financials", locals())


@super_admin_tool()
async def admin_list_influencer_campaigns(config: RunnableConfig, influencer_id: InfluencerId):
    """Campaigns an influencer joined or was assigned, with sales and commission per campaign."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/campaigns", locals())


@super_admin_tool()
async def admin_list_influencer_orders(
    config: RunnableConfig, influencer_id: InfluencerId, skip: Skip = None, limit: Limit = None,
):
    """Orders attributed to one influencer across every campaign."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/orders", locals())


@super_admin_tool()
async def admin_list_influencer_earning_trackers(
    config: RunnableConfig, influencer_id: InfluencerId,
    sort_by: Text("Sort field, e.g. request_date, payout_amount") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """Every payout request one influencer has made, with amounts and payment status."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/earning-trackers", locals())


@super_admin_tool()
async def admin_get_influencer_activity_timeline(
    config: RunnableConfig, influencer_id: InfluencerId, action: Text("Action text, partial match, e.g. PAYOUT") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """One influencer's activity feed, newest first."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/activity-timeline", locals())


@super_admin_tool()
async def admin_get_influencer_onboarding_timeline(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's onboarding trail, oldest first."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/onboarding-timeline", locals())


@super_admin_tool()
async def admin_list_top_earning_influencers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """Influencers ranked by total commission earned."""
    return await call(config, "/admin/influencer-activity/analytics/top-earners", locals())


@super_admin_tool()
async def admin_list_top_influencers_by_sales(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """Influencers ranked by total order sales value."""
    return await call(config, "/campaigns/admin/analytics/top-influencers", locals())


@super_admin_tool()
async def admin_list_all_influencer_orders(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None,
    sort_by: Text("Sort field, e.g. created_date, purchase_value") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """Every order attributed to any influencer; optionally narrowed to one."""
    return await call(config, "/campaigns/admin/influencer-orders", locals())


@super_admin_tool()
async def admin_list_all_influencer_wallet_transactions(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None,
    partner_id: Text("Narrow to one partner id") = None,
):
    """Every wallet transaction across influencers and partners; optionally narrowed."""
    return await call(config, "/wallet/admin/transactions", locals())


@super_admin_tool()
async def admin_search_influencer_audit_logs(
    config: RunnableConfig, influencer_id: Text("Influencer id") = None, actor_id: Text("Who did it, user id") = None,
    action: Text("Action text, partial match, e.g. DOCUMENT") = None, entity_type: Text("Entity type") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """Audit log of actions on influencer accounts across the platform."""
    return await call(config, "/admin/influencer-activity/audit-logs", locals())

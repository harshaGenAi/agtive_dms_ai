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
    """One page of all influencers on the platform: name, email and mobile (masked), status, onboarding status, state, city and created date. Use for "which influencers are pending approval". Filter by status, period, state, city or search. For totals use admin_get_influencer_summary."""
    return await call(config, "/admin/influencers", dict(
            search=search, status=status, period=period, state=state, city=city, include_deleted=include_deleted,
            sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit))


@super_admin_tool()
async def admin_get_influencer_summary(config: RunnableConfig):
    """Influencer dashboard numbers across the platform: total influencers, active influencers, total payout value and pending payout value. Use for "how many influencers are active". For the individual influencers use admin_list_influencers."""
    return await call(config, "/admin/influencers/summary")


@super_admin_tool()
async def admin_get_influencer_profile(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's profile: name, contact, status, onboarding status and source, date of birth, address, plus documents, bank details and KYC. Needs the influencer id from admin_list_influencers. Use for "show this influencer's KYC"."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/profile", dict(influencer_id=influencer_id))


@super_admin_tool()
async def admin_get_influencer_financials(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's money position: per-partner wallet balance and pending commission, the ledger and payouts. Needs the influencer id from admin_list_influencers. Use for "what is this influencer's wallet balance". For payout requests use admin_list_influencer_earning_trackers."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/financials", dict(influencer_id=influencer_id))


@super_admin_tool()
async def admin_list_influencer_campaigns(config: RunnableConfig, influencer_id: InfluencerId):
    """Campaigns one influencer joined or was assigned: campaign name and status, partner, join type, tier, commission rate, order count, order value and commission. Needs the influencer id from admin_list_influencers. For platform-wide campaign figures use admin_get_campaign_analytics."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/campaigns", dict(influencer_id=influencer_id))


@super_admin_tool()
async def admin_list_influencer_orders(
    config: RunnableConfig, influencer_id: InfluencerId, skip: Skip = None, limit: Limit = None,
):
    """One page of orders attributed to one influencer across every campaign: order number, status, farmer, campaign and referral. Needs the influencer id from admin_list_influencers. For orders of all influencers use admin_list_all_influencer_orders."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/orders", dict(
            influencer_id=influencer_id, skip=skip, limit=limit))


@super_admin_tool()
async def admin_list_influencer_earning_trackers(
    config: RunnableConfig, influencer_id: InfluencerId,
    sort_by: Text("Sort field, e.g. request_date, payout_amount") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """Every payout request one influencer has made: partner, available earnings, payout amount, request date, payment method and status. Needs the influencer id from admin_list_influencers. Use for "has this influencer been paid". For wallet balance use admin_get_influencer_financials."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/earning-trackers", dict(
            influencer_id=influencer_id, sort_by=sort_by, sort_dir=sort_dir))


@super_admin_tool()
async def admin_get_influencer_activity_timeline(
    config: RunnableConfig, influencer_id: InfluencerId, action: Text("Action text, partial match, e.g. PAYOUT") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """Audit-style activity feed of one influencer, newest first: when, who (actor), what action and on which entity, with old and new values. Needs the influencer id from admin_list_influencers. Filter by action or dates. For all influencers use admin_search_influencer_audit_logs."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/activity-timeline", dict(
            influencer_id=influencer_id, action=action, date_from=date_from, date_to=date_to, skip=skip,
            limit=limit))


@super_admin_tool()
async def admin_get_influencer_onboarding_timeline(config: RunnableConfig, influencer_id: InfluencerId):
    """Onboarding trail of one influencer, oldest first: when, who (actor) and what action moved the onboarding along, with old and new values. Needs the influencer id from admin_list_influencers. Use for "how did this influencer get onboarded". For later activity use admin_get_influencer_activity_timeline."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/onboarding-timeline", dict(
            influencer_id=influencer_id))


@super_admin_tool()
async def admin_list_top_earning_influencers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """One page of influencers ranked by total commission earned: rank, name, total payouts and total commission earned. Use for "who are the top earning influencers". For a ranking by order sales use admin_list_top_influencers_by_sales."""
    return await call(config, "/admin/influencer-activity/analytics/top-earners", dict(skip=skip, limit=limit))


@super_admin_tool()
async def admin_list_top_influencers_by_sales(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """One page of influencers ranked by total order sales value: rank, name, total orders, total sales value and commission earned. Use for "which influencers bring the most sales". For a ranking by commission use admin_list_top_earning_influencers."""
    return await call(config, "/campaigns/admin/analytics/top-influencers", dict(skip=skip, limit=limit))


@super_admin_tool()
async def admin_list_all_influencer_orders(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None,
    sort_by: Text("Sort field, e.g. created_date, purchase_value") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page of orders attributed to any influencer on the platform: date, farmer, product, quantity, pincode, purchase value, commission earned, fulfilled by and status. Optionally narrow to one influencer. For one influencer's orders by campaign use admin_list_influencer_orders."""
    return await call(config, "/campaigns/admin/influencer-orders", dict(
            influencer_id=influencer_id, sort_by=sort_by, sort_dir=sort_dir))


@super_admin_tool()
async def admin_list_all_influencer_wallet_transactions(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None,
    partner_id: Text("Narrow to one partner id") = None,
):
    """One page of wallet ledger transactions across all influencers and partners: partner, reference, amount and closing balance. Optionally narrow to one influencer or partner. Use for "show recent wallet credits". For one influencer's balance use admin_get_influencer_financials."""
    return await call(config, "/wallet/admin/transactions", dict(influencer_id=influencer_id, partner_id=partner_id))


@super_admin_tool()
async def admin_search_influencer_audit_logs(
    config: RunnableConfig, influencer_id: Text("Influencer id") = None, actor_id: Text("Who did it, user id") = None,
    action: Text("Action text, partial match, e.g. DOCUMENT") = None, entity_type: Text("Entity type") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """Audit log of actions on influencer accounts across the platform, showing who did what and when: actor, action, entity, and old and new values. Filter by influencer, actor, action, entity type or dates. Use for "who approved this influencer's documents"."""
    return await call(config, "/admin/influencer-activity/audit-logs", dict(
            influencer_id=influencer_id, actor_id=actor_id, action=action, entity_type=entity_type,
            date_from=date_from, date_to=date_to, skip=skip, limit=limit))

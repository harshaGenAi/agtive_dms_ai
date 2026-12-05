"""Influencers, seen by the Super Admin: influencer_service /admin/influencers*, /admin/influencer-activity/*,
plus campaign_service /campaigns/admin/* and /wallet/admin/transactions.

These are platform-wide with no ownership filter: any influencer id works. Every route is gated Super Admin / Admin only
(SUPER_ADMIN_ONLY in influencer_admin_router.py, influencer_router.py, campaign_service and wallet routers), and the tools are
gated Super Admin only, so taking a caller-supplied influencer id is safe here.

Privacy: these rows carry KYC, bank, UPI and wallet payouts of individuals. Every answer is rebuilt from a whitelist
(super_admin_influencers_metrics.py): no phone, email, Aadhaar or PAN number, bank account, IFSC, UPI id, document link, address, GPS or
date of birth is returned, only yes/no facts and counts. The audit log's old and new values hold those numbers, so only the names of
the changed fields are returned. Settlement references and reviewer ids are dropped.

Paging: the platform order list, the platform wallet ledger, earning trackers, campaigns, financials and the onboarding timeline return
every row in one reply (no paging); the tools read them whole, filter and total over all rows, and show 25 unless asked. The influencer
list, one influencer's orders and the audit log are paged; admin_get_influencer_totals and admin_get_influencer_order_totals read
every page (up to 30 pages of 100) and say when the cap is hit.

Not exposed: the influencer list export (a file) and every write route (create, update, deactivate, documents, bank accounts).
The fields left out, and why, are in tasks/2026-12-04/super_admin-influencers-adminfluencers/.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, Text, call, package_result, super_admin_tool
from tools.super_admin.end_users import totals as et
from tools.super_admin.influencers import metrics as im

InfluencerId = Required("Influencer id (UUID) from admin_list_influencers")
Rows = Num("Rows to show, 1 to 100 (25 when not given); the totals always cover every row", ge=1, le=100)
_ENTRY = Choice("Only this kind of ledger entry", "commission", "commission_reversal", "payout_requested", "payout_settled")


async def _influencer_names(config: RunnableConfig) -> dict[str, str]:
    """influencer_id -> name, from every page of the influencer list. A failure gives an empty map (rows then show no name)."""
    scan, failure = await et.scan_all(config, "/admin/influencers", dict(include_deleted=True), fields=["influencer_id", "name"])
    if failure or scan is None:
        return {}
    return {str(r["influencer_id"]): str(r["name"]) for r in scan.rows if r.get("influencer_id") and r.get("name")}


@super_admin_tool()
async def admin_list_influencers(
    config: RunnableConfig, search: Text("Name, email or mobile to look for (never shown in the answer)") = None,
    status: Choice("Status", "active", "inactive", "pending", "rejected") = None,
    period: Choice("Onboarded in", "this_week", "this_month") = None,
    state: Text("State, partial match") = None, city: Text("City, partial match") = None,
    include_deleted: Flag("Include deactivated influencers") = None,
    sort_by: Text("Sort field: name, status, onboarding_status, state, city or created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None, skip: Skip = None, limit: Limit = None,
):
    """One page of influencers on the platform, newest first, 25 unless you pass a limit (at most 100), with the total: influencer_id, name, status, onboarding_status, awaiting_approval, state, city, member_since and member_days. The note has this page's counts. Phone, email and user id are never returned. Use for "which influencers are pending approval" or "influencers in Karnataka". Filter by status, period, state, city or search. For counts over every influencer use admin_get_influencer_totals; for payout totals use admin_get_influencer_summary."""
    return await call(config, "/admin/influencers", dict(
        search=search, status=status, period=period, state=state, city=city, include_deleted=include_deleted, sort_by=sort_by,
        sort_dir=sort_dir, skip=skip, limit=limit or im.DEFAULT_PAGE), fields=im.LIST_FIELDS, enrich=im.add_list_figures)


@super_admin_tool()
async def admin_get_influencer_totals(
    config: RunnableConfig, status: Choice("Only this status", "active", "inactive", "pending", "rejected") = None,
    state: Text("State, partial match") = None, city: Text("City, partial match") = None,
    period: Choice("Onboarded in", "this_week", "this_month") = None,
    include_deleted: Flag("Include deactivated influencers (counts them by status)") = None,
):
    """Counts over ALL influencers (not one page): influencers, by status, by onboarding status, awaiting approval, active_pct, by state (top 15), top cities, joined this month and in the last 30 days, joined by month (last 12) and the five who have waited longest for approval with days waited. Use for "how many influencers per state", "how many are waiting for approval and for how long" or "how many joined this month". If note.scan.complete is false only the newest influencers were read and the figures are partial. For payout money use admin_get_influencer_summary."""
    scan, failure = await et.scan_all(config, "/admin/influencers", dict(
        status=status, state=state, city=city, period=period, include_deleted=include_deleted), fields=im.LIST_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(status=status, state=state, city=city, period=period,
                                                            include_deleted=include_deleted).items() if v}, **im.summarise_influencers(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=et.scan_note(scan, "influencers"))


@super_admin_tool()
async def admin_get_influencer_summary(config: RunnableConfig):
    """The platform's influencer dashboard numbers: total_influencers (deactivated ones included), active_influencers, not_active_influencers, active_pct, total_payout_value (settled), pending_payout_value (requested, not yet paid), payout_commitment (both) and paid_share_pct. Use for "how many influencers are active" or "how much have we paid influencers". For the individual influencers use admin_list_influencers; for splits by status or state use admin_get_influencer_totals."""
    return await call(config, "/admin/influencers/summary", fields=im.SUMMARY_FIELDS, enrich=im.add_summary_figures, record=True)


@super_admin_tool()
async def admin_get_influencer_profile(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's profile in safe form: name, account and onboarding status, member since, gender, age, state and district, KYC status with kyc_complete, yes/no facts national_id_on_file (Aadhaar saved), tax_id_on_file (PAN saved), documents_uploaded, bank_account_on_file with how many, payout_method_set; the admin's view: national_id_verified, tax_id_verified, documents_verified and documents_pending, bank accounts verified and unverified, status_last_changed_on and needs_attention (a list of what to chase). Also working area, farmers supported, crops, languages, content focus, platforms and linked dealer. Phone, email, address, GPS, date of birth, Aadhaar, PAN, bank and UPI details are never returned. Needs the influencer id from admin_list_influencers. Use for "is this influencer's KYC done" or "what documents are pending"."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/profile", dict(influencer_id=influencer_id), fields=im.PROFILE_FIELDS,
                      enrich=im.add_profile_figures, record=True)


@super_admin_tool()
async def admin_get_influencer_financials(config: RunnableConfig, influencer_id: InfluencerId):
    """One influencer's money position, all worked out: per_partner (balance, pending commission, payout in transit, total settled), totals over all partners including balance_after_payouts_in_transit, ledger_totals over the whole ledger (commission earned, reversed, net, paid out, payout requests, by month and partner, biggest credits, last credit and payout dates), the newest 10 ledger entries, payout_totals by status (pending, approved not paid, paid, rejected, still to receive, longest wait) and the newest 10 payout requests. A payout is never counted twice. Bank details, settlement references and reviewer ids are not returned. Needs the influencer id from admin_list_influencers. Use for "what is this influencer's wallet balance" or "how much has she been paid". For every payout request use admin_list_influencer_earning_trackers."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/financials", dict(influencer_id=influencer_id),
                      fields=im.FINANCIALS_FIELDS, enrich=im.add_financials_figures, record=True)


@super_admin_tool()
async def admin_list_influencer_campaigns(config: RunnableConfig, influencer_id: InfluencerId):
    """The campaigns one influencer joined or was assigned, all of them: campaign name and status, partner, join type (Self-joined or Assigned), tier, commission rate, order count, order value, commission, orders pending approval and approved, plus worked out rejected_or_other, avg_order_value, commission_pct and value_share_pct. The note has campaign_totals: campaigns, orders, value, commission, orders pending approval, the best campaign. Needs the influencer id from admin_list_influencers. Use for "which campaigns is this influencer in" or "how much did she sell". For platform-wide campaign figures use admin_get_campaign_analytics."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/campaigns", dict(influencer_id=influencer_id),
                      fields=im.CAMPAIGN_FIELDS, enrich=im.add_campaign_figures)


@super_admin_tool()
async def admin_list_influencer_orders(config: RunnableConfig, influencer_id: InfluencerId, skip: Skip = None, limit: Limit = None):
    """One page of orders attributed to one influencer across every campaign, newest first, 25 unless you pass a limit (at most 100), with the total: order number, order status, farmer name, campaign, product, order value, commission and its status (Pending, Approved, Rejected), date, commission_pct and days_pending. The note has this page's totals by commission status. Needs the influencer id from admin_list_influencers. For totals over every order (by campaign, product, month, commission pending) use admin_get_influencer_order_totals; for the orders of all influencers use admin_list_all_influencer_orders."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/orders", dict(influencer_id=influencer_id, skip=skip, limit=limit or im.DEFAULT_PAGE),
                      fields=im.ORDER_FIELDS, enrich=im.add_attribution_figures)


@super_admin_tool()
async def admin_get_influencer_order_totals(config: RunnableConfig, influencer_id: InfluencerId):
    """Totals over ALL the orders attributed to one influencer (not one page): orders, order_value, commission, avg_order_value, commission_pct, pending_commission (orders and amount awaiting the partner's approval), by commission status, by order status, by campaign and top products (by value), by month (last 12), first and last order dates and orders in the last 30 days. Needs the influencer id from admin_list_influencers. Use for "how much has this influencer sold", "how much commission is pending" or "which campaign sells most". If note.scan.complete is false only the first orders were read and the figures are partial."""
    scan, failure = await et.scan_all(config, "/admin/influencer-activity/{influencer_id}/orders", dict(influencer_id=influencer_id),
                                      fields=im.ORDER_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": im.summarise_attributions(scan.rows)}, scan.source, record=True, note=et.scan_note(scan, "orders"))


@super_admin_tool()
async def admin_list_influencer_earning_trackers(
    config: RunnableConfig, influencer_id: InfluencerId,
    sort_by: Choice("Sort field", "partner_name", "available_earnings", "payout_amount", "request_date", "payment_method", "status") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None, limit: Rows = None,
):
    """Every payout request one influencer has made, newest first, 25 shown unless you pass a limit: partner, available earnings at the time, payout amount, request date, payment method (a name, no account details), status (Pending review, Approved not yet paid, Rejected, Paid), days_waiting for open ones and payout_pct_of_available. The note has payout_totals over all requests: counts and amounts pending, approved_not_paid, paid, rejected, still_to_receive, oldest wait and a split by payment method. Needs the influencer id from admin_list_influencers. Use for "has this influencer been paid" or "which payouts are waiting". For the wallet balance use admin_get_influencer_financials."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/earning-trackers", dict(influencer_id=influencer_id, sort_by=sort_by, sort_dir=sort_dir),
                      fields=im.TRACKER_FIELDS, enrich=im.make_trackers_enrich(limit or im.DEFAULT_PAGE))


@super_admin_tool()
async def admin_get_influencer_activity_timeline(
    config: RunnableConfig, influencer_id: InfluencerId, action: Text("Action text, partial match, e.g. PAYOUT") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """Audit feed of one influencer, newest first, 25 unless you pass a limit (at most 100), with the total: date and time, who did it (actor name and type), the action, the entity type, a masked description, changed_fields (only the NAMES of the fields that changed) and change (old and new value for status, document type and a few harmless fields). Old and new values of numbers, bank and identity fields are never returned. The note has this page's counts by action and actor. Needs the influencer id from admin_list_influencers. Filter by action or dates. For all influencers use admin_search_influencer_audit_logs."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/activity-timeline", dict(
        influencer_id=influencer_id, action=action, date_from=date_from, date_to=date_to, skip=skip, limit=limit or im.DEFAULT_PAGE),
        fields=im.AUDIT_FIELDS, enrich=im.add_audit_figures)


@super_admin_tool()
async def admin_get_influencer_onboarding_timeline(config: RunnableConfig, influencer_id: InfluencerId):
    """The onboarding trail of one influencer, oldest first: step number, date and time, who (actor name and type), the action (documents uploaded or verified, bank account added or verified, approved, rejected), a masked description, changed_fields (names only), change and days_since_previous. The note has onboarding_summary: events, started_on, state (approved, rejected, in progress), approved_on, days from first to last event, document and bank events and days since the last event. Needs the influencer id from admin_list_influencers. Use for "how did this influencer get onboarded" or "how long did approval take". For later activity use admin_get_influencer_activity_timeline."""
    return await call(config, "/admin/influencer-activity/{influencer_id}/onboarding-timeline", dict(influencer_id=influencer_id),
                      fields=im.ONBOARDING_FIELDS, enrich=im.add_onboarding_figures)


@super_admin_tool()
async def admin_list_top_earning_influencers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """One page of influencers ranked by what was paid out to them (settled payouts), 25 unless you pass a limit (at most 100), with the number ranked: rank, influencer_id, name, total_payouts (the NUMBER of settled payouts), total_commission_earned (the amount paid out), avg_per_payout and share_of_page_pct. The note has this page's totals. Use for "who are the top earning influencers". For a ranking by order sales use admin_list_top_influencers_by_sales."""
    return await call(config, "/admin/influencer-activity/analytics/top-earners", dict(skip=skip, limit=limit or im.DEFAULT_PAGE),
                      fields=im.TOP_EARNER_FIELDS, enrich=im.add_top_earner_figures)


@super_admin_tool()
async def admin_list_top_influencers_by_sales(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """One page of influencers ranked by total order sales value, 25 unless you pass a limit (at most 100), with the number ranked: rank, influencer_id, name, total_orders, total_sales_value, commission earned, avg_order_value, commission_pct and share_of_page_pct. The note has this page's totals. Use for "which influencers bring the most sales". For a ranking by money paid out use admin_list_top_earning_influencers."""
    return await call(config, "/campaigns/admin/analytics/top-influencers", dict(skip=skip, limit=limit or im.DEFAULT_PAGE),
                      fields=im.TOP_SALES_FIELDS, enrich=im.add_top_sales_figures)


@super_admin_tool()
async def admin_list_all_influencer_orders(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None,
    status: Text("Only this order status, exact (e.g. Delivered)") = None, product: Text("Only products with this text in the name") = None,
    date_from: DateFrom = None, date_to: DateTo = None,
    sort_by: Choice("Sort field", "created_date", "farmer_name", "product_name", "quantity", "purchase_value", "commission_earned", "fulfilled_by", "order_status") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None, limit: Rows = None,
):
    """Orders attributed to any influencer on the platform, newest first, 25 shown unless you pass a limit (at most 100): order_id, date, farmer name, product, quantity, purchase value, commission earned, commission_pct, fulfilled by (the seller) and status. The route has no paging, so every order is read and the note has all_orders_totals over EVERY match: orders, sales value, commission, average order, by status, by seller, by month and top products. rows_total is the full match count. The farmer's pincode is not returned, and the rows do not say which influencer (use admin_list_top_influencers_by_sales for that, or pass influencer_id). Filter by status, product, dates or one influencer. Use for "how much did influencers sell last month" or "how many influencer orders were cancelled". For one influencer by campaign use admin_list_influencer_orders."""
    return await call(config, "/campaigns/admin/influencer-orders", dict(influencer_id=influencer_id, sort_by=sort_by, sort_dir=sort_dir),
                      fields=im.ALL_ORDER_FIELDS, enrich=im.make_all_orders_enrich(limit or im.DEFAULT_PAGE, date_from, date_to, status, product))


@super_admin_tool()
async def admin_list_all_influencer_wallet_transactions(
    config: RunnableConfig, influencer_id: Text("Narrow to one influencer id") = None, partner_id: Text("Narrow to one partner id") = None,
    entry_type: _ENTRY = None, date_from: DateFrom = None, date_to: DateTo = None, limit: Rows = None,
):
    """Wallet ledger entries across all influencers and partners, newest first, 25 shown unless you pass a limit (at most 100): influencer name, partner, date, entry_type (commission, commission_reversal for a cancelled order, payout_requested which changes no balance, payout_settled which does), amount, balance_effect, closing balance and a masked remark. The route has no paging, so every entry is read and the note has all_entries_totals over EVERY match: commission earned, reversed, net, paid out, payout requests, by month, by partner, by influencer (top 10), the five biggest credits and the last credit and payout dates. rows_total is the full match count. Filter by influencer, partner, entry type or dates. Use for "show recent wallet credits", "how much was paid out last month" or "which partner paid most commission". For one influencer's balance use admin_get_influencer_financials."""
    names = await _influencer_names(config)
    return await call(config, "/wallet/admin/transactions", dict(influencer_id=influencer_id, partner_id=partner_id), fields=im.WALLET_TXN_FIELDS,
                      enrich=im.make_wallet_txn_enrich(names, limit or im.DEFAULT_PAGE, date_from, date_to, entry_type))


@super_admin_tool()
async def admin_search_influencer_audit_logs(
    config: RunnableConfig, influencer_id: Text("Influencer id") = None, actor_id: Text("Who did it, user id") = None,
    action: Text("Action text, partial match, e.g. DOCUMENT") = None, entity_type: Text("Entity type") = None,
    date_from: DateFrom = None, date_to: DateTo = None, skip: Skip = None, limit: Limit = None,
):
    """Audit log of actions on influencer accounts across the platform, newest first, 25 unless you pass a limit (at most 100), with the total: influencer_id, date and time, actor name and type, action, entity type, a masked description, changed_fields (only the NAMES of the fields that changed) and change (old and new value for status, document type and a few harmless fields). Old and new values of numbers, bank and identity fields are never returned. The note has this page's counts by action and actor. Filter by influencer, actor, action, entity type or dates. Use for "who approved this influencer's documents" or "what happened to influencer accounts today"."""
    return await call(config, "/admin/influencer-activity/audit-logs", dict(
        influencer_id=influencer_id, actor_id=actor_id, action=action, entity_type=entity_type, date_from=date_from, date_to=date_to,
        skip=skip, limit=limit or im.DEFAULT_PAGE), fields=im.AUDIT_ALL_FIELDS, enrich=im.add_audit_figures)

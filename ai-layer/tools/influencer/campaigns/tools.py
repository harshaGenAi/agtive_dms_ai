"""Influencer campaigns (menu code: none, see tasks/2026-12-04/influencer-campaigns-infcampaigns/).

Routes: campaign_service/router.py, the /campaigns/my/... routes and /campaigns/referral-links/by-product/{sku_id}. All use
_influencer_svc (org_type INFLUENCER, the influencer resolved from the caller's own user_id), so they only return the caller's own
campaigns, links and attributed orders. Role: "Influencer".

The joined, joined-partners and referral-links routes send every row in one reply (no paging, no total), so the tools read them whole
(partner/campaign_metrics.read_all) and filter, sort and page here; the totals in the note therefore cover every match. The new
campaigns and campaign orders routes are paged: totals tools read every page. The field lists and arithmetic are in
influencer_campaigns_metrics.py (built on the partner campaign helper). Partner contacts (email, mobile) and internal ids are
dropped. The fields left out, and why, are in tasks/2026-12-04/influencer-campaigns-infcampaigns/.

Not exposed: join (POST), the exports, the QR PNG routes (binary), the public referral lookup, and every partner and Super Admin
campaign route (/campaigns/, /campaigns/admin/..., analytics, tiers) because they are for other portals.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Num, Required, Skip, SortDir, Text, call, influencer_tool, package_result
from tools.farmer.learn.scan import safe_scan
from tools.partner.campaigns.metrics import page, read_all, rows_of
from tools.influencer.campaigns import metrics as cm

ROLES = ("Influencer",)
DEFAULT_PAGE = 25
_LIMIT = Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100)


def _page(rows: list[Any], skip: int | None, limit: int | None) -> list[Any]:
    return page(rows, skip, limit, DEFAULT_PAGE)


async def _joined(config: RunnableConfig, **args: Any):
    """Every joined campaign as ((rows, source), None), or (None, failure). Flags and product names already added."""
    got, failure = await read_all(config, "/campaigns/my/joined", {k: v for k, v in args.items() if v})
    if failure:
        return None, failure
    rows = rows_of(got[0])
    cm.prepare_joined(rows)
    return (rows, got[1]), None


@influencer_tool(roles=ROLES)
async def list_influencer_my_campaigns(
    config: RunnableConfig,
    search: Text("Campaign name or id") = None,
    partner_name: Text("Partner name") = None,
    status_id: Text("Campaign status id") = None,
    live_only: Flag("true = only campaigns running today") = None,
    ending_within_days: Num("Only live campaigns ending within this many days; 7 is 'this week'", ge=0, le=3650) = None,
    sort_by: Choice("Sort column, highest first (end_date: soonest first)", "commission", "orders", "end_date", "joined_at") = None,
    skip: Skip = None,
    limit: _LIMIT = None,
):
    """The campaigns the influencer has joined, 25 unless you pass a limit (at most 100, with the total). Each has id, name, partner, tier, effective status, whether it is live, start and end dates, joined date, product names and count, orders, commission earned and the commission per order, and worked-out days_left, days_to_start, duration_days and is_ending_soon. Every campaign is read, so the note has totals over ALL matches: campaigns, live, ending soon, by status, orders, commission, campaigns with no orders, top three by commission, by partner and by tier. Use for "which campaigns am I in", "my live campaigns", "what ends this week" or "which campaign earned most". Filter by search, partner, status, live_only or ending_within_days. For campaigns not joined yet use list_influencer_new_campaigns; for one campaign's products and links use get_influencer_campaign_detail."""
    got, failure = await _joined(config, search=search, partner_name=partner_name, status_id=status_id)
    if failure:
        return failure
    rows, source = got
    if live_only or ending_within_days is not None:
        rows = [r for r in rows if r.get("is_live")]
    if ending_within_days is not None:
        rows = [r for r in rows if r.get("days_left") is not None and r["days_left"] <= ending_within_days]
    key = {"commission": lambda r: -cm._money(r.get("commission")), "orders": lambda r: -cm._orders_of(r),
           "end_date": lambda r: (str(r.get("end_date") or "9999"), str(r.get("name"))), "joined_at": lambda r: str(r.get("joined_at") or "")}.get(sort_by)
    if key:
        rows = sorted(rows, key=key, reverse=sort_by == "joined_at")
    return package_result({"data": _page(rows, skip, limit), "total": len(rows)}, source, cm.JOINED_FIELDS,
                          note={"totals": {"scope": "every matching campaign, not just this page", **cm.joined_totals(rows)}})


@influencer_tool(roles=ROLES)
async def get_influencer_campaign_summary(config: RunnableConfig):
    """Headline figures over ALL the influencer's joined campaigns, worked out: how many joined, live, ending within 7 days, by status, total orders and commission earned, the average commission per order, campaigns with no orders, the top three by commission, the split by partner and by tier, and how many new campaigns are open to join. Use for "how many campaigns am I in", "how many are live", "how much have my campaigns earned" or "what is new". For the campaigns themselves use list_influencer_my_campaigns; for commission by status and month use get_influencer_commission_totals."""
    got, failure = await _joined(config)
    if failure:
        return failure
    rows, source = got
    new_total = None
    fresh, fresh_failure = await read_all(config, "/campaigns/my/new", dict(skip=0, limit=1))
    if not fresh_failure and isinstance(fresh[0], dict) and isinstance(fresh[0].get("total"), (int, float)):
        new_total = int(fresh[0]["total"])
    return package_result({"data": {**cm.joined_totals(rows), "new_campaigns_available": new_total}}, source, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_campaign_partners(config: RunnableConfig):
    """The partners (companies) behind the campaigns the influencer has joined, with partner code, name, website, city and state, and worked out per partner: campaigns joined, how many are live, orders and commission earned (matched on the partner name). Contact details (email, mobile) are not returned. Use for "who are my campaign partners" or "which partner earns me most". For the campaigns themselves use list_influencer_my_campaigns."""
    got, failure = await read_all(config, "/campaigns/my/joined-partners")
    if failure:
        return failure
    partners = rows_of(got[0])
    joined, _ = await _joined(config)
    cm.add_partner_figures(partners, joined[0] if joined else None)
    partners.sort(key=lambda p: (-(p.get("commission") or 0), str(p.get("name"))))
    return package_result({"data": partners, "total": len(partners)}, got[1], cm.PARTNER_FIELDS)


@influencer_tool(roles=ROLES)
async def list_influencer_new_campaigns(
    config: RunnableConfig,
    search: Text("Part of the campaign name") = None,
    live_only: Flag("true = only campaigns running today") = None,
    open_only: Flag("true = only open campaigns the influencer can join without an invitation") = None,
    skip: Skip = None,
    limit: _LIMIT = None,
):
    """Published campaigns the influencer has not joined yet, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, effective status, whether it is live and open, the partner id (the name is not given by the route), objective, start and end dates, promo code, QR flag, product count and worked-out days_left, days_to_start, duration_days and is_ending_soon. search, live_only and open_only make the tool read every new campaign and filter here, so the total is exact. Use for "what new campaigns can I join" or "any live campaigns I have not joined". For campaigns already joined use list_influencer_my_campaigns."""
    if search or live_only or open_only:
        scan, failure = await safe_scan(config, "/campaigns/my/new", {}, fields=cm.NEW_FIELDS)
        if failure:
            return failure
        needle = (search or "").strip().lower()
        kept = [r for r in cm.dicts(scan.rows) if (not needle or needle in str(r.get("name") or "").lower())
                and (not live_only or r.get("is_live")) and (not open_only or r.get("is_open"))]
        note = scan.note()
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, scan.source, cm.NEW_FIELDS, cm.add_new_list_figures,
                              note={"scan": {"campaigns_read": note["scan"]["orders_read"], "campaigns_matching": note["scan"]["orders_matching"],
                                             **{k: v for k, v in note["scan"].items() if k in ("complete", "warning")}}})
    return await call(config, "/campaigns/my/new", dict(skip=skip, limit=limit or DEFAULT_PAGE), fields=cm.NEW_FIELDS, enrich=cm.add_new_list_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_campaign_detail(
    config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_influencer_my_campaigns"),
):
    """One campaign: name, type, partner, effective status, live and open flags, whether the influencer has joined it (joined), description, objective, dates with days_left or days_to_start, promo code, the commission tier, a performance overview (orders, revenue generated, commission earned, commission rate and commission per order) and the products with their allocation status and the influencer's referral link for each, plus products_allocated and products_not_allocated. The route also shows campaigns not joined yet: then joined is false and the links are empty. Needs the campaign id from list_influencer_my_campaigns or list_influencer_new_campaigns. Use for "show me details of my campaign" or "which products can I promote in it"."""
    got, failure = await read_all(config, "/campaigns/my/{campaign_id}", dict(campaign_id=campaign_id))
    if failure:
        return failure
    payload, source = got
    record = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(record, dict):
        joined, _ = await _joined(config)
        record["joined"] = None if joined is None else any(str(r.get("campaign_id")) == str(record.get("campaign_id", campaign_id)) for r in joined[0])
    return package_result(payload, source, cm.DETAIL_FIELDS, cm.add_detail_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_referral_links(
    config: RunnableConfig,
    search: Text("Part of the campaign or product name") = None,
    campaign_id: Text("Only this campaign: campaign id from list_influencer_my_campaigns") = None,
    sort_by: Choice("clicks = most clicked first (default), newest = latest first", "clicks", "newest") = None,
    skip: Skip = None,
    limit: _LIMIT = None,
):
    """The influencer's referral links across campaigns and products, most clicked first, 25 unless you pass a limit (at most 100, with the total). Each has campaign, product, SKU id, referral code, referral URL, click count, its share of all clicks and the created date. Every link is read, so the note has totals over ALL matches: links, total clicks, links with and without clicks, average clicks, the top link and clicks by campaign. Use for "give me my referral links", "which link gets most clicks" or "how many clicks did I get". For one product's link use get_influencer_product_referral_links."""
    got, failure = await read_all(config, "/campaigns/my/referral-links")
    if failure:
        return failure
    links = rows_of(got[0])
    needle = (search or "").strip().lower()
    links = [l for l in links if (not campaign_id or str(l.get("campaign_id")) == str(campaign_id))
             and (not needle or needle in str(l.get("campaign_name") or "").lower() or needle in str(l.get("product_name") or "").lower())]
    cm.prepare_links(links)
    links.sort(key=lambda l: str(l.get("created_at") or ""), reverse=True) if sort_by == "newest" else links.sort(
        key=lambda l: (-cm._clicks(l), str(l.get("campaign_name")), str(l.get("product_name"))))
    return package_result({"data": _page(links, skip, limit), "total": len(links)}, got[1], cm.LINK_FIELDS,
                          note={"totals": {"scope": "every matching link, not just this page", **cm.link_totals(links)}})


@influencer_tool(roles=ROLES)
async def get_influencer_product_referral_links(config: RunnableConfig, sku_id: Required("Product SKU id (UUID), as shown in list_influencer_referral_links")):
    """The influencer's referral link(s) for one product: product name, the campaigns that carry it (each with status, dates, promo code, referral code and URL, clicks, whether the influencer has joined and whether it can be promoted now), and worked out campaign count, joined count, promotable count and total clicks, plus the link to use now (referralUrl). Needs the product SKU id (list_influencer_referral_links shows it for joined products). Use for "what is my link for this product" or "can I promote this product". To see every link use list_influencer_referral_links."""
    return await call(config, "/campaigns/referral-links/by-product/{sku_id}", dict(sku_id=sku_id), fields=cm.PRODUCT_LINK_FIELDS,
                      enrich=cm.add_product_link_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_campaign_orders(
    config: RunnableConfig,
    campaign_id: Text("Campaign id") = None,
    partner_id: Text("Partner id") = None,
    commission_status_id: Choice("Commission status: CS001 pending, CS002 approved, CS003 rejected",
                                 "CS001", "CS002", "CS003") = None,
    order_status: Text("Order status, e.g. Delivered, Pending, Cancelled") = None,
    order_number: Text("Full or partial order number") = None,
    customer_name: Text("Full or partial customer name") = None,
    from_date: DateFrom = None,
    to_date: DateTo = None,
    sort_by: Choice("Sort column", "order_number", "order_status", "campaign_name", "product_name",
                    "order_value", "commission_amount", "commission_status_id", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: _LIMIT = None,
):
    """Orders attributed to the influencer's referral links (the commission entries), newest first, 25 unless you pass a limit (at most 100, with the total). Each has order number, order status, farmer name, campaign, product, order value, commission amount and status (pending, approved, rejected), the date and worked-out commission_pct, is_pending and days_pending. The note has page_totals for this page only; for totals over every order (commission by status and month, pending, top campaigns) use get_influencer_commission_totals. Use for "which orders earned me commission" or "show my pending commissions". Not for orders the influencer placed themselves; use list_influencer_placed_orders."""
    return await call(config, "/campaigns/my/orders", dict(
            campaign_id=campaign_id, partner_id=partner_id, commission_status_id=commission_status_id,
            order_status=order_status, order_number=order_number, customer_name=customer_name, from_date=from_date,
            to_date=to_date, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=cm.ORDER_FIELDS, enrich=cm.add_order_list_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_commission_totals(
    config: RunnableConfig,
    campaign_id: Text("Only this campaign: campaign id") = None,
    partner_id: Text("Only this partner: partner id") = None,
    commission_status_id: Choice("Only this commission status: CS001 pending, CS002 approved, CS003 rejected", "CS001", "CS002", "CS003") = None,
    order_status: Text("Order status, e.g. Delivered, Pending, Cancelled") = None,
    from_date: DateFrom = None,
    to_date: DateTo = None,
):
    """Totals over EVERY order attributed to the influencer's referral links that match the filters (every page is read, the note says how many): order count, order value, commission, average per order, commission as a share of value, pending, approved and rejected commission, how long pending ones have waited, groupings by commission status, order status and month, and the top campaigns, products and farmers (names only). Use for "how much commission did I earn this month", "how much is pending", "which campaign pays most" or "which farmer orders most". For the individual orders use list_influencer_campaign_orders. If note.scan.complete is false the figures are partial."""
    scan, failure = await safe_scan(config, "/campaigns/my/orders", dict(
            campaign_id=campaign_id, partner_id=partner_id, commission_status_id=commission_status_id, order_status=order_status,
            from_date=from_date, to_date=to_date), fields=cm.ORDER_SCAN_FIELDS)
    if failure:
        return failure
    data = {"scope": {k: v for k, v in dict(campaign_id=campaign_id, partner_id=partner_id, commission_status_id=commission_status_id,
                                            order_status=order_status, from_date=from_date, to_date=to_date).items() if v},
            **cm.summarise_orders(scan.rows)}
    note = scan.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note={"scan": note})

"""Promocodes: promotion_service routes mounted at /promotions (Super Admin only end to end: RoleChecker(["Super Admin"])).

The redemption routes (/validate, /status/{code}, /{id}/apply) are for a customer at checkout and are not exposed (one writes). The routes
list, stats, one code and its redemptions take only a promocode id (a number) the caller got from the list; the role gate is Super Admin only,
so no ownership check is needed.

Every tool keeps only the fields a question needs and adds worked-out ones (super_admin_promotions_metrics.py). The ids of the people a
private code is for, the ids of the staff who created or changed it, and the redemption row ids do not reach the model; the description and the
names are masked for contacts. The fields left out, and why, are listed in tasks/2026-12-04/super_admin-promotions-admpromotions/.

Not exposed: create, update and delete (writes), validate, apply and status (checkout).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Required, Skip, Text, call, package_result, super_admin_tool
from ..sub_dealer.sub_dealer_scan import scan_dicts
from . import super_admin_promotions_metrics as pm

DEFAULT_PAGE = 25


@super_admin_tool()
async def admin_list_promocodes(
    config: RunnableConfig,
    status: Choice("Stored status", "active", "inactive", "expired", "draft") = None,
    visibility: Choice("Visibility", "public", "private") = None,
    discount_type: Choice("Discount type", "percentage", "flat_amount") = None,
    search: Text("Promocode or description") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Choice("Sort field", "code", "discount_value", "min_order_value", "valid_to", "status", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """Promocodes across the platform, newest first, one page (25 unless you pass a limit, at most 100, with the total): code, description,
    discount type and value, discount_label, cap, minimum order value, validity dates, usage limits, visibility, stored status, current_usage,
    and worked-out figures: effective_status (expired once the end date has passed, scheduled before the start, exhausted at the limit),
    is_live, days_left, days_to_start, uses_left, usage_pct, lapsed_but_active and eligible_user_count (a private code's audience, ids not
    shown). The stored status is not updated when a code passes its end date, so use effective_status for "which are expired". The note has
    page_totals for this page only. Deleted codes may still appear (backend). For counts over every code use admin_get_promocode_totals."""
    return await call(config, "/promotions", dict(
            status=status, visibility=visibility, discount_type=discount_type, search=search, skip=skip,
            limit=limit or DEFAULT_PAGE, sort_by=sort_by, sort_dir=sort_dir),
            fields=pm.PROMO_FIELDS, enrich=pm.add_promo_list_figures)


@super_admin_tool()
async def admin_get_promocode_stats(config: RunnableConfig):
    """The promocode stat cards as the backend counts them: total, active, expired, inactive and draft, with shares. These are the STORED
    statuses over every code including deleted ones, and a code past its end date still counts as active, so the figures can be wrong for
    "how many are active now". Use admin_get_promocode_totals for the real counts (live now, expired by date, expiring soon, exhausted).
    For the promocodes themselves use admin_list_promocodes."""
    return await call(config, "/promotions/stats", fields=pm.STATS_FIELDS, enrich=pm.add_stats_figures, record=True)


@super_admin_tool()
async def admin_get_promocode_totals(
    config: RunnableConfig,
    status: Choice("Stored status", "active", "inactive", "expired", "draft") = None,
    visibility: Choice("Visibility", "public", "private") = None,
    discount_type: Choice("Discount type", "percentage", "flat_amount") = None,
    search: Text("Promocode or description") = None,
):
    """Totals over EVERY promocode, not one page: how many are live now (stored active, inside the dates, not exhausted), counts by stored
    and by effective status, by visibility and discount type, the codes expiring within 7 days, codes stored active although their end date
    has passed, exhausted codes and codes at 80 percent or more of their limit, live codes never used, total redemptions, the most used
    codes and the average discount. Use for "how many promocodes are active", "which codes expire this week" or "most used promocode". If the
    note says scan.complete is false, only the newest codes were read and the figures are partial."""
    args = dict(status=status, visibility=visibility, discount_type=discount_type, search=search)
    scan, failure = await scan_dicts(config, "/promotions", args, fields=pm.PROMO_SCAN_FIELDS)
    if failure:
        return failure
    data = {"scope": {k: v for k, v in args.items() if v} or "every promocode", **pm.summarise_promos(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())


@super_admin_tool()
async def admin_get_promocode(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number) from admin_list_promocodes"),
):
    """One promocode in full: code, description, discount type and value, discount_label, maximum discount cap, minimum order value, validity
    dates, usage limits, visibility, stored status, current_usage and the worked-out figures effective_status, is_live, days_left,
    days_to_start, uses_left, usage_pct, lapsed_but_active and eligible_user_count. Needs the promocode id (a number) from
    admin_list_promocodes. For who redeemed it use admin_get_promocode_usage."""
    return await call(config, "/promotions/{promocode_id}", dict(promocode_id=promocode_id), fields=pm.PROMO_FIELDS,
                      enrich=pm.add_promo_detail_figures, record=True)


@super_admin_tool()
async def admin_get_promocode_usage(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number)"), skip: Skip = None, limit: Limit = None,
):
    """Redemptions of one promocode, newest first, one page (25 unless you pass a limit, at most 100, with the total): who used it (a name),
    on which order, the discount applied, when, and used_on and days_ago. The note has page_totals for this page only (redemptions, discount
    applied, people). Needs the promocode id (a number) from admin_list_promocodes. Use for "who used promocode X". For the total discount
    given and the top users over every redemption use admin_get_promocode_usage_totals."""
    return await call(config, "/promotions/{promocode_id}/usage", dict(promocode_id=promocode_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=pm.USAGE_FIELDS, enrich=pm.add_usage_page_figures)


@super_admin_tool()
async def admin_get_promocode_usage_totals(config: RunnableConfig, promocode_id: Required("Promocode id (a number)")):
    """Totals over EVERY redemption of one promocode, not one page: how many redemptions, the total and average discount given, the biggest
    discount, how many different people and orders, redemptions in the last 7 and 30 days, the people who used it most (names only), the
    first, last and busiest day. Needs the promocode id (a number) from admin_list_promocodes. Use for "how much discount did this code
    give" or "how many times was it used this month". If the note says scan.complete is false, only the newest redemptions were read."""
    scan, failure = await scan_dicts(config, "/promotions/{promocode_id}/usage", dict(promocode_id=promocode_id), fields=pm.USAGE_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": {"promocode_id": promocode_id, **pm.summarise_usage(scan.rows)}}, scan.source, record=True, note=scan.note())

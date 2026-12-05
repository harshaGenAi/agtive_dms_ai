"""Influencer notifications (menu code: none, see tasks/2026-12-04/influencer-notifications-infnotifications/).

Routes: influencer_service/routers/notification_router.py (/influencer/notifications/, /unread-count: campaign broadcasts and the
personal payout, commission, onboarding and order alerts, org_type INFLUENCER only) and common/notification_router.py
(/notifications/, /unread-count: the unified feed). Both are keyed on the caller's own user_id. Role: "Influencer".

Notification text can hold a farmer's phone number, so title and message are masked and cut (influencer_notifications_metrics.py,
built on the farmer notification helper). The fields left out, and why, are in
tasks/2026-12-04/influencer-notifications-infnotifications/.

Not exposed: mark-as-read and dismiss (writes).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Num, Skip, Text, call, influencer_tool, package_result
from tools.farmer.account.totals import scan_list
from tools.fpo.content_support import metrics as sm
from tools.influencer.notifications import metrics as nm

ROLES = ("Influencer",)
DEFAULT_PAGE = 25


@influencer_tool(roles=ROLES)
async def list_influencer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = read only, false = unread only") = None,
    source: Choice("Category", "CAMPAIGN", "PAYOUT", "COMMISSION", "ONBOARDING", "ORDER_REFERRAL", "ORDER_BEHALF") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The influencer's own alerts, newest first, 25 unless you pass a limit (at most 100, with the total): campaign launches, payout and commission updates, onboarding and orders placed through referral or on a farmer's behalf. Each has source, title, message (phone numbers and emails masked, cut to 300 characters), read or unread, date and age in days. Filter by read state or category. The note has page_totals for this page only. Use for "any new notifications" or "payout alerts". For how many are unread, and by category, use get_influencer_notification_totals."""
    return await call(config, "/influencer/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=nm.OWN_FIELDS, enrich=nm.add_own_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_unread_notification_count(config: RunnableConfig):
    """Returns how many unread notifications the influencer has in the own alerts feed (campaign, payout, commission, onboarding, orders), as a single number, unread_count. Use for "do I have new notifications" or "how many unread". To read them use list_influencer_notifications; for unread counts by category use get_influencer_notification_totals."""
    return await call(config, "/influencer/notifications/unread-count", fields=["unread_count"], record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_all_notifications(
    config: RunnableConfig,
    is_read: Flag("true = read only, false = unread only") = None,
    source: Choice("Source", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The influencer's combined feed across campaigns, orders, indents and activities, newest first, 25 unless you pass a limit (at most 100, with the total): source, type, title, message (phone numbers and emails masked, cut to 300 characters), read or unread, date and age in days. Use for "all my alerts" or "activity reminders". Payout and commission alerts are not in this feed; use list_influencer_notifications for those. For counts use get_influencer_notification_totals with feed=all."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=nm.ALL_FIELDS, enrich=nm.add_all_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_notification_totals(
    config: RunnableConfig,
    feed: Choice("own = payout, commission, campaign, onboarding and order alerts (default); all = the combined feed with orders, indents and activities", "own", "all") = None,
    source: Text("Only this category or source, for example PAYOUT, COMMISSION, CAMPAIGN, ORDER, ACTIVITY") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the influencer's notifications in one feed, not one page (every page is read, the note says how many): how many, unread and read, the unread share, by source or category with the unread count of each, received today and in the last 7 days, how long the oldest unread one has waited, and the backend's own unread count for cross-checking. The combined feed (feed=all) also groups by type. Use for "how many unread payout alerts", "did anything come in this week" or "how many notifications do I have". If note.scan.complete is false the figures are partial."""
    feed = feed if feed in nm.FEEDS else "own"
    path = nm.FEEDS[feed]
    src = source.strip().upper() if source else None
    scan, failure = await scan_list(config, path, dict(source=src), nm.OWN_SCAN_FIELDS if feed == "own" else nm.ALL_SCAN_FIELDS)
    if failure:
        return failure
    rows = sm.within(scan.rows, "created_at", date_from, date_to)
    data: dict[str, Any] = {"feed": feed, "scope": {k: v for k, v in dict(source=src, date_from=date_from, date_to=date_to).items() if v},
                            **nm.summarise(rows, feed)}
    if not (date_from or date_to):
        try:
            unread = json.loads((await call(config, path + "unread-count", record=True))[0])
        except ValueError:
            unread = {}
        count = unread.get("data", {}).get("unread_count") if unread.get("ok") and isinstance(unread.get("data"), dict) else None
        data["unread_count_backend"] = count
        data["unread_matches"] = None if count is None or src else count == data["unread"]
    return package_result({"data": data}, scan.source, record=True, note=sm.scan_note(scan, "notifications"))

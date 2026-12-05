"""Retailer dashboard (RET001): dealer_service/router.py and common/notification_router.py.

The {org_id} in the dashboard path is the logged-in retailer's own id, filled from the login. The
backend lets a retailer open only its own dashboard (admins or self), and the id never comes from
the model anyway. The notification feed is scoped to the logged-in user by the backend.

What the backend calls "sales" on the dashboard is what the retailer BOUGHT from its dealer (see
retailer_dashboard_metrics.py), so the figures are named bought_value and bought_orders. A retailer
issues no invoices and receives no indents, so the receivable and pending-indent blocks are dropped.

Not exposed: /dealers/{id}/performance (login-only check with a caller-supplied id and no ownership
check, dealer-detail view), the child/state/territory dashboard filters (a retailer has no children,
and they narrow only receivables and indents), the notification mark-as-read/read-all/dismiss routes
(writes) and /unread-count (used inside get_retailer_notification_totals as a cross-check).
Notifications have no menu module, so they follow the portal and role only.
The fields left out, and why, are listed in tasks/2026-12-04/retailer-dashboard-ret001/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Skip, call, package_result, retailer_tool
from tools.retailer.dashboard import metrics as rm
from tools.retailer.dashboard.totals import scan_list, scan_note

ROLES = ("Retailer Admin", "Retailer")
DEFAULT_ROWS = 25
SOURCES = ("CAMPAIGN", "ORDER", "INDENT", "ACTIVITY")


@retailer_tool(module="RET001", roles=ROLES)
async def get_retailer_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
):
    """The retailer's own dashboard in one call. Over the window (default 30 days): what the retailer BOUGHT from its dealer
    (bought_value and bought_orders, each with the change against the window before and that window's value, cancelled orders
    included), average order value, the trend by day, week or month with its total, best bucket and latest change, stock health
    (healthy, low and out of stock SKUs with shares, and the low-stock count) and an attention list. What the retailer SOLD to
    farmers is not on the dashboard: use the retailer order tools. A retailer has no receivables and gets no indent requests, so
    those are not returned. Use for "how is my shop doing", "what needs my attention", "how much did I buy this month" or "how is my
    stock". For one specific list ask the matching tool (orders, indents, invoices, stock)."""
    window = period or 30
    return await call(config, "/dealers/{org_id}/dashboard-overview", dict(period=period),
                      fields=rm.RETAILER_DASHBOARD_FIELDS, enrich=lambda rows: rm.add_retailer_dashboard_figures(rows, window), record=True)


@retailer_tool(module=None, roles=ROLES)
async def list_retailer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Choice("Notification source", *SOURCES) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The logged-in user's notifications, newest first, 25 unless you pass a limit (at most 100, with the total): title,
    message (phone numbers and emails masked, cut to 300 characters), source (order, indent, campaign, activity), type, read or
    unread, date and age in days. Filter by read state or source. The note has page_totals for this page only. Use for "do I have
    any new notifications" or "what changed on my orders". For how many are unread, and by source, use
    get_retailer_notification_totals."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit or DEFAULT_ROWS),
                      fields=rm.NOTIFICATION_FIELDS, enrich=rm.add_notification_figures)


@retailer_tool(module=None, roles=ROLES)
async def get_retailer_notification_totals(
    config: RunnableConfig,
    source: Choice("Only this source", *SOURCES) = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the user's notifications, not one page: how many, unread and read, the unread share, by source (with the
    unread count of each), by type (top 10), received today and in the last 7 days, and how long the oldest unread one has waited.
    unread_count_backend is the backend's own unread count for cross-checking. Use for "how many unread notifications", "unread
    order alerts" or "did anything come in this week". If note.scan.complete is false the figures are partial."""
    scan, failure = await scan_list(config, "/notifications/", dict(source=source), rm.NOTIFICATION_SCAN_FIELDS)
    if failure:
        return failure
    rows = _within(scan.rows, date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(source=source, date_from=date_from, date_to=date_to).items() if v},
                            **rm.summarise_notifications(rows)}
    if not (date_from or date_to):
        try:
            body = json.loads((await call(config, "/notifications/unread-count", record=True))[0])
            count = body["data"].get("unread_count") if body.get("ok") and isinstance(body.get("data"), dict) else None
        except (ValueError, TypeError, KeyError, AttributeError):
            count = None
        data["unread_count_backend"] = count
        data["unread_matches"] = None if count is None or source else count == data["unread"]
    return package_result({"data": data}, scan.source, record=True, note=scan_note(scan, "notifications"))


def _within(rows: list[dict[str, Any]], start: str | None, end: str | None) -> list[dict[str, Any]]:
    """Rows whose created_at day falls in [start, end] (YYYY-MM-DD, compared as text on the first 10 characters)."""
    out = []
    for r in (r for r in rows if isinstance(r, dict)):
        day = str(r.get("created_at") or "")[:10]
        if (start and day < start) or (end and day > end):
            continue
        out.append(r)
    return out

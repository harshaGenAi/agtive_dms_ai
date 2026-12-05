"""Sub-Dealer dashboard (SDL001): dealer_service/router.py and the notification feed.

The {org_id} in these paths is the logged-in sub-dealer's own id, filled from the login. The dashboard route only lets a dealer-tier user
open its own id (or an admin), and /performance checks only that you are logged in (dealer_service/router.py:1634), so the id must never
come from the model. Open to both Sub-Dealer roles (no role check in the backend). The notification feed is scoped to the logged-in user
by the backend and has no menu module of its own, so it rides on SDL001.

What the backend calls "sales" on both dealer routes is what the sub-dealer BOUGHT from its dealer (see sub_dealer_dashboard_metrics.py),
so the figures are named bought_value and bought_orders. The fields left out, and why, are listed in
tasks/2026-12-04/sub_dealer-dashboard-sdl001/.

Not exposed: mark-read / read-all / dismiss notification routes (writes); /unread-count is used inside get_sub_dealer_notification_totals
as a cross-check; the per-source /activities/dealer/notifications feed (the unified /notifications feed covers it);
/dealers/{id}/sub-dealer-requests (login-only with a caller-supplied id, and not a sub-dealer screen).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Skip, Text, call, package_result, sub_dealer_tool
from tools.retailer.dashboard.totals import scan_list, scan_note
from tools.sub_dealer.dashboard import metrics as dm

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_ROWS = 25
SOURCES = ("CAMPAIGN", "ORDER", "INDENT", "ACTIVITY")


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def get_sub_dealer_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
    child_id: Text("Only this retailer under the sub-dealer") = None,
    state: Text("Only this state") = None,
    territory_id: Num("Only this territory id") = None,
    indent_limit: Num("How many pending indent requests to include, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """The sub-dealer's own dashboard in one call. Over the window (default 30 days): what the sub-dealer BOUGHT from its dealer
    (bought_value and bought_orders, each with the change against the window before and that window's value, cancelled orders
    included), average order value, the trend by day, week or month with its total, best bucket and latest change, stock health
    (healthy, low and out of stock SKUs with shares), the money its retailers owe it with the ageing (not due, past due, more than 30
    and 60 days late) and the indents they raised that wait for its decision, each with how long it has waited, and an attention list.
    What the sub-dealer SOLD is not on the dashboard: use the sub-dealer order tools. child_id, state and territory_id narrow only the
    receivables and the indents. Use for "how is my business doing", "what needs attention", "how much do my retailers owe me" or "how
    many indents are waiting". For the purchases by product use get_sub_dealer_performance; for one list ask the specific tool (orders,
    invoices, indents, stock)."""
    window = period or 30
    return await call(config, "/dealers/{org_id}/dashboard-overview", dict(
            period=period, child_id=child_id, state=state, territory_id=territory_id, indent_limit=indent_limit),
            fields=dm.SD_DASHBOARD_FIELDS, enrich=lambda rows: dm.add_sd_dashboard_figures(rows, window), record=True)


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def get_sub_dealer_performance(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7, 30, 90 or 365 (it sets only the weekly chart)", ge=7, le=365) = None,
):
    """The sub-dealer's own purchase performance. `lifetime` holds the all-time figures (everything it ever bought from its dealer,
    cancelled orders included, the indents it ever raised, and the deliveries made today); the weekly chart covers the period with its
    total, best week and latest change; the product trends compare this month so far with last month for the ten products bought
    most, each with change_qty, change_pct and up, down, new, stopped or flat, plus the biggest riser and faller. Satisfaction is
    always empty on the backend, so it is not returned. Use for "which products am I buying more of" or "how were my purchases over
    the last 90 days". For sales to the sub-dealer's retailers use the sub-dealer order tools; for the wider overview use
    get_sub_dealer_dashboard."""
    window = period or 30
    return await call(config, "/dealers/{org_id}/performance", dict(period=period),
                      fields=dm.SD_PERFORMANCE_FIELDS, enrich=lambda rows: dm.add_sd_performance_figures(rows, window), record=True)


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def list_sub_dealer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread notifications") = None,
    source: Choice("Where the notification came from", *SOURCES) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The signed-in user's own notifications, newest first, 25 unless you pass a limit (at most 100, with the total): title, message
    (phone numbers and emails masked, cut to 300 characters), source (order, indent, activity, campaign), type, read or unread, date
    and age in days. Filter by read state or source. The note has page_totals for this page only. Use for "what is new" or "any unread
    notifications". For how many are unread, and by source, use get_sub_dealer_notification_totals."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit or DEFAULT_ROWS),
                      fields=dm.NOTIFICATION_FIELDS, enrich=dm.add_notification_figures)


@sub_dealer_tool(module="SDL001", roles=BOTH)
async def get_sub_dealer_notification_totals(
    config: RunnableConfig,
    source: Choice("Only this source", *SOURCES) = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the user's notifications, not one page: how many, unread and read, the unread share, by source (with the unread
    count of each), by type (top 10), received today and in the last 7 days, and how long the oldest unread one has waited.
    unread_count_backend is the backend's own unread count for cross-checking. Use for "how many unread notifications", "unread order
    alerts" or "did anything come in this week". If note.scan.complete is false the figures are partial."""
    scan, failure = await scan_list(config, "/notifications/", dict(source=source), dm.NOTIFICATION_SCAN_FIELDS)
    if failure:
        return failure
    rows = _within(scan.rows, date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(source=source, date_from=date_from, date_to=date_to).items() if v},
                            **dm.summarise_notifications(rows)}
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

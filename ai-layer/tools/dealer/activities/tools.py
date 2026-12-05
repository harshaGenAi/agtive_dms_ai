"""Dealer activities (DLR012): activity_service/router.py, the /activities/dealer/... routes.

The dealer's own calendar (the activities it is enrolled in) and the events open to join. Every tool keeps the fields a
question needs and adds worked-out ones (see dealer_activity_metrics.py); the fields left out, and why, are listed in
tasks/2026-12-01/dealer-activities-dlr012/. The routes are tied to the caller's own entity (doc 13).

Note: the code seed gives DLR012 to both "Activity Management" and "Non-Partner Catalog" (doc 1).
Check a real dealer menu to see which one the database kept.

Not exposed: the attendance, feedback and enrol routes (writes), the feedback-question set (it feeds the feedback form), the
CSV/Excel/PDF export (a file), and the notification routes (the bell, not the activity screens).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Limit, Num, Required, Skip, Text, call, dealer_tool, package_result
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders
from tools.dealer.activities.metrics import (ACTIVITY_SCAN_FIELDS, DEALER_ACTIVITY_DETAIL_FIELDS, DEALER_ACTIVITY_LIST_FIELDS,
                                      DEALER_EVENT_DETAIL_FIELDS, DEALER_EVENT_FIELDS, SUMMARY_FIELDS, add_activity_detail_figures,
                                      add_activity_flags, add_activity_list_figures, add_activity_summary_figures,
                                      add_event_detail_figures, add_event_list_figures, summarise_activities)

# Rows a list tool asks for when the model gives no limit. The backend's own default is 100 for the calendar and 10 for events.
DEFAULT_PAGE = 25
_STATUS_DESC = ("Comma-separated tabs: upcoming, ongoing, completed, missed (feedback_pending also works on its own). "
                "'completed' includes attended activities still awaiting feedback.")


def _day_ok(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = om._day(row.get("start_datetime"))
    return bool(day) and (not start or day.isoformat() >= start) and (not end or day.isoformat() <= end)


def _scan_note(scan) -> dict[str, Any]:
    note = scan.note()["scan"]
    return {"scan": {"activities_read": note["orders_read"], "activities_matching": note["orders_matching"],
                     **{k: v for k, v in note.items() if k in ("complete", "warning")}}}


@dealer_tool(module="DLR012")
async def get_my_activity_summary(config: RunnableConfig):
    """Counts of the dealer's enrolled activities by status: total, upcoming, ongoing, completed, missed, plus attended,
    feedback pending and the attendance percentage. Already worked out: finished (attended + missed), still_to_come
    (upcoming + ongoing), missed_pct, each status's share and split_check. Use for "how many activities have I missed" or "what
    is my attendance". For the activities themselves use list_my_activities; for groupings by type, organiser or month and for
    what needs doing now use get_my_activity_totals."""
    return await call(config, "/activities/dealer/my-activities/summary", fields=SUMMARY_FIELDS, enrich=add_activity_summary_figures,
                      record=True)


@dealer_tool(module="DLR012")
async def list_my_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    type_id: Text("Activity type id") = None,
    status: Text(_STATUS_DESC) = None,
    needs_action: Flag("true = only activities that need the dealer to act: ongoing ones not yet attended, and attended ones awaiting feedback") = None,
    start_from: DateFrom = None,
    start_to: DateTo = None,
    upcoming_days: Num("Only activities not yet started that start within this many days", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The activities (demos, trainings, events) the dealer is enrolled in, soonest first, 25 unless you pass a limit (at
    most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory, the calendar
    status (UPCOMING, ONGOING, FEEDBACK_PENDING, COMPLETED, MISSED), whether attendance was marked and feedback given, and
    worked-out figures: status_label, days_to_start, days_left (an ongoing activity), days_since_end, duration_hours,
    starts_today and needs_action (Mark attendance or Give feedback). The note has page_totals for this page only.
    needs_action, start_from, start_to and upcoming_days make the tool read every matching activity and filter here, so the
    total is exact. Use for "what activities do I have this month", "my missed activities", "what is coming up in the next
    week" or "which activities need my feedback". When more match than are shown, ask for a bigger limit or the next skip. For
    counts use get_my_activity_summary; for events not yet joined use list_upcoming_events."""
    if any(v is not None for v in (needs_action, start_from, start_to, upcoming_days)):
        scan, failure = await scan_orders(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id, status=status),
                                          fields=ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_activity_flags(probe, today)
            if needs_action and not probe["needs_action"]:
                continue
            if (start_from or start_to) and not _day_ok(row, start_from, start_to):
                continue
            if upcoming_days is not None and not (probe["days_to_start"] is not None and probe["days_to_start"] <= upcoming_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              DEALER_ACTIVITY_LIST_FIELDS, add_activity_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, type_id=type_id, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=DEALER_ACTIVITY_LIST_FIELDS, enrich=add_activity_list_figures)


@dealer_tool(module="DLR012")
async def get_my_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_activities, for example ACT00001")):
    """Full detail of one activity the dealer is enrolled in: schedule, venue, status, worked-out timing (days_to_start,
    days_left, days_since_end, needs_action), whether attendance was marked and when, the dealer's own feedback (rating,
    products of interest, suggestion), the crop focus, the products to promote with brand and quantity, and how many
    materials and photos are attached. Contact details, links and GPS points are not returned. Use for "tell me about
    activity ACT00001" or "did I give feedback on it". Needs the activity id from list_my_activities."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id),
                      fields=DEALER_ACTIVITY_DETAIL_FIELDS, enrich=add_activity_detail_figures, record=True)


@dealer_tool(module="DLR012")
async def list_upcoming_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    starts_within_days: Num("Only events that start within this many days (events already running count as 0)", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events and activities open to the dealer to see and join (approved, not over, not yet joined), soonest first, 25
    unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end,
    venue, territory and worked-out figures: days_to_start, days_left (a running event), duration_hours, starts_today and
    is_ongoing. The note has page_totals for this page only. starts_within_days makes the tool read every open event and
    filter here, so the total is exact. Use for "what events are coming up" or "any training this week". For activities the
    dealer is already enrolled in use list_my_activities; for one event use get_upcoming_event."""
    if starts_within_days is not None:
        scan, failure = await scan_orders(config, "/activities/dealer/events", dict(search=search), fields=ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            day = om._day(row.get("start_datetime"))
            if day is None or (day - today).days <= starts_within_days:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              DEALER_EVENT_FIELDS, add_event_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=DEALER_EVENT_FIELDS, enrich=add_event_list_figures)


@dealer_tool(module="DLR012")
async def get_upcoming_event(config: RunnableConfig, activity_id: Required("Event id as shown in list_upcoming_events, for example ACT00001")):
    """One event the dealer can join: name, type, organiser, objective, start and end, venue, territory, worked-out timing
    (days_to_start, days_left, duration_hours, is_ongoing), whether registration is closed, and whether the dealer has already
    joined (is_enrolled, enrolled_at). The dealer's own contact details are not returned. Use for "tell me about event
    ACT00001" or "have I joined it". Needs the id from list_upcoming_events."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id),
                      fields=DEALER_EVENT_DETAIL_FIELDS, enrich=add_event_detail_figures, record=True)


@dealer_tool(module="DLR012")
async def get_my_activity_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text("Activity type id") = None,
    search: Text("Name, activity type or location") = None,
):
    """Totals over every activity in the dealer's calendar (every page is read, the note says how many): counts by status,
    attended, missed, attendance_pct, feedback_given_pct, hours attended, what needs doing now (ongoing not attended, feedback
    pending), the next five coming up with days_to_start, the five latest missed, and groupings by type, by organiser and by
    month, each with attended, missed and attendance_pct. date_from and date_to pick activities by the day they start. Use for
    "how many trainings did I attend this year", "which type do I miss most", "which month was my attendance lowest" or "what
    do I need to do now". For the plain counts use get_my_activity_summary."""
    scan, failure = await scan_orders(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id),
                                      fields=ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    figures = summarise_activities(scan.rows, date_from, date_to)
    figures["period"] = {"date_from": date_from, "date_to": date_to, "by": "the day the activity starts"}
    return package_result({"data": figures}, scan.source, record=True, note=_scan_note(scan))

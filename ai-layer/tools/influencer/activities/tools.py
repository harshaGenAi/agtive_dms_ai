"""Influencer events and activities (menu code: none, see tasks/2026-12-04/influencer-activities-infactivities/).

Routes: activity_service/router.py /activities/dealer/events, /events/{id}, /my-activities, /my-activities/summary and
/my-activities/{id}. _dealer_svc keys an influencer on the login's own user_id, so every route returns the caller's own
participation only. Unlike a farmer or FPO, an influencer's calendar is EVERY approved activity (no enrolment step), so "missed"
means every finished approved activity with no attendance; the figures and the tool descriptions say so. Role: "Influencer".

Every tool keeps the fields an influencer question needs and adds worked-out ones (influencer_activities_metrics.py and
influencer_activities_totals.py, built on the dealer activity helper). The fields left out, and why, are in
tasks/2026-12-04/influencer-activities-infactivities/.

Not exposed: enrol, attendance, feedback submit and notification mark-read/dismiss (writes); the my-activities export and the QR
code (files); the feedback read routes and the feedback question set; the partner-only /activities/... routes; and
/activities/dealer/notifications (the unified /notifications feed already carries ACTIVITY items, see notifications.py).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Num, Required, Skip, Text, call, influencer_tool, package_result
from tools.dealer.activities import metrics as dam
from tools.farmer.learn.scan import safe_scan
from tools.partner.orders import metrics as om
from tools.influencer.activities import metrics as am
from tools.influencer.activities import totals as totals

ROLES = ("Influencer",)
DEFAULT_PAGE = 25
_STATUS_DESC = ("Comma-separated tabs: upcoming, ongoing, completed, missed (feedback_pending also works on its own). "
                "'completed' includes attended activities still awaiting feedback.")


def _scan_note(scan) -> dict[str, Any]:
    note = scan.note()["scan"]
    return {"scan": {"activities_read": note["orders_read"], "activities_matching": note["orders_matching"],
                     **{k: v for k, v in note.items() if k in ("complete", "warning")}}}


def _day_ok(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = om._day(row.get("start_datetime"))
    return bool(day) and (not start or day.isoformat() >= start) and (not end or day.isoformat() <= end)


@influencer_tool(roles=ROLES)
async def get_influencer_activity_summary(config: RunnableConfig):
    """Counts over the influencer's whole activity calendar by status: total, upcoming, ongoing, attended, feedback pending, completed, missed and the attendance percentage. Already worked out: finished (attended + missed), still_to_come, missed_pct, each status's share and split_check. The calendar is every approved activity (no enrolment step), so missed counts every finished approved activity not attended. Use for "how many activities did I attend" or "what is my attendance". For the activities themselves use list_influencer_activities; for groupings by type or month and what needs doing now use get_influencer_activity_totals."""
    return await call(config, "/activities/dealer/my-activities/summary", fields=dam.SUMMARY_FIELDS,
                      enrich=am.add_summary_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    status: Text(_STATUS_DESC) = None,
    type_id: Text("Activity type id") = None,
    needs_action: Flag("true = only activities that need the influencer to act: ongoing ones not yet attended, and attended ones awaiting feedback") = None,
    start_from: DateFrom = None,
    start_to: DateTo = None,
    upcoming_days: Num("Only activities not yet started that start within this many days", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The influencer's activity calendar (demos, trainings, events), oldest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory, the calendar status (UPCOMING, ONGOING, FEEDBACK_PENDING, COMPLETED, MISSED), whether attendance was marked and feedback given, and worked-out figures: status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today and needs_action (Mark attendance or Give feedback). The calendar is every approved activity, so for what is coming use status=upcoming,ongoing or upcoming_days. needs_action, start_from, start_to and upcoming_days make the tool read every activity and filter here, so the total is exact. Use for "what activities do I have this week", "which did I miss" or "which need my feedback". For counts use get_influencer_activity_summary; for events open to join use list_influencer_upcoming_events."""
    if any(v is not None for v in (needs_action, start_from, start_to, upcoming_days)):
        scan, failure = await safe_scan(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id, status=status),
                                          fields=am.ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in (r for r in scan.rows if isinstance(r, dict)):
            probe = dict(row)
            dam.add_activity_flags(probe, today)
            if needs_action and not probe["needs_action"]:
                continue
            if (start_from or start_to) and not _day_ok(row, start_from, start_to):
                continue
            if upcoming_days is not None and not (probe["days_to_start"] is not None and probe["days_to_start"] <= upcoming_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              am.INFLUENCER_ACTIVITY_LIST_FIELDS, am.add_activity_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, type_id=type_id, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=am.INFLUENCER_ACTIVITY_LIST_FIELDS, enrich=am.add_activity_list_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_activity(
    config: RunnableConfig, activity_id: Required("Activity id as shown in list_influencer_activities, for example ACT00001"),
):
    """Full detail of one activity: schedule, venue, status, worked-out timing (days_to_start, days_left, days_since_end, needs_action), whether attendance was marked and when, the influencer's own feedback (rating, products of interest, suggestion), the crop focus, the products shown, and how many materials and photos are attached. The influencer's own phone and email, links and GPS points are not returned. Needs the activity id from list_influencer_activities. Use for "when and where is my demo" or "did I give feedback". For counts use get_influencer_activity_summary."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id),
                      fields=am.INFLUENCER_ACTIVITY_DETAIL_FIELDS, enrich=am.add_activity_detail_figures, record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_activity_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text("Activity type id") = None,
    search: Text("Name, activity type or location") = None,
):
    """Totals over every activity of the influencer's calendar (every page is read, the note says how many): counts by status, attended, missed, attendance_pct, feedback_given_pct, hours attended, what needs doing now (ongoing not attended, feedback pending), the next five coming up with days_to_start, the five latest missed, and groupings by type, by organiser and by month, each with attended, missed and attendance_pct. The calendar is every approved activity, so missed counts every finished one not attended. date_from and date_to pick activities by the day they start. Use for "how many trainings did I attend this year", "which type do I miss most" or "what do I need to do now". For the plain counts use get_influencer_activity_summary."""
    scan, failure = await safe_scan(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id),
                                    fields=am.ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": totals.summarise(scan.rows, date_from, date_to)}, scan.source, record=True, note=_scan_note(scan))


@influencer_tool(roles=ROLES)
async def list_influencer_upcoming_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    starts_within_days: Num("Only events that start within this many days (events already running count as 0); 7 is 'this week'", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Events, demos and trainings the influencer can join (approved, not over; ones already joined stay in with is_enrolled), soonest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory and worked-out figures: days_to_start, days_left (a running event), duration_hours, starts_today and is_ongoing. starts_within_days makes the tool read every open event and filter here, so the total is exact. Use for "which events can I join", "any trainings this week" or "events near me". For the influencer's own calendar use list_influencer_activities; for one event use get_influencer_event."""
    if starts_within_days is not None:
        scan, failure = await safe_scan(config, "/activities/dealer/events", dict(search=search), fields=am.EVENT_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in (r for r in scan.rows if isinstance(r, dict)):
            day = om._day(row.get("start_datetime"))
            if day is None or (day - today).days <= starts_within_days:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              am.INFLUENCER_EVENT_FIELDS, am.add_event_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=am.INFLUENCER_EVENT_FIELDS, enrich=am.add_event_list_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_event(
    config: RunnableConfig, activity_id: Required("Event id as shown in list_influencer_upcoming_events, for example ACT00001"),
):
    """One event the influencer can join: name, type, organiser, objective, start and end, venue, territory, worked-out timing (days_to_start, days_left, duration_hours, is_ongoing), whether registration is closed, and whether the influencer has already joined (is_enrolled, enrolled_at). The influencer's own contact details are not returned. Needs the event id from list_influencer_upcoming_events. For an activity on the influencer's calendar use get_influencer_activity."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id),
                      fields=am.INFLUENCER_EVENT_DETAIL_FIELDS, enrich=am.add_event_detail_figures, record=True)

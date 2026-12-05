"""FPO activities and notifications (menu code: none, see tasks/2026-12-04/fpo-activities-fpoactivities/).

Routes: activity_service/router.py /activities/dealer/events, /events/{id}, /my-activities, /my-activities/summary and
/my-activities/{id}, and common/notification_router.py /notifications/ and /notifications/unread-count.

_require_dealer / _dealer_svc accept org_type FPO and key the service on the login's own user_id (dealer_id=str(user_id)), so an
FPO sees only its own enrolments, exactly as a farmer does (an FPO is targeted for the same farmer-facing activity types). The
events list shows approved, open events of those types. Notifications are keyed on the login's user_id. Role: "Fpo".

Every tool keeps the fields an FPO question needs and adds worked-out ones (fpo_activities_metrics.py, which reuses the dealer
activity helper and the farmer notification helper). The fields left out, and why, are in
tasks/2026-12-04/fpo-activities-fpoactivities/.

Not exposed: enrol, attendance, feedback submit, notification mark-read/dismiss (writes); the my-activities export and the QR
code (files); the feedback read routes and the feedback question set (they feed the feedback form); the partner-only
/activities/... routes (_require_partner rejects an FPO); /activities/dealer/notifications (the unified /notifications feed
already includes ACTIVITY items).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Num, Required, Skip, Text, call, fpo_tool, package_result
from tools.dealer.activities import metrics as dam
from tools.farmer.account import metrics as fm
from tools.farmer.account.totals import scan_list
from tools.farmer.learn.scan import safe_scan
from tools.partner.orders import metrics as om
from tools.fpo.activities import metrics as am
from tools.fpo.content_support import metrics as sm

ROLES = ("Fpo", "FPO")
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


# --- the FPO's own activities ---------------------------------------------------------------------------------------------
@fpo_tool(roles=ROLES)
async def get_my_fpo_activity_summary(config: RunnableConfig):
    """Counts of the events the signed-in FPO joined by status: total, upcoming, ongoing, completed, missed, plus attended, feedback pending and the attendance percentage. Already worked out: finished (attended + missed), still_to_come (upcoming + ongoing), missed_pct, each status's share and split_check. Use for "how many trainings did I attend" or "what is our attendance". For the events themselves use list_my_fpo_activities; for groupings by type or month and what needs doing now use get_my_fpo_activity_totals."""
    return await call(config, "/activities/dealer/my-activities/summary", fields=dam.SUMMARY_FIELDS,
                      enrich=dam.add_activity_summary_figures, record=True)


@fpo_tool(roles=ROLES)
async def list_my_fpo_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    status: Text(_STATUS_DESC) = None,
    type_id: Text("Activity type id") = None,
    needs_action: Flag("true = only events that need the FPO to act: ongoing ones not yet attended, and attended ones awaiting feedback") = None,
    start_from: DateFrom = None,
    start_to: DateTo = None,
    upcoming_days: Num("Only events not yet started that start within this many days", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The events (demos, trainings, field days) the signed-in FPO joined, soonest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory, the calendar status (UPCOMING, ONGOING, FEEDBACK_PENDING, COMPLETED, MISSED), whether attendance was marked and feedback given, and worked-out figures: status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today and needs_action (Mark attendance or Give feedback). needs_action, start_from, start_to and upcoming_days make the tool read every joined event and filter here, so the total is exact. Use for "what events are we enrolled in", "our missed trainings", "what is coming up next week" or "which need our feedback". For counts use get_my_fpo_activity_summary; for events still open use list_fpo_open_events."""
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
                              am.FPO_ACTIVITY_LIST_FIELDS, am.add_activity_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, type_id=type_id, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=am.FPO_ACTIVITY_LIST_FIELDS, enrich=am.add_activity_list_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_fpo_activities, for example ACT00001")):
    """Full detail of one event the FPO joined: schedule, venue, status, worked-out timing (days_to_start, days_left, days_since_end, needs_action), whether attendance was marked and when, the FPO's own feedback (rating, products of interest, suggestion), the crop focus, the products shown at the event, and how many materials and photos are attached. The participant's phone and email, links and GPS points are not returned. Needs the activity id from list_my_fpo_activities. Use for "when and where is our demo" or "did we give feedback"."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id),
                      fields=am.FPO_ACTIVITY_DETAIL_FIELDS, enrich=am.add_activity_detail_figures, record=True)


@fpo_tool(roles=ROLES)
async def get_my_fpo_activity_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text("Activity type id") = None,
    search: Text("Name, activity type or location") = None,
):
    """Totals over every event the FPO joined (every page is read, the note says how many): counts by status, attended, missed, attendance_pct, feedback_given_pct, hours attended, what needs doing now (ongoing not attended, feedback pending), the next five coming up with days_to_start, the five latest missed, and groupings by type, by organiser and by month, each with attended, missed and attendance_pct. date_from and date_to pick events by the day they start. Use for "how many trainings did we attend this year", "which type do we miss most" or "what do we need to do now". For the plain counts use get_my_fpo_activity_summary."""
    scan, failure = await safe_scan(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id), fields=am.ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    figures = dam.summarise_activities(scan.rows, date_from, date_to)
    figures["period"] = {"date_from": date_from, "date_to": date_to, "by": "the day the event starts"}
    return package_result({"data": figures}, scan.source, record=True, note=_scan_note(scan))


# --- events open to join --------------------------------------------------------------------------------------------------
@fpo_tool(roles=ROLES)
async def list_fpo_open_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    starts_within_days: Num("Only events that start within this many days (events already running count as 0); 7 is 'this week'", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Events, demos and trainings open to the FPO to join (approved, not over, not yet joined), soonest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory and worked-out figures: days_to_start, days_left (a running event), duration_hours, starts_today and is_ongoing. starts_within_days makes the tool read every open event and filter here, so the total is exact. Use for "any upcoming trainings", "which events can we join" or "anything this week". For events already joined use list_my_fpo_activities; for one event use get_fpo_open_event."""
    if starts_within_days is not None:
        scan, failure = await safe_scan(config, "/activities/dealer/events", dict(search=search), fields=am.ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in (r for r in scan.rows if isinstance(r, dict)):
            day = om._day(row.get("start_datetime"))
            if day is None or (day - today).days <= starts_within_days:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              am.FPO_EVENT_FIELDS, am.add_event_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=am.FPO_EVENT_FIELDS, enrich=am.add_event_list_figures)


@fpo_tool(roles=ROLES)
async def get_fpo_open_event(config: RunnableConfig, activity_id: Required("Activity id as shown in list_fpo_open_events, for example ACT00001")):
    """One event the FPO can join: name, type, organiser, objective, start and end, venue, territory, worked-out timing (days_to_start, days_left, duration_hours, is_ongoing), whether registration is closed, and whether the FPO has already joined (is_enrolled, enrolled_at). The participant's own contact details are not returned. Needs the activity id from list_fpo_open_events. For an event already joined use get_my_fpo_activity."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id),
                      fields=am.FPO_EVENT_DETAIL_FIELDS, enrich=am.add_event_detail_figures, record=True)


# --- notifications --------------------------------------------------------------------------------------------------------
@fpo_tool(roles=ROLES)
async def list_my_fpo_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Text("One source only: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The signed-in FPO's notifications, newest first, 25 unless you pass a limit (at most 100, with the total): title, message (phone numbers and emails masked, cut to 300 characters), source (order, activity, campaign, indent), type, read or unread, date and age in days. Filter by read state or source. The note has page_totals for this page only. Use for "any new notifications" or "show my unread alerts". For how many are unread, and by source, use get_my_fpo_notification_totals."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source.strip().upper() if source else None, skip=skip,
                                                       limit=limit or DEFAULT_PAGE),
                      fields=am.NOTIFICATION_FIELDS, enrich=am.add_notification_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_notification_totals(
    config: RunnableConfig,
    source: Text("Only this source: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the FPO's notifications, not one page: how many, unread and read, the unread share, by source (with the unread count of each), by type (top 10), received today and in the last 7 days, and how long the oldest unread one has waited. unread_count_backend is the backend's own unread count for cross-checking. Use for "how many unread notifications", "unread order alerts" or "did anything come in this week". If note.scan.complete is false the figures are partial."""
    scan, failure = await scan_list(config, "/notifications/", dict(source=source.strip().upper() if source else None),
                                    am.NOTIFICATION_SCAN_FIELDS)
    if failure:
        return failure
    rows = sm.within(scan.rows, "created_at", date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(source=source, date_from=date_from, date_to=date_to).items() if v},
                            **fm.summarise_notifications(rows)}
    if not (date_from or date_to):
        try:
            unread = json.loads((await call(config, "/notifications/unread-count", record=True))[0])
        except ValueError:
            unread = {}
        count = unread.get("data", {}).get("unread_count") if unread.get("ok") and isinstance(unread.get("data"), dict) else None
        data["unread_count_backend"] = count
        data["unread_matches"] = None if count is None or source else count == data["unread"]
    return package_result({"data": data}, scan.source, record=True, note=sm.scan_note(scan, "notifications"))

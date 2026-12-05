"""Activity management (PRT006) and its dashboard (PRT017): activity_service/router.py, scoped to the partner.

Every tool keeps only the fields a question needs and adds worked-out ones (see activity_metrics.py). The fields left out, and
why, are listed in tasks/2026-12-01/partner-activities-prt006/. The approve, reject and complete actions are in
actions.py (this folder): built but never bound, because they change data.

Not exposed: the media routes (any logged-in user can read any activity's media by id, doc 13), the QR code (a file), the export
(a file), /partner/{partner_id}/performance (a caller-supplied id with no ownership check), the target-audience preview and the
dealer, farmer and product dropdowns that only feed the create form (they carry mobile numbers), /next-id, and every write.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, call, package_result,
                     partner_tool)
from tools.partner.orders import metrics as om
from tools.partner.activities.metrics import (ASSIGNEE_FIELDS, ENROLLMENT_FIELDS, HISTORY_FIELDS, PARTNER_ACTIVITY_ANALYTICS_FIELDS,
                               PARTNER_ACTIVITY_DETAIL_FIELDS, PARTNER_ACTIVITY_LIST_FIELDS, ACTIVITY_FLAG_FIELDS, STATUS_FIELDS,
                               SUMMARY_FIELDS, TYPE_FIELDS, add_activity_analytics_figures, add_activity_detail_figures,
                               add_activity_flags, add_activity_list_figures, add_activity_summary_figures,
                               add_assignee_figures, add_enrollment_figures, add_history_list_figures, add_type_figures)
from tools.partner.activities.totals import ACTIVITY_SCAN_FIELDS, summarise_activities, summarise_participation
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10.
DEFAULT_PAGE = 25
# get_activity_participation reads the enrollments of this many completed activities at most, the newest first.
MAX_PARTICIPATION = 40

STATUS = ("DRAFT", "PLANNED", "PENDING", "APPROVED", "REJECTED", "COMPLETED")
_STATUS_DESC = ("Activity status: DRAFT, PLANNED, PENDING (waiting for approval), APPROVED, REJECTED or COMPLETED. An approved activity "
                "with a completion request waiting is still APPROVED; use completion_requested for those")
_TYPE_DESC = ("Activity type id, for example FRMVISIT (farmer visit), PRODDEMO (demo), FLDINSP (field day), HARVDAY (harvest day), "
              "SAMPCOLL (produce samples), JEEPCAMP (jeep campaign) or TRAINING; list_activity_types has them all")
_SCAN_LIST: list[Any] = [*[f for f in PARTNER_ACTIVITY_LIST_FIELDS if f not in ACTIVITY_FLAG_FIELDS],
                         ("participants", ["name"]), "target_dealer_ids"]


def _read(result: tuple) -> dict[str, Any]:
    return json.loads(result[0])


def _day_filter(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = om._day(row.get("start_datetime"))
    return bool(day) and (not start or day.isoformat() >= start) and (not end or day.isoformat() <= end)


# ---- the summary -----------------------------------------------------------------------------------
async def _summary(config: RunnableConfig, path: str, count_requests: bool):
    first = await call(config, path, record=True)
    body = _read(first)
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    waiting = None
    if count_requests:
        counted = _read(await call(config, "/activities/", dict(completion_requested=True, limit=1)))
        waiting = counted["note"].get("rows_total") if counted.get("ok") else None
    data = body["data"]
    note = add_activity_summary_figures([data], waiting)
    return package_result({"data": data}, body["source"], SUMMARY_FIELDS, record=True, note=note)


@partner_tool(module="PRT006")
async def get_activity_summary(config: RunnableConfig):
    """Counts of the partner's field activities by status: total, draft, planned, pending, approved, rejected and completed, plus
    the five newest. Already worked out: active (planned, pending and approved), awaiting_approval, completed_pct, rejected_pct and
    each status's share. It also reads the completion requests waiting for approval (the backend summary has no bucket for them) as
    completion_requested. Use for "how many activities are pending approval" or "how many are completed". To see the activities use
    list_activities; for sums and groupings use get_activity_totals."""
    return await _summary(config, "/activities/summary", count_requests=True)


@partner_tool(module="PRT006")
async def get_assigned_activity_summary(config: RunnableConfig):
    """The same counts as get_activity_summary, but only for the activities assigned to the signed-in user (draft, planned, pending,
    approved, rejected, completed, with active, awaiting_approval and the shares). Use for "how many activities do I have". To see
    them use list_assigned_activities."""
    return await _summary(config, "/activities/my/summary", count_requests=False)


# ---- the lists -------------------------------------------------------------------------------------
@partner_tool(module="PRT006")
async def list_activities(
    config: RunnableConfig,
    search: Text("Activity id, name or assigned employee's name") = None,
    status_id: Choice(_STATUS_DESC, *STATUS) = None,
    type_id: Text(_TYPE_DESC) = None,
    territory: Text("Territory name, part of it") = None,
    completion_requested: Flag("true = only approved activities waiting for completion approval") = None,
    start_from: Text("Only activities starting on or after this day, YYYY-MM-DD") = None,
    start_to: Text("Only activities starting on or before this day, YYYY-MM-DD") = None,
    upcoming_days: Num("Only activities that have not started and start within this many days", ge=0, le=3650) = None,
    past_end_only: Flag("Only approved activities whose end time has passed and that are not completed") = None,
    waiting_approval_days: Num("Only pending activities that have waited at least this many days", ge=0, le=3650) = None,
    sort_by: Choice("Sort column", "name", "status_id", "created_at", "start_datetime") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the partner's field activities (demos, meetings, farmer visits, campaigns, trainings), newest first, 25 unless you
    pass a limit (at most 100), with the total. Each has id, name, type, category, geography, start and end, budget, the assigned
    employee's name, status and the approval dates, and worked-out figures: phase (upcoming, ongoing or ended), days_to_start,
    is_past_end, days_past_end, days_waiting_approval, days_to_decide, days_to_complete, completed_on_time, duration_hours,
    participant_count and target_dealer_count. The note has page_totals (by status, upcoming, ongoing, past end, budget) for this
    page only. start_from, start_to, upcoming_days, past_end_only and waiting_approval_days make the tool read every matching
    activity and filter here, so the total is exact. Use for "which activities are planned", "what starts next week" or "which are
    stuck pending". When more match than are shown, ask for a bigger limit or the next skip. For counts use get_activity_summary; for
    sums use get_activity_totals."""
    if any(v is not None for v in (start_from, start_to, upcoming_days, past_end_only, waiting_approval_days)):
        scan, failure = await scan_orders(config, "/activities/", dict(
                search=search, status_id=status_id, type_id=type_id, territory=territory, completion_requested=completion_requested,
                sort_by=sort_by, sort_dir=sort_dir), fields=_SCAN_LIST)
        if failure:
            return failure
        today, now, kept = om._today(), om._now(), []
        for row in scan.rows:
            probe = dict(row)
            add_activity_flags(probe, today, now)
            if (start_from or start_to) and not _day_filter(row, start_from, start_to):
                continue
            if upcoming_days is not None and not (probe["phase"] == "upcoming" and probe["days_to_start"] is not None
                                                  and probe["days_to_start"] <= upcoming_days):
                continue
            if past_end_only and not probe["is_past_end"]:
                continue
            if waiting_approval_days is not None and not ((probe["days_waiting_approval"] or -1) >= waiting_approval_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_ACTIVITY_LIST_FIELDS, add_activity_list_figures, note=scan.note())
    return await call(config, "/activities/", dict(
            search=search, status_id=status_id, type_id=type_id, territory=territory, completion_requested=completion_requested,
            sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_ACTIVITY_LIST_FIELDS, enrich=add_activity_list_figures)


@partner_tool(module="PRT006")
async def list_assigned_activities(
    config: RunnableConfig,
    search: Text("Activity id or name") = None,
    status_id: Choice(_STATUS_DESC, *STATUS) = None,
    type_id: Text(_TYPE_DESC) = None,
    completion_requested: Flag("true = only activities with a completion request waiting") = None,
    sort_by: Choice("Sort column", "name", "status_id", "created_at", "start_datetime") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the activities assigned to the signed-in user (not the whole partner's), newest first, 25 unless you pass a
    limit, in the same shape as list_activities with the same worked-out figures and page_totals. Use for "what activities are
    assigned to me" or "which of my activities are upcoming". For the partner's whole list use list_activities."""
    return await call(config, "/activities/my", dict(
            search=search, status_id=status_id, type_id=type_id, completion_requested=completion_requested, sort_by=sort_by,
            sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_ACTIVITY_LIST_FIELDS, enrich=add_activity_list_figures)


# ---- one activity ----------------------------------------------------------------------------------
@partner_tool(module="PRT006")
async def get_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Full detail of one activity: everything list_activities shows, plus the approval history (each step with who, role, remarks and
    the days between steps), history_count, section_row_counts (how many rows each type-specific section has, without the rows),
    showcase_products (products shown, with brand and quantity) and details_summary (training, harvest, demo and sample details
    without contact or plot details). Use for "show me activity ACT00001" or "what products were shown". Needs the activity id from
    list_activities. For who attended use get_activity_enrollments; for only the approval trail use get_activity_history."""
    return await call(config, "/activities/{activity_id}", dict(activity_id=activity_id),
                      fields=PARTNER_ACTIVITY_DETAIL_FIELDS, enrich=add_activity_detail_figures, record=True)


@partner_tool(module="PRT006")
async def get_activity_enrollments(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Which dealers enrolled in one activity, with each dealer's enrollment date, attendance and feedback, plus the invited dealers
    who did not enrol. Each dealer has participation (Not enrolled, Enrolled and did not attend, Attended, or Attended and gave
    feedback). The figures give invited_not_enrolled, enrolled_not_attended, attendance_rate_pct, feedback_rate_pct and
    average_rating. Walk-in dealers count as enrolled although they were never invited. The names and numbers of the people who came
    are not shown. Use for "who attended" or "who gave feedback". Needs the activity id from list_activities."""
    return await call(config, "/activities/{activity_id}/enrollments", dict(activity_id=activity_id),
                      fields=ENROLLMENT_FIELDS, enrich=add_enrollment_figures, record=True)


@partner_tool(module="PRT006")
async def get_activity_history(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Approval timeline of one activity, oldest first: each step (submitted, approved, rejected, completion requested, completion sent
    back, completed) with the person's name, role, remarks, the day, days ago and days since the step before. The note has a
    timeline: steps, current_step, approval_days (submission to decision), rejections, completion_requests and counts by step. Use
    for "who approved this", "why was it rejected" or "how long did approval take". Needs the activity id from list_activities."""
    return await call(config, "/activities/{activity_id}/history", dict(activity_id=activity_id),
                      fields=HISTORY_FIELDS, enrich=add_history_list_figures)


# ---- lookups ---------------------------------------------------------------------------------------
@partner_tool(module="PRT006")
async def list_activity_types(config: RunnableConfig):
    """All activity types (farmer visit, demo, field day, harvest day, produce samples, jeep campaign, training and so on) with type_id,
    name and category; the note counts them by category. Use to turn a type name into the type_id that list_activities,
    get_activity_totals and get_activity_analytics filter on. Not for activity data; use list_activities."""
    return await call(config, "/activities/types", fields=TYPE_FIELDS, enrich=add_type_figures)


@partner_tool(module="PRT006")
async def list_activity_statuses(config: RunnableConfig):
    """All activity statuses with status_id and name. The status_id is the code list_activities filters on (DRAFT, PLANNED, PENDING,
    APPROVED, REJECTED, COMPLETED). Not for activity data or counts; use list_activities or get_activity_summary."""
    return await call(config, "/activities/statuses", fields=STATUS_FIELDS)


@partner_tool(module="PRT006")
async def list_activity_territories(config: RunnableConfig):
    """The territories the partner's activities have been held in, in name order, with a count in the note. Use to turn a vague place
    into the territory name list_activities and get_activity_totals filter on."""
    return await call(config, "/activities/territories", enrich=lambda rows: {"totals": {"territories": len(rows)}})


@partner_tool(module="PRT006")
async def list_activity_assignees(config: RunnableConfig):
    """The partner's employees who can be given an activity (field executives and field agents), with name and role only; the note
    counts them by role. Use for "who can I assign an activity to". Email and phone numbers are not shown; for employee details use
    list_employees."""
    return await call(config, "/activities/assignees", fields=ASSIGNEE_FIELDS, enrich=add_assignee_figures)


# ---- totals, and attendance across activities ------------------------------------------------------------
@partner_tool(module="PRT006")
async def get_activity_totals(
    config: RunnableConfig,
    search: Text("Activity id, name or assigned employee's name") = None,
    status_id: Choice(_STATUS_DESC, *STATUS) = None,
    type_id: Text(_TYPE_DESC) = None,
    territory: Text("Territory name, part of it") = None,
    start_from: Text("Only activities starting on or after this day, YYYY-MM-DD") = None,
    start_to: Text("Only activities starting on or before this day, YYYY-MM-DD") = None,
):
    """Totals over ALL the partner's activities that match, not one page: counts by status (and the completion requests waiting), the
    activities in the pipeline; approvals (waiting, the oldest waiting with days, decided, rejected, rejection rate, average days to
    decide); completion (completed, share of approved, on time and late, average days to complete, activities past their end that
    are not completed); upcoming (next 7 and 30 days, and the next five); budget (total, average, completed); participants; and
    groupings by type, category, state, territory, owner (the assigned employee's name, with open and past-end counts) and month.
    start_from and start_to filter on the start day. Use for "how many activities this quarter", "which employee has most open",
    "how long does approval take", "completion rate by type" or "what is my budget". If the note says scan.complete is false, only the
    newest activities were read and the figures are partial."""
    scan, failure = await scan_orders(config, "/activities/", dict(search=search, status_id=status_id, type_id=type_id, territory=territory),
                                      fields=ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    rows = [r for r in scan.rows if not (start_from or start_to) or _day_filter(r, start_from, start_to)]
    data = {"scope": {k: v for k, v in dict(search=search, status_id=status_id, type_id=type_id, territory=territory,
                                             start_from=start_from, start_to=start_to).items() if v},
            **summarise_activities(rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())


@partner_tool(module="PRT006")
async def get_activity_participation(
    config: RunnableConfig,
    type_id: Text(_TYPE_DESC) = None,
    territory: Text("Territory name, part of it") = None,
    start_from: Text("Only activities starting on or after this day, YYYY-MM-DD") = None,
    start_to: Text("Only activities starting on or before this day, YYYY-MM-DD") = None,
):
    """Attendance across COMPLETED activities: for each, how many dealers were invited, enrolled, attended and gave feedback, the
    attendance rate and the average rating; overall and by type; and the activity with the best and the worst attendance. It reads the
    enrollments of up to 40 activities, the newest first; the note says how many were read. Use for "which activity had the best
    attendance", "what is our attendance rate" or "how do dealers rate our events". For one activity use get_activity_enrollments."""
    scan, failure = await scan_orders(config, "/activities/", dict(status_id="COMPLETED", type_id=type_id, territory=territory),
                                      fields=ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    chosen = [r for r in scan.rows if not (start_from or start_to) or _day_filter(r, start_from, start_to)][:MAX_PARTICIPATION]
    results = await asyncio.gather(*(call(config, "/activities/{activity_id}/enrollments", dict(activity_id=a["activity_id"]), record=True)
                                     for a in chosen))
    items, unread = [], 0
    for activity, result in zip(chosen, results):
        body = _read(result)
        if body.get("ok") and isinstance(body.get("data"), dict):
            items.append({"activity": activity, "enrollment": body["data"]})
        else:
            unread += 1
    note = {**scan.note(), "enrollments_read": len(items), "enrollments_unreadable": unread,
            "complete": scan.complete and len(chosen) == len([r for r in scan.rows if not (start_from or start_to) or _day_filter(r, start_from, start_to)])}
    return package_result({"data": summarise_participation(items)}, scan.source, record=True, note=note)


# ---- the analytics dashboard (PRT017) ------------------------------------------------------------------
@partner_tool(module="PRT017")
async def get_activity_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text(_TYPE_DESC) = None,
    trend_grouping: Choice("Trend bucket", "day", "week", "month", "quarter") = None,
    region: Text("State name") = None,
    zone: Text("Zone name") = None,
    coverage_dimension: Choice("What regional coverage is grouped by", "state", "zone", "division", "territory", "cluster") = None,
    employee_limit: Num("How many employees to list in employee completion, 1 to 50 (default 10)", ge=1, le=50) = None,
):
    """Activity analytics for a period (the last 30 days when no dates are given), among activities created in the period that are not
    draft: KPIs (completion rate, on-time completion rate, activities per employee, regional coverage, each with its change against
    the period before and a direction), counts (assigned, completed, not completed, active employees, locations planned and covered),
    and charts: employee completion, regional coverage, the completion trend, the type mix, planned against completed by type with a
    completion rate, and average days to complete by type. charts_summary names the best employee, the busiest period, the type
    with the lowest completion and the least covered region. Careful: the backend completes an approved activity by itself 30
    minutes after its end, so the on-time rate counts those as late. Use for "how are my field activities performing this quarter"
    or "which type completes least". For counts by status use get_activity_summary; for budget and approval times use
    get_activity_totals."""
    return await call(config, "/activities/reports/analytics", dict(
            date_from=date_from, date_to=date_to, type_id=type_id, trend_grouping=trend_grouping, region=region, zone=zone,
            coverage_dimension=coverage_dimension, employee_limit=employee_limit),
            fields=PARTNER_ACTIVITY_ANALYTICS_FIELDS, enrich=add_activity_analytics_figures, record=True)

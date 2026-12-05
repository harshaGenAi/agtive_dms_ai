"""What the partner activity tools return, and the figures worked out for them (PRT006 Activity Management, PRT017 dashboard).

Same idea as invoice_metrics.py: the backend sends about 50 fields per activity (contact details of the assigned employee,
every participant's name and mobile number, the venue's coordinates, storage links), so each tool keeps the ones a question
needs and adds a few ready-made ones. The fields left out, and why, are listed in tasks/2026-12-01/partner-activities-prt006/.

Rules used here:
  status ids      DRAFT, PLANNED, PENDING (waiting for approval), APPROVED, REJECTED, COMPLETED. The id is the code the filters take
  completion      an APPROVED activity can have a completion request waiting; the backend keeps status_id APPROVED and sets
                  completion_requested, so "waiting for completion approval" is that flag, not a status
  phase           for a PLANNED, PENDING or APPROVED activity: upcoming (starts later), ongoing, or ended (its end has passed)
  past end        APPROVED, the end has passed, not completed and no completion request waiting. The backend completes such an
                  activity by itself every 30 minutes, so a long one means the job is not running
  today           the India calendar day
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

OPEN_STATUSES = ("PLANNED", "PENDING", "APPROVED")
STATUS_ORDER = ("DRAFT", "PLANNED", "PENDING", "APPROVED", "REJECTED", "COMPLETED")
ACTION_LABELS = {
    "SUBMITTED": "Submitted for approval", "APPROVED": "Approved", "REJECTED": "Rejected", "COMPLETION_REQUESTED": "Completion requested",
    "COMPLETION_REJECTED": "Completion request sent back", "COMPLETED": "Completed", "CREATED": "Created",
}

# Computed for every activity row.
ACTIVITY_FLAG_FIELDS = ("phase", "days_to_start", "is_past_end", "days_past_end", "days_waiting_approval", "days_to_decide",
                        "days_to_complete", "completed_on_time", "duration_hours", "participant_count", "target_dealer_count")

_ROW_KEPT = [
    "activity_id", "name", "type_id", "type_name", "category_name", "zone", "state", "division", "territory", "cluster", "crop",
    "start_datetime", "end_datetime", "objective", "budget", "employee_name", "employee_designation", "qr_checkin_enabled",
    "target_network_types", "enrollment_deadline", "status_id", "status_name", "completion_requested", "display_status_name",
    "rejection_reason", "submitted_at", "approved_at", "rejected_at", "completed_at", "created_at",
]

PARTNER_ACTIVITY_LIST_FIELDS: list[Any] = [*_ROW_KEPT, *ACTIVITY_FLAG_FIELDS]


def _stamp(value: Any):
    return om._stamp(value)


def _hours(start, end) -> float | None:
    if not start or not end:
        return None
    return round(max((end - start).total_seconds(), 0) / 3600, 1)


def _days_between(start, end) -> float | None:
    if not start or not end:
        return None
    return round(max((end - start).total_seconds(), 0) / 86400, 1)


def add_activity_flags(row: dict[str, Any], today, now) -> None:
    """The ACTIVITY_FLAG_FIELDS of one activity, set in place."""
    status = str(row.get("status_id") or "").upper()
    start, end = _stamp(row.get("start_datetime")), _stamp(row.get("end_datetime"))
    submitted, approved, rejected = _stamp(row.get("submitted_at")), _stamp(row.get("approved_at")), _stamp(row.get("rejected_at"))
    completed, created = _stamp(row.get("completed_at")), _stamp(row.get("created_at"))
    requested = bool(row.get("completion_requested"))

    phase = None
    if status in OPEN_STATUSES and start:
        phase = "upcoming" if start > now else ("ended" if end and end < now else "ongoing")
    past_end = bool(status == "APPROVED" and end and end < now and not requested)
    decided = approved or rejected
    start_day, end_day, submitted_day = _day(row.get("start_datetime")), _day(row.get("end_datetime")), _day(row.get("submitted_at"))
    row.update(
        phase=phase,
        days_to_start=(start_day - today).days if phase == "upcoming" and start_day else None,
        is_past_end=past_end,
        days_past_end=(today - end_day).days if past_end and end_day else None,
        days_waiting_approval=(today - submitted_day).days if status == "PENDING" and submitted_day else None,
        days_to_decide=_days_between(submitted, decided) if submitted and decided else None,
        days_to_complete=_days_between(created, completed) if status == "COMPLETED" else None,
        completed_on_time=(completed <= end) if status == "COMPLETED" and completed and end else None,
        duration_hours=_hours(start, end),
        participant_count=len([p for p in (row.get("participants") or []) if isinstance(p, dict)]),
        target_dealer_count=len(row.get("target_dealer_ids") or row.get("target_dealers") or []),
    )


def _display(row: dict[str, Any]) -> str:
    return str(row.get("display_status_name") or row.get("status_name") or row.get("status_id") or "Unknown")


def add_activity_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each activity, and this page's totals for the tool note."""
    today, now = om._today(), om._now()
    acts = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    budget = 0.0
    counts = {"upcoming": 0, "ongoing": 0, "ended": 0}
    past_end = 0
    for a in acts:
        add_activity_flags(a, today, now)
        by_status[_display(a)] = by_status.get(_display(a), 0) + 1
        budget += _money(a.get("budget"))
        if a["phase"]:
            counts[a["phase"]] += 1
        past_end += a["is_past_end"]
    return {"page_totals": {
        "scope": "only the activities on this page, not every match; use rows_total for the full count",
        "activities": len(acts), "by_status": by_status, "upcoming": counts["upcoming"], "ongoing": counts["ongoing"],
        "ended_not_completed": counts["ended"], "past_end": past_end, "budget": round(budget, 2),
    }}


# ---- get_activity_summary and get_my_activity_summary ------------------------------------------------

SUMMARY_FIELDS: list[Any] = [
    "total", "draft", "planned", "pending", "approved", "rejected", "completed",
    ("latest_activities", ["activity_id", "name", "type_id", "status_id", "start_datetime", "end_datetime", "territory", "created_at",
                           "days_to_start"]),
    "completion_requested", "active", "awaiting_approval", "completed_pct", "rejected_pct", "status_share_pct",
]


def add_activity_summary_figures(records: list[Any], completion_requests: int | None = None) -> dict[str, Any]:
    """Counts the backend summary leaves for the model to add up, and (when the tool could read it) the number of
    completion requests waiting, which the summary has no bucket for.

    active                  planned + pending + approved: in the pipeline, not draft, rejected or completed
    awaiting_approval       pending (waiting for the Partner Admin)
    completion_requested    approved activities whose completion request is waiting for approval
    completed_pct, rejected_pct, status_share_pct   shares of all activities
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    count = lambda k: int(_money(record.get(k)))
    total = count("total")
    record["active"] = count("planned") + count("pending") + count("approved")
    record["awaiting_approval"] = count("pending")
    record["completed_pct"], record["rejected_pct"] = _pct(count("completed"), total), _pct(count("rejected"), total)
    record["status_share_pct"] = {k: _pct(count(k), total) for k in ("draft", "planned", "pending", "approved", "rejected", "completed")}
    if completion_requests is not None:
        record["completion_requested"] = completion_requests
    today = om._today()
    for a in record.get("latest_activities") or []:
        if isinstance(a, dict):
            start = _day(a.get("start_datetime"))
            a["days_to_start"] = (start - today).days if start else None
    return {"status_names": {k: v for k, v in zip(("draft", "planned", "pending", "approved", "rejected", "completed"),
                                                  ("Draft (not submitted)", "Planned", "Pending approval", "Approved", "Rejected", "Completed"))},
            "completion_requested": "approved activities with a completion request waiting; the backend summary has no bucket for them"}


# ---- get_activity (the detail) --------------------------------------------------------------------------

_SECTION_KEEP = {
    "training_detail": ["trainer_name", "learning_outcomes"],
    "harvest_detail": ["linked_demo_activity_id", "planned_cutting_date", "actual_cutting_date"],
    "demo_detail": ["linked_demo_activity_id", "applicable_date", "product_quantity", "crop_growth_stage", "application_method", "growth_observations"],
    "sample_collection": ["collection_request", "sample_barcode_id"],
}

_HISTORY_KEPT = ["action", "action_label", "actor_name", "actor_role", "remarks", "acted_at", "acted_on", "days_ago", "days_since_previous"]

PARTNER_ACTIVITY_DETAIL_FIELDS: list[Any] = [
    *_ROW_KEPT, *ACTIVITY_FLAG_FIELDS,
    ("history", _HISTORY_KEPT),
    "history_count", "section_row_counts", "showcase_products", "details_summary",
]


def add_history_figures(entries: list[Any], today=None) -> list[dict[str, Any]]:
    """action_label, the day, days ago and days since the step before, on each history entry, in place (oldest first)."""
    today = today or om._today()
    rows = [e for e in entries if isinstance(e, dict)]
    rows.sort(key=lambda e: _stamp(e.get("acted_at")) or om.datetime.min.replace(tzinfo=om.timezone.utc))
    previous = None
    for e in rows:
        moment = _stamp(e.get("acted_at"))
        day = _day(e.get("acted_at"))
        e["action_label"] = ACTION_LABELS.get(str(e.get("action")), str(e.get("action") or "").replace("_", " ").capitalize())
        e["actor_name"] = _person(e.get("actor_name")) or "-"
        e["acted_on"] = day.isoformat() if day else None
        e["days_ago"] = (today - day).days if day else None
        e["days_since_previous"] = _days_between(previous, moment) if previous and moment else None
        previous = moment or previous
    return rows


def add_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Flags, the history with its timings, and the parts of the type-specific sections that are not about a person.

    history_count        number of history entries
    section_row_counts   rows in each section (participants, crop plans and so on), without the rows: they hold names and numbers
    showcase_products    the products shown (product showcase section): name, brand and quantity
    details_summary      the one-row sections without trainer contact, host farmer and plot details
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_activity_flags(record, om._today(), om._now())
    record["history"] = add_history_figures(record.get("history") or [])
    record["history_count"] = len(record["history"])
    sections = record.get("sections") if isinstance(record.get("sections"), dict) else {}
    record["section_row_counts"] = {k: len(v) for k, v in sections.items() if isinstance(v, list)}
    record["showcase_products"] = [
        {k: p.get(k) for k in ("product_name", "brand_name", "quantity")} for p in sections.get("product_showcase") or [] if isinstance(p, dict)]
    details = record.get("details") if isinstance(record.get("details"), dict) else {}
    record["details_summary"] = {name: {k: d.get(k) for k in keep if d.get(k) not in (None, "")}
                                 for name, keep in _SECTION_KEEP.items() for d in [details.get(name)] if isinstance(d, dict)}
    return {}


# ---- get_activity_enrollments --------------------------------------------------------------------------

ENROLLMENT_FIELDS: list[Any] = [
    ("summary", ["total_invited", "total_enrolled", "total_attended", "total_feedback"]),
    ("data", ["dealer_name", "dealer_code", "territory", "enrolled", "enrolled_at", "attendance_marked", "attendance_marked_at",
              "feedback_submitted", "feedback_rating", "participation"]),
    "figures",
]


def add_enrollment_figures(records: list[Any]) -> dict[str, Any]:
    """participation on each dealer, and the rates over the whole activity, in place.

    participation   Not enrolled, Enrolled (did not attend), Attended, or Attended and gave feedback
    figures         invited_not_enrolled, enrolled_not_attended, attendance_rate_pct (attended of enrolled), feedback_rate_pct (feedback of
                    attended) and average_rating. Walk-in dealers count as enrolled even though they were never invited"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    rows = [r for r in (record.get("data") or []) if isinstance(r, dict)]
    for r in rows:
        r["participation"] = ("Attended and gave feedback" if r.get("feedback_submitted") else "Attended") if r.get("attendance_marked") else (
            "Enrolled (did not attend)" if r.get("enrolled") else "Not enrolled")
    enrolled = [r for r in rows if r.get("enrolled")]
    attended = [r for r in enrolled if r.get("attendance_marked")]
    ratings = [float(r["feedback_rating"]) for r in rows if r.get("feedback_rating") not in (None, "")]
    record["figures"] = {
        "dealers_listed": len(rows), "invited_not_enrolled": len(rows) - len(enrolled), "enrolled_not_attended": len(enrolled) - len(attended),
        "attendance_rate_pct": _pct(len(attended), len(enrolled)),
        "feedback_rate_pct": _pct(len([r for r in attended if r.get("feedback_submitted")]), len(attended)),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
    }
    return {}


# ---- get_activity_history ---------------------------------------------------------------------------------

HISTORY_FIELDS: list[Any] = _HISTORY_KEPT


def add_history_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Timings on each step, and what state the activity is in, for the tool note.

    approval_days   days from the first submission to the latest approval or rejection
    current_step    the label of the latest entry"""
    entries = add_history_figures(rows)
    rows[:] = entries                                   # oldest first, with the figures
    submitted = next((e for e in entries if e.get("action") == "SUBMITTED"), None)
    decided = next((e for e in reversed(entries) if e.get("action") in ("APPROVED", "REJECTED")), None)
    approval_days = _days_between(_stamp(submitted.get("acted_at")), _stamp(decided.get("acted_at"))) if submitted and decided else None
    by_action: dict[str, int] = {}
    for e in entries:
        by_action[e["action_label"]] = by_action.get(e["action_label"], 0) + 1
    return {"timeline": {"steps": len(entries), "current_step": entries[-1]["action_label"] if entries else None,
                         "approval_days": approval_days, "by_action": by_action,
                         "rejections": sum(e.get("action") == "REJECTED" for e in entries),
                         "completion_requests": sum(e.get("action") == "COMPLETION_REQUESTED" for e in entries)}}


# ---- types, statuses, territories, assignees -----------------------------------------------------------------

TYPE_FIELDS: list[Any] = ["type_id", "name", "category_name"]
STATUS_FIELDS: list[Any] = ["status_id", "name"]
ASSIGNEE_FIELDS: list[Any] = ["name", "role_name"]


def add_type_figures(rows: list[Any]) -> dict[str, Any]:
    types = [r for r in rows if isinstance(r, dict)]
    by_category: dict[str, int] = {}
    for t in types:
        by_category[str(t.get("category_name") or "Uncategorised")] = by_category.get(str(t.get("category_name") or "Uncategorised"), 0) + 1
    return {"totals": {"types": len(types), "by_category": by_category}}


def add_assignee_figures(rows: list[Any]) -> dict[str, Any]:
    people = [r for r in rows if isinstance(r, dict)]
    by_role: dict[str, int] = {}
    for p in people:
        p["name"] = _person(p.get("name")) or "-"
        by_role[str(p.get("role_name") or "No role")] = by_role.get(str(p.get("role_name") or "No role"), 0) + 1
    return {"totals": {"employees": len(people), "by_role": by_role}}


# ---- the analytics dashboard (PRT017) -----------------------------------------------------------------------

_KPI = ["value", "unit", "change_percent", "trend"]
PARTNER_ACTIVITY_ANALYTICS_FIELDS: list[Any] = [
    ("period", ["date_from", "date_to", "previous_date_from", "previous_date_to"]),
    ("kpis", ["activity_completion_rate", "on_time_completion_rate", "average_employee_productivity", "regional_coverage"]),
    ("counts", ["assigned", "completed", "completed_on_time", "active_employees", "planned_locations", "covered_locations", "not_completed"]),
    ("charts", ["employee_completion_rate", "regional_coverage", "activity_trend", "activity_type_distribution", "planned_vs_completed",
                "time_to_complete_by_type"]),
    "charts_summary",
]
ANALYTICS_DEFINITIONS = {
    "assigned": "activities created in the period that are not draft or cancelled",
    "completion_rate": "completed as a share of assigned, among activities created in the period",
    "on_time_completion_rate": "completed on or before the activity's end time. The backend completes an approved activity by itself every 30 minutes "
                               "after its end, so an activity it completes is always counted late",
    "productivity": "assigned activities per employee who has one",
    "coverage": "locations with a completed activity as a share of locations planned",
    "change_percent": "against the period of the same length just before; empty when the earlier period had no value",
    "trend": "completions per bucket, by the day each was completed (not created)",
}


def _kpi_trend(change: Any) -> str:
    if change is None:
        return "no earlier figure"
    return "up" if _money(change) > 0 else ("down" if _money(change) < 0 else "flat")


def add_activity_analytics_figures(records: list[Any]) -> dict[str, Any]:
    """not_completed and a direction on each KPI, completion rate on planned vs completed, and the best and worst of each chart."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    for kpi in (record.get("kpis") or {}).values():
        if isinstance(kpi, dict):
            kpi["trend"] = _kpi_trend(kpi.get("change_percent"))
    counts = record.get("counts")
    if isinstance(counts, dict):
        counts["not_completed"] = max(int(_money(counts.get("assigned"))) - int(_money(counts.get("completed"))), 0)
    charts = record.get("charts") if isinstance(record.get("charts"), dict) else {}
    for row in charts.get("planned_vs_completed") or []:
        if isinstance(row, dict):
            row["completion_rate_pct"] = _pct(_money(row.get("completed")), _money(row.get("planned")))
    summary: dict[str, Any] = {}
    people = [r for r in charts.get("employee_completion_rate") or [] if isinstance(r, dict)]
    if people:
        summary["best_employee"] = {"employee_name": people[0].get("employee_name"), "completion_rate": people[0].get("completion_rate")}
        summary["employees_listed"] = len(people)
    types = [r for r in charts.get("planned_vs_completed") or [] if isinstance(r, dict) and _money(r.get("planned"))]
    if types:
        lowest = min(types, key=lambda r: r["completion_rate_pct"])
        summary["lowest_completion_type"] = {"type_name": lowest.get("type_name"), "completion_rate_pct": lowest["completion_rate_pct"],
                                             "planned": lowest.get("planned"), "completed": lowest.get("completed")}
    trend = [r for r in charts.get("activity_trend") or [] if isinstance(r, dict)]
    if trend:
        peak = max(trend, key=lambda r: _money(r.get("completed")))
        summary["completed_in_trend"] = int(sum(_money(r.get("completed")) for r in trend))
        summary["busiest_period"] = {"period": peak.get("period"), "completed": peak.get("completed")}
    places = [r for r in charts.get("regional_coverage") or [] if isinstance(r, dict) and _money(r.get("planned_locations"))]
    if places:
        worst = min(places, key=lambda r: _money(r.get("coverage_rate")))
        summary["least_covered"] = {"name": worst.get("name"), "coverage_rate": worst.get("coverage_rate")}
    record["charts_summary"] = summary
    project_analytics(record)
    return {"definitions": ANALYTICS_DEFINITIONS}


_ANALYTICS_SUBFIELDS = {
    "employee_completion_rate": ["employee_name", "assigned", "completed", "completion_rate"],
    "regional_coverage": ["name", "planned_locations", "covered_locations", "coverage_rate", "completed_activities"],
    "activity_trend": ["period", "completed"],
    "activity_type_distribution": ["type_name", "count", "percentage"],
    "planned_vs_completed": ["type_name", "planned", "completed", "completion_rate_pct"],
    "time_to_complete_by_type": ["type_name", "average_days", "completed"],
}


def project_analytics(record: dict[str, Any]) -> dict[str, Any]:
    """Keep the chart rows to the fields in _ANALYTICS_SUBFIELDS (the trimmer cannot reach inside a dict of lists)."""
    charts = record.get("charts")
    if isinstance(charts, dict):
        record["charts"] = {k: [{f: r.get(f) for f in keep if f in r} for r in charts.get(k) or [] if isinstance(r, dict)]
                            for k, keep in _ANALYTICS_SUBFIELDS.items() if k in charts}
    return record

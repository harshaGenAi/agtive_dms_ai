"""Totals and groupings over a set of activities: what the activity routes cannot return on their own.

Pure functions over rows already read (see order_scan.py, which reads every page of a list route). Nothing here calls the
backend. Rules are the ones in activity_metrics.py. Only names and counts leave this module: no participant, no contact
detail, no coordinates.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.activities.metrics import STATUS_ORDER, add_activity_flags
from tools.partner.orders.metrics import _day, _money, _pct

_TOP = 10

# The scan reads the list fields plus the lists the counts come from. They stay in the tool: nothing here prints them.
ACTIVITY_SCAN_FIELDS: list[Any] = [
    "activity_id", "name", "type_id", "type_name", "category_name", "zone", "state", "division", "territory", "cluster",
    "start_datetime", "end_datetime", "budget", "employee_name", "status_id", "status_name", "completion_requested",
    "display_status_name", "submitted_at", "approved_at", "rejected_at", "completed_at", "created_at",
    ("participants", ["name"]), "target_dealer_ids",
]


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _group(rows: list[dict[str, Any]], key, *, top: int | None = None) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for a in rows:
        name = str(key(a) or "Not set")
        g = groups.setdefault(name, {"name": name, "activities": 0, "completed": 0, "open": 0, "budget": 0.0})
        g["activities"] += 1
        g["completed"] += a.get("status_id") == "COMPLETED"
        g["open"] += a.get("status_id") in ("PLANNED", "PENDING", "APPROVED")
        g["budget"] = round(g["budget"] + _money(a.get("budget")), 2)
    for g in groups.values():
        g["completion_rate_pct"] = _pct(g["completed"], g["activities"])
    ranked = sorted(groups.values(), key=lambda g: (-g["activities"], g["name"]))
    return ranked[:top] if top else ranked


def summarise_activities(rows: list[dict[str, Any]], today: date | None = None, now=None) -> dict[str, Any]:
    """Everything the totals tool reports for one set of activities."""
    today, now = today or om._today(), now or om._now()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_activity_flags(probe, today, now)
        flagged.append(probe)

    by_status: dict[str, int] = {}
    for a in flagged:
        label = str(a.get("display_status_name") or a.get("status_name") or a.get("status_id") or "Unknown")
        by_status[label] = by_status.get(label, 0) + 1
    ids: dict[str, int] = {s: 0 for s in STATUS_ORDER}
    for a in flagged:
        ids[str(a.get("status_id"))] = ids.get(str(a.get("status_id")), 0) + 1

    approved_ever = [a for a in flagged if a.get("approved_at")]
    decided = [a for a in flagged if a.get("approved_at") or a.get("rejected_at")]
    rejected = [a for a in flagged if a.get("status_id") == "REJECTED"]
    completed = [a for a in flagged if a.get("status_id") == "COMPLETED"]
    timed = [a for a in completed if a["completed_on_time"] is not None]
    pending = sorted((a for a in flagged if a.get("status_id") == "PENDING"), key=lambda a: -(a["days_waiting_approval"] or 0))
    upcoming = sorted((a for a in flagged if a["phase"] == "upcoming"), key=lambda a: a["days_to_start"] if a["days_to_start"] is not None else 10**6)
    past_end = sorted((a for a in flagged if a["is_past_end"]), key=lambda a: -(a["days_past_end"] or 0))
    months: dict[str, dict[str, Any]] = {}
    for a in flagged:
        d = _day(a.get("start_datetime")) or _day(a.get("created_at"))
        key = d.strftime("%Y-%m") if d else "unknown"
        m = months.setdefault(key, {"month": key, "activities": 0, "completed": 0, "budget": 0.0})
        m["activities"] += 1
        m["completed"] += a.get("status_id") == "COMPLETED"
        m["budget"] = round(m["budget"] + _money(a.get("budget")), 2)
    owners = _group([a for a in flagged if a.get("employee_name")], lambda a: a.get("employee_name"), top=_TOP)
    for o in owners:
        o["past_end"] = sum(1 for a in flagged if a.get("employee_name") == o["name"] and a["is_past_end"])
    brief = lambda a: {"activity_id": a.get("activity_id"), "name": a.get("name"), "type_name": a.get("type_name"),
                       "territory": a.get("territory"), "start_datetime": a.get("start_datetime"), "employee_name": a.get("employee_name")}
    budget = sum(_money(a.get("budget")) for a in flagged)
    people = [a["participant_count"] for a in flagged if a["participant_count"]]

    return {
        "activities": {"count": len(flagged), "by_status": by_status, "by_status_id": ids,
                       "completion_requests_waiting": sum(bool(a.get("completion_requested")) for a in flagged),
                       "in_pipeline": sum(a.get("status_id") in ("PLANNED", "PENDING", "APPROVED") for a in flagged)},
        "approvals": {
            "waiting": len(pending), "oldest_waiting": [{**brief(a), "days_waiting": a["days_waiting_approval"]} for a in pending[:5]],
            "decided": len(decided), "rejected": len(rejected), "rejection_rate_pct": _pct(len(rejected), len(decided)),
            "avg_days_to_decide": _avg([a["days_to_decide"] for a in decided if a["days_to_decide"] is not None]),
        },
        "completion": {
            "completed": len(completed), "of_approved_pct": _pct(len(completed), len(approved_ever)),
            "completed_on_time": sum(a["completed_on_time"] is True for a in timed), "completed_late": sum(a["completed_on_time"] is False for a in timed),
            "on_time_pct": _pct(sum(a["completed_on_time"] is True for a in timed), len(timed)),
            "avg_days_to_complete": _avg([a["days_to_complete"] for a in completed if a["days_to_complete"] is not None]),
            "past_end": len(past_end), "most_past_end": [{**brief(a), "days_past_end": a["days_past_end"]} for a in past_end[:5]],
        },
        "upcoming": {
            "count": len(upcoming), "next_7_days": sum(a["days_to_start"] is not None and a["days_to_start"] <= 7 for a in upcoming),
            "next_30_days": sum(a["days_to_start"] is not None and a["days_to_start"] <= 30 for a in upcoming),
            "next": [{**brief(a), "days_to_start": a["days_to_start"]} for a in upcoming[:5]],
        },
        "budget": {"total": round(budget, 2), "avg_per_activity": round(budget / len(flagged), 2) if flagged else None,
                   "completed": round(sum(_money(a.get("budget")) for a in completed), 2)},
        "participants": {"total": sum(people), "avg_per_activity": _avg(people), "activities_with_participants": len(people)},
        "by_type": _group(flagged, lambda a: a.get("type_name") or a.get("type_id"), top=_TOP),
        "by_category": _group(flagged, lambda a: a.get("category_name")),
        "by_state": _group(flagged, lambda a: a.get("state"), top=_TOP),
        "by_territory": _group(flagged, lambda a: a.get("territory"), top=_TOP),
        "by_owner": owners,
        "by_month": [months[k] for k in sorted(months)],
    }


def summarise_participation(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-activity and overall attendance from each activity's enrollment record.

    `items` are {"activity": <list row>, "enrollment": <the enrollments payload: summary and data rows>}."""
    rows: list[dict[str, Any]] = []
    for item in items:
        a, enrol = item["activity"], item["enrollment"]
        data = [r for r in (enrol.get("data") or []) if isinstance(r, dict)]
        enrolled = [r for r in data if r.get("enrolled")]
        attended = [r for r in enrolled if r.get("attendance_marked")]
        ratings = [float(r["feedback_rating"]) for r in data if r.get("feedback_rating") not in (None, "")]
        rows.append({
            "activity_id": a.get("activity_id"), "name": a.get("name"), "type_name": a.get("type_name"), "territory": a.get("territory"),
            "start_datetime": a.get("start_datetime"), "invited": int(_money((enrol.get("summary") or {}).get("total_invited"))),
            "enrolled": len(enrolled), "attended": len(attended), "gave_feedback": sum(1 for r in attended if r.get("feedback_submitted")),
            "attendance_rate_pct": _pct(len(attended), len(enrolled)),
            "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        })
    enrolled_total, attended_total = sum(r["enrolled"] for r in rows), sum(r["attended"] for r in rows)
    ratings_all = [r["average_rating"] for r in rows if r["average_rating"] is not None]
    with_people = [r for r in rows if r["enrolled"]]
    by_type: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = by_type.setdefault(str(r["type_name"] or "Not set"), {"type": str(r["type_name"] or "Not set"), "activities": 0, "enrolled": 0, "attended": 0})
        g["activities"] += 1
        g["enrolled"] += r["enrolled"]
        g["attended"] += r["attended"]
    for g in by_type.values():
        g["attendance_rate_pct"] = _pct(g["attended"], g["enrolled"])
    best = max(with_people, key=lambda r: (r["attendance_rate_pct"], r["attended"]), default=None)
    worst = min(with_people, key=lambda r: (r["attendance_rate_pct"], r["attended"]), default=None)
    return {
        "overall": {"activities": len(rows), "enrolled": enrolled_total, "attended": attended_total,
                    "attendance_rate_pct": _pct(attended_total, enrolled_total), "gave_feedback": sum(r["gave_feedback"] for r in rows),
                    "average_rating": round(sum(ratings_all) / len(ratings_all), 2) if ratings_all else None,
                    "activities_nobody_attended": sum(1 for r in with_people if not r["attended"])},
        "best_attendance": {k: best[k] for k in ("activity_id", "name", "attendance_rate_pct", "attended", "enrolled")} if best else None,
        "worst_attendance": {k: worst[k] for k in ("activity_id", "name", "attendance_rate_pct", "attended", "enrolled")} if worst else None,
        "by_type": sorted(by_type.values(), key=lambda g: (-g["activities"], g["type"])),
        "activities": rows,
    }

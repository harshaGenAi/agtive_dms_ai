"""A small, made-up partner activity book and a fake backend that serves it (PRT006, PRT017).

Rows carry every field the real routes send (activity_service/service.py _to_dict, the history, enrollments and analytics
builders were read), so what a tool keeps and drops is tested against the full shape, including the contact details of
the assigned employee and the participants, which must never come out. "Today" is Tuesday 2026-12-01 (India), 12:00 UTC.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

TYPES = {"FRMVISIT": ("Farmer Visit", "FLD", "Field Activity"), "PRODDEMO": ("Product Demo", "FLD", "Field Activity"),
         "TRAINING": ("Training", "AWR", "Awareness"), "JEEPCAMP": ("Jeep Campaign", "AWR", "Awareness")}
STATUS_NAMES = {"DRAFT": "Draft", "PLANNED": "Planned", "PENDING": "Pending", "APPROVED": "Approved", "REJECTED": "Rejected", "COMPLETED": "Completed"}
EMPLOYEES = {"Asha Rao": ("asha.rao@example.com", "9111100001", "Field Executive"), "Ravi Patil": ("ravi.patil@example.com", "9111100002", "Field Agent"),
             "Meena Kale": ("meena.kale@example.com", "9111100003", "Field Executive")}


def ts(day: str, hh: int = 9) -> str:
    return f"{day}T{hh:02d}:00:00+00:00"


# id, type, status, employee, territory, state, created, start, end, submitted, approved, rejected, completed, budget, participants, requested, extra
SPECS = [
    ("ACT00001", "TRAINING", "COMPLETED", "Asha Rao", "North", "Maharashtra", "2026-10-01", ("2026-10-10", 9), ("2026-10-10", 17), "2026-10-02", "2026-10-03", None, ("2026-10-10", 18), 10000.0, 5, False, {}),
    ("ACT00002", "PRODDEMO", "COMPLETED", "Ravi Patil", "South", "Karnataka", "2026-10-05", ("2026-10-20", 9), ("2026-10-20", 13), "2026-10-06", "2026-10-09", None, ("2026-10-20", 12), 5000.0, 3, False, {}),
    ("ACT00003", "FRMVISIT", "PENDING", "Asha Rao", "North", "Maharashtra", "2026-11-20", ("2026-12-10", 9), ("2026-12-10", 17), "2026-11-25", None, None, None, 2000.0, 0, False, {}),
    ("ACT00004", "JEEPCAMP", "APPROVED", "Ravi Patil", "South", "Karnataka", "2026-11-22", ("2026-12-05", 9), ("2026-12-05", 18), "2026-11-26", "2026-11-27", None, None, 8000.0, 0, False, {"target_dealer_ids": ["d1", "d2", "d3"]}),
    ("ACT00005", "TRAINING", "APPROVED", "Asha Rao", "North", "Maharashtra", "2026-11-15", ("2026-11-28", 9), ("2026-11-28", 17), "2026-11-20", "2026-11-21", None, None, 6000.0, 4, True, {}),
    ("ACT00006", "PRODDEMO", "REJECTED", "Meena Kale", "North", "Maharashtra", "2026-11-10", ("2026-12-12", 9), ("2026-12-12", 13), "2026-11-11", None, "2026-11-13", None, 9000.0, 0, False, {"rejection_reason": "Budget too high"}),
    ("ACT00007", "FRMVISIT", "DRAFT", "Ravi Patil", "South", "Karnataka", "2026-11-29", ("2026-12-15", 9), ("2026-12-15", 17), None, None, None, None, 1000.0, 0, False, {}),
    ("ACT00008", "TRAINING", "PLANNED", "Meena Kale", "North", "Maharashtra", "2026-11-18", ("2026-12-03", 9), ("2026-12-03", 17), None, None, None, None, 3000.0, 0, False, {}),
    ("ACT00009", "PRODDEMO", "APPROVED", "Ravi Patil", "South", "Karnataka", "2026-11-24", ("2026-11-30", 9), ("2026-11-30", 17), "2026-11-25", "2026-11-26", None, None, 4000.0, 0, False, {}),
    ("ACT00010", "JEEPCAMP", "COMPLETED", "Asha Rao", "North", "Maharashtra", "2026-11-01", ("2026-11-14", 9), ("2026-11-15", 18), "2026-11-02", "2026-11-02", None, ("2026-11-15", 17), 7000.0, 8, False, {}),
]


def build() -> list[dict]:
    rows = []
    for aid, typ, status, who, terr, state, created, start, end, sub, app, rej, comp, budget, people, requested, extra in SPECS:
        email, mobile, designation = EMPLOYEES[who]
        name, cat_id, cat = TYPES[typ]
        rows.append({
            "activity_id": aid, "partner_id": "PRT00001", "name": f"{name} {aid[-2:]}", "type_id": typ, "type_name": name, "category_id": cat_id,
            "category_name": cat, "section_key": "training_detail", "zone": "West", "state": state, "division": "D1", "territory": terr,
            "cluster": f"{terr} cluster", "crop": "Cotton", "geo_address": "Plot 12, Village Road, near the school", "geo_lat": 18.52, "geo_lng": 73.85,
            "pincode": "411001", "start_datetime": ts(*start), "end_datetime": ts(*end), "objective": f"Objective of {aid}", "budget": budget,
            "assigned_to_user_id": f"uuid-{who.split()[0].lower()}", "employee_name": who, "employee_email": email, "employee_mobile": mobile,
            "employee_designation": designation, "collateral_requirements": [{"category": "Banner", "quantity": 2, "unit_cost": 500, "total_cost": 1000}],
            "participants": [{"name": f"Farmer {i}", "village": "Rampur", "mobile": f"98000000{i:02d}", "crop_acres": 2, "attendance_status_id": "PRESENT"} for i in range(people)],
            "crop_focus": [{"product": "Urea", "variety": "x", "quantity": 1}], "media_attachments": [{"type": "photo", "filename": "a.jpg", "url": "https://blob.example.com/a.jpg?sig=SECRET"}],
            "qr_checkin_enabled": True, "target_network_types": ["DEALER"], "target_dealer_ids": extra.get("target_dealer_ids", []),
            "target_dealers": [{"dealer_id": d, "name": f"Dealer {d}", "dealer_code": d.upper(), "territory": terr} for d in extra.get("target_dealer_ids", [])] or None,
            "enrollment_deadline": ts(start[0], 8), "status_id": status, "status_name": STATUS_NAMES[status], "completion_requested": requested,
            "display_status_id": "COMPLETION_REQUESTED" if requested else status, "display_status_name": "Completion Requested" if requested else STATUS_NAMES[status],
            "rejection_reason": extra.get("rejection_reason"), "submitted_at": ts(sub) if sub else None, "approved_at": ts(app) if app else None,
            "rejected_at": ts(rej) if rej else None, "completed_at": ts(*comp) if comp else None, "created_at": ts(created, 8), "updated_at": ts(created, 10),
        })
    return rows


ACTIVITIES = build()
BY_ID = {a["activity_id"]: a for a in ACTIVITIES}


def history_of(a: dict) -> list[dict]:
    steps = [("SUBMITTED", a["submitted_at"]), ("APPROVED", a["approved_at"]), ("REJECTED", a["rejected_at"])]
    if a["completion_requested"]:
        steps.append(("COMPLETION_REQUESTED", "2026-11-29T10:00:00+00:00"))
    if a["completed_at"]:
        steps.append(("COMPLETED", a["completed_at"]))
    return [{"history_id": f"h-{a['activity_id']}-{i}", "action": act, "actor_id": f"uuid-{i}", "actor_name": "Priya Admin" if act != "SUBMITTED" else a["employee_name"],
             "actor_role": "Partner Admin" if act != "SUBMITTED" else "Field Executive", "remarks": a["rejection_reason"] if act == "REJECTED" else None, "acted_at": when}
            for i, (act, when) in enumerate(steps) if when]


def detail_of(a: dict) -> dict:
    d = dict(a)
    d["history"] = history_of(a)
    d["sections"] = {"training_participant": [{"name": f"Farmer {i}", "village": "Rampur", "mobile": f"98000000{i:02d}", "role": "farmer"} for i in range(a["participants"] and len(a["participants"]) or 0)]}
    d["details"] = {}
    if a["type_id"] == "TRAINING":
        d["details"]["training_detail"] = {"trainer_name": "Dr Iyer", "trainer_contact_number": "9222200001", "trainer_details": "Agronomist, 12 years", "learning_outcomes": "Dose and timing"}
    if a["type_id"] == "PRODDEMO":
        d["sections"]["product_showcase"] = [{"product_name": "Urea", "brand_name": "Agtive", "quantity": 10, "sku_id": "sku-1", "image_url": "https://img/x.png", "selling_price": 300.0}]
        d["details"]["demo_detail"] = {"linked_demo_activity_id": None, "host_farmer_profile": "Ram, 3 acres, Rampur", "applicable_date": "2026-10-20", "product_quantity": "10 bags",
                                       "crop_growth_stage": "Vegetative", "application_method": "Broadcast", "growth_observations": "Good", "central_plot_setup": "x", "plot_location": "Near the school"}
    return d


DEALERS = {"d1": ("Green Agro", "DC001"), "d2": ("Sunrise Traders", "DC002"), "d3": ("Kisan Mart", "DC003"), "d4": ("Rural Mart", "DC004")}


def enroll_row(d: str, enrolled: bool, attended: bool, feedback: int | None) -> dict:
    return {"dealer_id": d, "dealer_name": DEALERS[d][0], "dealer_code": DEALERS[d][1], "territory": "North", "enrolled": enrolled,
            "enrollment_id": f"e-{d}" if enrolled else None, "enrolled_at": "2026-10-05T10:00:00+00:00" if enrolled else None,
            "participant_name": "Mr Contact" if enrolled else None, "participant_mobile": "9333300001" if enrolled else None,
            "participant_email": "contact@example.com" if enrolled else None, "attendance_marked": attended,
            "attendance_marked_at": "2026-10-10T10:00:00+00:00" if attended else None, "feedback_submitted": feedback is not None, "feedback_rating": feedback}


ENROLLMENTS = {
    "ACT00001": {"summary": {"total_invited": 4, "total_enrolled": 3, "total_attended": 2, "total_feedback": 1},
                 "data": [enroll_row("d1", True, True, 5), enroll_row("d2", True, True, None), enroll_row("d3", True, False, None), enroll_row("d4", False, False, None)]},
    "ACT00002": {"summary": {"total_invited": 2, "total_enrolled": 2, "total_attended": 2, "total_feedback": 2},
                 "data": [enroll_row("d1", True, True, 4), enroll_row("d2", True, True, 3)]},
    "ACT00010": {"summary": {"total_invited": 1, "total_enrolled": 1, "total_attended": 0, "total_feedback": 0}, "data": [enroll_row("d3", True, False, None)]},
}

COUNTS = {s: sum(a["status_id"] == s for a in ACTIVITIES) for s in STATUS_NAMES}
SUMMARY = {"total": len(ACTIVITIES), "draft": COUNTS["DRAFT"], "planned": COUNTS["PLANNED"], "pending": COUNTS["PENDING"], "approved": COUNTS["APPROVED"],
           "rejected": COUNTS["REJECTED"], "completed": COUNTS["COMPLETED"],
           "latest_activities": [{"activity_id": a["activity_id"], "name": a["name"], "type_id": a["type_id"], "status_id": a["status_id"], "start_datetime": a["start_datetime"],
                                  "end_datetime": a["end_datetime"], "territory": a["territory"], "created_at": a["created_at"], "updated_at": a["updated_at"]}
                                 for a in sorted(ACTIVITIES, key=lambda a: a["created_at"], reverse=True)[:5]]}

TYPE_ROWS = [{"type_id": k, "name": v[0], "category_id": v[1], "category_name": v[2], "section_key": "training_detail"} for k, v in TYPES.items()]
STATUS_ROWS = [{"status_id": k, "name": v} for k, v in STATUS_NAMES.items()]
ASSIGNEES = [{"user_id": f"uuid-{n.split()[0].lower()}", "name": n, "email": e, "mobile": m, "role_name": r} for n, (e, m, r) in EMPLOYEES.items()]

ANALYTICS = {
    "period": {"date_from": "2026-11-02", "date_to": "2026-12-01", "previous_date_from": "2026-10-03", "previous_date_to": "2026-11-01"},
    "filters": {"region": None, "zone": None, "type_id": None, "employee_id": None, "trend_grouping": "month", "coverage_dimension": "state"},
    "filter_options": {"regions": ["Karnataka", "Maharashtra"], "zones": ["West"]},
    "kpis": {"activity_completion_rate": {"value": 25.0, "unit": "percent", "change_percent": 50.0},
             "on_time_completion_rate": {"value": 100.0, "unit": "percent", "change_percent": None},
             "average_employee_productivity": {"value": 2.0, "unit": "activities_per_employee", "change_percent": -20.0},
             "regional_coverage": {"value": 50.0, "unit": "percent", "change_percent": 0.0}},
    "counts": {"assigned": 8, "completed": 2, "completed_on_time": 2, "active_employees": 3, "planned_locations": 4, "covered_locations": 2},
    "charts": {
        "employee_completion_rate": [{"employee_id": "uuid-asha", "employee_name": "Asha Rao", "assigned": 4, "completed": 2, "completion_rate": 50.0},
                                     {"employee_id": "uuid-ravi", "employee_name": "Ravi Patil", "assigned": 3, "completed": 0, "completion_rate": 0.0}],
        "regional_coverage": [{"name": "Karnataka", "planned_locations": 2, "covered_locations": 0, "coverage_rate": 0.0, "completed_activities": 0},
                              {"name": "Maharashtra", "planned_locations": 2, "covered_locations": 2, "coverage_rate": 100.0, "completed_activities": 2}],
        "activity_trend": [{"period": "2026-11", "label": "Nov 2026", "completed": 1}, {"period": "2026-12", "label": "Dec 2026", "completed": 3}],
        "activity_type_distribution": [{"type_id": "TRAINING", "type_name": "Training", "count": 4, "percentage": 50.0},
                                       {"type_id": "JEEPCAMP", "type_name": "Jeep Campaign", "count": 2, "percentage": 25.0}],
        "planned_vs_completed": [{"type_id": "TRAINING", "type_name": "Training", "planned": 4, "completed": 1}, {"type_id": "JEEPCAMP", "type_name": "Jeep Campaign", "planned": 2, "completed": 1},
                                 {"type_id": "PRODDEMO", "type_name": "Product Demo", "planned": 2, "completed": 0}],
        "time_to_complete_by_type": [{"type_id": "JEEPCAMP", "type_name": "Jeep Campaign", "average_days": 14.0, "completed": 1}],
    },
}


def _filtered(q: dict, mine: str | None = None) -> list[dict]:
    rows = list(ACTIVITIES)
    if mine:
        rows = [a for a in rows if a["assigned_to_user_id"] == mine]
    if q.get("search"):
        s = q["search"].lower()
        rows = [a for a in rows if any(s in str(a[k] or "").lower() for k in ("name", "activity_id", "employee_name"))]
    if q.get("status_id"):
        rows = [a for a in rows if a["status_id"] == q["status_id"]]
    if q.get("type_id"):
        rows = [a for a in rows if a["type_id"] == q["type_id"]]
    if q.get("territory"):
        rows = [a for a in rows if q["territory"].lower() in (a["territory"] or "").lower()]
    if q.get("completion_requested") is not None:
        want = q["completion_requested"] == "true"
        rows = [a for a in rows if a["completion_requested"] == want]
    key = q.get("sort_by", "created_at")
    if key not in ("name", "status_id", "created_at", "start_datetime"):
        key = "created_at"
    return sorted(rows, key=lambda a: (a.get(key) is None, a.get(key)), reverse=q.get("sort_dir", "desc") == "desc")


def backend(request: httpx.Request) -> httpx.Response:
    route = request.url.path.split("/activities", 1)[1]
    q = dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if route == "/summary":
        return ok(SUMMARY)
    if route == "/my/summary":
        mine = [a for a in ACTIVITIES if a["assigned_to_user_id"] == "uuid-asha"]
        c = lambda s: sum(a["status_id"] == s for a in mine)
        return ok({"total": len(mine), "draft": c("DRAFT"), "planned": c("PLANNED"), "pending": c("PENDING"), "approved": c("APPROVED"), "rejected": c("REJECTED"),
                   "completed": c("COMPLETED"), "latest_activities": []})
    if route == "/types":
        return ok(TYPE_ROWS)
    if route == "/statuses":
        return ok(STATUS_ROWS)
    if route == "/territories":
        return ok(sorted({a["territory"] for a in ACTIVITIES}))
    if route == "/assignees":
        return ok(ASSIGNEES)
    if route == "/reports/analytics":
        return ok(ANALYTICS)
    if route in ("/", "") or route == "/my":
        rows = _filtered(q, "uuid-asha" if route == "/my" else None)
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return ok(rows[skip:skip + limit], len(rows))
    parts = route.strip("/").split("/")
    a = BY_ID.get(parts[0])
    if not a:
        return httpx.Response(404, json={"detail": "Activity not found"})
    if len(parts) == 1:
        return ok(detail_of(a))
    if parts[1] == "history":
        return ok(history_of(a))
    if parts[1] == "enrollments":
        return ok(ENROLLMENTS.get(a["activity_id"], {"summary": {"total_invited": 0, "total_enrolled": 0, "total_attended": 0, "total_feedback": 0}, "data": []}))
    return httpx.Response(404, json={"detail": f"fixture has no route {route}"})

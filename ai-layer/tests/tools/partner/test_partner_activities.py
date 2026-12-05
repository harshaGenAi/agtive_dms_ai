"""The partner activity tools (PRT006, PRT017): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx
import pytest

from tests.fixtures.partner import activities as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as om

PRIVATE = ["asha.rao@example.com", "ravi.patil@example.com", "9111100001", "98000000", "9222200001", "contact@example.com", "9333300001",
           "SECRET", "blob.example.com", "Near the school", "Plot 12", "411001", "18.52", "73.85", "Rampur", "Mr Contact", "Ram, 3 acres",
           "uuid-asha", "uuid-ravi", "Farmer 0", "h-ACT"]


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(om, "_today", return_value=F.TODAY), mock.patch.object(om, "_now", return_value=F.NOW):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def ids(out):
    return sorted(r["activity_id"][-2:] for r in out["data"])


def by_id(out):
    return {r["activity_id"][-2:]: r for r in out["data"]}


# =================================== get_activity_summary ===================================
def test_summary_keeps_the_counts_and_adds_the_figures():
    d = run("get_activity_summary")["data"]
    assert (d["total"], d["draft"], d["planned"], d["pending"], d["approved"], d["rejected"], d["completed"]) == (10, 1, 1, 1, 3, 1, 3)
    assert (d["active"], d["awaiting_approval"], d["completed_pct"], d["rejected_pct"]) == (5, 1, 30.0, 10.0)
    assert d["status_share_pct"]["approved"] == 30.0 and d["status_share_pct"]["draft"] == 10.0


def test_summary_reads_the_completion_requests_the_backend_has_no_bucket_for():
    out, seen = recorded("get_activity_summary")
    assert out["data"]["completion_requested"] == 1
    assert any(r.url.params.get("completion_requested") == "true" and r.url.params.get("limit") == "1" for r in seen)
    assert "completion_requested" in out["note"]


def test_summary_latest_activities_keep_the_trimmed_fields_and_a_days_to_start():
    latest = run("get_activity_summary")["data"]["latest_activities"]
    assert len(latest) == 5 and "updated_at" not in latest[0] and "days_to_start" in latest[0]
    by = {a["activity_id"][-2:]: a for a in latest}
    assert by["07"]["days_to_start"] == 14 and by["09"]["days_to_start"] == -1


def test_summary_still_answers_when_the_completion_read_fails():
    def handler(request):
        if request.url.path.endswith("/summary"):
            return httpx.Response(200, json={"data": dict(F.SUMMARY)})
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_activity_summary", handler=handler)
    assert out["ok"] is True and out["data"]["total"] == 10 and "completion_requested" not in out["data"]


def test_assigned_summary_is_for_the_signed_in_user_only():
    out, seen = recorded("get_assigned_activity_summary")
    assert out["data"]["total"] == 4 and out["data"]["completed"] == 2 and out["data"]["active"] == 2
    assert seen[0].url.path.endswith("/activities/my/summary") and len(seen) == 1


# =================================== list_activities ===================================
def test_list_keeps_30_fields_adds_11_and_drops_the_rest():
    row = run("list_activities")["data"][0]
    flags = ("phase", "days_to_start", "is_past_end", "days_past_end", "days_waiting_approval", "days_to_decide", "days_to_complete",
             "completed_on_time", "duration_hours", "participant_count", "target_dealer_count")
    assert len([k for k in row if k not in flags]) == 30 and all(f in row for f in flags)
    for gone in ("partner_id", "category_id", "section_key", "geo_address", "geo_lat", "geo_lng", "pincode", "assigned_to_user_id", "employee_email",
                 "employee_mobile", "collateral_requirements", "participants", "crop_focus", "media_attachments", "target_dealer_ids", "target_dealers",
                 "display_status_id", "updated_at"):
        assert gone not in row, gone


def test_list_flags_from_the_dates():
    rows = by_id(run("list_activities"))
    assert (rows["09"]["phase"], rows["09"]["is_past_end"], rows["09"]["days_past_end"]) == ("ended", True, 1)
    assert (rows["05"]["phase"], rows["05"]["is_past_end"], rows["05"]["completion_requested"], rows["05"]["display_status_name"]) == ("ended", False, True, "Completion Requested")
    assert (rows["04"]["phase"], rows["04"]["days_to_start"], rows["04"]["target_dealer_count"]) == ("upcoming", 4, 3)
    assert (rows["03"]["days_waiting_approval"], rows["03"]["days_to_start"]) == (6, 9)
    assert (rows["01"]["completed_on_time"], rows["01"]["days_to_complete"], rows["01"]["days_to_decide"], rows["01"]["duration_hours"], rows["01"]["participant_count"]) == (False, 9.4, 1.0, 8.0, 5)
    assert (rows["02"]["completed_on_time"], rows["02"]["days_to_decide"]) == (True, 3.0)
    assert (rows["06"]["phase"], rows["06"]["days_to_decide"], rows["06"]["rejection_reason"]) == (None, 2.0, "Budget too high")
    assert rows["07"]["phase"] is None and rows["07"]["days_waiting_approval"] is None


def test_list_page_totals_and_the_default_page():
    out, seen = recorded("list_activities")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25" and out["note"]["rows_total"] == 10
    assert t["activities"] == 10 and t["upcoming"] == 3 and t["ended_not_completed"] == 2 and t["past_end"] == 1 and t["budget"] == 55000.0
    assert t["by_status"] == {"Completed": 3, "Approved": 2, "Completion Requested": 1, "Pending": 1, "Planned": 1, "Draft": 1, "Rejected": 1} and "this page" in t["scope"]


def test_list_filters_that_the_backend_has_go_through():
    _, seen = recorded("list_activities", {"status_id": "APPROVED", "type_id": "TRAINING", "territory": "North", "search": "asha",
                                           "completion_requested": True, "sort_by": "start_datetime", "sort_dir": "asc"})
    q = seen[0].url.params
    assert (q["status_id"], q["type_id"], q["territory"], q["search"], q["completion_requested"], q["sort_by"]) == ("APPROVED", "TRAINING", "North", "asha", "true", "start_datetime")
    assert ids(run("list_activities", {"completion_requested": True})) == ["05"]
    assert ids(run("list_activities", {"search": "ravi"})) == ["02", "04", "07", "09"]


def test_list_filters_the_backend_lacks_read_every_page_and_give_an_exact_total():
    up = run("list_activities", {"upcoming_days": 5})
    assert ids(up) == ["04", "08"] and up["note"]["rows_total"] == 2 and up["note"]["scan"]["complete"] is True
    assert ids(run("list_activities", {"upcoming_days": 10})) == ["03", "04", "08"]
    assert ids(run("list_activities", {"past_end_only": True})) == ["09"]
    assert ids(run("list_activities", {"waiting_approval_days": 5})) == ["03"] and ids(run("list_activities", {"waiting_approval_days": 7})) == []
    assert ids(run("list_activities", {"start_from": "2026-12-01", "start_to": "2026-12-10"})) == ["03", "04", "08"]
    assert ids(run("list_activities", {"upcoming_days": 10, "type_id": "TRAINING"})) == ["08"]          # the backend filter still applies
    page = run("list_activities", {"upcoming_days": 10, "limit": 1, "skip": 1})
    assert len(page["data"]) == 1 and page["note"]["rows_total"] == 3


def test_list_refuses_an_unknown_status_before_any_request():
    seen = []
    out = run("list_activities", {"status_id": "NONSENSE"}, lambda r: seen.append(r) or F.backend(r))
    assert out["ok"] is False and not seen


def test_assigned_activities_are_the_signed_in_users_only():
    out, seen = recorded("list_assigned_activities", {"status_id": "COMPLETED"})
    assert seen[0].url.path.endswith("/activities/my") and ids(out) == ["01", "10"] and "participants" not in out["data"][0]
    assert ids(run("list_assigned_activities")) == ["01", "03", "05", "10"]


# =================================== get_activity ===================================
def test_detail_keeps_the_row_the_history_and_summaries_of_the_sections():
    d = run("get_activity", {"activity_id": "ACT00001"})["data"]
    assert d["name"] == "Training 01" and d["history_count"] == 3 and d["section_row_counts"] == {"training_participant": 5}
    assert [h["action_label"] for h in d["history"]] == ["Submitted for approval", "Approved", "Completed"]
    assert [h["days_since_previous"] for h in d["history"]] == [None, 1.0, 7.4]
    assert set(d["history"][0]) == {"action", "action_label", "actor_name", "actor_role", "remarks", "acted_at", "acted_on", "days_ago", "days_since_previous"}
    assert d["details_summary"] == {"training_detail": {"trainer_name": "Dr Iyer", "learning_outcomes": "Dose and timing"}}
    for gone in ("sections", "details", "participants", "employee_email"):
        assert gone not in d


def test_detail_shows_the_products_shown_and_the_demo_without_the_host_farmer():
    d = run("get_activity", {"activity_id": "ACT00002"})["data"]
    assert d["showcase_products"] == [{"product_name": "Urea", "brand_name": "Agtive", "quantity": 10}]
    assert d["section_row_counts"] == {"training_participant": 3, "product_showcase": 1}
    assert d["details_summary"]["demo_detail"] == {"applicable_date": "2026-10-20", "product_quantity": "10 bags", "crop_growth_stage": "Vegetative",
                                                  "application_method": "Broadcast", "growth_observations": "Good"}


def test_detail_of_an_unknown_activity_is_a_clear_error():
    out = run("get_activity", {"activity_id": "ACT99999"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_activity_enrollments and history ===================================
def test_enrollments_say_who_took_part_without_the_people():
    d = run("get_activity_enrollments", {"activity_id": "ACT00001"})["data"]
    rows = {r["dealer_name"]: r["participation"] for r in d["data"]}
    assert rows == {"Green Agro": "Attended and gave feedback", "Sunrise Traders": "Attended", "Kisan Mart": "Enrolled (did not attend)", "Rural Mart": "Not enrolled"}
    assert d["summary"] == {"total_invited": 4, "total_enrolled": 3, "total_attended": 2, "total_feedback": 1}
    assert d["figures"] == {"dealers_listed": 4, "invited_not_enrolled": 1, "enrolled_not_attended": 1, "attendance_rate_pct": 66.7,
                            "feedback_rate_pct": 50.0, "average_rating": 5.0}
    for gone in ("dealer_id", "enrollment_id", "participant_name", "participant_mobile", "participant_email"):
        assert gone not in d["data"][0]


def test_enrollments_of_an_activity_nobody_joined():
    d = run("get_activity_enrollments", {"activity_id": "ACT00003"})["data"]
    assert d["data"] == [] and d["figures"]["attendance_rate_pct"] is None and d["figures"]["average_rating"] is None


def test_history_timings_and_the_timeline_note():
    out = run("get_activity_history", {"activity_id": "ACT00001"})
    assert [h["action_label"] for h in out["data"]] == ["Submitted for approval", "Approved", "Completed"]
    t = out["note"]["timeline"]
    assert (t["steps"], t["current_step"], t["approval_days"], t["rejections"]) == (3, "Completed", 1.0, 0)
    assert "history_id" not in out["data"][0] and "actor_id" not in out["data"][0]


def test_history_of_a_rejected_activity_carries_the_reason():
    out = run("get_activity_history", {"activity_id": "ACT00006"})
    t = out["note"]["timeline"]
    assert (t["current_step"], t["rejections"], t["approval_days"]) == ("Rejected", 1, 2.0) and out["data"][-1]["remarks"] == "Budget too high"


def test_history_names_can_arrive_as_objects_and_only_the_name_is_kept():
    def handler(request):
        row = [{"history_id": "h", "action": "APPROVED", "actor_id": "u", "actor_name": {"name": "Priya Admin", "email": "priya@example.com"},
                "actor_role": "Partner Admin", "remarks": None, "acted_at": "2026-11-27T09:00:00+00:00"}]
        return httpx.Response(200, json={"data": row})

    out = run("get_activity_history", {"activity_id": "ACT00004"}, handler)
    assert out["data"][0]["actor_name"] == "Priya Admin" and "example.com" not in json.dumps(out)


# =================================== lookups ===================================
def test_types_statuses_territories_and_assignees():
    types = run("list_activity_types")
    assert set(types["data"][0]) == {"type_id", "name", "category_name"} and types["note"]["totals"] == {"types": 4, "by_category": {"Field Activity": 2, "Awareness": 2}}
    assert run("list_activity_statuses")["data"][0] == {"status_id": "DRAFT", "name": "Draft"}
    terr = run("list_activity_territories")
    assert terr["data"] == ["North", "South"] and terr["note"]["totals"] == {"territories": 2}
    people = run("list_activity_assignees")
    assert set(people["data"][0]) == {"name", "role_name"} and people["note"]["totals"] == {"employees": 3, "by_role": {"Field Executive": 2, "Field Agent": 1}}


# =================================== get_activity_totals ===================================
def test_totals_activities_approvals_completion():
    d = run("get_activity_totals")["data"]
    assert d["activities"]["count"] == 10 and d["activities"]["completion_requests_waiting"] == 1 and d["activities"]["in_pipeline"] == 5
    assert d["activities"]["by_status"] == {"Completed": 3, "Approved": 2, "Completion Requested": 1, "Pending": 1, "Planned": 1, "Draft": 1, "Rejected": 1}
    a = d["approvals"]
    assert (a["waiting"], a["decided"], a["rejected"], a["rejection_rate_pct"], a["avg_days_to_decide"]) == (1, 7, 1, 14.3, 1.3)
    assert a["oldest_waiting"][0]["activity_id"] == "ACT00003" and a["oldest_waiting"][0]["days_waiting"] == 6
    c = d["completion"]
    assert (c["completed"], c["of_approved_pct"], c["completed_on_time"], c["completed_late"], c["on_time_pct"], c["avg_days_to_complete"]) == (3, 50.0, 2, 1, 66.7, 13.0)
    assert c["past_end"] == 1 and c["most_past_end"][0]["activity_id"] == "ACT00009" and c["most_past_end"][0]["days_past_end"] == 1


def test_totals_upcoming_budget_participants():
    d = run("get_activity_totals")["data"]
    assert (d["upcoming"]["count"], d["upcoming"]["next_7_days"], d["upcoming"]["next_30_days"], d["upcoming"]["next"][0]["activity_id"]) == (3, 2, 3, "ACT00008")
    assert d["budget"] == {"total": 55000.0, "avg_per_activity": 5500.0, "completed": 22000.0}
    assert d["participants"] == {"total": 20, "avg_per_activity": 5.0, "activities_with_participants": 4}


def test_totals_groupings():
    d = run("get_activity_totals")["data"]
    assert [(g["name"], g["activities"], g["completed"]) for g in d["by_type"]] == [("Product Demo", 3, 1), ("Training", 3, 1), ("Farmer Visit", 2, 0), ("Jeep Campaign", 2, 1)]
    assert [(g["name"], g["activities"], g["completed"], g["open"], g["past_end"]) for g in d["by_owner"]] == [
        ("Asha Rao", 4, 2, 2, 0), ("Ravi Patil", 4, 1, 2, 1), ("Meena Kale", 2, 0, 1, 0)]
    assert [(m["month"], m["activities"], m["completed"]) for m in d["by_month"]] == [("2026-10", 2, 2), ("2026-11", 3, 1), ("2026-12", 5, 0)]
    assert {g["name"]: g["activities"] for g in d["by_state"]} == {"Maharashtra": 6, "Karnataka": 4}
    assert {g["name"]: g["activities"] for g in d["by_category"]} == {"Field Activity": 5, "Awareness": 5}


def test_totals_filters_and_the_scan_note():
    out = run("get_activity_totals", {"type_id": "TRAINING"})
    assert out["data"]["activities"]["count"] == 3 and out["data"]["scope"] == {"type_id": "TRAINING"} and out["note"]["scan"]["complete"] is True
    nov = run("get_activity_totals", {"start_from": "2026-11-01", "start_to": "2026-11-30"})["data"]
    assert nov["activities"]["count"] == 3 and nov["scope"] == {"start_from": "2026-11-01", "start_to": "2026-11-30"}


def test_totals_with_no_activities_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_activity_totals", handler=empty)["data"]
    assert d["activities"]["count"] == 0 and d["budget"]["avg_per_activity"] is None and d["completion"]["on_time_pct"] is None and d["approvals"]["avg_days_to_decide"] is None


def test_totals_stop_at_the_cap_and_say_so():
    rows = [dict(F.ACTIVITIES[0], activity_id=f"ACT{i:05d}") for i in range(2500)]

    def handler(request):
        q = dict(request.url.params)
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})

    scan = run("get_activity_totals", handler=handler)["note"]["scan"]
    assert scan["orders_read"] == 2000 and scan["orders_matching"] == 2500 and scan["complete"] is False and "partial" in scan["warning"]


# =================================== get_activity_participation ===================================
def test_participation_across_completed_activities():
    out = run("get_activity_participation")
    d = out["data"]
    assert d["overall"] == {"activities": 3, "enrolled": 6, "attended": 4, "attendance_rate_pct": 66.7, "gave_feedback": 3, "average_rating": 4.25, "activities_nobody_attended": 1}
    assert d["best_attendance"]["activity_id"] == "ACT00002" and d["worst_attendance"]["activity_id"] == "ACT00010"
    assert {r["activity_id"]: r["attendance_rate_pct"] for r in d["activities"]} == {"ACT00010": 0.0, "ACT00002": 100.0, "ACT00001": 66.7}
    assert {g["type"]: g["attended"] for g in d["by_type"]} == {"Jeep Campaign": 0, "Product Demo": 2, "Training": 2}
    assert out["note"]["enrollments_read"] == 3 and out["note"]["complete"] is True


def test_participation_reads_at_most_40_activities_and_survives_an_unreadable_one():
    rows = [dict(F.ACTIVITIES[0], activity_id=f"ACT{i:05d}") for i in range(60)]

    def handler(request):
        q = dict(request.url.params)
        if request.url.path.endswith("/enrollments"):
            return httpx.Response(500, json={"detail": "boom"}) if "ACT00003" in request.url.path else httpx.Response(
                200, json={"data": F.ENROLLMENTS["ACT00001"]})
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})

    out = run("get_activity_participation", handler=handler)
    assert out["note"]["enrollments_read"] == 39 and out["note"]["enrollments_unreadable"] == 1 and out["note"]["complete"] is False


# =================================== get_activity_analytics ===================================
def test_analytics_keeps_the_sections_and_adds_directions_and_a_summary():
    d = run("get_activity_analytics")["data"]
    assert [d["kpis"][k]["trend"] for k in ("activity_completion_rate", "on_time_completion_rate", "average_employee_productivity", "regional_coverage")] == [
        "up", "no earlier figure", "down", "flat"]
    assert d["counts"]["not_completed"] == 6 and d["period"]["date_from"] == "2026-11-02"
    assert "filters" not in d and "filter_options" not in d
    assert [r["completion_rate_pct"] for r in d["charts"]["planned_vs_completed"]] == [25.0, 50.0, 0.0]
    assert d["charts"]["employee_completion_rate"][0] == {"employee_name": "Asha Rao", "assigned": 4, "completed": 2, "completion_rate": 50.0}
    assert all("type_id" not in r for r in d["charts"]["activity_type_distribution"]) and "label" not in d["charts"]["activity_trend"][0]
    s = d["charts_summary"]
    assert s["best_employee"] == {"employee_name": "Asha Rao", "completion_rate": 50.0} and s["busiest_period"] == {"period": "2026-12", "completed": 3}
    assert s["lowest_completion_type"]["type_name"] == "Product Demo" and s["least_covered"] == {"name": "Karnataka", "coverage_rate": 0.0}
    assert s["completed_in_trend"] == 4


def test_analytics_warns_that_the_system_completes_activities_late_and_sends_its_filters():
    out, seen = recorded("get_activity_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "region": "Karnataka", "coverage_dimension": "zone",
                                                    "employee_limit": 20, "trend_grouping": "week", "type_id": "TRAINING"})
    assert "30 minutes" in out["note"]["definitions"]["on_time_completion_rate"] and "30 minutes" in TOOL_DESC("get_activity_analytics")
    q = seen[0].url.params
    assert (q["region"], q["coverage_dimension"], q["employee_limit"], q["trend_grouping"], q["type_id"]) == ("Karnataka", "zone", "20", "week", "TRAINING")


def TOOL_DESC(name):
    from tools import REGISTRY
    return next(t.description for t in REGISTRY if t.name == name)


# =================================== privacy ===================================
@pytest.mark.parametrize("tool,args", [
    ("get_activity_summary", {}), ("get_assigned_activity_summary", {}), ("list_activities", {}), ("list_activities", {"upcoming_days": 30}),
    ("list_assigned_activities", {}), ("get_activity", {"activity_id": "ACT00001"}), ("get_activity", {"activity_id": "ACT00002"}),
    ("get_activity_enrollments", {"activity_id": "ACT00001"}), ("get_activity_history", {"activity_id": "ACT00001"}), ("list_activity_types", {}),
    ("list_activity_statuses", {}), ("list_activity_territories", {}), ("list_activity_assignees", {}), ("get_activity_totals", {}),
    ("get_activity_participation", {}), ("get_activity_analytics", {}),
])
def test_no_contact_detail_participant_coordinate_or_link_reaches_the_model(tool, args):
    text = json.dumps(run(tool, args))
    leaked = [p for p in PRIVATE if p in text]
    assert not leaked, f"{tool} leaked {leaked}"

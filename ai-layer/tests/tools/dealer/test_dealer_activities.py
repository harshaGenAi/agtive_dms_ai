"""Dealer activities (DLR012): flags, filters that read every page, the totals, the detail and the events.

Expected values are worked out here from the fixture rows in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.dealer.activities import CALENDAR, DETAIL, EVENTS, act, summary_of
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)
CTX = UserContext(token="t", user_id="u9", org_id="DLR00007", org_type="DEALER", allowed_modules={"DLR012"})
DEALER_TOOLS = ("get_my_activity_summary", "list_my_activities", "get_my_activity", "list_upcoming_events", "get_upcoming_event",
                "get_my_activity_totals")


def make_backend(calendar=None, events=None):
    calendar = CALENDAR if calendar is None else calendar
    events = EVENTS if events is None else events
    seen = []

    def backend(request):
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        if path.endswith("/dealer/my-activities/summary"):
            return httpx.Response(200, json={"data": summary_of(calendar)})
        if path.endswith("/dealer/my-activities/ACT04"):
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/dealer/events/EVT01"):
            return httpx.Response(200, json={"data": {**events[0], "is_enrolled": False, "enrolled_at": None,
                                                       "your_details": {"mobile": "9876543210", "email": "dealer@example.com", "dealer_code": "DLR00007"}}})
        if path.endswith("/dealer/my-activities"):
            rows = list(calendar)
            if q.get("status"):
                want = {s.strip().upper() for s in q["status"].split(",")}
                if "COMPLETED" in want:
                    want.add("FEEDBACK_PENDING")
                rows = [r for r in rows if r["calendar_status"] in want]
            if q.get("search"):
                rows = [r for r in rows if q["search"].lower() in r["name"].lower()]
            if q.get("type_id"):
                rows = [r for r in rows if r["type_id"] == q["type_id"]]
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 100))
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows), "summary": summary_of(rows)})
        if path.endswith("/dealer/events"):
            rows = [r for r in events if not q.get("search") or q["search"].lower() in r["name"].lower()]
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke(tool, args or {}, backend, CTX).content)
    return out, backend


def test_all_six_tools_are_dealer_tools_of_the_activity_menu():
    for name in DEALER_TOOLS:
        assert name in BY_NAME


def test_the_summary_adds_finished_still_to_come_and_the_shares():
    out, _ = run("get_my_activity_summary")
    d, rows = out["data"], CALENDAR
    attended = sum(r["calendar_status"] in ("COMPLETED", "FEEDBACK_PENDING") for r in rows)
    missed = sum(r["calendar_status"] == "MISSED" for r in rows)
    assert (d["totalActivities"], d["attended"], d["missed"]) == (8, 3, 2)
    assert d["finished"] == attended + missed == 5
    assert d["still_to_come"] == 3                               # 1 upcoming + 2 ongoing
    assert d["missed_pct"] == 40.0 and d["attendancePercentage"] == 60.0
    assert d["status_share_pct"]["missed"] == 25.0 and d["status_share_pct"]["ongoing"] == 25.0
    assert d["split_check"] is True


def test_the_summary_flags_counts_that_do_not_add_up():
    bad = [dict(r) for r in CALENDAR]
    backend = make_backend(bad)

    def lying(request):
        if request.url.path.endswith("/summary"):
            return httpx.Response(200, json={"data": {**summary_of(bad), "totalActivities": 9}})
        return backend(request)
    out, _ = run("get_my_activity_summary", backend=lying)
    assert out["data"]["split_check"] is False


def test_the_list_asks_for_25_rows_and_adds_the_worked_out_figures():
    out, backend = run("list_my_activities")
    assert backend.seen[0][1]["limit"] == "25"
    rows = {r["activity_id"]: r for r in out["data"]}
    assert rows["ACT01"]["days_to_start"] == 5 and rows["ACT01"]["needs_action"] is None
    assert rows["ACT02"]["days_left"] == 1 and rows["ACT02"]["needs_action"] == "Mark attendance"
    assert rows["ACT03"]["needs_action"] is None and rows["ACT03"]["starts_today"] is True and rows["ACT03"]["days_left"] == 0
    assert rows["ACT04"]["needs_action"] == "Give feedback" and rows["ACT04"]["days_since_end"] == 10
    assert rows["ACT04"]["status_label"] == "Attended, feedback pending"
    assert rows["ACT06"]["days_since_end"] == 25 and rows["ACT06"]["days_to_start"] is None
    assert rows["ACT01"]["duration_hours"] == 6.0
    totals = out["note"]["page_totals"]
    assert totals["activities"] == 8 and totals["needs_action"] == 2
    assert totals["by_status"]["Missed"] == 2 and totals["by_status"]["Ongoing"] == 2


def test_the_list_drops_the_fields_it_does_not_need():
    out, _ = run("list_my_activities")
    row = out["data"][0]
    for gone in ("pincode", "enrollment_deadline", "registrationClosed", "image_url", "enrollment_id"):
        assert gone not in row


def test_a_status_tab_goes_to_the_backend_and_the_total_follows():
    out, backend = run("list_my_activities", {"status": "completed"})
    assert backend.seen[0][1]["status"] == "completed"
    assert sorted(r["activity_id"] for r in out["data"]) == ["ACT04", "ACT05", "ACT08"] and out["note"]["rows_total"] == 3


def test_needs_action_reads_every_page_and_counts_exactly():
    out, backend = run("list_my_activities", {"needs_action": True})
    assert [r["activity_id"] for r in out["data"]] == ["ACT02", "ACT04"] and out["note"]["rows_total"] == 2
    assert out["note"]["scan"] == {"activities_read": 8, "activities_matching": 8, "complete": True}
    assert backend.seen[0][1]["limit"] == "100"


def test_start_dates_and_the_next_days_filter_on_the_start_day():
    out, _ = run("list_my_activities", {"start_from": "2026-11-01", "start_to": "2026-11-25"})
    assert [r["activity_id"] for r in out["data"]] == ["ACT04", "ACT05", "ACT06"]
    soon, _ = run("list_my_activities", {"upcoming_days": 7})
    assert [r["activity_id"] for r in soon["data"]] == ["ACT01"]
    none, _ = run("list_my_activities", {"upcoming_days": 3})
    assert none["data"] == [] and none["note"]["rows_total"] == 0


def test_a_filter_pages_the_kept_rows():
    out, _ = run("list_my_activities", {"start_to": "2026-11-25", "limit": 2, "skip": 1})
    assert [r["activity_id"] for r in out["data"]] == ["ACT05", "ACT06"]
    assert out["note"]["rows_total"] == 5


def test_the_detail_keeps_no_contact_link_or_gps_and_masks_the_feedback_text():
    out, _ = run("get_my_activity", {"activity_id": "ACT04"})
    d, text = out["data"], json.dumps(out["data"])
    for gone in ("participant_mobile", "participant_email", "9876543210", "dealer@example.com", "qr_image_url", "gps_lat", "gps_lng",
                 "https://store", "/media/qr.png", "participant_code", "enrollment_id"):
        assert gone not in text, gone
    assert "98765 43210" not in text
    assert d["attended"] is True and d["location_captured"] is True and d["attendance_marked_at"]
    assert d["needs_action"] == "Give feedback" and d["days_since_end"] == 10
    assert d["crop_focus"] == ["Cotton", "Onion"]
    assert d["product_count"] == 2 and d["products_to_promote"][0] == {"product_name": "Booster", "brand_name": "Agtive", "quantity": 20}
    assert (d["photo_count"], d["material_count"]) == (1, 2)
    assert d["feedback_submitted"] is False and d["feedback_suggestion"].startswith("Call me on")


def test_events_get_start_flags_and_the_note():
    out, backend = run("list_upcoming_events")
    assert backend.seen[0][1]["limit"] == "25"
    rows = {r["activity_id"]: r for r in out["data"]}
    assert rows["EVT01"]["starts_today"] is True and rows["EVT01"]["is_ongoing"] is True and rows["EVT01"]["days_left"] == 2
    assert rows["EVT02"]["days_to_start"] == 4 and rows["EVT02"]["is_ongoing"] is False
    assert rows["EVT03"]["days_to_start"] == 63
    totals = out["note"]["page_totals"]
    assert totals["events"] == 3 and totals["starting_today"] == 1 and totals["already_started"] == 1 and totals["next_starts_in_days"] == 4
    assert "image_url" not in rows["EVT01"] and "pincode" not in rows["EVT01"]


def test_starts_within_days_reads_every_event_and_filters():
    out, _ = run("list_upcoming_events", {"starts_within_days": 7})
    assert [r["activity_id"] for r in out["data"]] == ["EVT01", "EVT02"] and out["note"]["rows_total"] == 2
    assert out["note"]["scan"]["complete"] is True


def test_one_event_drops_the_dealers_own_contact_details():
    out, _ = run("get_upcoming_event", {"activity_id": "EVT01"})
    text = json.dumps(out["data"])
    assert "9876543210" not in text and "dealer@example.com" not in text and "your_details" not in text
    assert out["data"]["is_enrolled"] is False and out["data"]["days_left"] == 2


def test_the_totals_are_worked_out_over_the_whole_calendar():
    out, _ = run("get_my_activity_totals")
    d = out["data"]
    assert d["activities"] == 8 and d["attended"] == 3 and d["missed"] == 2 and d["finished"] == 5
    assert d["attendance_pct"] == 60.0 and d["feedback_given_pct"] == round(100 * 2 / 3, 1)
    assert d["by_status"]["Ongoing"] == 2 and d["by_status"]["Attended, feedback pending"] == 1
    assert d["hours_attended"] == 18.0                          # three attended activities of 6 hours
    assert [a["activity_id"] for a in d["needs_action"]["activities"]] == ["ACT02", "ACT04"] and d["needs_action"]["count"] == 2
    assert [a["activity_id"] for a in d["next_up"]] == ["ACT02", "ACT03", "ACT01"]
    assert [a["activity_id"] for a in d["recent_missed"]] == ["ACT06", "ACT07"]
    training = next(t for t in d["by_type"] if t["name"] == "Training")
    assert (training["activities"], training["attended"], training["missed"], training["attendance_pct"]) == (4, 1, 2, 33.3)
    months = {m["month"]: m for m in d["by_month"]}
    assert months["2026-11"]["activities"] == 5 and months["2026-10"]["missed"] == 1 and months["2026-12"]["upcoming_or_ongoing"] == 1
    assert out["note"]["scan"] == {"activities_read": 8, "activities_matching": 8, "complete": True}


def test_the_totals_can_be_limited_to_a_period():
    out, _ = run("get_my_activity_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    d = out["data"]
    assert d["activities"] == 5 and d["missed"] == 1 and d["attended"] == 2
    assert d["period"]["date_from"] == "2026-11-01"


def test_the_totals_read_every_page_of_a_long_calendar():
    long = [act(f"A{i:03d}", f"Training {i}", "2026-10-01", "2026-10-01", "MISSED" if i % 2 else "COMPLETED", attended=i % 2 == 0, feedback=i % 2 == 0)
            for i in range(230)]
    out, backend = run("get_my_activity_totals", backend=make_backend(long))
    assert out["data"]["activities"] == 230 and out["data"]["missed"] == 115 and out["data"]["attended"] == 115
    assert out["note"]["scan"]["complete"] is True and len(backend.seen) == 3
    assert out["data"]["attendance_pct"] == 50.0


def test_a_failed_page_is_handed_back_not_hidden():
    def broken(request):
        return httpx.Response(500, json={})
    out, _ = run("get_my_activity_totals", backend=broken)
    assert out["ok"] is False


def test_tools_use_the_dealers_own_login_and_only_get():
    out, backend = run("list_my_activities")
    assert all(path.endswith("/activities/dealer/my-activities") for path, _ in backend.seen)
    assert "org_id" not in backend.seen[0][1]

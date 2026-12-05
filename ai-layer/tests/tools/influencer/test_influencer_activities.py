"""Influencer activity tools, checked against plain code. They call the same /activities/dealer/... routes as the dealer, scoped to the
caller's own user id, so the made-up calendar comes from tests/dealer_activities_fixture.py (today is 2026-11-30 there)."""
import json
from collections import Counter
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.dealer.activities import CALENDAR, DETAIL, EVENTS, act, summary_of
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)
INF = UserContext(token="t", user_id="user-inf", org_id=None, org_type="INFLUENCER", allowed_modules=set())
TOOLS = ("get_influencer_activity_summary", "list_influencer_activities", "get_influencer_activity", "get_influencer_activity_totals",
         "list_influencer_upcoming_events", "get_influencer_event")
PHONE_NOTE = "Call 98765 43210 for details"
EVENTS_WITH_CONTACT = [{**EVENTS[0], "objective": PHONE_NOTE, "is_enrolled": True}, *({**e, "is_enrolled": False} for e in EVENTS[1:])]


def make_backend(calendar=None):
    seen = []
    rows_all = list(CALENDAR) if calendar is None else calendar

    def backend(request):
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        if path.endswith("/dealer/my-activities/summary"):
            return httpx.Response(200, json={"data": summary_of(rows_all)})
        if path.endswith("/dealer/my-activities/ACT04"):
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/dealer/events/EVT01"):
            return httpx.Response(200, json={"data": {**EVENTS_WITH_CONTACT[0], "enrolled_at": "2026-11-29T08:00:00+00:00",
                                                       "your_details": {"participant_name": "Me", "mobile": "9876543210", "email": "x@example.com"}}})
        if path.endswith("/dealer/my-activities"):
            rows = list(rows_all)
            if q.get("status"):
                want = {s.strip().upper() for s in q["status"].split(",")}
                if "COMPLETED" in want:
                    want.add("FEEDBACK_PENDING")
                rows = [r for r in rows if r["calendar_status"] in want]
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows), "summary": summary_of(rows)})
        if path.endswith("/dealer/events"):
            return httpx.Response(200, json={"data": EVENTS_WITH_CONTACT[skip:skip + limit], "total": len(EVENTS_WITH_CONTACT)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, INF).content
    return json.loads(text), text, backend


def test_all_tools_are_influencer_tools():
    for name in TOOLS:
        assert BY_NAME[name].metadata["portals"] == ["INFLUENCER"] and BY_NAME[name].metadata["roles"] == ["influencer"]


def test_summary_adds_finished_shares_and_says_what_missed_means():
    out, _, _ = run("get_influencer_activity_summary")
    d = out["data"]
    assert (d["totalActivities"], d["attended"], d["missed"], d["finished"], d["still_to_come"]) == (8, 3, 2, 5, 3)
    assert d["missed_pct"] == 40.0 and d["split_check"] is True
    assert "every approved activity" in out["note"]["definitions"]["scope"] and "attendancePercentage" in out["note"]["definitions"]


def test_my_activities_list_asks_for_25_and_has_flags():
    out, _, backend = run("list_influencer_activities")
    assert backend.seen[0][1]["limit"] == "25" and out["note"]["rows_total"] == 8
    by = {r["activity_id"]: r for r in out["data"]}
    assert by["ACT01"]["days_to_start"] == 5 and by["ACT04"]["needs_action"] == "Give feedback" and by["ACT06"]["days_since_end"] == 25
    assert out["note"]["page_totals"]["needs_action"] == 2


def test_my_activities_filters_read_every_page():
    out, _, _ = run("list_influencer_activities", {"status": "missed"})
    assert sorted(r["activity_id"] for r in out["data"]) == ["ACT06", "ACT07"]
    need, _, _ = run("list_influencer_activities", {"needs_action": True})
    assert [r["activity_id"] for r in need["data"]] == ["ACT02", "ACT04"] and need["note"]["scan"]["complete"] is True
    week, _, _ = run("list_influencer_activities", {"upcoming_days": 7})
    assert [r["activity_id"] for r in week["data"]] == ["ACT01"]
    window, _, _ = run("list_influencer_activities", {"start_from": "2026-11-01", "start_to": "2026-11-30"})
    assert window["note"]["rows_total"] == sum("2026-11-01" <= r["start_datetime"][:10] <= "2026-11-30" for r in CALENDAR)


def test_a_long_calendar_is_read_in_full():
    many = [act(f"M{i:03d}", f"Meet {i}", "2026-10-01", "2026-10-01", "MISSED" if i % 3 == 0 else "COMPLETED", attended=i % 3 != 0,
                feedback=i % 3 != 0) for i in range(230)]
    out, _, backend = run("get_influencer_activity_totals", backend=make_backend(many))
    d = out["data"]
    missed = sum(i % 3 == 0 for i in range(230))
    assert d["activities"] == 230 and d["missed"] == missed and d["attended"] == 230 - missed
    assert d["attendance_pct"] == round((230 - missed) * 100 / 230, 1)
    assert out["note"]["scan"]["activities_read"] == 230 and out["note"]["scan"]["complete"] is True
    assert len([c for c in backend.seen if c[0].endswith("/my-activities")]) >= 3


def test_activity_totals_by_status_type_and_period():
    out, _, _ = run("get_influencer_activity_totals")
    d = out["data"]
    assert (d["activities"], d["attended"], d["missed"], d["attendance_pct"]) == (8, 3, 2, 60.0)
    assert [a["activity_id"] for a in d["needs_action"]["activities"]] == ["ACT02", "ACT04"]
    assert {t["name"]: t["activities"] for t in d["by_type"]} == dict(Counter(r["type_name"] for r in CALENDAR))
    assert "every approved activity" in d["scope"]
    nov, _, _ = run("get_influencer_activity_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert nov["data"]["activities"] == 5


def test_activity_detail_drops_contacts_gps_links_and_names_the_products():
    out, text, _ = run("get_influencer_activity", {"activity_id": "ACT04"})
    d = out["data"]
    for gone in ("participant_mobile", "participant_email", "9876543210", "dealer@example.com", "gps_lat", "https://store", "qr_image_url",
                 "participant_code", "enrollment_id", "98765 43210", "quantity"):
        assert gone not in text, gone
    assert d["attended"] is True and d["needs_action"] == "Give feedback" and d["crop_focus"] == ["Cotton", "Onion"]
    assert d["products_shown_count"] == 2 and (d["photo_count"], d["material_count"]) == (1, 2)


def test_open_events_have_timing_enrolled_flag_masked_text_and_this_week_filter():
    out, text, backend = run("list_influencer_upcoming_events")
    assert backend.seen[0][1]["limit"] == "25" and "98765" not in text
    by = {r["activity_id"]: r for r in out["data"]}
    assert by["EVT02"]["days_to_start"] == 4 and by["EVT01"]["is_ongoing"] is True and by["EVT03"]["days_to_start"] == 63
    assert by["EVT01"]["is_enrolled"] is True and by["EVT02"]["is_enrolled"] is False
    week, text, _ = run("list_influencer_upcoming_events", {"starts_within_days": 7})
    assert [r["activity_id"] for r in week["data"]] == ["EVT01", "EVT02"] and week["note"]["rows_total"] == 2 and "98765" not in text
    assert week["note"]["scan"]["complete"] is True and week["data"][0]["is_enrolled"] is True


def test_one_event_has_no_contact_details():
    out, text, _ = run("get_influencer_event", {"activity_id": "EVT01"})
    assert out["data"]["is_enrolled"] is True and out["data"]["days_left"] == 2 and out["data"]["enrolled_at"]
    for gone in ("9876543210", "example.com", "your_details", "98765"):
        assert gone not in text, gone


def test_odd_shapes_do_not_raise():
    args = {"get_influencer_event": {"activity_id": "E"}, "get_influencer_activity": {"activity_id": "A"},
            "list_influencer_activities": {"needs_action": True}, "list_influencer_upcoming_events": {"starts_within_days": 3}}
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"data": "x"}, "total": "n"}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            assert "ok" in json.loads(invoke(tool, args.get(tool, {}), handler, INF).content), tool
    for tool in TOOLS:
        assert json.loads(invoke(tool, args.get(tool, {}), lambda r: httpx.Response(500), INF).content)["ok"] is False

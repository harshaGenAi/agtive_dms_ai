"""Farmer learn tools: content, FAQs, open events and the farmer's own activities. Expected values come from the fixtures in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.dealer.activities import CALENDAR, DETAIL, EVENTS, summary_of
from tests.fixtures.farmer.learn import ARTICLE, CONTENT, FAQS
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)
CTX = UserContext(token="t", user_id="u9", org_id="FRM00001", org_type="FARMER", allowed_modules=set())
TOOLS = ("list_farmer_content", "get_farmer_content", "list_farmer_content_categories", "list_farmer_faqs", "list_farmer_open_events",
         "get_farmer_open_event", "get_my_farmer_activity_summary", "list_my_farmer_activities", "get_my_farmer_activity",
         "get_my_farmer_activity_totals")
PRIVATE = ("98765", "9876543210", "help@example.com", "author-secret", "u-secret", "https://store", "SEO", "slug-", "cat-1", "t1")


def make_backend():
    seen = []

    def backend(request):
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        if path.endswith("/content/categories"):
            return httpx.Response(200, json={"data": [{"category_id": "cat-1", "name": "Crop care", "created_at": "x"}]})
        if path.endswith("/content/faqs"):
            rows = [r for r in FAQS if not q.get("faq_category_id") or r["faq_category_id"] == q["faq_category_id"]]
            return httpx.Response(200, json={"data": rows[int(q.get("skip", 0)):][:int(q.get("limit", 50))], "total": len(rows)})
        if path.endswith("/content/c1"):
            return httpx.Response(200, json={"data": ARTICLE})
        if path.endswith("/content/"):
            rows = [r for r in CONTENT if not q.get("content_type_id") or r["content_type_id"] == q["content_type_id"]]
            return httpx.Response(200, json={"data": rows, "total": len(rows)})
        if path.endswith("/dealer/my-activities/summary"):
            return httpx.Response(200, json={"data": summary_of(CALENDAR)})
        if path.endswith("/dealer/my-activities/ACT04"):
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/dealer/events/EVT01"):
            return httpx.Response(200, json={"data": {**EVENTS[0], "is_enrolled": False, "enrolled_at": None,
                                                       "your_details": {"mobile": "9876543210", "email": "x@example.com"}}})
        if path.endswith("/dealer/my-activities"):
            rows = list(CALENDAR)
            if q.get("status"):
                want = {s.strip().upper() for s in q["status"].split(",")}
                if "COMPLETED" in want:
                    want.add("FEEDBACK_PENDING")
                rows = [r for r in rows if r["calendar_status"] in want]
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 100))
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows), "summary": summary_of(rows)})
        if path.endswith("/dealer/events"):
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
            return httpx.Response(200, json={"data": EVENTS[skip:skip + limit], "total": len(EVENTS)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def test_all_tools_are_farmer_tools():
    for name in TOOLS:
        assert BY_NAME[name].metadata["roles"] == ["farmer"]


def test_content_list_is_slim_readable_and_counted():
    out, text, backend = run("list_farmer_content")
    assert backend.seen[0][1]["limit"] == "25" and backend.seen[0][1]["sort_by"] == "published_at"
    rows = {r["content_id"]: r for r in out["data"]}
    assert rows["c1"]["description"] == "Short text" and rows["c1"]["published_on"] == "2026-11-20" and rows["c1"]["days_since_published"] == 10
    assert rows["c1"]["category_name"] == "Crop care" and rows["c1"]["tag_names"] == ["Pests"] and rows["c1"]["crop_names"] == ["Paddy"]
    assert rows["c1"]["reading_time_minutes"] == 4 and "98765" not in rows["c1"]["key_takeaway"]
    assert rows["c3"]["duration_minutes"] == 4.5 and rows["c3"]["has_video"] is True
    totals = out["note"]["page_totals"]
    assert totals["items"] == 3 and totals["by_type"] == {"ADVISORY": 1, "BLOG": 1, "VIDEO": 1}
    assert totals["most_viewed"] == "Drip irrigation video" and totals["newest"] == "2026-11-25" and out["note"]["rows_total"] == 3
    for s in PRIVATE:
        assert s not in text, s


def test_content_filter_goes_to_the_backend():
    out, _, backend = run("list_farmer_content", {"content_type_id": "VIDEO", "lang": "hi", "sort_by": "view_count"})
    assert [r["content_id"] for r in out["data"]] == ["c3"]
    assert backend.seen[0][1]["lang"] == "hi" and backend.seen[0][1]["sort_by"] == "view_count"


def test_article_is_plain_text_with_overview_faqs_and_no_links():
    out, text, _ = run("get_farmer_content", {"content_id": "c1"})
    d = out["data"]
    assert d["text"].startswith("Stem borer\nSpray chlorantraniliprole at 150 ml per acre.")
    assert "- Scout weekly" in d["text"] and "- Keep bunds clean" in d["text"] and "alert" not in d["text"] and "<" not in d["text"]
    assert d["overview"] == [{"name": "Crop", "value": "Paddy"}, {"name": "Season", "value": "Kharif"}]
    assert d["faq_list"] == [{"question": "When to spray?", "answer": "At 30 days."}] and d["faq_count"] == 1
    assert d["documents"] == [{"file_name": "guide.pdf", "file_size_kb": 120}] and d["document_count"] == 1
    assert d["text_shortened"] is False
    for s in PRIVATE:
        assert s not in text, s


def test_a_long_article_is_cut_and_says_so():
    long_article = {**ARTICLE, "description": "<p>" + "word " * 3000 + "</p>"}

    def backend(request):
        return httpx.Response(200, json={"data": long_article})
    out, _, _ = run("get_farmer_content", {"content_id": "c1"}, backend)
    assert len(out["data"]["text"]) <= 6000 and out["data"]["text_shortened"] is True and "cut to 6000" in out["note"]["text"]


def test_content_categories():
    out, _, _ = run("list_farmer_content_categories")
    assert out["data"] == [{"category_id": "cat-1", "name": "Crop care"}]


def test_faqs_have_category_names_and_masked_answers():
    out, text, backend = run("list_farmer_faqs")
    assert backend.seen[0][1]["limit"] == "25"
    rows = out["data"]
    assert rows[0]["category"] == "Rewards" and rows[0]["answer"].startswith("Earn 1 point per 100 rupees.") and "98765" not in text
    assert rows[1]["category"] == "Orders" and rows[1]["crop_id"] == "C1" and rows[0]["published_on"] == "2026-10-10"
    assert out["note"]["page_totals"]["by_category"] == {"Rewards": 1, "Orders": 1} and out["note"]["rows_total"] == 2
    assert "u-secret" not in text and "created_by" not in text
    only, _, _ = run("list_farmer_faqs", {"faq_category_id": "ORDERS"})
    assert len(only["data"]) == 1


def test_open_events_get_flags_and_this_week_filter():
    out, _, backend = run("list_farmer_open_events")
    assert backend.seen[0][1]["limit"] == "25"
    rows = {r["activity_id"]: r for r in out["data"]}
    assert rows["EVT02"]["days_to_start"] == 4 and rows["EVT01"]["is_ongoing"] is True and rows["EVT03"]["days_to_start"] == 63
    week, _, _ = run("list_farmer_open_events", {"starts_within_days": 7})
    assert [r["activity_id"] for r in week["data"]] == ["EVT01", "EVT02"] and week["note"]["rows_total"] == 2
    assert week["note"]["scan"]["complete"] is True


def test_one_open_event_has_no_contact_details():
    out, text, _ = run("get_farmer_open_event", {"activity_id": "EVT01"})
    assert out["data"]["is_enrolled"] is False and out["data"]["days_left"] == 2
    assert "9876543210" not in text and "example.com" not in text and "your_details" not in text


def test_activity_summary_adds_finished_and_shares():
    d = run("get_my_farmer_activity_summary")[0]["data"]
    assert (d["totalActivities"], d["attended"], d["missed"], d["finished"], d["still_to_come"]) == (8, 3, 2, 5, 3)
    assert d["missed_pct"] == 40.0 and d["split_check"] is True


def test_my_activities_by_status_and_needs_action():
    out, _, _ = run("list_my_farmer_activities", {"status": "missed"})
    assert sorted(r["activity_id"] for r in out["data"]) == ["ACT06", "ACT07"] and out["note"]["rows_total"] == 2
    need, _, _ = run("list_my_farmer_activities", {"needs_action": True})
    assert [r["activity_id"] for r in need["data"]] == ["ACT02", "ACT04"] and need["note"]["scan"]["complete"] is True
    week, _, _ = run("list_my_farmer_activities", {"upcoming_days": 7})
    assert [r["activity_id"] for r in week["data"]] == ["ACT01"]


def test_activity_detail_drops_contacts_gps_links_and_names_the_products():
    out, text, _ = run("get_my_farmer_activity", {"activity_id": "ACT04"})
    d = out["data"]
    for gone in ("participant_mobile", "participant_email", "9876543210", "dealer@example.com", "gps_lat", "https://store", "qr_image_url",
                 "participant_code", "enrollment_id", "98765 43210", "quantity"):
        assert gone not in text, gone
    assert d["attended"] is True and d["needs_action"] == "Give feedback" and d["crop_focus"] == ["Cotton", "Onion"]
    assert d["products_shown"] == [{"product_name": "Booster", "brand_name": "Agtive"}, {"product_name": "Seed", "brand_name": "Agtive"}]
    assert d["products_shown_count"] == 2 and (d["photo_count"], d["material_count"]) == (1, 2)


def test_activity_totals_cover_the_whole_calendar():
    out, _, _ = run("get_my_farmer_activity_totals")
    d = out["data"]
    assert (d["activities"], d["attended"], d["missed"], d["attendance_pct"]) == (8, 3, 2, 60.0)
    assert [a["activity_id"] for a in d["needs_action"]["activities"]] == ["ACT02", "ACT04"]
    assert out["note"]["scan"]["complete"] is True
    year, _, _ = run("get_my_farmer_activity_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert year["data"]["activities"] == 5


def test_odd_shapes_do_not_raise():
    args = {"get_farmer_content": {"content_id": "c1"}, "get_farmer_open_event": {"activity_id": "E"}, "get_my_farmer_activity": {"activity_id": "A"},
            "list_my_farmer_activities": {"needs_action": True}, "list_farmer_open_events": {"starts_within_days": 3}}
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"data": "x"}, "total": "n"}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            assert "ok" in json.loads(invoke(tool, args.get(tool, {}), handler, CTX).content), tool
    for tool in TOOLS:
        assert json.loads(invoke(tool, args.get(tool, {}), lambda r: httpx.Response(500), CTX).content)["ok"] is False

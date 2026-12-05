"""The partner content tools (PRT020): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import content as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

FLAGS = ("category_name", "tag_names", "crop_names", "document_count", "description_length", "text_shortened", "days_since_published",
         "days_to_expiry", "is_expired", "likes_per_100_views", "engagement")
T = lambda out: {r["title"]: r for r in out["data"]}


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY), mock.patch.object(order_metrics, "_now", return_value=F.NOW):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


# =================================== list_content ===================================
def test_list_keeps_22_fields_and_drops_links_ids_and_reader_flags():
    out, seen = recorded("list_content")
    assert seen[-1].url.params["limit"] == "25"
    row = out["data"][0]
    assert len([k for k in row if k not in FLAGS]) <= 22
    for gone in ("image_url", "preview_url", "slug", "meta_title", "author_id", "tenant_id", "created_by", "updated_by", "published_by", "is_deleted",
                 "is_liked_by_me", "is_saved_by_me", "tags", "crops", "category", "faqs", "documents", "video_detail", "targets", "regions"):
        assert gone not in row, gone
    text = json.dumps(out)
    assert "storage.example" not in text and "9876543210" not in text                         # a helpline typed into the text is masked


def test_list_figures():
    rows = T(run("list_content", {"limit": 100}))
    a = rows["Managing paddy pests"]
    assert (a["category_name"], a["tag_names"], a["crop_names"], a["days_since_published"], a["likes_per_100_views"], a["engagement"]) == \
           ("Crop care", ["paddy", "pest"], ["Paddy"], 6, 10.0, 64)
    assert rows["Fertiliser prices this month"]["days_to_expiry"] == 14 and rows["Fertiliser prices this month"]["is_expired"] is False
    assert (rows["Applying urea correctly"]["is_expired"], rows["Applying urea correctly"]["days_to_expiry"]) == (True, -11)
    assert rows["Holiday schedule"]["category_name"] is None and rows["Pink bollworm alert"]["days_since_published"] is None
    assert rows["Composting at home"]["likes_per_100_views"] is None                                   # no views: no ratio
    assert rows["Understanding soil pH"]["text_shortened"] is True and len(rows["Understanding soil pH"]["description"]) <= 300


def test_list_page_totals():
    t = run("list_content", {"limit": 100})["note"]["page_totals"]
    assert (t["items"], t["views"], t["likes"], t["expired"], t["most_viewed"]) == (10, 3330, 332, 1, "Drip irrigation in 5 minutes")
    assert t["by_type"] == {"BLOG": 3, "ARTICLE": 2, "VIDEO": 2, "ADVISORY": 2, "ANNOUNCE": 1} and "this page" in t["scope"]


def test_list_takes_category_and_language_by_name():
    out, seen = recorded("list_content", {"category": "crop", "language": "hindi"})
    q = seen[-1].url.params
    assert q["category_id"] == F.CATEGORIES[0]["category_id"] and q["language_id"] == "HI" and out["data"] == []
    out = run("list_content", {"language": "telugu"})
    assert sorted(T(out)) == ["Drip irrigation in 5 minutes", "Rabi planning"]


def test_list_says_which_names_exist_when_a_name_is_wrong():
    bad = run("list_content", {"category": "cooking"})
    assert bad["ok"] is False and "Crop care, Market news, Soil health" in bad["error"]


def test_list_sorts_and_filters_by_type_in_the_backend():
    out = run("list_content", {"sort_by": "view_count", "limit": 3})
    assert [r["view_count"] for r in out["data"]] == [1200, 800, 500]
    assert sorted(T(run("list_content", {"content_type_id": "VIDEO"}))) == ["Applying urea correctly", "Drip irrigation in 5 minutes"]


# =================================== get_content_item ===================================
def test_detail_flattens_the_blocks_and_drops_links():
    d = run("get_content_item", {"content_id": F.CONTENT[2]["content_id"]})["data"]
    assert (d["key_takeaway"], d["reading_time_minutes"], d["overview"]) == ("Test the soil", 6, [{"name": "Season", "value": "Kharif"}])
    assert d["document_list"] == [{"file_name": "guide.pdf", "file_size_kb": 120}] and d["document_count"] == 1
    assert "storage.example" not in json.dumps(d) and "image_url" not in d and "documents" not in d
    video = run("get_content_item", {"content_id": F.CONTENT[3]["content_id"]})["data"]
    assert (video["duration_seconds"], video["duration_minutes"], video["has_video"]) == (300, 5.0, True) and "video_url" not in json.dumps(video)
    blog = run("get_content_item", {"content_id": F.CONTENT[0]["content_id"]})["data"]
    assert blog["faq_list"] == [{"question": "When to apply?", "answer": "Early morning."}] and blog["crop_category"] == "Cereal"


def test_detail_cuts_a_long_description_and_says_so():
    out = run("get_content_item", {"content_id": F.CONTENT[2]["content_id"]})
    assert out["data"]["text_shortened"] is False                                 # about 600 characters: under the 2,000 limit
    long = dict(F.CONTENT[2], description="word " * 1000)
    out = run("get_content_item", {"content_id": long["content_id"]}, handler=lambda r: httpx.Response(200, json={"data": long}))
    assert len(out["data"]["description"]) <= 2000 and out["data"]["text_shortened"] and "cut to 2000" in out["note"]["text"]


def test_detail_of_an_unknown_item_is_a_clear_error():
    assert run("get_content_item", {"content_id": "nope"})["ok"] is False


# =================================== lookups ===================================
def test_lookups_keep_ids_and_names_and_count():
    cats = run("list_content_categories")
    assert cats["data"][0] == {"category_id": F.CATEGORIES[0]["category_id"], "name": "Crop care"} and cats["note"]["count"] == 3
    assert run("list_content_languages")["note"]["count"] == 3
    seg = run("list_content_segments")
    assert seg["data"] == [{"segment_id": F.SEGMENTS[0]["segment_id"], "name": "Large farmers"}]
    assert run("list_faq_categories")["data"][0] == {"category_id": "ORDERS", "category_name": "Orders"}


# =================================== get_content_totals ===================================
def test_totals():
    d = run("get_content_totals")["data"]
    assert d["content"] == {"count": 10, "expired": 1, "expiring_in_30_days": 2, "inactive": 1}
    assert d["reach"]["views"] == 3330 and d["reach"]["likes"] == 332 and d["reach"]["avg_views_per_item"] == 333.0
    assert d["by_type"]["VIDEO"] == 2 and d["views_by_type"]["VIDEO"] == 1300 and d["by_status"] == {"PUBLISHED": 9, "CREATED": 1}
    assert d["by_category"]["Crop care"] == 5 and d["by_category"]["No category"] == 1 and d["by_language"]["English"] == 5
    assert d["most_viewed"][0] == {"title": "Drip irrigation in 5 minutes", "type": "VIDEO", "views": 1200, "likes": 150}
    assert d["never_viewed"] == 2 and d["top_tags"]["pest"] == 2
    assert {"month": "2026-11", "items": 7} in d["by_month"]


def test_totals_for_a_type_and_a_period_with_comparison():
    d = run("get_content_totals", {"content_type_id": "BLOG"})["data"]
    assert d["content"]["count"] == 3 and d["reach"]["views"] == 950
    out = run("get_content_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    c = out["data"]["compare"]
    assert out["data"]["content"]["count"] == 7 and c["published"] == {"now": 7, "before": 1, "change_pct": 600.0}
    assert out["note"]["scan"]["complete"] is True


def test_totals_change_is_empty_when_the_earlier_period_is_empty_and_both_dates_are_needed():
    c = run("get_content_totals", {"date_from": "2026-11-01", "compare_from": "2025-01-01", "compare_to": "2025-01-31"})["data"]["compare"]
    assert c["views"]["change_pct"] is None
    assert run("get_content_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_with_no_content_do_not_divide_by_zero():
    d = run("get_content_totals", handler=lambda r: httpx.Response(200, json={"data": [], "total": 0}))["data"]
    assert d["content"]["count"] == 0 and d["reach"]["avg_views_per_item"] is None and d["most_viewed"] == []


# =================================== FAQs ===================================
def test_faq_list_keeps_the_answer_short_and_names_the_category():
    out, seen = recorded("list_faqs")
    assert seen[-1].url.params["limit"] == "25"
    rows = {r["question"]: r for r in out["data"]}
    assert rows["How do I track my order?"]["category_name"] == "Orders" and rows["How do I track my order?"]["days_since_published"] == 11
    long = rows["When is payment due?"]
    assert long["text_shortened"] is True and len(long["answer"]) <= 300 and long["answer_length"] == len("Within 30 days of the invoice. " * 15)
    assert out["note"]["page_totals"]["by_category"]["Payments"] == 2 and out["note"]["page_totals"]["by_status"] == {"PUBLISHED": 4, "CREATED": 1}


def test_faq_list_takes_a_category_by_name_and_says_which_exist_when_wrong():
    out, seen = recorded("list_faqs", {"faq_category": "payments"})
    assert seen[-1].url.params["faq_category_id"] == "PAYMENTS" and len(out["data"]) == 2
    assert "Orders, Products" in run("list_faqs", {"faq_category": "tax"})["error"]


def test_faq_answers_have_phone_numbers_masked():
    out = run("list_faqs", {"search": "track"})
    assert "9876543210" not in json.dumps(out) and "3210" in out["data"][0]["answer"]


def test_faq_detail_has_the_full_answer():
    d = run("get_faq", {"faq_id": F.FAQS[1]["faq_id"]})["data"]
    assert d["category_name"] == "Payments" and d["text_shortened"] is False and d["answer_length"] == len(F.FAQS[1]["answer"])
    assert "created_by" not in d and "published_by" not in d and "updated_by" not in d
    assert run("get_faq", {"faq_id": "nope"})["ok"] is False

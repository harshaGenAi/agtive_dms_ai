"""FPO content and support tools, checked against plain code over the made-up data in fpo_content_support_fixture.py."""
import json
from collections import Counter
from datetime import date, datetime, timezone
from unittest import mock

import httpx

from tests.fixtures.fpo import content_support as fx
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

FPO = UserContext(token="t", user_id="user-fpo", org_id="user-fpo", org_type="FPO", allowed_modules=set())
NOW = datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)
TOOLS = ("list_fpo_content", "get_fpo_content_item", "get_my_fpo_ticket_dashboard", "list_my_fpo_tickets", "get_my_fpo_ticket",
         "get_my_fpo_ticket_totals", "get_fpo_support_contact")
PRIVATE = (fx.PHONE, fx.EMAIL, "ABCDE1234F", "98765", "help@example.com", "author-secret", "https://store", "slug-")


def run(tool, args=None, backend=None, ctx=FPO):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY), mock.patch.object(order_metrics, "_now", return_value=NOW):
        text = invoke(tool, args or {}, backend, ctx).content
    out = json.loads(text)
    out["_calls"], out["_text"] = backend.calls, text
    return out


def keys(obj, found=None):
    found = set() if found is None else found
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            keys(v, found)
    elif isinstance(obj, list):
        for v in obj:
            keys(v, found)
    return found


def age(stamp):
    return (fx.TODAY - date.fromisoformat(stamp[:10])).days


def is_open(t):
    return t["status_id"] not in ("IS05", "IS06")


def test_tools_are_fpo_only():
    for name in TOOLS:
        assert BY_NAME[name].metadata["roles"] == ["fpo", "FPO".lower()] or "fpo" in BY_NAME[name].metadata["roles"]
        assert BY_NAME[name].metadata["portals"] == ["FPO"]


# ---- content -------------------------------------------------------------------------------------

def test_content_list_is_slim_readable_and_counted():
    out = run("list_fpo_content")
    assert out["_calls"][0][1]["limit"] == "25" and out["_calls"][0][1]["sort_by"] == "published_at"
    rows = {r["content_id"]: r for r in out["data"]}
    assert rows["c1"]["description"] == "Short text" and rows["c1"]["days_since_published"] == age("2026-11-20")
    assert rows["c1"]["crop_names"] == ["Paddy"] and "98765" not in rows["c1"]["key_takeaway"]
    assert rows["c3"]["duration_minutes"] == 4.5 and rows["c3"]["has_video"] is True
    assert out["note"]["page_totals"]["by_type"] == {"ADVISORY": 1, "BLOG": 1, "VIDEO": 1} and out["note"]["rows_total"] == 3
    for s in PRIVATE:
        assert s not in out["_text"], s
    assert not keys(out["data"]) & {"image_url", "slug", "meta_title", "author_id", "is_liked_by_me", "share_count"}


def test_content_filters_and_sort_reach_the_backend():
    out = run("list_fpo_content", {"content_type_id": "VIDEO", "lang": "hi", "sort_by": "view_count", "category_id": "cat-1"})
    assert [r["content_id"] for r in out["data"]] == ["c3"]
    q = out["_calls"][0][1]
    assert q["lang"] == "hi" and q["sort_by"] == "view_count" and q["category_id"] == "cat-1"


def test_content_item_is_plain_text():
    out = run("get_fpo_content_item", {"content_id": "c1"})
    d = out["data"]
    assert d["text"].startswith("Stem borer\nSpray chlorantraniliprole") and "<" not in d["text"] and "alert" not in d["text"]
    assert d["faq_count"] == 1 and d["document_count"] == 1 and d["documents"] == [{"file_name": "guide.pdf", "file_size_kb": 120}]
    for s in PRIVATE:
        assert s not in out["_text"], s


# ---- tickets -------------------------------------------------------------------------------------

def test_ticket_dashboard_adds_the_two_missing_statuses():
    d = run("get_my_fpo_ticket_dashboard")["data"]
    rows = fx.TICKETS
    assert d["total"] == len(rows) == 130 and d["pending_customer"] == 0 and d["reopened"] == 1
    assert d["unresolved"] == sum(is_open(t) for t in rows) and d["split_check"] is True
    assert d["open"] == 1 and d["closed"] == 125


def test_ticket_dashboard_survives_a_backend_error():
    out = run("get_my_fpo_ticket_dashboard", backend=fx.Backend(broken_dashboard=True))
    assert out["ok"] is False


def test_ticket_list_has_names_and_no_personal_fields():
    out = run("list_my_fpo_tickets")
    assert out["_calls"][-1][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    assert not keys(out["data"]) & {"raised_by_name", "raised_by_code", "raised_by_user_name", "raised_by_org_id", "assigned_user_name",
                                    "description", "comments", "attachment_url", "freescout_conversation_id", "assigned_org_id"}
    for s in PRIVATE:
        assert s not in out["_text"], s
    by = {t["ticket_number"]: t for t in out["data"]}
    assert by["SUP-0001"]["age_days"] == 12 and by["SUP-0001"]["category"] == "Payments" and by["SUP-0001"]["priority"] == "High"
    assert by["SUP-0004"]["assigned_role"] == "PARTNER" and by["SUP-0004"]["assigned_name"] == "Agri Partner Ltd"
    assert by["SUP-0003"]["days_to_resolve"] == 3 and by["SUP-0003"]["is_open"] is False and by["SUP-0002"]["escalation_count"] == 1


def test_ticket_filters_by_name_and_open_only_read_every_page():
    resolved = run("list_my_fpo_tickets", {"status": "resolved"})
    assert [t["ticket_number"] for t in resolved["data"]] == ["SUP-0003"]
    bad = run("list_my_fpo_tickets", {"status": "Bogus"})
    assert bad["ok"] is False and "Open" in bad["error"]
    openish = run("list_my_fpo_tickets", {"open_only": True, "limit": 100})
    want = sorted(t["ticket_number"] for t in fx.TICKETS if is_open(t))
    assert sorted(t["ticket_number"] for t in openish["data"]) == want and openish["note"]["rows_total"] == len(want)
    assert openish["note"]["scan"]["complete"] is True and openish["note"]["scan"]["tickets_read"] == 130
    old = run("list_my_fpo_tickets", {"older_than_days": 7})
    assert sorted(t["ticket_number"] for t in old["data"]) == sorted(t["ticket_number"] for t in fx.TICKETS
                                                                      if is_open(t) and age(t["created_at"]) > 7)


def test_ticket_totals_cover_every_page_and_match_plain_counts():
    out = run("get_my_fpo_ticket_totals")
    d, rows = out["data"], fx.TICKETS
    assert d["tickets"]["count"] == 130 and d["tickets"]["open"] == sum(is_open(t) for t in rows)
    assert d["tickets"]["resolved_or_closed"] == sum(not is_open(t) for t in rows)
    assert d["open"]["unassigned"] == 1 and d["open"]["older_than_7_days"] == sum(is_open(t) and age(t["created_at"]) > 7 for t in rows)
    assert d["open"]["oldest"]["ticket_number"] == "SUP-0005"
    cats = Counter({"CAT01": "Orders", "CAT02": "Payments"}[t["category_id"]] for t in rows)
    assert d["by_category"] == dict(cats)
    assert "top_raisers" not in d and "open_by_assignee" not in d
    assert out["note"]["scan"]["tickets_read"] == 130 and out["note"]["scan"]["complete"] is True
    assert run("get_my_fpo_ticket_totals", {"category": "payments"})["data"]["tickets"]["count"] == cats["Payments"]
    window = run("get_my_fpo_ticket_totals", {"date_from": fx.day(30), "date_to": fx.day(0)})["data"]["tickets"]["count"]
    assert window == sum(age(t["created_at"]) <= 30 for t in rows)


def test_totals_say_when_the_page_cap_is_hit():
    many = fx.make_tickets(extra=2200)        # more than the scan cap
    out = run("get_my_fpo_ticket_totals", backend=fx.Backend(tickets=many))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and "partial" in scan["warning"] and scan["tickets_matching"] == len(many)


def test_ticket_detail_masks_text_and_names():
    out = run("get_my_fpo_ticket", {"ticket_id": "t-2"})
    d = out["data"]
    for s in PRIVATE:
        assert s not in out["_text"], s
    assert d["comment_count"] == 1 and d["last_comment_by"] == "PARTNER" and d["first_response_hours"] is not None
    assert not keys(d) & {"commented_by_user_name", "raised_by_name", "can_edit", "assigned_user_name"}


def test_support_contact_is_the_company_line_only():
    c = run("get_fpo_support_contact")["data"]
    assert c["customer_care_number"] == "1800-120-4567" and c["open_now"] is True and c["today_hours"] == "9:00 AM - 6:00 PM"
    assert c["support_email"] == "support@agripurchase.in"


# ---- never raise ----------------------------------------------------------------------------------

def test_odd_replies_never_raise():
    for name in TOOLS:
        args = {"content_id": "c1"} if "content_item" in name else {"ticket_id": "t-1"} if name == "get_my_fpo_ticket" else {}
        for body in ([], None, "text", {"data": None}, {"data": [1, "x"]}, {"data": {"total": "x"}}):
            def backend(request, body=body):
                return httpx.Response(200, json=body)
            out = json.loads(invoke(name, args, backend, FPO).content)
            assert isinstance(out, dict), (name, body)
        out = json.loads(invoke(name, args, lambda r: httpx.Response(500, json={}), FPO).content)
        assert out["ok"] is False

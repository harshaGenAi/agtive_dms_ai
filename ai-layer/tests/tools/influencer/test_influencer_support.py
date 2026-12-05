"""Influencer support tools, checked against plain code over the made-up data in influencer_support_fixture.py."""
import json
from collections import Counter
from datetime import date, datetime, timezone
from unittest import mock

import httpx

from tests.fixtures.influencer import support as fx
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

INF = UserContext(token="t", user_id="user-inf", org_id=None, org_type="INFLUENCER", allowed_modules=set())
NOW = datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)
TOOLS = ("get_influencer_ticket_dashboard", "get_influencer_ticket_lookups", "list_influencer_tickets", "get_influencer_ticket",
         "get_influencer_ticket_totals", "get_influencer_support_contact")
PRIVATE = (fx.PHONE, fx.EMAIL, "ABCDE1234F", "98765", "help@example.com", "Ravi", "INF001", "user-inf", "Desk")


def run(tool, args=None, backend=None, ctx=INF):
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


def is_open(t):
    return t["status_id"] not in ("IS05", "IS06")


def age(created):
    return (fx.TODAY - date.fromisoformat(created[:10])).days


def test_dashboard_adds_the_two_missing_statuses():
    d = run("get_influencer_ticket_dashboard")["data"]
    rows = fx.TICKETS
    assert d["total"] == len(rows) == 130 and d["reopened"] == 1 and d["pending_customer"] == 0
    assert d["unresolved"] == sum(is_open(t) for t in rows) and d["split_check"] is True
    assert run("get_influencer_ticket_dashboard", backend=fx.Backend(broken_dashboard=True))["ok"] is False


def test_list_has_names_and_no_personal_fields():
    out = run("list_influencer_tickets")
    assert out["_calls"][-1][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    assert not keys(out["data"]) & {"raised_by_name", "raised_by_code", "raised_by_user_name", "raised_by_org_id", "assigned_user_name",
                                    "description", "comments", "attachment_url", "freescout_conversation_id", "assigned_org_id"}
    for s in PRIVATE:
        assert s not in out["_text"], s
    by = {t["ticket_number"]: t for t in out["data"]}
    assert by["SUP-0001"]["age_days"] == 12 and by["SUP-0001"]["category"] == "Payments" and by["SUP-0001"]["priority"] == "High"
    assert by["SUP-0004"]["assigned_role"] == "RETAILER" and by["SUP-0004"]["assigned_name"] == "Kisan Agro Shop"
    assert by["SUP-0003"]["days_to_resolve"] == 3 and by["SUP-0002"]["escalation_count"] == 1


def test_filters_by_name_and_open_only_read_every_page():
    assert [t["ticket_number"] for t in run("list_influencer_tickets", {"status": "resolved"})["data"]] == ["SUP-0003"]
    bad = run("list_influencer_tickets", {"status": "Bogus"})
    assert bad["ok"] is False and "Open" in bad["error"]
    openish = run("list_influencer_tickets", {"open_only": True, "limit": 100})
    want = sorted(t["ticket_number"] for t in fx.TICKETS if is_open(t))
    assert sorted(t["ticket_number"] for t in openish["data"]) == want and openish["note"]["rows_total"] == len(want)
    assert openish["note"]["scan"]["complete"] is True and openish["note"]["scan"]["tickets_read"] == 130
    old = run("list_influencer_tickets", {"older_than_days": 7})
    assert sorted(t["ticket_number"] for t in old["data"]) == sorted(
        t["ticket_number"] for t in fx.TICKETS if is_open(t) and age(t["created_at"]) > 7)


def test_totals_cover_every_page_and_match_plain_counts():
    out = run("get_influencer_ticket_totals")
    d, rows = out["data"], fx.TICKETS
    assert d["tickets"]["count"] == 130 and d["tickets"]["open"] == sum(is_open(t) for t in rows)
    assert d["tickets"]["resolved_or_closed"] == sum(not is_open(t) for t in rows)
    assert d["open"]["unassigned"] == 1 and d["open"]["oldest"]["ticket_number"] == "SUP-0005"
    cats = Counter({"CAT01": "Orders", "CAT02": "Payments"}[t["category_id"]] for t in rows)
    assert d["by_category"] == dict(cats)
    assert "top_raisers" not in d and "open_by_assignee" not in d
    for s in PRIVATE:
        assert s not in out["_text"], s
    assert out["note"]["scan"]["tickets_read"] == 130 and out["note"]["scan"]["complete"] is True
    assert run("get_influencer_ticket_totals", {"category": "payments"})["data"]["tickets"]["count"] == cats["Payments"]
    window = run("get_influencer_ticket_totals", {"date_from": fx.day(30), "date_to": fx.day(0)})["data"]["tickets"]["count"]
    assert window == sum(age(t["created_at"]) <= 30 for t in rows)


def test_totals_say_when_the_page_cap_is_hit():
    out = run("get_influencer_ticket_totals", backend=fx.Backend(tickets=fx.make_tickets(extra=2200)))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and "partial" in scan["warning"]


def test_detail_masks_text_and_names():
    out = run("get_influencer_ticket", {"ticket_id": "t-2"})
    for s in PRIVATE:
        assert s not in out["_text"], s
    d = out["data"]
    assert d["comment_count"] == 1 and d["last_comment_by"] == "PARTNER" and d["first_response_hours"] is not None
    assert not keys(d) & {"commented_by_user_name", "raised_by_name", "can_edit", "assigned_user_name"}


def test_contact_is_the_company_line_only():
    c = run("get_influencer_support_contact")["data"]
    assert c["customer_care_number"] == "1800-120-4567" and c["open_now"] is True and c["support_email"] == "support@agripurchase.in"


def test_odd_replies_never_raise():
    for name in TOOLS:
        args = {"ticket_id": "t-1"} if name == "get_influencer_ticket" else {}
        for body in ([], None, "text", {"data": None}, {"data": [1, "x"]}, {"data": {"total": "x"}}):
            def backend(request, body=body):
                return httpx.Response(200, json=body)
            assert isinstance(json.loads(invoke(name, args, backend, INF).content), dict), (name, body)
        assert json.loads(invoke(name, args, lambda r: httpx.Response(500, json={}), INF).content)["ok"] is False

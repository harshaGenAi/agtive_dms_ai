"""Influencer notification tools, checked against plain code on made-up data (tests/influencer_notifications_fixture.py)."""
import json
from collections import Counter
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.influencer import notifications as fx
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

INF = UserContext(token="t", user_id="user-inf", org_id=None, org_type="INFLUENCER", allowed_modules=set())
TOOLS = ("list_influencer_notifications", "get_influencer_unread_notification_count", "list_influencer_all_notifications",
         "get_influencer_notification_totals")


def run(tool, args=None, backend=None):
    backend = backend or fx.make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or {}, backend, INF).content
    return json.loads(text), text, backend


def age(n):
    return (fx.TODAY - date.fromisoformat(n["created_at"][:10])).days


def test_all_tools_are_influencer_tools():
    for name in TOOLS:
        assert BY_NAME[name].metadata["portals"] == ["INFLUENCER"] and BY_NAME[name].metadata["roles"] == ["influencer"]


def test_own_list_asks_for_25_renames_body_masks_text_and_drops_ids():
    out, text, backend = run("list_influencer_notifications")
    assert backend.seen[0][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    first = out["data"][0]
    assert first["message"] and "body" not in first and first["age_days"] == age(fx.OWN[0]) and first["created_on"] == fx.OWN[0]["created_at"][:10]
    for gone in (fx.PHONE, fx.EMAIL, "notification_id", "reference_id", "reference_type", "ref-", "n-1", "9876"):
        assert gone not in text, gone
    assert "get_influencer_notification_totals" in text
    page = out["note"]["page_totals"]
    assert page["shown"] == 25 and page["unread"] == sum(not n["is_read"] for n in fx.OWN[:25])
    assert page["by_source"]["PAYOUT"]["shown"] == sum(n["source"] == "PAYOUT" for n in fx.OWN[:25])


def test_own_list_filters_go_to_the_backend():
    out, _, backend = run("list_influencer_notifications", {"source": "PAYOUT", "is_read": False, "limit": 100})
    assert backend.seen[0][0].endswith("/influencer/notifications/") and backend.seen[0][1]["source"] == "PAYOUT" and backend.seen[0][1]["is_read"] == "false"
    assert out["note"]["rows_total"] == sum(n["source"] == "PAYOUT" and not n["is_read"] for n in fx.OWN)


def test_unread_count_is_one_number():
    out, _, backend = run("get_influencer_unread_notification_count")
    assert out["data"] == {"unread_count": sum(not n["is_read"] for n in fx.OWN)} and backend.seen[0][0].endswith("/influencer/notifications/unread-count")


def test_all_feed_masks_text_and_keeps_type():
    out, text, backend = run("list_influencer_all_notifications", {"source": "ACTIVITY"})
    assert backend.seen[0][0].endswith("/api/v1/notifications/") or backend.seen[0][0].endswith("/notifications/")
    assert out["note"]["rows_total"] == sum(n["source"] == "ACTIVITY" for n in fx.ALL) and fx.PHONE not in text
    every, text, _ = run("list_influencer_all_notifications", {"limit": 100})
    assert every["data"][0]["type"] and fx.PHONE not in text and "u-" not in text and "***" in text


def test_own_totals_read_every_page_and_match_plain_counts():
    out, _, backend = run("get_influencer_notification_totals")
    d, rows = out["data"], fx.OWN
    assert d["feed"] == "own" and d["notifications"] == 130 and d["unread"] == sum(not n["is_read"] for n in rows) and d["read"] == 130 - d["unread"]
    assert d["unread_by_source"] == dict(sorted(Counter(n["source"] for n in rows if not n["is_read"]).items()))
    assert d["by_source"]["PAYOUT"] == {"total": sum(n["source"] == "PAYOUT" for n in rows), "unread": sum(n["source"] == "PAYOUT" and not n["is_read"] for n in rows)}
    assert d["oldest_unread_days"] == max(age(n) for n in rows if not n["is_read"]) and d["newest_days_ago"] == min(age(n) for n in rows)
    assert d["received_last_7_days"] == sum(age(n) <= 7 for n in rows) and d["received_today"] == sum(age(n) == 0 for n in rows)
    assert d["unread_pct"] == round(d["unread"] * 100 / 130, 1) and "by_type" not in d
    assert d["unread_count_backend"] == d["unread"] and d["unread_matches"] is True
    assert out["note"]["scan"] == {"notifications_read": 130, "notifications_matching": 130, "complete": True}
    assert len([c for c in backend.seen if c[0].endswith("/influencer/notifications/")]) == 2


def test_totals_for_a_source_and_a_period():
    only, _, backend = run("get_influencer_notification_totals", {"source": "payout"})
    want = [n for n in fx.OWN if n["source"] == "PAYOUT"]
    assert backend.seen[0][1]["source"] == "PAYOUT" and only["data"]["notifications"] == len(want) and only["data"]["unread_matches"] is None
    week, _, _ = run("get_influencer_notification_totals", {"date_from": "2026-11-27", "date_to": "2026-12-04"})
    assert week["data"]["notifications"] == sum("2026-11-27" <= n["created_at"][:10] <= "2026-12-04" for n in fx.OWN)
    assert "unread_count_backend" not in week["data"]


def test_all_feed_totals_group_by_type():
    out, _, backend = run("get_influencer_notification_totals", {"feed": "all"})
    d = out["data"]
    assert d["feed"] == "all" and d["notifications"] == 60 and d["unread"] == sum(not n["is_read"] for n in fx.ALL)
    assert d["by_type"] and sum(d["by_type"].values()) <= 60 and d["unread_matches"] is True
    assert all(not c[0].endswith("/influencer/notifications/") for c in backend.seen)


def test_odd_shapes_do_not_raise():
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"data": "x"}, "total": "n"}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            for args in ({}, {"feed": "all"}) if tool == "get_influencer_notification_totals" else ({},):
                assert "ok" in json.loads(invoke(tool, args, handler, INF).content), tool
    for tool in TOOLS:
        assert json.loads(invoke(tool, {}, lambda r: httpx.Response(500), INF).content)["ok"] is False

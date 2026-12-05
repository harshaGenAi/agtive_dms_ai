"""The sub-dealer dashboard tools (SDL001): bought-not-sold naming, previous values, receivables from retailers, indent waits, attention list,
product trends and the notification tools.

Expected values are worked out here from the made-up payloads in plain code, not copied from the tool's output.
"""
import json
import re
from datetime import date, timedelta
from unittest import mock

import httpx

from tests.fixtures.sub_dealer import dashboard as F
from tests.helpers import BASE_PATH, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u9", org_id="SDL00007", org_type="SUB_DEALER", role="Sub-Dealer Admin", allowed_modules={"SDL001"})
PHONE = re.compile(r"\d{5}\s?\d{5}")


def run(tool, args=None, payload=None, handler=None):
    seen = []

    def backend(request):
        seen.append(request)
        if handler:
            return handler(request)
        return httpx.Response(200, json={"data": json.loads(json.dumps(payload))})

    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        out = json.loads(invoke(tool, args or {}, backend, CTX).content)
    return out, seen


# =================================== dashboard ===================================
def test_own_id_from_login_and_the_filters_go_through():
    out, seen = run("get_sub_dealer_dashboard", {"period": 90, "child_id": "RT1", "state": "MH", "territory_id": 4, "indent_limit": 20}, F.OVERVIEW)
    assert seen[0].url.path == BASE_PATH + "/dealers/SDL00007/dashboard-overview"
    assert dict(seen[0].url.params) == {"period": "90", "child_id": "RT1", "state": "MH", "territory_id": "4", "indent_limit": "20"}
    assert out["data"]["window"]["period_days"] == 90 and out["data"]["window"]["group_by"] == "week"


def test_org_id_typed_by_the_model_is_ignored():
    _, seen = run("get_sub_dealer_dashboard", {"org_id": "SDL99999"}, F.OVERVIEW)
    assert seen[0].url.path == BASE_PATH + "/dealers/SDL00007/dashboard-overview"


def test_bought_not_sold_with_previous_values_and_trend():
    d = run("get_sub_dealer_dashboard", payload=F.OVERVIEW)[0]["data"]
    assert "total_sales" not in json.dumps(d) and "sales_value" not in json.dumps(d)
    bv = d["kpis"]["bought_value"]
    assert bv["value"] == 120000 and bv["previous_value"] == 100000 and bv["change_value"] == 20000
    bo = d["kpis"]["bought_orders"]
    assert bo["value"] == 12 and bo["previous_value"] == 15 and bo["change_value"] == -3
    t = d["trend_totals"]
    assert t["bought_value"] == 120000 and t["orders"] == 12 and t["avg_order_value"] == 10000 and t["empty_buckets"] == 1
    assert t["best_bucket"] == {"bucket": "2026-11-16", "bought_value": 60000}
    assert t["latest_vs_previous_bucket_pct"] == round((10000 - 30000) * 100 / 30000, 1)
    assert d["window"]["from_date"] == (F.TODAY - timedelta(days=30)).isoformat()


def test_receivables_are_what_retailers_owe_and_split_by_lateness():
    d = run("get_sub_dealer_dashboard", payload=F.OVERVIEW)[0]["data"]
    r = d["receivables"]
    assert r["total_outstanding"] == 50000 and r["not_due"] == 10000 and r["past_due"] == 40000 and r["past_due_pct"] == 80.0
    assert r["more_than_30_days_late"] == 12000 + 8000 + 5000 and r["more_than_60_days_late"] == 8000 + 5000
    assert r["largest_past_due_bucket"] == {"label": "0-30", "amount": 15000} and r["split_check"] is True
    assert d["kpis"]["outstanding_receivable"]["avg_per_invoice"] == 12500.0


def test_pending_retailer_indents_with_waits():
    d = run("get_sub_dealer_dashboard", payload=F.OVERVIEW)[0]["data"]
    s = d["pending_indents_summary"]
    assert s["total_pending"] == 7 and s["shown"] == 2 and s["more_not_shown"] == 5 and s["value_shown"] == 10000
    assert s["oldest_shown_days"] == (F.TODAY - date(2026, 11, 20)).days == 10
    first = d["pending_indents_list"][0]
    assert first["from"] == "Kisan Retail" and first["days_waiting"] == 10 and first["total_qty"] == 40


def test_stock_shares_and_attention_list():
    d = run("get_sub_dealer_dashboard", payload=F.OVERVIEW)[0]["data"]
    assert d["stock"]["healthy_pct"] == 70.0 and d["stock"]["at_risk_pct"] == 30.0 and d["kpis"]["low_stock_items"] == 3
    assert d["attention"] == ["2 SKUs out of stock", "4 SKUs low on stock", "13,000.00 owed by retailers is more than 60 days late",
                              "7 retailer indents wait for your decision (the oldest shown has waited 10 days)"]


def test_attention_flags_a_fall_in_purchases():
    payload = json.loads(json.dumps(F.OVERVIEW))
    payload["kpis"]["total_sales"]["change_pct"] = -30.0
    d = run("get_sub_dealer_dashboard", payload=payload)[0]["data"]
    assert d["attention"][-1] == "purchases down 30.0% on the window before"


def test_definitions_name_the_sub_dealer_not_the_dealer():
    note = run("get_sub_dealer_dashboard", payload=F.OVERVIEW)[0]["note"]["definitions"]
    text = json.dumps(note)
    assert "sub-dealer" in text and "its retailers" in text and "partner" not in text and "get_my_order_totals" not in text


def test_dashboard_has_no_contacts_or_ids():
    payload = json.loads(json.dumps(F.OVERVIEW))
    payload["pending_indents"]["items"][0]["mobile"] = "9876543210"
    text = json.dumps(run("get_sub_dealer_dashboard", payload=payload)[0])
    assert "9876543210" not in text and "mobile" not in text


# =================================== performance ===================================
def test_performance_is_purchases_with_lifetime_chart_and_trends():
    out, seen = run("get_sub_dealer_performance", {"period": 90}, F.PERFORMANCE)
    assert seen[0].url.path == BASE_PATH + "/dealers/SDL00007/performance" and dict(seen[0].url.params) == {"period": "90"}
    d = out["data"]
    assert d["lifetime"] == {"total_bought_value": 900000, "indents_raised": 12, "deliveries_today": 1}
    assert d["chart_totals"]["bought_value"] == 90000 and d["chart_totals"]["best_week"] == {"week": "2026-11-09", "bought_value": 50000}
    assert d["chart_totals"]["latest_vs_previous_week_pct"] == -80.0
    trends = {p["product_name"]: p for p in d["product_trends"]}
    assert trends["Urea"]["change_qty"] == 50 and trends["Urea"]["change_pct"] == 100.0 and trends["Urea"]["trend"] == "up"
    assert trends["Seed"]["trend"] == "new" and trends["Zinc"]["trend"] == "stopped" and trends["MOP"]["trend"] == "flat" and trends["DAP"]["trend"] == "down"
    s = d["product_trends_summary"]
    assert s["this_month_units"] == 160 and s["last_month_units"] == 180 and s["days_into_this_month"] == 30
    assert s["biggest_riser"] == {"product_name": "Urea", "change_qty": 50} and s["biggest_faller"] == {"product_name": "DAP", "change_qty": -60}
    assert "satisfaction" not in json.dumps(d) and "sub-dealer" in json.dumps(out["note"]["definitions"])


def test_odd_shapes_do_not_raise():
    for payload in ([], None, "text", {"kpis": None}, {"stock_health": []}, {"sales_chart": "x", "product_trends": [1, None]}, {"pending_indents": {"items": 3}}):
        for name in ("get_sub_dealer_dashboard", "get_sub_dealer_performance"):
            out, _ = run(name, payload=payload)
            assert isinstance(out, dict)


# =================================== notifications ===================================
def test_notification_list_masks_text_and_dates():
    out, seen = run("list_sub_dealer_notifications", {"source": "INDENT"}, handler=F.feed)
    assert dict(seen[0].url.params) == {"source": "INDENT", "skip": "0", "limit": "25"} or dict(seen[0].url.params)["limit"] == "25"
    text = json.dumps(out)
    assert not PHONE.search(text) and "a@b.com" not in text and "ABCDE1234F" not in text
    rows = out["data"]
    assert [r["age_days"] for r in rows] == [1, 10] and "notification_id" not in rows[0]
    assert out["note"]["page_totals"]["unread"] == 2 and out["note"]["rows_total"] == 2
    assert "get_sub_dealer_notification_totals" in out["note"]["page_totals"]["scope"]


def test_notification_totals_unread_by_source():
    out, _ = run("get_sub_dealer_notification_totals", handler=F.feed)
    d = out["data"]
    assert (d["notifications"], d["unread"], d["read"]) == (4, 3, 1) and d["unread_pct"] == 75.0
    assert d["unread_by_source"] == {"CAMPAIGN": 1, "INDENT": 2}
    assert d["by_source"]["INDENT"] == {"total": 2, "unread": 2}
    assert d["received_today"] == 1 and d["received_last_7_days"] == 2 and d["oldest_unread_days"] == 10
    assert d["unread_count_backend"] == 3 and d["unread_matches"] is True and out["note"]["scan"]["complete"] is True


def test_notification_totals_date_filter_source_and_every_page():
    out, _ = run("get_sub_dealer_notification_totals", {"date_from": "2026-11-25"}, handler=F.feed)
    assert out["data"]["notifications"] == 2 and "unread_count_backend" not in out["data"]
    out, _ = run("get_sub_dealer_notification_totals", {"source": "INDENT"}, handler=F.feed)
    assert out["data"]["notifications"] == 2 and out["data"]["unread_matches"] is None
    many = [{**F.NOTIFS[1], "notification_id": f"x{i}", "is_read": i % 4 != 0} for i in range(250)]

    def handler(request):
        if request.url.path.endswith("/unread-count"):
            return httpx.Response(200, json={"data": {"unread_count": 63}})
        q = dict(request.url.params)
        lo = int(q.get("skip", 0))
        return httpx.Response(200, json={"data": many[lo:lo + int(q.get("limit", 10))], "total": len(many)})

    out, _ = run("get_sub_dealer_notification_totals", handler=handler)
    assert out["data"]["notifications"] == 250 and out["data"]["unread"] == 63 and out["data"]["unread_matches"] is True
    assert out["note"]["scan"] == {"notifications_read": 250, "notifications_matching": 250, "complete": True}


def test_notification_odd_shapes_do_not_raise():
    for payload in ([], None, "text", {"data": "x"}, {"data": [1, None, {"created_at": 5}]}):
        for name in ("list_sub_dealer_notifications", "get_sub_dealer_notification_totals"):
            out, _ = run(name, handler=lambda r, p=payload: httpx.Response(200, json=p))
            assert isinstance(out, dict)

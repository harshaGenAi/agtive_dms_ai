"""Influencer dashboard tools, checked against plain code over the made-up data in influencer_dashboard_fixture.py."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.influencer import dashboard as fx
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

INF = UserContext(token="t", user_id="u1", org_id=None, org_type="INFLUENCER", allowed_modules=set())
TOOLS = ("get_influencer_kpi_summary", "get_influencer_referral_funnel", "get_influencer_performance_trend",
         "get_influencer_top_campaigns", "get_influencer_top_territories", "get_influencer_farmer_report",
         "get_influencer_farmer_report_totals", "list_influencer_action_log", "get_influencer_action_totals",
         "get_influencer_action_detail")
ARGS = {"get_influencer_action_detail": {"reference_type": "order_attribution", "reference_id": "at-0"}}
PRIVATE = (fx.MOBILE, fx.PHONE_IN_NAME, "98765000", "fu-", "farmer_mobile", "farmer_user_id", "attribution_id", "commission_status_id")


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or {}, backend, INF).content
    out = json.loads(text)
    out["_text"], out["_calls"] = text, backend.calls
    return out


def clean(out):
    for s in PRIVATE:
        assert s not in out["_text"], s


def test_kpi_summary_works_back_the_previous_window_and_says_what_each_label_means():
    out = run("get_influencer_kpi_summary", {"period": "this_month"})
    d = out["data"]
    clean(out)
    assert d["window"] == {"period": "this_month", "date_from": "2026-12-01", "date_to": "2026-12-04"} and d["compare_available"] is True
    assert d["registrations"] == {"count": 12, "growth_pct": 20.0, "previous_count": 10, "change": 2}
    assert d["visits"]["previous_count"] == 16 and d["visits"]["change"] == -8 and d["referrals"]["previous_count"] is None
    assert d["total_earnings"]["amount"] == "4800.50" and d["total_earnings"]["previous_amount"] == 4364.09
    assert "currency" not in d["total_earnings"]
    assert d["average_earning_per_order"] == round(4800.5 / 16, 2) and d["average_earning_per_conversion"] == 480.05
    assert d["direct_orders"] == 6 and "campaigns the influencer joined" in d["meaning"]["referrals"]
    assert run("get_influencer_kpi_summary")["data"]["window"]["period"] == "all time"
    assert run("get_influencer_kpi_summary")["data"]["compare_available"] is False
    assert run("get_influencer_kpi_summary", {"date_from": "2026-11-01"})["data"]["window"]["date_to"] == "2026-12-04"


def test_funnel_flags_rates_over_100_and_the_weakest_step():
    d = run("get_influencer_referral_funnel", {"period": "today"})["data"]
    assert d["has_data"] is True and d["weakest_step"] == "visit_to_referral" and "100 percent" in d["rates_note"]
    assert d["funnel"] == {"visits": 8, "referrals": 3, "conversions": 10} and d["overall_conversion_rate"] == 125.0
    empty = {"funnel": {"visits": 0, "referrals": 0, "conversions": 0}, "overall_conversion_rate": None,
             "visit_to_referral_rate": None, "referral_to_conversion_rate": None}
    out = json.loads(invoke("get_influencer_referral_funnel", {}, lambda r: httpx.Response(200, json={"data": empty}), INF).content)
    assert out["data"]["has_data"] is False and out["data"]["weakest_step"] is None


def test_trend_totals_best_period_and_the_range_that_follows_the_granularity():
    out = run("get_influencer_performance_trend", {"granularity": "monthly"})
    d = out["data"]
    assert d["window"]["period"] == "this_month" and run("get_influencer_performance_trend")["data"]["window"]["period"] == "this_week"
    assert d["totals"] == {"orders": 16, "conversions": 10, "direct_orders": 6, "earnings": 4800.5}
    assert d["periods"] == 3 and d["active_periods"] == 2 and d["best_period"]["period_start"] == "2026-11-30"
    assert d["average_orders_per_period"] == round(16 / 3, 1) and d["data_points"][2]["direct_orders"] == 5
    given = run("get_influencer_performance_trend", {"date_from": "2026-11-01", "date_to": "2026-12-04"})["data"]["window"]
    assert given == {"period": "custom", "date_from": "2026-11-01", "date_to": "2026-12-04"}


def test_campaigns_and_territories_get_shares_and_default_to_25_rows():
    out = run("get_influencer_top_campaigns")
    d = out["data"]
    assert out["_calls"][-1][1]["limit"] == "25" and d["total_count"] == 5 and d["campaigns_shown"] == 2
    assert d["shown_totals"] == {"orders": 10, "earnings": 4000.0} and d["top_campaign"] == "Rabi Seeds"
    assert d["all_campaigns_shown"] is False and d["campaigns"][0]["earnings_share_pct"] == 75.0
    assert d["campaigns"][1]["earnings_per_order"] == 250.0 and "conversions" not in d["campaigns"][0]
    t = run("get_influencer_top_territories")
    td = t["data"]
    assert t["_calls"][-1][1]["limit"] == "25" and td["shown_orders"] == 16 and td["top_territory"] == "Nalgonda"
    assert td["unknown_orders"] == 3 and td["territories"][0]["share_of_shown_pct"] == 56.2


def test_farmer_report_page_has_no_phone_and_page_totals_only_for_the_page():
    out = run("get_influencer_farmer_report")
    clean(out)
    assert out["_calls"][-1][1]["page_size"] == "25" and len(out["data"]["items"]) == 25 and out["data"]["total"] == 130
    row = out["data"]["items"][0]
    assert set(row) == {"farmer_name", "order_count", "total_order_value", "total_commission", "last_order_date", "average_order_value",
                        "commission_pct_of_value", "days_since_last_order"}
    assert row["average_order_value"] == round(row["total_order_value"] / row["order_count"], 2)
    pt = out["note"]["page_totals"]
    assert pt["farmers"] == 25 and "this page only" in pt["note"]
    assert pt["orders"] == sum(r["order_count"] for r in out["data"]["items"])


def test_farmer_totals_read_every_page_and_match_plain_counts():
    out = run("get_influencer_farmer_report_totals", {"period": "this_month"})
    clean(out)
    d, rows = out["data"], fx.FARMERS
    assert out["note"]["scan"] == {"farmers_read": 130, "farmers_matching": 130, "complete": True}
    assert len([c for c in out["_calls"] if c[0].endswith("farmer-report")]) == 2 and out["_calls"][0][1]["period"] == "this_month"
    assert d["farmers"] == 130 and d["orders"] == sum(r["order_count"] for r in rows)
    assert d["order_value"] == round(sum(r["total_order_value"] for r in rows), 2)
    assert d["commission"] == round(sum(r["total_commission"] for r in rows), 2)
    assert d["repeat_farmers"] == sum(r["order_count"] > 1 for r in rows) and d["one_order_farmers"] == sum(r["order_count"] == 1 for r in rows)
    assert d["farmers_with_no_commission"] == sum(r["total_commission"] == 0 for r in rows) == 26
    assert d["quiet_farmers"] == {"over_30_days": 99, "over_60_days": 69, "over_90_days": 39} and d["last_order_on"] == fx.day(0)
    assert d["top_by_order_value"][0]["farmer_name"] == max(rows, key=lambda r: r["total_order_value"])["farmer_name"]
    assert len(d["top_by_orders"]) == 5 and set(d["top_by_orders"][0]) == {"farmer_name", "orders", "order_value", "commission"}


def test_farmer_totals_say_when_the_page_cap_is_hit():
    many = fx.make_farmers(2300)
    out = run("get_influencer_farmer_report_totals", backend=fx.Backend(farmers=many))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["farmers_read"] == 2000 and scan["farmers_matching"] == 2300 and "partial" in scan["warning"]


def test_action_log_splits_rupees_from_points_and_masks_names():
    out = run("list_influencer_action_log", {"source": "referral"})
    clean(out)
    rows = out["data"]["items"]
    assert out["_calls"][-1][1]["page_size"] == "25" and out["data"]["total"] == sum(a["source"] == "referral" for a in fx.ACTIONS)
    assert all(r["commission_rs"] is None and r["points"] is not None for r in rows) and "id" not in rows[0] and "commission_amount" not in rows[0]
    assert any(r["related_to"] == "Person 2 ******2233" for r in rows)
    orders = run("list_influencer_action_log", {"source": "order", "status": "approved"})["data"]["items"]
    assert orders and all(r["points"] is None and r["status"] == "approved" and r["commission_rs"] > 50 for r in orders)
    both = run("list_influencer_action_log")
    assert both["note"]["page_totals"]["actions"] == 25 and "this page only" in both["note"]["page_totals"]["note"]
    assert both["data"]["items"][0]["days_ago"] == 0 and both["data"]["items"][0]["reference_type"] == "order_attribution"


def test_action_totals_keep_rupees_and_points_apart_over_every_action():
    out = run("get_influencer_action_totals")
    clean(out)
    d, rows = out["data"], fx.ACTIONS
    assert out["note"]["scan"] == {"actions_read": 130, "actions_matching": 130, "complete": True}
    orders, refs = [a for a in rows if a["source"] == "order"], [a for a in rows if a["source"] == "referral"]
    assert d["actions"] == 130 and d["orders"] == len(orders) and d["referrals"] == len(refs)
    assert d["order_commission"]["total_rs"] == round(sum(a["commission_amount"] for a in orders), 2)
    for status, key in (("approved", "approved_rs"), ("pending", "pending_rs")):
        assert d["order_commission"][key] == round(sum(a["commission_amount"] for a in orders if a["status"] == status), 2)
    assert d["order_commission"]["by_status"]["rejected"]["count"] == sum(a["status"] == "rejected" for a in orders)
    assert d["referral_points"]["total"] == sum(a["commission_amount"] for a in refs)
    assert d["referral_points"]["released"] == sum(a["commission_amount"] for a in refs if a["status"] == "released")
    assert d["referral_points"]["pending"] == 0 and sum(m["actions"] for m in d["by_month"].values()) == 130
    assert d["latest_action_on"] == fx.day(0) and d["first_action_on"] == fx.day(129)
    only = run("get_influencer_action_totals", {"source": "order", "status": "pending"})["data"]
    assert only["referrals"] == 0 and only["order_commission"]["total_rs"] == only["order_commission"]["pending_rs"]


def test_action_detail_checks_the_commission_and_drops_the_phone():
    out = run("get_influencer_action_detail", {"reference_type": "order_attribution", "reference_id": "at-0"})
    clean(out)
    d = out["data"]
    assert d["commission_status"] == "approved" and d["commission_pct_of_value"] == 2.0 and d["commission_matches_rate"] is True
    assert d["days_since_order"] == 10 and d["order_date"] == fx.day(10) and d["order_number"] == "ORD-0"
    assert out["_calls"][-1][0].endswith("/action-log/order_attribution/at-0")
    ref = run("get_influencer_action_detail", {"reference_type": "referral_tracking", "reference_id": "rt-2"})
    clean(ref)
    assert ref["data"]["farmer_name"] == "Chitra" and ref["data"]["is_rewarded"] is True and ref["data"]["days_since_validated"] == 5
    assert "farmer_mobile" not in ref["data"] and "referral_tracking_id" not in ref["data"]


def test_odd_replies_never_raise():
    for name in TOOLS:
        for body in ([], None, "text", {"data": None}, {"data": [1, "x"]}, {"data": {"items": "x", "total": "x", "total_pages": "x"}},
                     {"data": {"funnel": [], "campaigns": 3, "data_points": "x", "territories": {"a": 1}}},
                     {"data": {"items": [{"order_count": "x", "commission_amount": "y", "date": 5}]}}):
            def backend(request, body=body):
                return httpx.Response(200, json=body)
            assert isinstance(json.loads(invoke(name, ARGS.get(name, {}), backend, INF).content), dict), (name, body)
        assert json.loads(invoke(name, ARGS.get(name, {}), lambda r: httpx.Response(500, json={}), INF).content)["ok"] is False


def test_a_failed_second_page_is_reported_not_hidden():
    class Flaky(fx.Backend):
        def __call__(self, request):
            if request.url.path.endswith("farmer-report") and request.url.params.get("page") == "2":
                return httpx.Response(500, json={})
            return super().__call__(request)
    assert run("get_influencer_farmer_report_totals", backend=Flaky())["ok"] is False

"""Dealer dashboard (DLR001): the bought-not-sold naming, previous values, receivables split, indent waits, product trends.

Expected values are worked out here from the made-up payloads in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)
CTX = UserContext(token="t", user_id="u9", org_id="DLR00007", org_type="DEALER", allowed_modules={"DLR001"})

OVERVIEW = {
    "kpis": {
        "total_sales": {"value": 120000, "change_pct": 20.0},
        "total_orders": {"value": 12, "change_pct": -20.0},
        "outstanding_payments": {"value": 50000, "change_pct": 5.0, "invoices_pending": 4, "applicable": True},
        "low_stock_items": {"value": 3, "change_pct": None},
    },
    "avg_order_value": 10000,
    "sales_order_trend": [
        {"bucket": "2026-11-02", "sales_value": 20000, "order_volume": 2}, {"bucket": "2026-11-09", "sales_value": 0, "order_volume": 0},
        {"bucket": "2026-11-16", "sales_value": 60000, "order_volume": 6}, {"bucket": "2026-11-23", "sales_value": 30000, "order_volume": 3},
        {"bucket": "2026-11-30", "sales_value": 10000, "order_volume": 1}],
    "stock_health": {"total_skus": 20, "buckets": {"healthy": 14, "low_stock": 4, "out_of_stock": 2}},
    "receivables_ageing": {"total_outstanding": 50000, "applicable": True, "buckets": [
        {"label": "not_due", "amount": 10000, "pct": 20.0}, {"label": "0-30", "amount": 15000, "pct": 30.0},
        {"label": "31-60", "amount": 12000, "pct": 24.0}, {"label": "61-90", "amount": 8000, "pct": 16.0}, {"label": "90+", "amount": 5000, "pct": 10.0}]},
    "pending_indents": {"total": 7, "items": [
        {"indent_id": "IND1", "business_name": "Sub A", "network_type": "Sub-Dealer", "requested_date": "2026-11-20T08:00:00+00:00",
         "product_count": 40, "estimated_value": 8000},
        {"indent_id": "IND2", "business_name": "Retail B", "network_type": "Retailer", "requested_date": "2026-11-28T08:00:00+00:00",
         "product_count": 10, "estimated_value": 2000}]},
}

PERFORMANCE = {
    "total_sales": 900000, "total_indents": 12, "deliveries_today": 1, "satisfaction": None,
    "sales_chart": [{"week": "2026-11-02", "amount": 30000}, {"week": "2026-11-09", "amount": 50000}, {"week": "2026-11-16", "amount": 10000}],
    "product_trends": [
        {"product_name": "Urea", "last_month": 50, "this_month": 100, "change_pct": 100.0},
        {"product_name": "DAP", "last_month": 80, "this_month": 20, "change_pct": -75.0},
        {"product_name": "Seed", "last_month": 0, "this_month": 30, "change_pct": 0},
        {"product_name": "Zinc", "last_month": 40, "this_month": 0, "change_pct": -100.0},
        {"product_name": "MOP", "last_month": 10, "this_month": 10, "change_pct": 0.0}],
}


def run(tool, args=None, payload=None):
    seen = []

    def backend(request):
        seen.append((request.url.path, dict(request.url.params)))
        return httpx.Response(200, json={"data": json.loads(json.dumps(payload))})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke(tool, args or {}, backend, CTX).content)
    return out, seen


def test_the_dealers_own_id_comes_from_the_login_and_the_filters_go_through():
    out, seen = run("get_my_dashboard", {"period": 90, "state": "Maharashtra", "org_id": "DLR99999"}, OVERVIEW)
    assert seen[0][0].endswith("/dealers/DLR00007/dashboard-overview")
    assert seen[0][1] == {"period": "90", "state": "Maharashtra"}
    assert out["data"]["window"]["period_days"] == 90 and out["data"]["window"]["group_by"] == "week"


def test_the_window_defaults_to_30_days_by_week():
    out, _ = run("get_my_dashboard", payload=OVERVIEW)
    w = out["data"]["window"]
    assert (w["period_days"], w["group_by"], w["from_date"], w["to_date"]) == (30, "week", "2026-10-31", "2026-11-30")


def test_what_the_backend_calls_sales_is_named_bought_and_gets_its_previous_value():
    d = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]
    assert "total_sales" not in json.dumps(d)
    assert d["kpis"]["bought_value"] == {"value": 120000, "previous_value": 100000.0, "change_pct": 20.0, "change_value": 20000.0}
    assert d["kpis"]["bought_orders"]["previous_value"] == 15.0 and d["kpis"]["bought_orders"]["change_value"] == -3.0
    assert d["avg_order_value"] == 10000


def test_the_receivables_card_has_the_average_invoice_and_the_applicable_flag():
    d = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]
    assert d["kpis"]["outstanding_receivable"] == {"value": 50000, "invoices_pending": 4, "avg_per_invoice": 12500.0, "change_pct": 5.0, "applicable": True}
    assert d["kpis"]["low_stock_items"] == 3


def test_the_trend_total_equals_the_kpi_and_names_the_best_and_latest_bucket():
    d = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]
    t = d["trend_totals"]
    assert t["bought_value"] == sum(p["sales_value"] for p in OVERVIEW["sales_order_trend"]) == 120000
    assert t["orders"] == 12 and t["avg_order_value"] == 10000.0 and t["buckets"] == 5 and t["empty_buckets"] == 1
    assert t["best_bucket"] == {"bucket": "2026-11-16", "bought_value": 60000}
    assert t["latest_vs_previous_bucket_pct"] == round(100 * (10000 - 30000) / 30000, 1) == -66.7
    assert d["trend"][0] == {"bucket": "2026-11-02", "bought_value": 20000, "orders": 2}


def test_stock_shares():
    s = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]["stock"]
    assert (s["total_skus"], s["healthy"], s["low_stock"], s["out_of_stock"]) == (20, 14, 4, 2)
    assert s["healthy_pct"] == 70.0 and s["at_risk_pct"] == 30.0


def test_the_receivables_split_into_not_due_past_due_and_late():
    r = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]["receivables"]
    assert r["total_outstanding"] == 50000 and r["not_due"] == 10000.0
    assert r["past_due"] == 40000.0 and r["past_due_pct"] == 80.0
    assert r["more_than_30_days_late"] == 12000 + 8000 + 5000 and r["more_than_60_days_late"] == 8000 + 5000
    assert r["largest_past_due_bucket"] == {"label": "0-30", "amount": 15000}
    assert r["split_check"] is True and [b["label"] for b in r["buckets"]][0] == "not_due"


def test_a_receivables_split_that_does_not_add_up_is_flagged():
    bad = json.loads(json.dumps(OVERVIEW))
    bad["receivables_ageing"]["total_outstanding"] = 60000
    assert run("get_my_dashboard", payload=bad)[0]["data"]["receivables"]["split_check"] is False


def test_pending_indents_get_their_waiting_days_and_the_count_not_shown():
    d = run("get_my_dashboard", payload=OVERVIEW)[0]["data"]
    s = d["pending_indents_summary"]
    assert s == {"total_pending": 7, "shown": 2, "value_shown": 10000.0, "oldest_shown_days": 10, "more_not_shown": 5}
    first = d["pending_indents_list"][0]
    assert first == {"indent_id": "IND1", "from": "Sub A", "network_type": "Sub-Dealer", "requested_date": "2026-11-20T08:00:00+00:00",
                     "total_qty": 40, "estimated_value": 8000, "days_waiting": 10}
    assert d["pending_indents_list"][1]["days_waiting"] == 2


def test_the_note_says_what_the_backend_figures_really_are():
    note = run("get_my_dashboard", payload=OVERVIEW)[0]["note"]
    assert "get_my_order_totals" in note["definitions"]["bought_value"]
    assert "not the number of products" in note["definitions"]["pending_indents"]


def test_an_odd_payload_does_not_raise():
    for payload in ({}, {"kpis": None, "sales_order_trend": "x", "pending_indents": []}, {"receivables_ageing": {"buckets": None}}):
        assert run("get_my_dashboard", payload=payload)[0]["ok"] is True


def test_performance_keeps_the_alltime_figures_apart_from_the_period():
    out, seen = run("get_my_performance", {"period": 90}, PERFORMANCE)
    assert seen[0][0].endswith("/dealers/DLR00007/performance") and seen[0][1] == {"period": "90"}
    d = out["data"]
    assert d["lifetime"] == {"total_bought_value": 900000, "indents_raised": 12, "deliveries_today": 1}
    assert "satisfaction" not in d and "total_sales" not in d
    c = d["chart_totals"]
    assert c["bought_value"] == 90000.0 and c["weeks_with_orders"] == 3 and c["avg_per_week_with_orders"] == 30000.0
    assert c["best_week"] == {"week": "2026-11-09", "bought_value": 50000} and c["latest_vs_previous_week_pct"] == -80.0 and c["period_days"] == 90


def test_product_trends_name_new_stopped_and_flat_products_and_never_a_false_percent():
    d = run("get_my_performance", payload=PERFORMANCE)[0]["data"]
    rows = {p["product_name"]: p for p in d["product_trends"]}
    assert (rows["Urea"]["trend"], rows["Urea"]["change_qty"], rows["Urea"]["change_pct"]) == ("up", 50.0, 100.0)
    assert (rows["DAP"]["trend"], rows["DAP"]["change_qty"], rows["DAP"]["change_pct"]) == ("down", -60.0, -75.0)
    assert rows["Seed"]["trend"] == "new" and rows["Seed"]["change_pct"] is None
    assert rows["Zinc"]["trend"] == "stopped" and rows["Zinc"]["change_pct"] == -100.0
    assert rows["MOP"]["trend"] == "flat" and rows["MOP"]["change_qty"] == 0
    s = d["product_trends_summary"]
    assert (s["this_month_units"], s["last_month_units"]) == (160.0, 180.0) and s["change_pct"] == round(100 * -20 / 180, 1)
    assert s["new"] == ["Seed"] and s["stopped"] == ["Zinc"] and s["days_into_this_month"] == 30
    assert s["biggest_riser"] == {"product_name": "Urea", "change_qty": 50.0} and s["biggest_faller"] == {"product_name": "DAP", "change_qty": -60.0}


def test_the_performance_note_says_the_total_is_all_time():
    note = run("get_my_performance", payload=PERFORMANCE)[0]["note"]
    assert "all time" in note["definitions"]["lifetime"] and "satisfaction" in note["definitions"]


def test_an_odd_performance_payload_does_not_raise():
    for payload in ({}, {"sales_chart": None, "product_trends": [None, 3]}, {"product_trends": [{"product_name": "X"}]}):
        assert run("get_my_performance", payload=payload)[0]["ok"] is True

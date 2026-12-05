"""Retailer dashboard (RET001): bought-not-sold naming, no receivables or indent block, attention list, notification totals.

Expected values are worked out here from the made-up payloads in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="RET00007", org_type="RETAILER", allowed_modules={"RET001"})

OVERVIEW = {
    "kpis": {
        "total_sales": {"value": 90000, "change_pct": -25.0},
        "total_orders": {"value": 9, "change_pct": 12.5},
        "outstanding_payments": {"value": 0, "change_pct": None, "invoices_pending": 0, "applicable": False},
        "low_stock_items": {"value": 3, "change_pct": None},
    },
    "avg_order_value": 10000,
    "sales_order_trend": [
        {"bucket": "2026-11-16", "sales_value": 30000, "order_volume": 3}, {"bucket": "2026-11-23", "sales_value": 0, "order_volume": 0},
        {"bucket": "2026-11-30", "sales_value": 60000, "order_volume": 6}],
    "stock_health": {"total_skus": 20, "buckets": {"healthy": 14, "low_stock": 4, "out_of_stock": 2}},
    "receivables_ageing": {"total_outstanding": 0, "applicable": False, "buckets": [{"label": "not_due", "amount": 0, "pct": 0.0}]},
    "pending_indents": {"total": 0, "items": []},
}

NOTIFS = [
    {"notification_id": "n1", "source": "ORDER", "type": "ORDER_SHIPPED", "title": "Order shipped", "is_read": False,
     "message": "Call 98765 43210 or mail a@b.com", "created_at": "2026-12-03T10:00:00+00:00"},
    {"notification_id": "n2", "source": "ORDER", "type": "ORDER_DELIVERED", "title": "Delivered", "is_read": True,
     "message": "ok", "created_at": "2026-11-20T10:00:00+00:00"},
    {"notification_id": "n3", "source": "INDENT", "type": "INDENT_APPROVED", "title": "Indent approved", "is_read": False,
     "message": "ok", "created_at": "2026-11-30T10:00:00+00:00"},
    {"notification_id": "n4", "source": "CAMPAIGN", "type": "PROMO", "title": "Offer", "is_read": False,
     "message": "ok", "created_at": "2026-12-04T01:00:00+00:00"},
]


def run(tool, args=None, payload=None, handler=None):
    seen = []

    def backend(request):
        seen.append((request.url.path, dict(request.url.params)))
        if handler:
            return handler(request)
        return httpx.Response(200, json={"data": json.loads(json.dumps(payload))})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke(tool, args or {}, backend, CTX).content)
    return out, seen


def test_own_id_from_login_and_only_period_goes_through():
    out, seen = run("get_retailer_dashboard", {"period": 90, "state": "X", "org_id": "RET99"}, OVERVIEW)
    assert seen[0][0].endswith("/dealers/RET00007/dashboard-overview")
    assert seen[0][1] == {"period": "90"}
    assert out["data"]["window"]["period_days"] == 90


def test_bought_not_sold_with_previous_value():
    d = run("get_retailer_dashboard", payload=OVERVIEW)[0]["data"]
    assert "total_sales" not in json.dumps(d)
    bv = d["kpis"]["bought_value"]
    assert bv["value"] == 90000 and bv["previous_value"] == 120000 and bv["change_value"] == -30000
    assert d["trend_totals"]["bought_value"] == 90000 and d["trend_totals"]["orders"] == 9
    assert d["trend_totals"]["best_bucket"]["bucket"] == "2026-11-30"


def test_no_receivables_or_pending_indent_block_for_a_retailer():
    d = run("get_retailer_dashboard", payload=OVERVIEW)[0]["data"]
    assert d["receivables"] == {"applicable": False, "note": "a retailer issues no invoices, so nothing is owed to it"}
    assert "outstanding_receivable" not in d["kpis"]
    assert "pending_indents_summary" not in d and "pending_indents_list" not in d


def test_stock_shares_and_attention_list():
    d = run("get_retailer_dashboard", payload=OVERVIEW)[0]["data"]
    assert d["stock"]["healthy_pct"] == 70.0 and d["stock"]["at_risk_pct"] == 30.0
    assert d["kpis"]["low_stock_items"] == 3
    assert d["attention"] == ["2 SKUs out of stock", "4 SKUs low on stock", "purchases down 25.0% on the window before"]


def test_odd_shapes_do_not_raise():
    for payload in ([], None, "text", {"kpis": None}, {"stock_health": []}):
        out, _ = run("get_retailer_dashboard", payload=payload)
        assert isinstance(out, dict)


def test_notification_list_masks_and_dates():
    out, seen = run("list_retailer_notifications", {"source": "ORDER"}, handler=lambda r: httpx.Response(
        200, json={"data": NOTIFS, "total": 4}))
    assert seen[0][1]["limit"] == "25" and seen[0][1]["source"] == "ORDER"
    rows = out["data"]
    assert "98765" not in rows[0]["message"] and "a@b.com" not in rows[0]["message"]
    assert rows[0]["age_days"] == 1 and rows[1]["age_days"] == 14
    assert out["note"]["page_totals"]["unread"] == 3
    assert "notification_id" not in rows[0]


def _scan_handler(request):
    if request.url.path.endswith("/unread-count"):
        return httpx.Response(200, json={"data": {"unread_count": 3}})
    return httpx.Response(200, json={"data": NOTIFS, "total": 4})


def test_notification_totals_unread_by_source():
    out, _ = run("get_retailer_notification_totals", handler=_scan_handler)
    d = out["data"]
    assert (d["notifications"], d["unread"], d["read"]) == (4, 3, 1)
    assert d["unread_pct"] == 75.0
    assert d["unread_by_source"] == {"CAMPAIGN": 1, "INDENT": 1, "ORDER": 1}
    assert d["by_source"]["ORDER"] == {"total": 2, "unread": 1}
    assert d["received_today"] == 1 and d["received_last_7_days"] == 3 and d["oldest_unread_days"] == 4
    assert d["unread_count_backend"] == 3 and d["unread_matches"] is True
    assert out["note"]["scan"]["complete"] is True


def test_notification_totals_date_filter_and_odd_shapes():
    out, _ = run("get_retailer_notification_totals", {"date_from": "2026-12-01"}, handler=_scan_handler)
    assert out["data"]["notifications"] == 2 and "unread_count_backend" not in out["data"]
    for payload in ([], None, "text"):
        out, _ = run("get_retailer_notification_totals", handler=lambda r, p=payload: httpx.Response(200, json=p))
        assert isinstance(out, dict)

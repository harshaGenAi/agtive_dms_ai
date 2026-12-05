"""Made-up payloads for the sub-dealer dashboard, the performance route and the notification feed (dealer_service/service.py
`get_dashboard_overview` and `get_dealer_performance`, common/notification_router.py were read). "Today" is 2026-11-30."""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 11, 30)

# For a sub-dealer: "sales" are what it BOUGHT from its dealer; receivables are what its retailers owe it; the pending indents come from its retailers.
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
        {"indent_id": "IND1", "business_name": "Kisan Retail", "network_type": "Retailer", "requested_date": "2026-11-20T08:00:00+00:00",
         "product_count": 40, "estimated_value": 8000},
        {"indent_id": "IND2", "business_name": "Shiva Stores", "network_type": "Retailer", "requested_date": "2026-11-28T08:00:00+00:00",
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

NOTIFS = [
    {"notification_id": "n1", "source": "INDENT", "type": "INDENT_RAISED", "title": "New indent from 98765 43210", "is_read": False,
     "message": "Kisan Retail raised an indent. Call 98765 43210 or mail a@b.com, PAN ABCDE1234F", "created_at": "2026-11-29T10:00:00+00:00"},
    {"notification_id": "n2", "source": "ORDER", "type": "ORDER_DELIVERED", "title": "Delivered", "is_read": True, "message": "ok",
     "created_at": "2026-11-10T10:00:00+00:00"},
    {"notification_id": "n3", "source": "INDENT", "type": "INDENT_APPROVED", "title": "Indent approved", "is_read": False, "message": "ok",
     "created_at": "2026-11-20T10:00:00+00:00"},
    {"notification_id": "n4", "source": "CAMPAIGN", "type": "PROMO", "title": "Offer", "is_read": False, "message": "ok",
     "created_at": "2026-11-30T01:00:00+00:00"},
]


def feed(request: httpx.Request) -> httpx.Response:
    """The notification feed: /unread-count, and /notifications/ with paging."""
    if request.url.path.endswith("/unread-count"):
        return httpx.Response(200, json={"data": {"unread_count": sum(not n["is_read"] for n in NOTIFS)}})
    q = dict(request.url.params)
    rows = [n for n in NOTIFS if (not q.get("source") or n["source"] == q["source"]) and (q.get("is_read") is None or str(n["is_read"]).lower() == q["is_read"])]
    lo = int(q.get("skip", 0))
    return httpx.Response(200, json={"data": rows[lo:lo + int(q.get("limit", 10))], "total": len(rows)})

"""A made-up dashboard payload in the shape partner_service sends (/partners/dashboard-overview), and a fake backend."""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)

DASHBOARD = {
    "stat_cards": {"dealers": {"value": 20, "change_pct": 5.0}, "sub_dealers": {"value": 30, "change_pct": None}, "retailers": {"value": 50, "change_pct": 10.0}},
    "revenue": {"day": {"value": 10000, "change_pct": -20.0, "label": "vs yesterday"}, "week": {"value": 70000, "change_pct": 5.0, "label": "vs last week"},
                "month": {"value": 300000, "change_pct": 12.5, "label": "vs last month"}, "year": {"value": 3000000, "change_pct": None, "label": "vs last year"}},
    "sales_order_trend": [{"bucket": "2026-11-29", "sales_value": 10000, "order_volume": 2, "growth_rate": None},
                          {"bucket": "2026-11-30", "sales_value": 30000, "order_volume": 3, "growth_rate": 200.0},
                          {"bucket": "2026-12-01", "sales_value": 0, "order_volume": 0, "growth_rate": None}],
    "stock_health": {"total_skus": 40, "buckets": {"healthy": 30, "low_stock": 6, "out_of_stock": 4}},
    "pending_indents": {"total": 7, "items": [
        {"indent_id": "ind-1", "request_id": "REQ-001", "business_name": "Green Agro", "network_type": "Dealer", "requested_date": "2026-11-26T08:00:00", "product_count": 12, "estimated_value": 40000},
        {"indent_id": "ind-2", "request_id": "REQ-002", "business_name": "Kisan Mart", "network_type": "Dealer", "requested_date": "2026-11-30T08:00:00", "product_count": 5, "estimated_value": 15000.5}]},
    "trend_meta": {"group_by": "day", "group_by_options": ["day", "week"], "from_date": "2026-11-29", "to_date": "2026-12-01"},
}


def backend(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"data": DASHBOARD})

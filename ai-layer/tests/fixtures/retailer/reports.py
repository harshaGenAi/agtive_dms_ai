"""Made-up analytics payloads in the shape the real retailer routes send, and a fake backend that serves them (RET005).

Shapes read from OrderRepository.get_order_analytics, InvoiceRepository.get_invoice_analytics and
IndentRepository.get_indent_analytics. Internal ids (sku_id, dealer_id) and an address and GST number are included so the
tests can check they are dropped. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

import httpx

from tests.fixtures.retailer import invoices as INV

TODAY = INV.TODAY

ORDERS = {
    "summary": {"total_orders": 8, "total_orders_change_pct": 14.3, "pending_orders": 3, "pending_orders_change_pct": 0.0,
                "completed_orders": 4, "completed_orders_change_pct": 33.3, "cancelled_orders": 1, "cancelled_orders_change_pct": -50.0,
                "order_conversion_rate": 50.0, "order_conversion_rate_change": 5.0, "purchase_returns_count": 2,
                "purchase_returns_count_change_pct": 100.0, "purchase_returns_value": 1800.0, "purchase_returns_value_change_pct": 20.0},
    "order_trend": [{"week": "W1", "week_start": "2026-11-02", "order_count": 2}, {"week": "W2", "week_start": "2026-11-09", "order_count": 0},
                    {"week": "W3", "week_start": "2026-11-16", "order_count": 5}, {"week": "W4", "week_start": "2026-11-23", "order_count": 1}],
    "order_status": {"completed": {"count": 4, "pct": 50.0}, "pending": {"count": 3, "pct": 37.5}, "cancelled": {"count": 1, "pct": 12.5}},
    "indent_vs_order_conversion": [{"week": "W1", "week_start": "2026-11-02", "indent_value": 10000.0, "order_value": 5000.0},
                                   {"week": "W2", "week_start": "2026-11-09", "indent_value": 0.0, "order_value": 0.0},
                                   {"week": "W3", "week_start": "2026-11-16", "indent_value": 20000.0, "order_value": 15000.0},
                                   {"week": "W4", "week_start": "2026-11-23", "indent_value": 5000.0, "order_value": 1000.0}],
    "top_ordered_products": [{"sku_id": "sku-1", "product_name": "Urea", "quantity": 60.0, "amount": 6000.0},
                             {"sku_id": "sku-2", "product_name": "DAP", "quantity": 40.0, "amount": 8000.0}],
    "purchase_returns": [{"sku_id": "sku-1", "product_name": "Urea", "quantity": 5.0, "amount": 500.0}],
}

INDENTS = {
    "summary": {"total_indents": 10, "total_indents_change_pct": 25.0, "pending_indents": 4, "pending_indents_change_pct": 0.0,
                "approved_indents": 5, "approved_indents_change_pct": 66.7, "rejected_indents": 1, "rejected_indents_change_pct": -50.0,
                "indent_conversion_rate": 50.0, "indent_conversion_rate_change_pct": 10.0},
    "indent_trend": [{"week": "W1", "week_start": "2026-11-02", "indent_value": 10000.0, "order_value": 5000.0},
                     {"week": "W2", "week_start": "2026-11-09", "indent_value": 0.0, "order_value": 0.0},
                     {"week": "W3", "week_start": "2026-11-16", "indent_value": 20000.0, "order_value": 15000.0},
                     {"week": "W4", "week_start": "2026-11-23", "indent_value": 5000.0, "order_value": 1000.0}],
    "indent_status_share": {"approved": {"count": 5, "pct": 50.0}, "pending": {"count": 4, "pct": 40.0}, "rejected": {"count": 1, "pct": 10.0}},
    "top_indented_products": [{"sku_id": "sku-1", "product_name": "Urea", "quantity": 75.0},
                              {"sku_id": "sku-2", "product_name": "DAP", "quantity": 25.0}],
    "pending_indent_aging": [{"bucket": "0-7 Days", "count": 1}, {"bucket": "7-15 Days", "count": 1},
                             {"bucket": "15-30 Days", "count": 0}, {"bucket": "30+ Days", "count": 2}],
}


def backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path

    def ok(data):
        return httpx.Response(200, json={"data": data})

    if path.endswith("/orders/invoices/analytics"):
        return ok(INV.ANALYTICS)
    if path.endswith("/orders/analytics"):
        return ok(ORDERS)
    if path.endswith("/indents/analytics"):
        return ok(INDENTS)
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

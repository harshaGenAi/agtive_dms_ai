"""Made-up analytics payloads in the shape the real sub-dealer routes send, and a fake backend that serves them (SDL005).

Orders, invoices and indents reuse the retailer fixture's payloads (the same routes and shapes); the inventory payload is
added here (shape read from InventoryRepository.get_analytics). Internal ids are included so the tests can check they are
dropped. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

import httpx

from tests.fixtures.retailer import reports as R

TODAY = R.TODAY
INV = R.INV
ORDERS, INDENTS = R.ORDERS, R.INDENTS

INVENTORY = {
    "summary": {"total_inventory_value": 200000.0, "total_inventory_value_change_pct": 5.0, "total_skus": 40,
                "total_skus_change_pct": 0.0, "low_stock_items": 6, "low_stock_change_pct": 20.0, "out_of_stock_items": 2,
                "out_of_stock_change_pct": -10.0, "stock_turnover_rate": 4.0, "stock_turnover_change": 0.5},
    "fast_moving_products": [{"sku_id": "s1", "product_name": "Urea", "category_name": "Fertiliser", "qty_moved": 300.0},
                             {"sku_id": "s2", "product_name": "DAP", "category_name": "Fertiliser", "qty_moved": 100.0}],
    "slow_moving_products": [{"sku_id": "s9", "product_name": "Neem Oil", "category_name": "Pesticide", "qty_moved": 2.0}],
    "stock_availability": {"total": 40, "available": 32, "low_stock": 6, "out_of_stock": 2},
    "inventory_value_by_category": [{"category_name": "Fertiliser", "value": 150000.0}, {"category_name": "Pesticide", "value": 50000.0}],
    "stock_aging": [{"stock_status": "Fresh", "batch_count": 10, "value": 120000.0},
                    {"stock_status": "Aging", "batch_count": 4, "value": 80000.0}],
}


def backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/inventories/analytics"):
        return httpx.Response(200, json={"data": INVENTORY})
    return R.backend(request)

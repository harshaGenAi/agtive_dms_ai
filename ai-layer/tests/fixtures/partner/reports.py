"""Made-up report payloads in the shape the real routes send (reports_service/service.py, reward_analytics.py, lookup.py), and a
fake backend that serves them. Includes the warehouse ids, colours and labels the tools drop."""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)


def card(key, label, value, fmt, previous=None, change=None, severity="INFO", note=None):
    return {"key": key, "label": label, "value": value, "format": fmt, "severity": severity, "note": note,
            "delta": {"previousValue": previous, "changePercent": change, "direction": "UP" if (change or 0) > 0 else "DOWN", "vsLabel": "vs same period"}
            if previous is not None else None}


INVENTORY = {
    "module": "INVENTORY", "context": "PARTNER_ADMIN",
    "filters": {"stateId": None, "territoryId": None, "divisionId": None, "zoneId": None, "customZoneId": None, "categoryId": None, "agingCriteria": None,
                "period": {"fromDate": "2026-12-01", "toDate": "2026-12-01", "days": 1, "previousFromDate": "2026-11-30", "previousToDate": "2026-11-30"}},
    "valuationBasis": "selling",
    "scope": {"partnerId": "PRT00001", "warehouseScope": "own", "warehouseIds": ["wh-1", "wh-2"], "warehouseCount": 2, "entityCount": 0,
              "geoFiltered": False, "geoFiltersSupported": ["state"], "unsupportedFilters": []},
    "kpis": [card("totalInventoryValue", "Total Inventory Value", 500000.0, "CURRENCY", 400000.0, 25.0),
             card("totalActiveSkus", "Total Active SKUs", 40, "COUNT"),
             card("lowStockItems", "Low Stock Items", 6, "COUNT", severity="WARNING", note="Requires attention"),
             card("outOfStockItems", "Out of Stock Items", 4, "COUNT", severity="CRITICAL", note="Critical action required"),
             card("stockTurnoverRate", "Stock Turnover Rate", 2.5, "MULTIPLIER", 2.0, 25.0)],
    "reports": {
        "fastMovingProducts": {"unit": "units", "items": [{"skuId": "s1", "name": "Urea 50kg", "unitsSold": 900.0}, {"skuId": "s2", "name": "DAP 50kg", "unitsSold": 600.0},
                                                         {"skuId": "s3", "name": "Potash", "unitsSold": 150.0}]},
        "slowMovingProducts": {"unit": "units", "agingCriteria": "60+", "items": [
            {"skuId": "s4", "name": "Zinc Sulphate", "unitsSold": 0.0, "stockOnHand": 300.0, "ageDays": 120},
            {"skuId": "s5", "name": "Borax", "unitsSold": 0.0, "stockOnHand": 50.0, "ageDays": 95},
            {"skuId": "s6", "name": "Gypsum", "unitsSold": 5.0, "stockOnHand": 700.0, "ageDays": 70}]},
        "stockAvailability": {"total": 50, "segments": [{"key": "IN_STOCK", "label": "In Stock", "count": 40, "percent": 80.0},
                                                        {"key": "LOW_STOCK", "label": "Low Stock", "count": 6, "percent": 12.0},
                                                        {"key": "OUT_OF_STOCK", "label": "Out of Stock", "count": 4, "percent": 8.0}]},
        "inventoryValueByCategory": {"unit": "currency", "items": [{"categoryId": "C1", "name": "Fertilisers", "inventoryValue": 300000.0},
                                                                  {"categoryId": "C2", "name": "Pesticides", "inventoryValue": 150000.0},
                                                                  {"categoryId": "C3", "name": "Seeds", "inventoryValue": 50000.0}]},
        "stockAging": {"metric": "value", "buckets": ["0-30", "31-60", "61-90", "90+"],
                       "warehouses": [{"warehouseId": "wh-1", "name": "Main Godown", "buckets": {"0-30": 100000.0, "31-60": 50000.0, "61-90": 20000.0, "90+": 30000.0}},
                                      {"warehouseId": "wh-2", "name": "North Yard", "buckets": {"0-30": 150000.0, "31-60": 80000.0, "61-90": 20000.0, "90+": 50000.0}}],
                       "bucketTotals": {"0-30": 250000.0, "31-60": 130000.0, "61-90": 40000.0, "90+": 80000.0},
                       "bucketCounts": {"0-30": 20, "31-60": 10, "61-90": 5, "90+": 8}},
    },
    "insights": [{"key": "fastMoving", "ruleType": "RANKING", "severity": "INFO", "title": "Fast Moving", "message": "Urea 50kg is the highest-selling product with 900 units sold this period.", "metrics": {}},
                 {"key": "stockRisk", "ruleType": "STATUS", "severity": "CRITICAL", "title": "Stock Risk", "message": "4 products are out of stock and 6 products have fallen to their reorder level.", "metrics": {}}],
}

REWARDS = {
    "period": {"date_from": "2026-11-01", "date_to": "2026-11-30"},
    "summary": {"total_points_issued": 10000, "total_points_issued_change_pct": 25.0, "total_points_redeemed": 4000, "total_points_redeemed_change_pct": -10.0,
                "active_members": 50, "active_members_change_pct": 5.0, "redemption_rate": 40.0, "redemption_rate_change": -6.0,
                "points_expiring_soon": 1200, "points_expiring_soon_days": 30},
    "points_trend": [{"label": "Week 1", "date_from": "2026-11-01", "date_to": "2026-11-07", "issued": 2000, "redeemed": 500},
                     {"label": "Week 2", "date_from": "2026-11-08", "date_to": "2026-11-14", "issued": 3500, "redeemed": 1500},
                     {"label": "Week 3", "date_from": "2026-11-15", "date_to": "2026-11-21", "issued": 2500, "redeemed": 1000},
                     {"label": "Week 4", "date_from": "2026-11-22", "date_to": "2026-11-30", "issued": 2000, "redeemed": 1000}],
    "top_redeemed_rewards": [{"reward_key": "tshirt", "label": "T-shirt", "redemptions": 30, "points": 3000},
                             {"reward_key": "cap", "label": "Cap", "redemptions": 10, "points": 1000}],
    "tier_distribution": {"total": 50, "tiers": [{"key": "bronze", "label": "Bronze", "level": 1, "color": "#cd7f32", "members": 30, "pct": 60.0},
                                                 {"key": "silver", "label": "Silver", "level": 2, "color": "#c0c0c0", "members": 15, "pct": 30.0},
                                                 {"key": "gold", "label": "Gold", "level": 3, "color": "#ffd700", "members": 5, "pct": 10.0}]},
    "program_performance": [{"program_id": "P1", "program_name": "Kharif Rewards", "issued": 8000, "redeemed": 3000},
                            {"program_id": "P2", "program_name": "Loyalty Plus", "issued": 2000, "redeemed": 1000}],
}

FILTERS = {"source": "PARTNER_NETWORK", "scope": {"warehouseIds": ["wh-1"]},
           "states": [{"stateId": "KA", "name": "Karnataka"}, {"stateId": "TN", "name": "Tamil Nadu"}],
           "territories": [{"territoryId": 1, "name": "South 1", "divisionId": 10}], "divisions": [{"divisionId": 10, "name": "South"}],
           "zones": [{"zoneId": "Z1", "name": "Zone A"}], "customZones": [], "unplacedWarehouses": [], "zoneOptions": [],
           "categories": [{"categoryId": "C1", "name": "Fertilisers"}, {"categoryId": "C2", "name": "Pesticides"}],
           "agingCriteria": [{"value": "30+", "label": "30+ Days", "days": 30}, {"value": "60+", "label": "60+ Days", "days": 60}],
           "agingMetrics": [{"value": "value", "label": "Stock Value"}, {"value": "quantity", "label": "Stock Quantity"}],
           "valuationBases": [{"value": "selling", "label": "Selling Price"}], "defaults": {"agingMetric": "value", "limit": 5}}


def backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    data = INVENTORY if path.endswith("/partner/inventory") else REWARDS if path.endswith("/partner/rewards") else FILTERS
    return httpx.Response(200, json={"data": data})

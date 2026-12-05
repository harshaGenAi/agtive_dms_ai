"""Made-up Super Admin analytics data for tests/test_super_admin_analytics.py, behind a fake backend.

Three active partners (Agro One, Bharat Seeds, Quiet Co) plus the "Others / Non-partner" row where the real route adds one. Rows carry
things that must never reach the model: an owner email and phone in a breakdown row, a dealer's GST and street address in
dealer_outstanding, and a raw database error (host and login name) in stale_partners. "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 4)
OWNER_EMAIL = "owner@agroone.example"
OWNER_PHONE = "9876500011"
DEALER_GST = "36AAAPL1234C1ZV"
DEALER_STREET = "12 Market Road Warangal"
DB_ERROR = "connection to db-host-7.internal as user partner_rw failed"

PARTNERS = [("p-1", "Agro One", "PRT-001"), ("p-2", "Bharat Seeds", "PRT-002"), ("p-3", "Quiet Co", "PRT-003")]


def _who(i, **kw):
    pid, name, code = PARTNERS[i]
    return {"partner_id": pid, "partner_name": name, "partner_code": code, **kw}


ORDERS = {
    "summary": {"total_orders": 100, "total_orders_change_pct": 10.0, "pending_orders": 20, "pending_orders_change_pct": 0.0,
                "completed_orders": 70, "completed_orders_change_pct": 5.0, "cancelled_orders": 10, "cancelled_orders_change_pct": -2.0,
                "order_conversion_rate": 70.0, "order_conversion_rate_change": 1.0, "purchase_returns_count": 3,
                "purchase_returns_count_change_pct": 0.0, "purchase_returns_value": 900.0, "purchase_returns_value_change_pct": 0.0},
    "order_trend": [{"week_start": "2026-11-09", "week_label": "W1", "order_count": 30}, {"week_start": "2026-11-16", "week_label": "W2", "order_count": 0},
                    {"week_start": "2026-11-23", "week_label": "W3", "order_count": 70}],
    "order_status": {"completed": {"count": 70, "pct": 70.0}, "pending": {"count": 20, "pct": 20.0}, "cancelled": {"count": 10, "pct": 10.0}},
    "indent_vs_order_conversion": [{"week_start": "2026-11-09", "indent_value": 1000, "order_value": 500},
                                   {"week_start": "2026-11-16", "indent_value": 0, "order_value": 0}],
    "top_ordered_products": [{"sku_id": "s1", "product_name": "Urea", "quantity": 60, "amount": 6000},
                             {"sku_id": "s2", "product_name": "DAP", "quantity": 40, "amount": 14000}],
    "purchase_returns": [],
    "partner_breakdown": [
        _who(0, total_orders=60, completed_orders=45, pending_orders=9, cancelled_orders=6, order_conversion_rate=75.0,
             owner_email=OWNER_EMAIL, owner_phone=OWNER_PHONE),
        _who(1, total_orders=30, completed_orders=25, pending_orders=1, cancelled_orders=4, order_conversion_rate=83.3),
        _who(2, total_orders=0, completed_orders=0, pending_orders=0, cancelled_orders=0, order_conversion_rate=0.0),
    ],
}

INVOICES = {
    "summary": {"total_invoiced_value": 100000.0, "paid_amount": 60000.0, "pending_amount": 25000.0, "overdue_amount": 10000.0,
                "credited_amount": 5000.0, "collection_rate": 60.0},
    "invoice_trend": [{"month": "2026-10-01", "label": "Oct", "invoiced_value": 40000.0}, {"month": "2026-11-01", "label": "Nov", "invoiced_value": 50000.0}],
    "invoice_status": {"paid": {"amount": 60000.0, "pct": 60.0}, "pending": {"amount": 25000.0, "pct": 25.0},
                       "overdue": {"amount": 10000.0, "pct": 10.0}, "credited": {"amount": 5000.0, "pct": 5.0}},
    "outstanding_aging": [{"bucket": "0-30", "outstanding_amount": 20000.0}, {"bucket": "31-60", "outstanding_amount": 10000.0},
                          {"bucket": "61-90", "outstanding_amount": 5000.0}, {"bucket": "90+", "outstanding_amount": 0.0}],
    "dealer_outstanding": [
        {"dealer_id": "d-1", "dealer_name": "Sri Agro Traders", "dealer_code": "DLR-1", "gst_number": DEALER_GST,
         "billed_to": {"address": DEALER_STREET}, "outstanding_amount": 21000.0, "invoice_count": 4},
        {"dealer_id": "d-2", "dealer_name": "Kisan Mart", "dealer_code": "DLR-2", "outstanding_amount": 7000.0, "invoice_count": 2}],
    "receivables_vs_payables": {"receivables": 35000.0, "payables": 0.0, "receivables_pct": 100.0, "payables_pct": 0.0, "net_position": 35000.0},
    "partner_breakdown": [
        _who(0, total_invoiced_value=70000.0, paid_amount=50000.0, pending_amount=12000.0, overdue_amount=8000.0, credited_amount=0.0, collection_rate=71.4),
        _who(1, total_invoiced_value=20000.0, paid_amount=8000.0, pending_amount=10000.0, overdue_amount=2000.0, credited_amount=0.0, collection_rate=40.0),
        _who(2, total_invoiced_value=0.0, paid_amount=0.0, pending_amount=0.0, overdue_amount=0.0, credited_amount=0.0, collection_rate=0.0),
        {"partner_id": None, "partner_name": "Others / Non-partner", "partner_code": None, "total_invoiced_value": 10000.0, "paid_amount": 2000.0,
         "pending_amount": 3000.0, "overdue_amount": 0.0, "credited_amount": 5000.0, "collection_rate": 20.0},
    ],
}

INVENTORY = {
    "summary": {"total_inventory_value": 500000.0, "total_inventory_value_change_pct": 2.0, "total_skus": 50, "total_skus_change_pct": 0.0,
                "low_stock_items": 6, "low_stock_change_pct": 0.0, "out_of_stock_items": 3, "out_of_stock_change_pct": 0.0,
                "stock_turnover_rate": 4.0, "stock_turnover_change": 0.5},
    "fast_moving_products": [{"sku_id": "s1", "product_name": "Urea", "category_name": "Fertiliser", "qty_moved": 90}],
    "slow_moving_products": [{"sku_id": "s9", "product_name": "Zinc", "category_name": "Micro", "qty_moved": 1}],
    "stock_availability": {"total": 50, "available": 41, "low_stock": 6, "out_of_stock": 3},
    "inventory_value_by_category": [{"category_id": "c1", "category_name": "Fertiliser", "value": 300000.0},
                                    {"category_id": "c2", "category_name": "Seeds", "value": 200000.0}],
    "stock_aging": [{"stock_status": "Fresh", "batch_count": 10, "value": 400000.0}, {"stock_status": "Old", "batch_count": 2, "value": 100000.0}],
    "data_as_of": "2026-12-04T05:00:00+00:00",
    "stale_partners": [{"partner_id": "p-2", "last_success": "2026-12-03T05:00:00+00:00", "error": DB_ERROR},
                       {"partner_id": "p-3", "last_success": None, "error": None}],
    "partner_breakdown": [
        _who(0, total_inventory_value=350000.0, total_skus=30, low_stock_items=3, out_of_stock_items=1, is_isolated=False),
        _who(1, total_inventory_value=100000.0, total_skus=15, low_stock_items=3, out_of_stock_items=2, is_isolated=True),
        _who(2, total_inventory_value=0, total_skus=0, low_stock_items=0, out_of_stock_items=0, is_isolated=True),
        {"partner_id": None, "partner_name": "Others / Non-partner", "partner_code": None, "total_inventory_value": 50000.0, "total_skus": 5,
         "low_stock_items": 0, "out_of_stock_items": 0, "is_isolated": False},
    ],
}

CAMPAIGNS = {
    "summary": {"active_campaigns": 4, "active_campaigns_change_pct": 0.0, "total_participants": 200, "campaign_orders": 20,
                "campaign_orders_change_pct": 5.0, "campaign_revenue": 40000.0, "campaign_revenue_change_pct": 3.0,
                "campaign_conversion_rate": 10.0, "campaign_conversion_rate_change_pct": 0.0},
    "performance": [{"campaign_id": "c1", "name": "Rabi Push", "revenue": 30000.0}, {"campaign_id": "c2", "name": "Kharif", "revenue": 10000.0}],
    "participation_trend": [{"week_start": "2026-11-23", "orders": 5, "participants": 5}, {"week_start": "2026-11-30", "orders": 15, "participants": 15}],
    "conversion_funnel": [{"stage": "Clicks", "count": 200, "pct": 100.0}, {"stage": "Orders", "count": 20, "pct": 10.0}],
    "revenue_contribution": [{"campaign_id": "c1", "name": "Rabi Push", "revenue": 30000.0, "pct": 75.0}],
    "partner_breakdown": [
        _who(0, active_campaigns=3, campaign_orders=15, campaign_revenue=30000.0, campaign_conversion_rate=12.0),
        _who(1, active_campaigns=1, campaign_orders=5, campaign_revenue=10000.0, campaign_conversion_rate=6.0),
        _who(2, active_campaigns=0, campaign_orders=0, campaign_revenue=0.0, campaign_conversion_rate=0.0),
    ],
}

REWARDS = {
    "period": {"date_from": "2026-11-05", "date_to": "2026-12-04"},
    "summary": {"total_points_issued": 10000, "total_points_issued_change_pct": 10.0, "total_points_redeemed": 4000,
                "total_points_redeemed_change_pct": 0.0, "active_members": 250, "active_members_change_pct": 1.0, "redemption_rate": 40.0,
                "redemption_rate_change": 2.0, "points_expiring_soon": 300, "points_expiring_soon_days": 30},
    "points_trend": [{"label": "W1", "date_from": "2026-11-05", "date_to": "2026-11-11", "issued": 6000, "redeemed": 1000},
                     {"label": "W2", "date_from": "2026-11-12", "date_to": "2026-11-18", "issued": 0, "redeemed": 0},
                     {"label": "W3", "date_from": "2026-11-19", "date_to": "2026-11-25", "issued": 4000, "redeemed": 3000}],
    "top_redeemed_rewards": [{"reward_key": "k1", "label": "Cash back", "redemptions": 30, "points": 3000},
                             {"reward_key": "k2", "label": "Seed kit", "redemptions": 10, "points": 1000}],
    "tier_distribution": {"total": 250, "tiers": [{"key": "gold", "label": "Gold", "level": 2, "color": "#fc0", "members": 50, "pct": 20.0},
                                                  {"key": "silver", "label": "Silver", "level": 1, "color": "#ccc", "members": 200, "pct": 80.0}]},
    "program_performance": [{"program_id": "p-1:pr1", "program_name": "Agro Rewards", "issued": 10000, "redeemed": 4000}],
    "data_as_of": "2026-12-04T05:00:00+00:00",
    "stale_partners": [{"partner_id": "p-3", "last_success": None, "error": DB_ERROR}],
    "partner_breakdown": [
        {"partner_id": "p-1", "partner_name": "Agro One", "partner_code": "PRT-001", "total_points_issued": 8000, "total_points_redeemed": 3000,
         "redemption_rate": 37.5, "active_members": 200},
        {"partner_id": "p-2", "partner_name": "Bharat Seeds", "partner_code": "PRT-002", "total_points_issued": 2000, "total_points_redeemed": 1000,
         "redemption_rate": 50.0, "active_members": 50},
    ],
}

STATS = {"total_users": 1000, "active_users": 900, "admin_count": 4, "super_admin_count": 2, "db_status": "HEALTHY"}

ROUTES = {"/orders": ORDERS, "/invoices": INVOICES, "/inventory": INVENTORY, "/campaigns": CAMPAIGNS, "/rewards": REWARDS}


class Backend:
    """Serves the analytics routes. `down` is a set of route suffixes that answer 500."""

    def __init__(self, down=()):
        self.calls = []
        self.down = set(down)

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/admin/stats"):
            return httpx.Response(200, json={"data": STATS})
        for suffix, body in ROUTES.items():
            if path.endswith("/admin/analytics" + suffix):
                if suffix in self.down:
                    return httpx.Response(500, json={})
                data = {k: v for k, v in body.items() if not (q.get("partner_id") and k == "partner_breakdown")}
                return httpx.Response(200, json={"data": data})
        return httpx.Response(404, json={})

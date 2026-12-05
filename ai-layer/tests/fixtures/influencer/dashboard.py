"""Made-up influencer dashboard data for tests/test_influencer_dashboard.py, behind a fake backend.

Farmer rows carry the farmer's mobile (the real route sends it) and one referral name holds a phone number, so a test can prove nothing
personal reaches the output. 130 farmers and 130 actions, so the totals tools must read more than one page of 100. "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx

TODAY = date(2026, 12, 4)
MOBILE = "9876501234"
PHONE_IN_NAME = "9811122233"


def day(offset: int) -> str:
    return (TODAY - timedelta(days=offset)).isoformat()


def make_farmers(n=130):
    rows = []
    for i in range(n):
        orders = (i % 4) + 1 if i < 100 else 1
        value = 1000.0 * orders + i
        rows.append({"farmer_user_id": f"fu-{i}", "farmer_name": f"Farmer {i:03d}", "farmer_mobile": f"98765{i:05d}",
                     "order_count": orders, "total_order_value": value, "total_commission": 0 if i % 5 == 0 else round(value * 0.02, 2),
                     "last_order_date": f"{day(i)}T10:00:00+00:00"})
    rows.sort(key=lambda r: (-r["order_count"], -r["total_order_value"]))
    return rows


def make_actions(n=130):
    rows = []
    for i in range(n):
        if i % 3 == 2:
            status = "released" if i % 2 else "pending"
            rows.append({"date": day(i), "id": f"RAVI-{i}", "source": "referral", "type": "farmer_registration",
                         "related_to": f"Person {i} {PHONE_IN_NAME}" if i == 2 else f"Person {i}", "commission_amount": 100 if status == "released" else 0,
                         "status": status, "reference_id": f"rt-{i}", "reference_type": "referral_tracking"})
        else:
            status = ("pending", "approved", "rejected", "cancelled")[i % 4]
            rows.append({"date": day(i), "id": f"ORD-{i}", "source": "order", "type": "order_commission", "related_to": f"Order #ORD-{i}",
                         "commission_amount": 50.5 + i, "status": status, "reference_id": f"at-{i}", "reference_type": "order_attribution"})
    return rows


FARMERS = make_farmers()
ACTIONS = make_actions()
KPI = {"registrations": {"count": 12, "growth_pct": 20.0}, "referrals": {"count": 3, "growth_pct": None},
       "visits": {"count": 8, "growth_pct": -50.0}, "demos": {"count": 2, "growth_pct": 100.0},
       "conversions": {"count": 10, "growth_pct": 25.0}, "orders": {"count": 16, "growth_pct": 60.0},
       "total_earnings": {"amount": "4800.50", "growth_pct": 10.0, "currency": "INR"}}
FUNNEL = {"funnel": {"visits": 8, "referrals": 3, "conversions": 10}, "overall_conversion_rate": 125.0,
          "visit_to_referral_rate": 37.5, "referral_to_conversion_rate": 333.33}
TREND = {"granularity": "weekly", "data_points": [
    {"period_start": "2026-11-16", "period_end": "2026-11-22", "orders": 4, "conversions": 3, "earnings": 600},
    {"period_start": "2026-11-23", "period_end": "2026-11-29", "orders": 0, "conversions": 0, "earnings": 0},
    {"period_start": "2026-11-30", "period_end": "2026-12-06", "orders": 12, "conversions": 7, "earnings": 4200.5}]}
CAMPAIGNS = {"campaigns": [{"campaign_id": "c1", "campaign_name": "Rabi Seeds", "orders": 6, "conversions": 6, "earnings": 3000},
                           {"campaign_id": "c2", "campaign_name": "Kharif Pesticide", "orders": 4, "conversions": 4, "earnings": 1000}],
             "total_count": 5}
TERRITORIES = {"territories": [{"territory": "Nalgonda", "orders": 9}, {"territory": "Unknown", "orders": 3},
                               {"territory": "Suryapet", "orders": 4}]}
ORDER_DETAIL = {"reference_type": "order_attribution", "attribution_id": "at-0", "order_id": "o-0", "order_number": "ORD-0", "campaign_name": "Rabi Seeds",
                "order_value": 5000, "commission_amount": 100, "commission_rate": 2, "commission_status_id": "CS002",
                "commission_status": "approved", "attribution_source": "referral_link", "referral_code": "RAVI123",
                "order_date": f"{day(10)}T09:00:00", "territory": "Nalgonda"}
REFERRAL_DETAIL = {"reference_type": "referral_tracking", "referral_tracking_id": "rt-2", "farmer_name": "Chitra", "farmer_mobile": MOBILE,
                   "referral_code": "RAVI123", "referral_status": "SIGNED_UP", "reward_status": "AWARDED", "reward_points": 100,
                   "validated_at": f"{day(5)}T09:00:00"}


def paged(rows, q):
    size, page = int(q.get("page_size", 20)), int(q.get("page", 1))
    pages = -(-len(rows) // size)
    return {"items": rows[(page - 1) * size: page * size], "total": len(rows), "page": page, "page_size": size, "total_pages": pages}


class Backend:
    def __init__(self, farmers=None, actions=None):
        self.calls = []
        self.farmers = FARMERS if farmers is None else farmers
        self.actions = ACTIONS if actions is None else actions

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/kpi-summary"):
            return httpx.Response(200, json={"data": KPI})
        if path.endswith("/referral-funnel"):
            return httpx.Response(200, json={"data": FUNNEL})
        if path.endswith("/order-campaign-performance"):
            return httpx.Response(200, json={"data": TREND})
        if path.endswith("/campaign-performance"):
            return httpx.Response(200, json={"data": CAMPAIGNS})
        if path.endswith("/top-territories"):
            return httpx.Response(200, json={"data": TERRITORIES})
        if path.endswith("/farmer-report"):
            return httpx.Response(200, json={"data": paged(self.farmers, q)})
        if path.endswith("/action-log"):
            rows = [a for a in self.actions if all(not q.get(k) or a[k] == q[k] for k in ("source", "status"))]
            return httpx.Response(200, json={"data": paged(rows, q)})
        if "/action-log/order_attribution/" in path:
            return httpx.Response(200, json={"data": ORDER_DETAIL})
        if "/action-log/referral_tracking/" in path:
            return httpx.Response(200, json={"data": REFERRAL_DETAIL})
        return httpx.Response(404, json={})

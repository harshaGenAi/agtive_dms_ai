"""A made-up influencer campaign world and a fake backend for tests/test_influencer_campaigns.py.

Rows have every field the real routes send (campaign_service/services/campaign_service.py list_my_joined_campaigns,
list_my_joined_partners, list_available_campaigns, get_campaign_detail_for_influencer, _links_to_dicts, get_product_referral_links,
_attributions_to_dicts), including contacts and ids that must not reach the model. "Today" is Friday 2026-12-04 (India).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx

TODAY = date(2026, 12, 4)
PHONE = "9876543210"
EMAIL = "partner.desk@example.com"


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def joined(cid, name, partner, start, end, *, live, status="Active", orders=0, commission=0.0, tier="Silver", products=("Booster",), eff=None, desc="Plain text"):
    return {"campaign_id": cid, "name": name, "description": desc, "status_id": "ACT", "status_name": "Active", "effective_status": "ACT",
            "effective_status_name": eff or status, "is_live": live, "start_date": d(start), "end_date": d(end), "partner_name": partner,
            "products": [{"product_name": p, "product_url": f"https://app.example/r/{cid}{i}", "referral_url": f"https://app.example/r/{cid}{i}"}
                         for i, p in enumerate(products)],
            "tier": tier, "orders": orders, "commission": commission, "joined_at": f"2026-10-0{1 + int(cid[-1]) % 8}T08:00:00+00:00"}


JOINED: list[dict[str, Any]] = [
    joined("C1", "Kharif Booster Drive", "Agri Seeds Ltd", -30, 3, live=True, orders=12, commission=840.5, products=("Booster", "Seed Pack", "Bio Gel")),
    joined("C2", "Rabi Soil Care", "Agri Seeds Ltd", -10, 40, live=True, orders=4, commission=130.0, tier="Gold", products=("Soil Mix",),
           desc="Call the coordinator on 98765 43210 to join"),
    joined("C3", "Drip Irrigation Push", "Green Fields Co", -60, -5, live=False, eff="Expired", orders=0, commission=0.0, tier=None, products=("Drip Kit",)),
    joined("C4", "Spring Preview", "Green Fields Co", 12, 60, live=False, eff="Upcoming", orders=0, commission=0.0, products=()),
    joined("C5", "Pesticide Safety Month", "Crop Guard Pvt", -5, 5, live=True, orders=7, commission=210.25, tier="Bronze", products=("Spray A", "Spray B")),
]

PARTNERS: list[dict[str, Any]] = [
    {"partner_id": "P1", "partner_code": "PRT001", "name": "Agri Seeds Ltd", "email": EMAIL, "mobile": PHONE, "website": "https://agri.example", "city": "Nashik", "state": "MH"},
    {"partner_id": "P2", "partner_code": "PRT002", "name": "Green Fields Co", "email": "gf@example.com", "mobile": "9123456789", "website": None, "city": "Pune", "state": "MH"},
    {"partner_id": "P3", "partner_code": "PRT003", "name": "Crop Guard Pvt", "email": "cg@example.com", "mobile": "9000000001", "website": None, "city": "Indore", "state": "MP"},
    {"partner_id": "P4", "partner_code": "PRT004", "name": "Idle Partner", "email": "ip@example.com", "mobile": "9000000002", "website": None, "city": "Agra", "state": "UP"},
]


def new_campaign(i: int) -> dict[str, Any]:
    live = i % 2 == 0
    return {"campaign_id": f"N{i:03d}", "name": f"New Drive {i}", "campaign_type_id": "T1", "campaign_type_name": "Product Promotion", "status_id": "ACT",
            "status_name": "Active", "effective_status": "ACT" if live else "UPC", "effective_status_name": "Active" if live else "Upcoming",
            "is_live": live, "partner_id": f"P{1 + i % 3}", "description": "Long text", "objective": f"Promote item {i}. Call {PHONE}" if i == 3 else f"Promote item {i}",
            "is_open": i % 3 != 0, "targeted_revenue": 500000, "start_date": d(-3 if live else 9), "end_date": d(20 + i % 5), "promocode": f"PR{i}",
            "qr_applicable": i % 4 == 0, "campaign_document": "https://store/doc.pdf", "published_at": d(-5) + "T09:00:00+00:00", "product_count": 1 + i % 4,
            "created_at": d(-9) + "T09:00:00+00:00", "updated_at": d(-8) + "T09:00:00+00:00"}


NEW: list[dict[str, Any]] = [new_campaign(i) for i in range(130)]


def link(i: int) -> dict[str, Any]:
    camp = JOINED[i % 3]
    return {"referral_link_id": f"rl-{i}", "campaign_id": camp["campaign_id"], "campaign_name": camp["name"], "sku_id": f"sku-{i}",
            "product_name": f"Product {i}", "referral_code": f"CODE{i:04d}", "referral_url": f"https://app.example/r/CODE{i:04d}",
            "click_count": (i * 7) % 23, "created_at": d(-(i % 40)) + "T08:00:00+00:00"}


LINKS: list[dict[str, Any]] = [link(i) for i in range(60)]

DETAIL: dict[str, Any] = {
    **new_campaign(1), "campaign_id": "C1", "name": "Kharif Booster Drive", "campaign_type_name": "Product Promotion", "partner_id": "P1",
    "partner_name": "Agri Seeds Ltd", "objective": "Sell more. Mail desk@example.com", "description": "Plain text",
    "start_date": d(-30), "end_date": d(3), "is_live": True, "effective_status_name": "Active", "tier": "Silver",
    "products": [{"mapping_id": "m1", "sku_id": "sku-1", "product_name": "Booster", "created_at": d(-30), "product_url": "https://app.example/r/A", "referral_url": "https://app.example/r/A", "allocated": True},
                 {"mapping_id": "m2", "sku_id": "sku-2", "product_name": "Seed Pack", "created_at": d(-30), "product_url": None, "referral_url": None, "allocated": False}],
    "performance_overview": {"total_orders": 12, "revenue_generated": 16810.0, "commission_earned": 840.5, "commission_rate": 5.0},
}

PRODUCT_LINKS: dict[str, Any] = {
    "skuId": "sku-1", "productName": "Booster", "influencerId": "inf-1",
    "campaigns": [
        {"campaignId": "C1", "campaignName": "Kharif Booster Drive", "campaignStatus": "ACT", "effectiveStatus": "ACT", "isLive": True, "notLiveMessage": None,
         "isOpen": True, "startDate": d(-30), "endDate": d(3), "promocode": "KB1", "referralLinkId": "rl-1", "referralCode": "CODE1", "referralUrl": "https://app.example/r/CODE1",
         "productUrl": "https://app.example/r/CODE1", "clickCount": 9, "joined": True, "canPromote": True},
        {"campaignId": "C3", "campaignName": "Drip Irrigation Push", "campaignStatus": "ACT", "effectiveStatus": "EXP", "isLive": False, "notLiveMessage": "Campaign ended",
         "isOpen": True, "startDate": d(-60), "endDate": d(-5), "promocode": None, "referralLinkId": "rl-3", "referralCode": "CODE3", "referralUrl": "https://app.example/r/CODE3",
         "productUrl": "https://app.example/r/CODE3", "clickCount": 4, "joined": True, "canPromote": False},
        {"campaignId": "C9", "campaignName": "Other Drive", "campaignStatus": "ACT", "effectiveStatus": "ACT", "isLive": True, "notLiveMessage": None, "isOpen": True,
         "startDate": d(-1), "endDate": d(9), "promocode": None, "referralLinkId": None, "referralCode": None, "referralUrl": None, "productUrl": None,
         "clickCount": 0, "joined": False, "canPromote": False}],
    "campaignCount": 3, "referralUrl": "https://app.example/r/CODE1", "productUrl": "https://app.example/r/CODE1"}

FARMERS = ["Ravi Kumar", "Sita Devi", "Mohan Lal", "Geeta Rani", "Arun Patil", "Kiran Shah", "Lata Joshi"]
PRODUCTS = ["Booster", "Seed Pack", "Soil Mix", "Spray A"]
CAMPAIGN_IDS = [("C1", "Kharif Booster Drive"), ("C2", "Rabi Soil Care"), ("C5", "Pesticide Safety Month")]
ORDER_STATUSES = ["Delivered", "Pending", "Cancelled", "Delivered"]


def order_row(i: int) -> dict[str, Any]:
    cid, cname = CAMPAIGN_IDS[i % 3]
    value = 1000 + i * 10
    status = ("CS001", "Pending") if i % 3 == 0 else ("CS002", "Approved") if i % 3 == 1 else ("CS003", "Rejected")
    farmer: Any = FARMERS[i % 7]
    if i == 5:
        farmer = {"name": "Sita Devi", "email": "sita@example.com", "mobile": PHONE}
    return {"attribution_id": f"at-{i}", "order_id": f"ord-{i}", "order_number": f"SO-2026-{i:05d}", "order_status": ORDER_STATUSES[i % 4], "farmer_name": farmer,
            "campaign_id": cid, "campaign_name": cname, "influencer_id": "inf-1", "influencer_name": "Me Myself", "referral_id": f"rl-{i}",
            "product_name": PRODUCTS[i % 4], "order_value": value, "commission_amount": round(value * 0.05, 2), "commission_status_id": status[0],
            "commission_status": status[1], "created_at": d(-(i % 100)) + "T10:00:00+00:00"}


ORDERS: list[dict[str, Any]] = [order_row(i) for i in range(230)]


def make_backend(orders=None, joined_rows=None):
    seen: list[tuple[str, dict[str, str]]] = []
    all_orders = list(ORDERS) if orders is None else orders
    joined_all = list(JOINED) if joined_rows is None else joined_rows

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        if path.endswith("/campaigns/my/joined-partners"):
            return httpx.Response(200, json={"data": PARTNERS})
        if path.endswith("/campaigns/my/joined"):
            rows = [r for r in joined_all if (not q.get("search") or q["search"].lower() in r["name"].lower())
                    and (not q.get("partner_name") or q["partner_name"].lower() in r["partner_name"].lower())]
            return httpx.Response(200, json={"data": rows})
        if path.endswith("/campaigns/my/new"):
            return httpx.Response(200, json={"data": NEW[skip:skip + limit], "total": len(NEW)})
        if path.endswith("/campaigns/my/referral-links"):
            return httpx.Response(200, json={"data": LINKS})
        if path.endswith("/campaigns/my/orders"):
            rows = [r for r in all_orders if (not q.get("campaign_id") or r["campaign_id"] == q["campaign_id"])
                    and (not q.get("commission_status_id") or r["commission_status_id"] == q["commission_status_id"])
                    and (not q.get("order_status") or r["order_status"].lower() == q["order_status"].lower())
                    and (not q.get("from_date") or r["created_at"][:10] >= q["from_date"])
                    and (not q.get("to_date") or r["created_at"][:10] <= q["to_date"])]
            return httpx.Response(200, json={"data": rows[skip:skip + min(limit, 200)], "total": len(rows)})
        if path.endswith("/campaigns/referral-links/by-product/sku-1"):
            return httpx.Response(200, json={"data": PRODUCT_LINKS})
        if path.endswith("/campaigns/my/C1"):
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/campaigns/my/C4"):
            return httpx.Response(200, json={"data": {**DETAIL, "campaign_id": "C4", "name": "Spring Preview"}})
        return httpx.Response(404, json={"detail": "not found"})

    backend.seen = seen
    return backend

"""A small, made-up partner campaign book (campaigns, influencers, attributed orders, payouts, wallet ledger, tiers) and a fake
backend that serves it.

Rows have every field the real routes send (the campaign_service routers and services were read for each route), so what a
tool keeps and drops is tested against the full shape. Four routes (orders, commission attributions, payout requests and the
wallet ledger) return every row in one response with no paging and no total, like the real ones. "Today" is Tuesday
2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

INFLUENCERS = {
    "i1": {"name": "Asha Rao", "email": "asha.rao@example.com", "mobile": "9876501111", "joined": 3, "last": "2026-10-15T09:00:00+00:00"},
    "i2": {"name": "Ravi Patil", "email": "ravi.patil@example.com", "mobile": "9876502222", "joined": 3, "last": "2026-11-02T09:00:00+00:00"},
    "i3": {"name": "Meena Kale", "email": "meena.kale@example.com", "mobile": "9876503333", "joined": 4, "last": "2026-11-20T09:00:00+00:00"},
    "i4": {"name": "Sunil Verma", "email": "sunil.v@example.com", "mobile": "9876504444", "joined": 1, "last": "2026-11-28T09:00:00+00:00"},
}
IID = {k: f"00000000-0000-0000-0000-0000000000{n:02d}" for n, k in enumerate(INFLUENCERS, 1)}

TYPES = [{"type_id": "TYP1", "name": "Product Promotion"}, {"type_id": "TYP2", "name": "Seasonal Offer"}]
STATUSES = [{"status_id": "DRF", "name": "Draft"}, {"status_id": "ACT", "name": "Active"}, {"status_id": "CMP", "name": "Completed"}]


def effective(status: str, start: str | None, end: str | None) -> tuple[str, str]:
    if status != "ACT":
        return status, {"DRF": "Draft", "CMP": "Completed"}[status]
    if start and TODAY < date.fromisoformat(start):
        return "UPC", "Upcoming"
    if end and TODAY > date.fromisoformat(end):
        return "EXP", "Expired"
    return "ACT", "Active"


# key, name, type, stored status, open, target, start, end, promocode, products
CAMPAIGN_SPECS = [
    ("c1", "Kharif Boost", "TYP1", "ACT", True, 100000, "2026-10-01", "2026-12-31", "KHARIF10", 3),
    ("c2", "Rabi Launch", "TYP2", "ACT", True, 50000, "2026-12-10", "2027-02-28", None, 2),
    ("c3", "Diwali Dhamaka", "TYP2", "ACT", True, 40000, "2026-10-15", "2026-11-20", "DIWALI5", 2),
    ("c4", "Winter Draft", "TYP1", "DRF", True, None, None, None, None, 0),
    ("c5", "Seed Week", "TYP1", "CMP", True, 30000, "2026-09-01", "2026-09-30", None, 2),
    ("c6", "Pesticide Push", "TYP1", "ACT", False, 60000, "2026-11-01", "2026-12-05", "PEST20", 0),
]
CID = {k: f"cccccccc-0000-0000-0000-0000000000{n:02d}" for n, (k, *_rest) in enumerate(CAMPAIGN_SPECS, 1)}
TYPE_NAME = {t["type_id"]: t["name"] for t in TYPES}


def build_campaigns() -> list[dict]:
    rows = []
    for i, (key, name, typ, status, is_open, target, start, end, promo, products) in enumerate(CAMPAIGN_SPECS, 1):
        eff, eff_name = effective(status, start, end)
        rows.append({
            "campaign_id": CID[key], "name": name, "campaign_type_id": typ, "campaign_type_name": TYPE_NAME[typ], "status_id": status,
            "status_name": {"DRF": "Draft", "ACT": "Active", "CMP": "Completed"}[status], "effective_status": eff,
            "effective_status_name": eff_name, "is_live": eff == "ACT", "partner_id": "PRT00001",
            "description": f"{name}: a campaign for the season.", "objective": "Grow sales through influencers.", "is_open": is_open,
            "targeted_revenue": target, "start_date": start, "end_date": end, "promocode": promo, "qr_applicable": key == "c1",
            "campaign_document": f"https://storage.example.com/docs/{key}.pdf" if key == "c1" else None, "published_at": "2026-09-01T00:00:00+00:00" if status != "DRF" else None,
            "product_count": products, "created_at": f"2026-09-{i:02d}T08:00:00+00:00", "updated_at": f"2026-09-{i:02d}T09:00:00+00:00",
        })
    return rows


CAMPAIGNS = build_campaigns()
CAMPAIGN_BY_ID = {c["campaign_id"]: c for c in CAMPAIGNS}
CAMPAIGN_NAME = {c["campaign_id"]: c["name"] for c in CAMPAIGNS}

PRODUCTS = {
    "c1": [("Urea 50kg", "UREA50", 300.0, 330.0), ("DAP 50kg", "DAP50", 1100.0, 1200.0), ("Zinc 1kg", "ZN1", 150.0, 150.0)],
    "c2": [("Seed Pack", "SEED1", 90.0, 100.0), ("Bio Boost", "BIO1", 200.0, 250.0)],
    "c3": [("Urea 50kg", "UREA50", 300.0, 330.0), ("Zinc 1kg", "ZN1", 150.0, 150.0)],
    "c5": [("Seed Pack", "SEED1", 90.0, 100.0), ("DAP 50kg", "DAP50", 1100.0, 1200.0)],
}


def products_of(key: str) -> list[dict]:
    return [{"mapping_id": f"m-{key}-{n}", "sku_id": f"sku-{code}", "product_name": name, "item_code": code, "product_code": f"P-{code}",
             "image_url": f"https://img.example.com/{code}.png", "selling_price": sell, "standard_price": std, "created_at": "2026-09-02T10:00:00+00:00"}
            for n, (name, code, sell, std) in enumerate(PRODUCTS.get(key, []), 1)]


# n, campaign, influencer, farmer, product, order value, commission, commission status, order date
ORDER_SPECS = [
    (1, "c1", "i1", "Farmer A", "Urea 50kg", 20000, 600, "CS002", "2026-10-10"),
    (2, "c1", "i1", "Farmer B", "DAP 50kg", 30000, 900, "CS002", "2026-10-25"),
    (3, "c1", "i2", "Farmer C", "Urea 50kg", 15000, 450, "CS001", "2026-11-20"),
    (4, "c1", "i1", "Farmer D", "Zinc 1kg", 10000, 300, "CS001", "2026-11-27"),
    (5, "c1", "i3", "Farmer E", "DAP 50kg", 25000, 750, "CS003", "2026-11-05"),
    (6, "c3", "i2", "Farmer F", "Urea 50kg", 12000, 360, "CS002", "2026-10-20"),
    (7, "c3", "i3", "Farmer G", "Zinc 1kg", 8000, 240, "CS002", "2026-11-02"),
    (8, "c3", "i1", "Farmer H", "DAP 50kg", 18000, 540, "CS002", "2026-11-10"),
    (9, "c5", "i2", "Farmer I", "Urea 50kg", 9000, 270, "CS002", "2026-09-12"),
    (10, "c5", "i3", "Farmer J", "DAP 50kg", 11000, 330, "CS002", "2026-09-25"),
    (11, "c6", "i2", "Farmer K", "Urea 50kg", 14000, 420, "CS001", "2026-11-25"),
    (12, "c6", "i3", "Farmer L", "Zinc 1kg", 6000, 180, "CS001", "2026-11-28"),
    (13, "c1", "i2", "Farmer M", "DAP 50kg", 22000, 660, "CS003", "2026-10-30"),
    (14, "c1", "i3", "Farmer N", "Urea 50kg", 16000, 480, "CS002", "2026-11-15"),
]
STATUS_NAME = {"CS001": "Pending", "CS002": "Approved", "CS003": "Rejected"}


def build_orders(wallet_shape: bool) -> list[dict]:
    """The attributed orders. The campaign route's row has `referral_id`; the wallet route's has `referral_link_id`, `referral_code`
    and `payment_mode` (18 fields against 16)."""
    rows = []
    for n, camp, inf, farmer, product, value, comm, status, day in ORDER_SPECS:
        row = {
            "attribution_id": f"aaaaaaaa-0000-0000-0000-{n:012d}", "order_id": f"bbbbbbbb-0000-0000-0000-{n:012d}",
            "order_number": f"SO-2026-{n:05d}", "order_status": "Delivered" if n % 3 else "In Transit", "farmer_name": farmer,
            "campaign_id": CID[camp], "campaign_name": CAMPAIGN_NAME[CID[camp]], "influencer_id": IID[inf],
            "influencer_name": INFLUENCERS[inf]["name"], "product_name": product, "order_value": float(value), "commission_amount": float(comm),
            "commission_status_id": status, "commission_status": STATUS_NAME[status], "created_at": f"{day}T10:00:00+00:00",
        }
        if wallet_shape:
            row.update(referral_link_id=f"rl-{n}", referral_code=f"REF{n:04d}", payment_mode="UPI")
        else:
            row["referral_id"] = f"rl-{n}"
        rows.append(row)
    return rows


ORDERS = build_orders(wallet_shape=False)
ATTRIBUTIONS = build_orders(wallet_shape=True)
ATTRIBUTION_BY_ID = {a["attribution_id"]: a for a in ATTRIBUTIONS}


# influencer, amount, status, requested, reviewed, settled, remarks, reference, campaigns
PAYOUT_SPECS = [
    ("i1", 1500.0, "SETTLED", "2026-10-28", "2026-10-30", "2026-11-02", "Approved", "UTR-1001", "Kharif Boost, Diwali Dhamaka"),
    ("i2", 700.0, "APPROVED", "2026-11-20", "2026-11-22", None, "Approved", None, "Kharif Boost, Pesticide Push"),
    ("i3", 900.0, "PENDING", "2026-11-25", None, None, None, None, "Kharif Boost, Pesticide Push"),
    ("i1", 600.0, "PENDING", "2026-11-29", None, None, None, None, "Kharif Boost"),
    ("i2", 300.0, "REJECTED", "2026-11-10", "2026-11-11", None, "Balance too low", None, "Kharif Boost"),
    ("i3", 500.0, "SETTLED", "2026-11-01", "2026-11-03", "2026-11-06", "Approved", "UTR-1002", "Seed Week"),
]


def build_payouts() -> list[dict]:
    rows = []
    for n, (inf, amount, status, asked, reviewed, settled, remarks, ref, camps) in enumerate(PAYOUT_SPECS, 1):
        rows.append({
            "payout_request_id": f"pppppppp-0000-0000-0000-{n:012d}", "wallet_id": f"w-{inf}", "influencer_id": IID[inf],
            "influencer_name": INFLUENCERS[inf]["name"], "partner_id": "PRT00001", "partner_name": "Geetha Partner", "campaign_name": camps,
            "bank_account_id": f"bank-{inf}", "requested_amount": amount, "available_balance_at_request": amount + 400.0,
            "receivable_amount": amount, "status_id": status, "requested_at": f"{asked}T09:00:00+00:00",
            "reviewed_by": "user-1" if reviewed else None, "reviewed_at": f"{reviewed}T09:00:00+00:00" if reviewed else None,
            "review_remarks": remarks, "settlement_reference": ref, "settled_at": f"{settled}T09:00:00+00:00" if settled else None,
        })
    return rows


PAYOUTS = build_payouts()

# influencer, type, amount, closing balance, date, remarks
LEDGER_SPECS = [
    ("i1", "WTT001", 600.0, 600.0, "2026-10-12", "Commission for SO-2026-00001"),
    ("i1", "WTT001", 900.0, 1500.0, "2026-10-26", "Commission for SO-2026-00002"),
    ("i1", "WTT002", 1500.0, 0.0, "2026-11-02", "Payout UTR-1001"),
    ("i2", "WTT001", 360.0, 360.0, "2026-10-22", "Commission for SO-2026-00006"),
    ("i2", "WTT001", 270.0, 630.0, "2026-09-14", "Commission for SO-2026-00009"),
    ("i3", "WTT001", 330.0, 330.0, "2026-09-26", "Commission for SO-2026-00010"),
    ("i3", "WTT002", 500.0, 0.0, "2026-11-06", "Payout UTR-1002"),
    ("i3", "WTT001", 480.0, 480.0, "2026-11-16", "Commission for SO-2026-00014"),
]


def build_ledger() -> list[dict]:
    rows = []
    for n, (inf, kind, amount, closing, day, remarks) in enumerate(LEDGER_SPECS, 1):
        rows.append({
            "ledger_id": f"llllllll-0000-0000-0000-{n:012d}", "wallet_id": f"w-{inf}", "influencer_id": IID[inf], "partner_id": "PRT00001",
            "partner_name": "Geetha Partner", "transaction_type_id": kind, "reference_type": "COMMISSION" if kind == "WTT001" else "PAYOUT",
            "reference_id": f"ref-{n}", "amount": amount, "closing_balance": closing, "remarks": remarks, "transaction_date": f"{day}T10:00:00+00:00",
            "created_at": f"{day}T10:00:00+00:00", "payment_type": "UPI" if kind == "WTT002" else None,
            "order_id": f"bbbbbbbb-0000-0000-0000-{n:012d}" if kind == "WTT001" else None,
        })
    return rows


LEDGER = build_ledger()

TIERS = [
    {"tier_id": "T1", "partner_id": "PRT00001", "level": 1, "name": "Bronze", "color": "#cd7f32", "revenue_min": 0, "revenue_max": 50000,
     "commission_rate": 2.0, "is_active": True, "created_at": "2026-09-01T00:00:00+00:00", "updated_at": "2026-09-01T00:00:00+00:00"},
    {"tier_id": "T3", "partner_id": "PRT00001", "level": 3, "name": "Gold", "color": "#ffd700", "revenue_min": 200000, "revenue_max": None,
     "commission_rate": 5.0, "is_active": True, "created_at": "2026-09-01T00:00:00+00:00", "updated_at": "2026-09-01T00:00:00+00:00"},
    {"tier_id": "T2", "partner_id": "PRT00001", "level": 2, "name": "Silver", "color": "#c0c0c0", "revenue_min": 50000, "revenue_max": 200000,
     "commission_rate": 3.0, "is_active": True, "created_at": "2026-09-01T00:00:00+00:00", "updated_at": "2026-09-01T00:00:00+00:00"},
]


def influencer_rows(campaign_id: str | None) -> list[dict]:
    rows = []
    for key, p in INFLUENCERS.items():
        if campaign_id and not any(o["influencer_id"] == IID[key] and o["campaign_id"] == campaign_id for o in ORDERS) and key != "i4":
            continue
        rows.append({"influencer_id": IID[key], "name": p["name"], "email": p["email"], "mobile": p["mobile"], "campaigns_joined": p["joined"],
                     "last_joined_at": p["last"]})
    return rows


def performance_of(campaign_id: str) -> dict:
    by: dict[str, dict] = {}
    for key, p in INFLUENCERS.items():
        mine = [o for o in ORDERS if o["campaign_id"] == campaign_id and o["influencer_id"] == IID[key]]
        if mine or key == "i4":
            by[key] = {"influencer_id": IID[key], "influencer_name": p["name"], "total_orders": len(mine), "total_revenue": float(sum(o["order_value"] for o in mine)),
                       "total_commission": float(sum(o["commission_amount"] for o in mine)), "reach": {"i1": 120, "i2": 80, "i3": 60, "i4": 10}[key]}
    return {"campaign_id": campaign_id, "influencers": list(by.values())}


def trend_of(campaign_id: str, days: int) -> dict:
    from datetime import timedelta
    out = []
    for back in range(days - 1, -1, -1):
        d = TODAY - timedelta(days=back)
        mine = [o for o in ORDERS if o["campaign_id"] == campaign_id and o["created_at"][:10] == d.isoformat()]
        revenue = float(sum(o["order_value"] for o in mine))
        out.append({"date": d.isoformat(), "average_click_count": 42.86, "orders": len(mine), "revenue": revenue,
                    "commission": float(sum(o["commission_amount"] for o in mine)), "average_order_value": round(revenue / len(mine), 2) if mine else 0.0})
    return {"campaign_id": campaign_id, "period_days": days, "trend": out}


ANALYTICS = {
    "summary": {"active_campaigns": 2, "active_campaigns_change_pct": 0.0, "total_participants": 270, "total_participants_change_pct": None,
                "campaign_orders": 6, "campaign_orders_change_pct": 20.0, "campaign_revenue": 88000.0, "campaign_revenue_change_pct": 10.5,
                "campaign_conversion_rate": 2.2, "campaign_conversion_rate_change_pct": 0.4},
    "performance": [{"campaign_id": CID["c1"], "name": "Kharif Boost", "revenue": 60000.0}, {"campaign_id": CID["c6"], "name": "Pesticide Push", "revenue": 20000.0}],
    "participation_trend": [{"week": "W1", "week_start": "2026-11-02", "participants": 2, "orders": 2}, {"week": "W2", "week_start": "2026-11-09", "participants": 0, "orders": 0},
                            {"week": "W3", "week_start": "2026-11-16", "participants": 1, "orders": 1}, {"week": "W4", "week_start": "2026-11-23", "participants": 3, "orders": 3}],
    "conversion_funnel": [{"stage": "Participants", "count": 270, "pct": 100.0}, {"stage": "Orders Placed", "count": 6, "pct": 2.2}, {"stage": "Completed Orders", "count": 5, "pct": 1.9}],
    "revenue_contribution": [{"campaign_id": CID["c1"], "name": "Kharif Boost", "revenue": 60000.0, "pct": 68.2},
                             {"campaign_id": CID["c6"], "name": "Pesticide Push", "revenue": 20000.0, "pct": 22.7},
                             {"campaign_id": None, "name": "Others", "revenue": 8000.0, "pct": 9.1}],
}


def _paged(rows: list, q: dict, default: int, cap: int) -> list:
    skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", default)), cap)
    return rows[skip:skip + limit]


def _list_campaigns(q: dict) -> list:
    rows = list(CAMPAIGNS)
    if q.get("search"):
        rows = [c for c in rows if q["search"].lower() in c["name"].lower() or q["search"] == c["campaign_id"]]
    if q.get("status_id"):
        rows = [c for c in rows if c["status_id"] == q["status_id"]]
    if q.get("type_id"):
        rows = [c for c in rows if c["campaign_type_id"] == q["type_id"]]
    if q.get("is_open") is not None:
        rows = [c for c in rows if str(c["is_open"]).lower() == q["is_open"].lower()]
    key = q.get("sort_by", "created_at")
    return sorted(rows, key=lambda c: (c.get(key) is None, c.get(key)), reverse=q.get("sort_dir", "desc") == "desc")


def _filter_orders(source: list, q: dict) -> list:
    rows = list(source)
    if q.get("campaign_id"):
        rows = [r for r in rows if r["campaign_id"] == q["campaign_id"]]
    if q.get("influencer_id"):
        rows = [r for r in rows if r["influencer_id"] == q["influencer_id"]]
    if q.get("status_id"):
        rows = [r for r in rows if r["commission_status_id"] == q["status_id"]]
    if q.get("order_date"):
        rows = [r for r in rows if r["created_at"][:10] == q["order_date"]]
    return sorted(rows, key=lambda r: r["created_at"], reverse=True)


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/campaigns" in path:
        route = path.split("/campaigns", 1)[1].strip("/")
        if route == "":
            rows = _list_campaigns(q)
            return ok(_paged(rows, q, 10, 100), len(rows))
        if route == "types":
            return ok(TYPES)
        if route == "statuses":
            return ok(STATUSES)
        if route == "summary":
            running = len([c for c in CAMPAIGNS if c["is_live"]])
            by = {s: sum(o["commission_amount"] for o in ORDERS if o["commission_status_id"] == s) for s in ("CS001", "CS002", "CS003")}
            return ok({"total_campaigns": len(CAMPAIGNS), "total_active_campaigns": running, "total_commission": sum(by.values()), "pending_commission": by["CS001"]})
        if route == "orders/summary":
            by = {s: sum(o["commission_amount"] for o in ORDERS if o["commission_status_id"] == s) for s in ("CS001", "CS002", "CS003")}
            return ok({"total_commission": sum(by.values()), "paid_commission": by["CS002"], "pending_commission": by["CS001"], "total_payout_requests": len(PAYOUTS)})
        if route == "orders":
            return ok(_filter_orders(ORDERS, q))                                   # every row, no paging, no total
        if route == "influencers":
            rows = influencer_rows(q.get("campaign_id"))
            if q.get("sort_dir") == "desc":
                rows = sorted(rows, key=lambda r: r["name"], reverse=True)
            return ok(_paged(rows, q, 20, 200), len(rows))
        if route == "analytics":
            return ok(ANALYTICS)
        cid, _, rest = route.partition("/")
        camp = CAMPAIGN_BY_ID.get(cid)
        if not camp:
            return httpx.Response(404, json={"detail": "Campaign not found"})
        key = next(k for k, v in CID.items() if v == cid)
        if rest == "products":
            return ok(products_of(key))
        if rest == "analytics/performance":
            return ok(performance_of(cid))
        if rest == "analytics/performance-trends":
            return ok(trend_of(cid, int(q.get("days", 7))))
        return ok({**camp, "products": products_of(key)})

    if "/wallet" in path:
        route = path.split("/wallet", 1)[1].strip("/")
        if route == "commission-attributions":
            rows = _filter_orders(ATTRIBUTIONS, q)
            return ok(rows)
        if route.startswith("commission-attributions/"):
            row = ATTRIBUTION_BY_ID.get(route.rsplit("/", 1)[1])
            return ok(row) if row else httpx.Response(404, json={"detail": "Commission attribution not found"})
        if route == "payout-requests/summary":
            n = lambda s: sum(p["status_id"] == s for p in PAYOUTS)
            return ok({"total_payout_requests": len(PAYOUTS), "pending_requests": n("PENDING"), "approved_requests": n("APPROVED"), "settled_requests": n("SETTLED"),
                       "total_amount_settled": sum(p["requested_amount"] for p in PAYOUTS if p["status_id"] == "SETTLED")})
        if route == "payout-requests":
            rows = list(PAYOUTS)
            if q.get("status_id"):
                rows = [p for p in rows if p["status_id"] == q["status_id"]]
            if q.get("search"):
                rows = [p for p in rows if q["search"].lower() in p["influencer_name"].lower() or q["search"] == p["payout_request_id"]]
            if q.get("campaign_id"):
                name = CAMPAIGN_NAME.get(q["campaign_id"], "")
                rows = [p for p in rows if name in p["campaign_name"]]
            if q.get("requested_date"):
                rows = [p for p in rows if p["requested_at"][:10] == q["requested_date"]]
            return ok(sorted(rows, key=lambda p: p["requested_at"], reverse=True))
        if route == "transactions":
            return ok(LEDGER)
    if "/partner" in path:
        route = path.split("/partner", 1)[1].strip("/")
        if route == "commission-tiers":
            return ok(sorted(TIERS, key=lambda t: t["level"]))
        if route.startswith("influencers/") and route.endswith("/tier"):
            inf = route.split("/")[1]
            if inf == IID["i1"]:
                t = TIERS[0]
                return ok({**t, "influencer_id": inf, "effective_from": "2026-09-01T00:00:00+00:00"})
            if inf == IID["i3"]:
                t = TIERS[2]
                return ok({**t, "influencer_id": inf, "effective_from": "2026-11-10T00:00:00+00:00"})
            return httpx.Response(404, json={"detail": "No tier assigned to this influencer"})
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

"""A made-up promocode list and a fake backend (promotion_service router, service and repository were read).

Rows carry what the real route sends that must NOT reach the model (ids of the people a private code is for, staff ids, redemption row ids).
Dates are relative to today so statuses stay true. The route does not leave deleted codes out and never flips a code to expired: the fixture
has a code stored as active whose end date has passed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

TODAY = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def stamp(offset: int) -> str:
    return (datetime.combine(TODAY, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=offset, hours=6)).isoformat()


# code, type, value, cap, min order, from, to, per user, total limit, visibility, status, used, eligible ids, description
SPEC = [
    ("KHARIF10", "percentage", "10.00", "200.00", "500.00", -20, 10, 1, 100, "public", "active", 40, [], "Kharif season offer"),
    ("FLAT100", "flat_amount", "100.00", None, "1000.00", -5, 3, 2, 10, "public", "active", 10, [], "Flat 100 call 9876543210 for help"),
    ("OLDONE", "percentage", "5.00", None, "0.00", -90, -30, 1, None, "public", "active", 7, [], "Stored active, ended"),
    ("SOON", "flat_amount", "50.00", None, "200.00", 4, 30, 1, 50, "public", "active", 0, [], None),
    ("VIP", "percentage", "20.00", "500.00", "0.00", -10, 60, 1, 5, "private", "active", 4, ["u-1", "u-2", "u-3"], "Mail ops@example.com"),
    ("PAUSED", "percentage", "15.00", None, "300.00", -10, 60, 1, None, "inactive", "inactive", 2, [], "paused"),
    ("DRAFT1", "flat_amount", "75.00", None, "0.00", -1, 20, 1, None, "public", "draft", 0, [], None),
    ("DONE", "percentage", "8.00", None, "0.00", -60, -10, 1, None, "public", "expired", 12, [], "ended"),
]


def promos():
    return [{"promocode_id": i, "code": c, "description": d, "discount_type": t, "discount_value": v, "max_discount_cap": cap, "min_order_value": mo,
             "valid_from": stamp(f), "valid_to": stamp(to), "usage_limit_per_user": pu, "total_usage_limit": tl, "visibility": vis, "status": st,
             "current_usage": used, "eligible_user_ids": elig, "created_by": "11111111-aaaa-bbbb-cccc-000000000001", "created_at": stamp(-100),
             "updated_by": "11111111-aaaa-bbbb-cccc-000000000002", "updated_at": stamp(-2)}
            for i, (c, t, v, cap, mo, f, to, pu, tl, vis, st, used, elig, d) in enumerate(SPEC, 1)]


PROMOS = promos()

# user id, name, order, amount, days ago
USAGE_SPEC = [("u-1", "Asha Rao", "o-1", "27.00", 1), ("u-2", "Ravi Kumar", "o-2", "40.50", 3), ("u-1", "Asha Rao", "o-3", "10.00", 8),
              ("u-3", "Meena Devi", "o-4", "100.00", 40), ("u-2", "Ravi Kumar", None, "5.50", 41)]


def usage():
    return [{"usage_id": 900 + i, "user_id": u, "user_name": n, "order_id": o, "discount_amount_applied": a, "used_at": stamp(-ago)}
            for i, (u, n, o, a, ago) in enumerate(USAGE_SPEC)]


USAGE = usage()


def page(rows, q):
    lo = int(q.get("skip", 0))
    return rows[lo:lo + int(q.get("limit", 10))]


def make_backend(promo_rows=None, usage_rows=None):
    pr, us = (PROMOS if promo_rows is None else promo_rows), (USAGE if usage_rows is None else usage_rows)

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        tail = path.rstrip("/").rsplit("/promotions", 1)[-1]
        if tail == "/stats":
            counts = {s: sum(p["status"] == s for p in pr) for s in ("active", "expired", "inactive", "draft")}
            return httpx.Response(200, json={"data": {"total": len(pr), **counts}})
        if tail.endswith("/usage"):
            return httpx.Response(200, json={"data": page(us, q), "total": len(us)})
        if tail in ("", "/"):
            rows = [p for p in pr if (not q.get("status") or p["status"] == q["status"]) and (not q.get("visibility") or p["visibility"] == q["visibility"])]
            return httpx.Response(200, json={"data": page(rows, q), "total": len(rows)})
        one = [p for p in pr if str(p["promocode_id"]) == tail.strip("/")]
        return httpx.Response(200, json={"data": one[0]}) if one else httpx.Response(404, json={})

    return backend


backend = make_backend()

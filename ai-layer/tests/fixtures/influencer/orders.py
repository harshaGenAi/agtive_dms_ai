"""Made-up influencer order history (GET /orders/influencer/order-history) for tests/test_influencer_orders.py. Today is 2026-12-04."""
from __future__ import annotations

from typing import Any

FARMERS = {
    "f-1": ("Ramesh Patil", "FRM0001"),
    "f-2": ("Sita Devi", "FRM0002"),
    "f-3": ("Mohan Rao", "FRM0003"),
}
INFLUENCER_NAME = "Influ Encer"
SECRETS = ("9876543210", "ramesh@example.com", "4821", "Plot 4", "geo", "dispatch_details", "delivery_pin", "u-secret")


def order(n: int, farmer: str | None, status: str, created: str, net: float, items=None, requester="FARMER", **extra) -> dict[str, Any]:
    name, code = FARMERS.get(farmer, (INFLUENCER_NAME, "INF0001"))
    items = items or [("Urea", 2, 100.0)]
    lines = [{"item_id": f"i-{n}-{k}", "sku_id": "s", "product_name": p, "category": "Fertiliser", "ordered_qty": q, "delivered_qty": None,
              "unit_price": price, "discount_percent": 0, "amount": q * price, "image": "https://img/x.png", "gst_rate": 5,
              "redemption_request_id": "r"} for k, (p, q, price) in enumerate(items)]
    return {"order_id": f"o-{n}", "order_number": f"ORD-{n:03d}", "order_status": status, "created_at": f"{created}T08:00:00+00:00",
            "updated_at": f"{created}T09:00:00+00:00", "closed_at": None, "expected_delivery_date": None, "payment_terms": "Prepaid",
            "total_amount": net, "product_discount": 0.0, "coupon_discount": 5.0, "coupon_code": "SAVE5", "points_discount": 0.0,
            "total_discount": 5.0, "tax_amount": 0.0, "net_amount": net, "total_products": len(lines), "total_quantity": sum(q for _, q, _ in items),
            "invoice_number": None, "requester_type": requester, "partner_id": "RET-1", "dealer_id": "u-secret",
            "ordered_by": "u-secret", "farmer_id": farmer if requester == "FARMER" else "inf-self",
            "farmer_code": code, "farmer_name": name, "farmer_mobile": "9876543210",
            "delivery_details": {"delivery_pin": "4821", "address": "Plot 4, Khed road", "geo": [1, 2]},
            "dispatch_details": {"driver_mobile": "9123456780"}, "items": lines, **extra}


ORDERS = [
    order(1, "f-1", "Collected", "2026-11-03", 200.0),
    order(2, "f-1", "Ready for Pickup", "2026-11-28", 300.0, items=[("DAP", 1, 300.0)], updated_at="2026-12-01T09:00:00+00:00"),
    order(3, "f-2", "Order Closed", "2026-11-20", 450.0, items=[("Urea", 3, 150.0)]),
    order(4, "f-2", "CANCELLED", "2026-12-01", 999.0),
    order(5, "f-3", "Sales Order Created", "2026-12-02", 120.0, items=[("Seed", 1, 120.0)]),
    order(6, None, "Collected", "2026-10-15", 80.0, requester="INFLUENCER"),
    order(7, "f-1", "APPROVED", "2026-12-03", 60.0),
]


def make_backend(orders=None, page_cap=100):
    """A fake order-history route: the backend's own status default (completed), filters, skip and limit."""
    source = ORDERS if orders is None else orders
    seen: list[dict[str, str]] = []

    def backend(request):
        import httpx
        seen.append(dict(request.url.params))
        path = request.url.path
        if path.endswith("/orders/influencer/order-history"):
            p = request.url.params
            rows = list(source)
            status = p.get("status", "completed")
            if status.lower() == "completed":
                rows = [r for r in rows if r["order_status"] in ("Delivered", "Collected", "Order Closed")]
            elif status.lower() == "processing":
                rows = [r for r in rows if r["order_status"] not in ("Delivered", "Collected", "Order Closed", "CANCELLED")]
            elif status.lower() != "all":
                rows = [r for r in rows if r["order_status"] == status]
            if p.get("farmer_id"):
                rows = [r for r in rows if r["farmer_id"] == p["farmer_id"]]
            if p.get("date_from"):
                rows = [r for r in rows if r["created_at"][:10] >= p["date_from"]]
            if p.get("date_to"):
                rows = [r for r in rows if r["created_at"][:10] <= p["date_to"]]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 10)), page_cap)
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        if "/orders/influencer/tracking/" in path:
            if path.endswith("/o-404"):
                return httpx.Response(403, json={"detail": "Access denied"})
            return httpx.Response(200, json={"data": {
                "order_id": "o-2", "order_number": "ORD-002", "order_status": "Ready for Pickup", "is_terminal": False,
                "created_at": "2026-11-28T08:00:00+00:00", "updated_at": "2026-12-01T09:00:00+00:00", "closed_at": None,
                "dealer_info": {"name": "Green Agro", "dealer_code": "RET-1", "primary_contact_mobile": "9876543210",
                                "primary_contact_email": "ramesh@example.com", "gst_number": "29ABCDE1234F1Z5", "dealer_otp": "4821",
                                "address_line1": "Plot 4"},
                "steps": [{"status": "APPROVED", "label": "x", "done": True, "current": False}],
                "current_step": {"status": "Ready for Pickup", "label": "Ready for Pickup", "done": True, "current": True},
                "status_history": [
                    {"timestamp": "2026-11-28T08:00:00+00:00", "status": "Sales Order Created", "note": "Request submitted"},
                    {"timestamp": "2026-11-29T08:00:00+00:00", "status": "APPROVED", "note": "Approved by 11111111-2222-3333-4444-555555555555"},
                    {"timestamp": "2026-12-01T09:00:00+00:00", "status": "Ready for Pickup", "note": "Ready"}],
                "poll_interval_seconds": 30}})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend

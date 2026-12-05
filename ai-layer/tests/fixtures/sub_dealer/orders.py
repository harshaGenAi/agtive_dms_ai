"""A small, made-up sub-dealer order book and a fake backend that serves it (SDL003).

The sub-dealer BOUGHT some orders from its dealer (requester_type SUB_DEALER) and SOLD others to its retailers (requester_type
RETAILER). Contacts, GST, a delivery PIN and an address are put on the detail and tracking replies so tests can check that none of
them reaches the model. "Today" is 2026-11-30.
"""
from __future__ import annotations

import json
from datetime import date

import httpx

TODAY = date(2026, 11, 30)
SECRETS = ["9876543210", "buyer@example.com", "29ABCDE1234F1Z5", "482913", "12 Market Road", "ABCDE1234F", "98765 43210"]

OPEN = {"Sales Order Created", "APPROVED", "Invoice", "Dispatched", "In Transit", "Ready for Pickup"}


def _order(i, requester, status, placed, net, product="Urea", qty=10, due="2026-12-10", terms="Credit", buyer="Green Retail",
           delivered=None):
    return {
        "order_id": f"id{i}", "order_number": f"SO-{i:03d}", "order_status": status, "requester_type": requester,
        "parent_type": "DEALER" if requester == "SUB_DEALER" else "SUB_DEALER",
        "net_amount": net, "total_amount": net * 0.9, "total_discount": 5.0, "tax_amount": 10.0,
        "created_at": f"{placed}T08:00:00+00:00", "updated_at": f"{placed}T09:00:00+00:00",
        "expected_delivery_date": due, "payment_terms": terms,
        "dealer_name": "Sub Dealer Self" if requester == "SUB_DEALER" else buyer, "dealer_id": f"d{i}",
        "farmer_mobile": "9876543210", "dealer_otp": "482913",
        "items": [{"product_name": product, "ordered_qty": qty, "dispatched_qty": qty if delivered else 0,
                   "delivered_qty": qty if delivered else 0, "amount": net * 0.9, "unit_price": 100}],
        "delivery_details": {"delivered_at": f"{delivered}T10:00:00+00:00"} if delivered else {},
    }


ORDERS = [
    _order(1, "SUB_DEALER", "Delivered", "2026-11-02", 1000, "Urea", 10, due="2026-11-12", delivered="2026-11-10"),
    _order(2, "SUB_DEALER", "In Transit", "2026-11-20", 500, "DAP", 5, due="2026-11-25"),
    _order(3, "SUB_DEALER", "CANCELLED", "2026-11-05", 300, "Zinc", 3),
    _order(4, "RETAILER", "Delivered", "2026-11-03", 400, "Urea", 4, due="2026-11-08", delivered="2026-11-12", buyer="Green Retail"),
    _order(5, "RETAILER", "Sales Order Created", "2026-11-25", 250, "DAP", 2, buyer="Kisan Mart"),
    _order(6, "RETAILER", "Ready for Pickup", "2026-11-22", 150, "Urea", 1, terms="Cash", buyer="Green Retail"),
    _order(7, "RETAILER", "CANCELLED", "2026-11-15", 90, "Zinc", 1, buyer="Kisan Mart"),
    _order(8, "RETAILER", "APPROVED", "2026-10-28", 600, "Urea", 6, due="2026-11-05", buyer="Kisan Mart"),
]
BY_ID = {o["order_id"]: o for o in ORDERS}

HISTORY = {
    "id2": [("Sales Order Created", "2026-11-20"), ("APPROVED", "2026-11-21"), ("Invoice", "2026-11-22"), ("In Transit", "2026-11-24")],
    "id5": [("Sales Order Created", "2026-11-25")],
    "id6": [("Sales Order Created", "2026-11-22"), ("APPROVED", "2026-11-23"), ("Ready for Pickup", "2026-11-26")],
    "id8": [("Sales Order Created", "2026-10-28"), ("APPROVED", "2026-11-01")],
}


def _day(o):
    return o["created_at"][:10]


class Backend:
    """order_service as the tools see it: scoped list with filters and paging, summary, history, detail, tracking."""

    def __init__(self, orders=None, page_cap=100):
        self.orders = list(ORDERS if orders is None else orders)
        self.requests: list[httpx.Request] = []
        self.page_cap = page_cap

    def _filter(self, q, rows):
        if q.get("requester_type"):
            rows = [r for r in rows if r["requester_type"] in q["requester_type"].split(",")]
        status = q.get("status")
        if status == "processing":
            rows = [r for r in rows if r["order_status"] in OPEN]
        elif status == "completed":
            rows = [r for r in rows if r["order_status"] in ("Delivered", "Collected", "Order Closed")]
        elif status:
            rows = [r for r in rows if r["order_status"] == status]
        if q.get("date_from"):
            rows = [r for r in rows if _day(r) >= q["date_from"]]
        if q.get("date_to"):
            rows = [r for r in rows if _day(r) <= q["date_to"]]
        if q.get("search"):
            s = q["search"].lower()
            rows = [r for r in rows if s in r["order_number"].lower() or s in r["dealer_name"].lower()]
        return rows

    def __call__(self, request):
        self.requests.append(request)
        q = dict(request.url.params)
        path = request.url.path.split("/api/v1")[-1] if "/api/v1" in request.url.path else request.url.path
        rows = sorted(self.orders, key=lambda r: r["created_at"], reverse=True)
        if path.endswith("/orders/list-orders") or path.endswith("/orders/order-history"):
            rows = self._filter(q, rows)
            if path.endswith("order-history"):
                rows = [r for r in rows if r["order_status"] in ("Delivered", "Collected", "Order Closed")]
            skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", 10)), self.page_cap)
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        if path.endswith("/orders/order-summary"):
            def n(s):
                return sum(1 for r in self.orders if r["order_status"] == s)
            return httpx.Response(200, json={"data": {
                "total": len(self.orders), "sales_order": n("Sales Order Created"), "invoice": n("Invoice"),
                "dispatch": n("Dispatched"), "in_transit": n("In Transit"), "delivered": n("Delivered"),
                "order_closed": n("Order Closed"), "collected": n("Collected"),
                "total_value": sum(r["net_amount"] for r in self.orders)}})
        if "/orders/tracking/" in path:
            oid = path.rsplit("/", 1)[-1]
            o = BY_ID.get(oid)
            if not o:
                return httpx.Response(404, json={"detail": "not found"})
            hist = HISTORY.get(oid) or [(o["order_status"], _day(o))]
            return httpx.Response(200, json={"data": {
                "order_id": oid, "order_number": o["order_number"], "order_status": o["order_status"],
                "is_terminal": o["order_status"] not in OPEN, "created_at": o["created_at"], "updated_at": o["updated_at"],
                "status_history": [{"timestamp": f"{d}T09:00:00+00:00", "status": s, "label": s, "note": "ok"} for s, d in hist],
                "dealer_info": {"dealer_code": "DC1", "name": o["dealer_name"],
                                "dealer_type": "SUB_DEALER" if o["requester_type"] == "SUB_DEALER" else "RETAILER",
                                "contact_person": "Ravi", "mobile": "9876543210", "email": "buyer@example.com",
                                "territory": "North", "dealer_otp": "482913", "gst_number": "29ABCDE1234F1Z5"}}})
        if "/orders/get-order/" in path:
            oid = path.rsplit("/", 1)[-1]
            o = BY_ID.get(oid)
            if not o:
                return httpx.Response(404, json={"detail": "not found"})
            return httpx.Response(200, json={"data": {
                **o, "farmer_name": None, "fpo_contact_person": "Suresh 9876543210", "contact_person_mobile": "9876543210",
                "dealer_info": {"dealer_code": "DC1", "name": o["dealer_name"], "dealer_type": "RETAILER",
                                "mobile": "9876543210", "email": "buyer@example.com", "gst_number": "29ABCDE1234F1Z5",
                                "company_address": "12 Market Road", "contact_person": "Ravi", "dealer_otp": "482913",
                                "territory": "North", "credit_period": 30},
                "delivery_details": {**o["delivery_details"], "delivered_address": "12 Market Road", "received_by": "Anil"},
                "dispatch_details": {"lr_number": "LR1", "transport_partner": "TP", "dealer_otp": "482913"}}})
        return httpx.Response(404, json={"detail": "no such route in the fixture"})


def text_of(result) -> str:
    return result.content if hasattr(result, "content") else json.dumps(result)

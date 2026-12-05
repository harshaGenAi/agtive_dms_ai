"""A small, made-up sub-dealer return book and a fake backend that serves it (SDL011).

RAISED returns go from the sub-dealer to its dealer (requester_type SUB_DEALER, dealer_name is the sub-dealer itself, the supplier is
partner_name); RECEIVED returns come from its retailers (requester_type RETAILER, dealer_name is the retailer). Remarks carry a
phone number and an email so tests can check they are masked. "Today" is 2026-11-30.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 11, 30)
SECRETS = ["9876543210", "boss@example.com", "98765 43210", "ABCDE1234F"]


def _ret(i, requester, status, raised, qty, amount, reason="DAMAGED", product="Urea", retailer="Green Retail", approved=None,
         remarks="call 9876543210 or boss@example.com"):
    own = requester == "SUB_DEALER"
    return {
        "return_id": f"r{i}", "return_number": f"RET-{i:03d}", "return_reason": reason, "return_mode": "CREDIT_NOTE", "status": status,
        "requester_type": requester, "parent_type": "DEALER" if own else "SUB_DEALER",
        "dealer_name": "Sub Dealer Self" if own else retailer, "dealer_code": "SD1" if own else f"RT{i}", "dealer_type": "x",
        "partner_name": "North Dealer" if own else None, "partner_code": "DL1" if own else None,
        "order_id": f"o{i % 3}", "total_quantity": qty, "total_amount": amount, "total_products": 1,
        "remarks": remarks, "rejection_reason": "bad photo ABCDE1234F" if status == "REJECTED" else None,
        "approved_by_name": {"name": "Asha", "email": "boss@example.com"} if approved else None, "approved_on": approved,
        "created_by_name": "Ravi", "created_on": f"{raised}T08:00:00+00:00", "from_entity_id": "SD-OWN", "to_entity_id": "X",
        "items": [{"product_name": product, "category_name": "Fert", "quantity": qty, "unit_price": amount / qty, "total_amount": amount,
                   "damage_severity": "HIGH" if reason == "DAMAGED" else None, "sku_id": "secret-sku", "remarks": "ring 98765 43210"}],
        "status_history": [{"status": "SUBMITTED", "changed_on": f"{raised}T08:00:00+00:00", "remarks": "x", "changed_by_name": "Ravi"}],
        "attachments": [{"file_name": "p.jpg", "file_path": "https://blob/x.jpg", "uploaded_by": "u", "uploaded_on": raised}],
    }


RETURNS = [
    _ret(1, "SUB_DEALER", "COMPLETED", "2026-11-02", 10, 1000, approved="2026-11-05"),
    _ret(2, "SUB_DEALER", "SUBMITTED", "2026-11-20", 5, 500, "EXPIRED", "DAP"),
    _ret(3, "SUB_DEALER", "REJECTED", "2026-11-04", 2, 200),
    _ret(4, "RETAILER", "SUBMITTED", "2026-11-18", 4, 400, retailer="Green Retail"),
    _ret(5, "RETAILER", "SUBMITTED", "2026-11-25", 6, 900, "EXPIRED", "DAP", retailer="Kisan Mart"),
    _ret(6, "RETAILER", "APPROVED", "2026-11-10", 3, 300, retailer="Kisan Mart", approved="2026-11-12"),
    _ret(7, "RETAILER", "CANCELLED", "2026-11-12", 1, 100, retailer="Green Retail"),
]
BY_ID = {r["return_id"]: r for r in RETURNS}

RETURNABLE = [{"order_id": "o9", "order_number": "SO-009", "order_status": "Delivered", "created_at": "2026-11-01", "warehouse_id": "w1",
               "source_indent_id": "IND1", "indent_id": "IND1",
               "items": [{"item_id": "i1", "sku_id": "s1", "product_name": "Urea", "quantity": 10, "dealer_price": 90.0,
                          "batches": [{"warehouse_id": "w1", "batch_number": "B1", "expiry_date": "2026-10-01", "available_qty": 4,
                                       "is_expired": True},
                                      {"warehouse_id": "w1", "batch_number": "B2", "expiry_date": "2027-10-01", "available_qty": 6,
                                       "is_expired": False}],
                          "batch_number": None, "is_expired": True},
                         {"item_id": "i2", "sku_id": "s2", "product_name": "DAP", "quantity": 2, "dealer_price": 50.0, "batches": [],
                          "batch_number": None, "is_expired": False}]}]


class Backend:
    def __init__(self, returns=None):
        self.returns = list(RETURNS if returns is None else returns)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        q = dict(request.url.params)
        path = request.url.path
        if path.endswith("/returns/list-returns"):
            rows = sorted(self.returns, key=lambda r: r["created_on"], reverse=True)
            if q.get("status"):
                rows = [r for r in rows if r["status"] == q["status"]]
            if q.get("return_reason"):
                rows = [r for r in rows if r["return_reason"] == q["return_reason"]]
            if q.get("date_from"):
                rows = [r for r in rows if r["created_on"][:10] >= q["date_from"]]
            if q.get("date_to"):
                rows = [r for r in rows if r["created_on"][:10] < q["date_to"]]
            if q.get("search"):
                rows = [r for r in rows if q["search"].lower() in r["return_number"].lower()]
            skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", 10)), 100)
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        if "/returns/get-return/" in path:
            r = BY_ID.get(path.rsplit("/", 1)[-1])
            if not r:
                return httpx.Response(404, json={"detail": "nope"})
            return httpx.Response(200, json={"data": {**r, "credit_note": {"credit_note_number": "CN-1", "total_amount": 1, "status": "x"}}})
        if path.endswith("/returns/orders"):
            return httpx.Response(200, json={"data": RETURNABLE})
        if "/returns/orders/" in path:
            o = RETURNABLE[0]
            return httpx.Response(200, json={"data": {**o, "total_amount": 100.0, "discount_amount": 1.0, "gst_amount": 5.0,
                                                      "net_amount": 104.0, "return_id": "r1", "return_number": "RET-001",
                                                      "return_status": "SUBMITTED",
                                                      "attachments": [{"file_name": "p.jpg", "url": "https://blob/x", "uploaded_by": "u",
                                                                       "uploaded_on": "2026-11-01"}]}})
        if "/orders/get-order/" in path:
            return httpx.Response(200, json={"data": {"order_number": "SO-0" + path[-1], "order_status": "Delivered",
                                                      "dealer_info": {"mobile": "9876543210"}}})
        return httpx.Response(404, json={"detail": "no such route"})

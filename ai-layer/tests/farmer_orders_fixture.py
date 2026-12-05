"""A fake backend for the farmer order, invoice and return tools, with made-up data shaped like the real routes
(order_service/router.py _fmt, invoice_router.py _fmt, returns_service/router.py _fmt for org_type FARMER).

The farmer's own name and phone sit on every order (dealer_name, farmer_name, farmer_mobile) as the real backend sends
them, so the tests can check they never reach the model. The seller is only a retailer id on the list routes; get-order
and tracking name it in dealer_info (which also carries a phone and an email here, for the same reason).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

import httpx

FARMER_NAME = "Ramesh Patil"
FARMER_PHONE = "9876543210"
RETAILER_PHONE = "9123456780"
RETAILER_EMAIL = "shop@example.com"
RETAILERS = {"R1": "Green Agro Store", "R2": "Kisan Seva Kendra", "R3": "Bhoomi Traders"}
TODAY = date(2026, 12, 4)

STATUSES = ["Sales Order Created", "APPROVED", "Invoice", "Ready for Pickup", "Collected", "Order Closed", "CANCELLED",
            "Collected", "Order Closed", "Ready for Pickup"]
PRODUCTS = ["Urea 45kg", "DAP 50kg", "Neem Oil 1L", "Hybrid Maize Seed 4kg"]


def _ts(day: date, hour: int = 8) -> str:
    return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc).isoformat(sep=" ")


def make_orders(n: int = 130) -> list[dict]:
    """n orders, newest first, over about 130 days, with every status in the pickup flow."""
    orders = []
    for i in range(n):
        day = TODAY - timedelta(days=i)
        status = STATUSES[i % len(STATUSES)]
        qty, price = 1 + i % 4, 100.0 + 10 * (i % 7)
        product = PRODUCTS[i % len(PRODUCTS)]
        amount = qty * price
        product_discount = 5.0 if i % 3 == 0 else 0.0
        coupon = 20.0 if i % 5 == 0 else 0.0
        points = 7.0 if i % 11 == 0 else 0.0
        tax = round(amount * 0.05, 2)
        net = round(amount - product_discount - coupon - points + tax, 2)
        retailer = f"R{1 + i % 3}"
        orders.append({
            "order_id": f"o{i}", "order_number": f"SO-2026-{i:05d}", "order_status": status, "partner_id": retailer,
            "requester_type": "FARMER", "parent_type": "RETAILER", "dealer_id": "farmer-user-1",
            "farmer_name": FARMER_NAME, "dealer_name": FARMER_NAME, "farmer_mobile": FARMER_PHONE,
            "farmer_code": "FRM001", "order_type": "B2C", "priority": "Medium", "territory": "Nashik",
            "expected_delivery_date": None, "payment_terms": "Prepaid",
            "total_amount": amount, "subtotal_amount": amount - product_discount, "product_discount": product_discount,
            "discount_amount": product_discount + coupon, "coupon_discount": coupon, "coupon_code": "KHARIF" if coupon else None,
            "points_discount": points, "total_discount": product_discount + coupon + points, "tax_amount": tax,
            "net_amount": net, "total_products": 1, "total_quantity": qty, "isShortDispatched": False,
            "invoice_id": f"inv{i}" if status not in ("Sales Order Created", "APPROVED", "CANCELLED") else None,
            "invoice_number": f"INV-2026-{i:05d}" if status not in ("Sales Order Created", "APPROVED", "CANCELLED") else None,
            "created_at": _ts(day), "updated_at": _ts(day, 10), "closed_at": None,
            "delivery_details": {"delivered_at": _ts(day, 12)} if status in ("Collected", "Order Closed") else {},
            "items": [{"product_name": product, "category": "Fertilizer", "ordered_qty": qty, "delivered_qty": qty if status in ("Collected", "Order Closed") else None,
                       "dispatched_qty": None, "shortage_qty": None, "unit_price": price, "discount_percent": 0.0,
                       "amount": amount, "gst_rate": 5.0, "gst_amount": tax, "points_applied": points}],
        })
    return orders


def make_invoices(orders: list[dict]) -> list[dict]:
    """One invoice for every order that has one: a mix of issued, paid, partly paid and overdue."""
    out = []
    for i, o in enumerate(orders):
        if not o["invoice_id"]:
            continue
        total = o["net_amount"]
        kind = i % 4
        paid = total if kind == 0 else round(total / 2, 2) if kind == 1 else 0.0
        status = "paid" if kind == 0 else "partial_paid" if kind == 1 else "over_due" if kind == 2 else "issue"
        day = date.fromisoformat(o["created_at"][:10])
        out.append({
            "invoice_id": o["invoice_id"], "invoice_number": o["invoice_number"], "order_id": o["order_id"],
            "order_number": o["order_number"], "dealer_name": None, "dealer_code": None, "dealer_mobile": FARMER_PHONE,
            "gst_number": "27ABCDE1234F1Z5", "billing_address": "Plot 4, Nashik", "seller_name": None, "seller_code": None,
            "requester_type": "FARMER", "parent_type": "RETAILER", "credit_summary": None,
            "invoice_date": day.isoformat(), "due_date": (day + timedelta(days=10)).isoformat(), "payment_terms": "Prepaid",
            "subtotal_amount": o["total_amount"], "discount_amount": o["total_discount"], "tax_amount": o["tax_amount"],
            "total_amount": total, "paid_amount": paid, "credited_amount": 0.0, "settled_amount": paid,
            "balance_amount": round(total - paid, 2), "status": status,
            "status_label": {"paid": "Paid", "partial_paid": "Partially Paid", "over_due": "Overdue", "issue": "Issued"}[status],
            "is_overdue": status == "over_due", "payment_method": "UPI" if paid else None, "created_at": _ts(day),
            "items": [{"product_name": o["items"][0]["product_name"], "ordered_qty": o["items"][0]["ordered_qty"],
                       "billedQty": o["items"][0]["ordered_qty"], "unit_price": o["items"][0]["unit_price"],
                       "amount": o["total_amount"], "gst_rate": 5.0, "gst_amount": o["tax_amount"]}],
            "payments": [{"payment_id": f"p{i}", "amount_paid": paid, "payment_date": day.isoformat(), "payment_mode": "UPI",
                          "reference_number": "REF1", "remarks": None, "created_at": _ts(day)}] if paid else [],
        })
    return out


def make_returns() -> list[dict]:
    rows = []
    spec = [("SUBMITTED", "DAMAGED", "REFUND", "Urea 45kg", 2, 200.0, 1), ("APPROVED", "EXPIRED", "CREDIT_NOTE", "DAP 50kg", 1, 120.0, 5),
            ("REJECTED", "OTHER", "REFUND", "Neem Oil 1L", 1, 90.0, 9), ("COMPLETED", "DAMAGED", "CREDIT_NOTE", "Urea 45kg", 3, 300.0, 20),
            ("DRAFT", "OTHER", "REFUND", "Hybrid Maize Seed 4kg", 1, 400.0, 2)]
    for i, (status, reason, mode, product, qty, value, ago) in enumerate(spec):
        day = TODAY - timedelta(days=ago)
        rows.append({
            "return_id": f"r{i}", "return_number": f"RET-{i:04d}", "return_reason": reason, "return_mode": mode, "status": status,
            "dealer_name": None, "dealer_code": None, "partner_name": RETAILERS[f"R{1 + i % 3}"], "order_id": f"o{i}",
            "invoice_id": None, "total_quantity": qty, "total_amount": value, "total_products": 1, "remarks": None,
            "rejection_reason": "Not eligible" if status == "REJECTED" else None, "approved_by_name": "Shop Owner" if status in ("APPROVED", "COMPLETED") else None,
            "approved_on": _ts(day, 15) if status in ("APPROVED", "COMPLETED") else None, "created_by_name": FARMER_NAME,
            "created_on": _ts(day), "requester_type": "FARMER", "parent_type": "RETAILER",
            "items": [{"product_name": product, "category_name": "Fertilizer", "batch_number": f"B{i}", "expiry_date": "2027-01-01",
                       "quantity": qty, "unit_price": value / qty, "total_amount": value, "damage_type": "TORN" if reason == "DAMAGED" else None,
                       "damage_severity": "HIGH" if reason == "DAMAGED" else None}],
            "status_history": [{"status": "SUBMITTED", "changed_on": _ts(day), "changed_by_name": FARMER_NAME, "remarks": None}],
            "attachments": [{"file_name": "photo.jpg", "uploaded_on": _ts(day)}] if reason == "DAMAGED" else [],
            "credit_note": {"credit_note_number": "CN-1", "total_amount": value, "status": "Issued", "status_label": "Issued"} if mode == "CREDIT_NOTE" else None,
        })
    return rows


def tracking_of(order: dict) -> dict:
    day = date.fromisoformat(order["created_at"][:10])
    history = [{"status": "Sales Order Created", "label": "Request Submitted", "timestamp": _ts(day), "note": "Order placed"}]
    reached = ["Sales Order Created", "APPROVED", "Invoice", "Ready for Pickup", "Collected", "Order Closed"]
    if order["order_status"] == "CANCELLED":
        history.append({"status": "CANCELLED", "label": "Cancelled", "timestamp": _ts(day + timedelta(days=1)),
                        "note": "Cancelled — Taking too long to be ready for pickup"})
    else:
        for step, label, offset in (("APPROVED", "Approved", 1), ("Invoice", "Approved by Retailer", 2),
                                    ("Ready for Pickup", "Ready for Pickup", 3), ("Collected", "Collected", 5),
                                    ("Order Closed", "Completed", 6)):
            if reached.index(step) <= reached.index(order["order_status"]):
                history.append({"status": step, "label": label, "timestamp": _ts(day + timedelta(days=offset)), "note": "x"})
    return {"order_id": order["order_id"], "order_number": order["order_number"], "order_status": order["order_status"],
            "status_history": history, "is_terminal": order["order_status"] in ("Collected", "Order Closed", "CANCELLED"),
            "created_at": order["created_at"], "updated_at": order["updated_at"], "closed_at": None,
            "steps": [{"status": "Invoice", "done": True}], "current_step": None,
            "dealer_info": {"name": RETAILERS[order["partner_id"]], "dealer_code": "DC001", "mobile": RETAILER_PHONE,
                            "email": RETAILER_EMAIL}}


class Backend:
    """Handles every route the farmer order tools call. `requests` records them."""

    def __init__(self, orders=None, invoices=None, returns=None):
        self.orders = make_orders() if orders is None else orders
        self.invoices = make_invoices(self.orders) if invoices is None else invoices
        self.returns = make_returns() if returns is None else returns
        self.requests: list[httpx.Request] = []

    @staticmethod
    def _page(rows, q):
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})

    @staticmethod
    def _dates(rows, q, key):
        if q.get("date_from"):
            rows = [r for r in rows if r[key][:10] >= q["date_from"]]
        if q.get("date_to"):
            rows = [r for r in rows if r[key][:10] <= q["date_to"]]
        return rows

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        q = dict(request.url.params)
        path = request.url.path[request.url.path.index("/orders") if "/orders" in request.url.path else request.url.path.index("/returns"):]
        if path == "/orders/order-summary":
            o = self.orders
            count = lambda s: sum(1 for r in o if r["order_status"] == s)
            return httpx.Response(200, json={"data": {
                "total": len(o), "sales_order": count("Sales Order Created"), "invoice": count("Invoice"), "dispatch": 0,
                "in_transit": 0, "delivered": 0, "order_closed": count("Order Closed"), "collected": count("Collected"),
                "total_value": sum(r["net_amount"] for r in o)}})
        if path == "/orders/list-orders":
            rows = self._dates(self.orders, q, "created_at")
            if q.get("status"):
                s = q["status"]
                rows = [r for r in rows if (r["order_status"] not in ("Collected", "Order Closed", "Delivered", "CANCELLED") if s == "processing"
                                            else r["order_status"] in ("Collected", "Order Closed", "Delivered") if s == "completed"
                                            else r["order_status"] == s)]
            if q.get("dealer_id"):
                rows = [r for r in rows if r["partner_id"] == q["dealer_id"]]
            if q.get("search"):
                rows = [r for r in rows if q["search"].lower() in r["order_number"].lower()]
            return self._page(rows, q)
        m = re.fullmatch(r"/orders/get-order/(.+)", path)
        if m:
            o = next(r for r in self.orders if r["order_id"] == m.group(1))
            return httpx.Response(200, json={"data": {**o, "dealer_info": {
                "name": RETAILERS[o["partner_id"]], "dealer_code": "DC001", "mobile": RETAILER_PHONE, "email": RETAILER_EMAIL,
                "gst_number": "27AAAAA0000A1Z5", "company_address": "Main Road"},
                "dispatch_warehouse_info": {"warehouse_id": "w1", "name": "Green Agro Godown"},
                "invoice_details": {"invoice_date": o["created_at"][:10], "billing_address": "secret road"},
                "delivery_details": {**o["delivery_details"], "delivered_address": "Plot 4", "received_by": "someone"}}})
        m = re.fullmatch(r"/orders/tracking/(.+)", path)
        if m:
            o = next(r for r in self.orders if r["order_id"] == m.group(1))
            return httpx.Response(200, json={"data": tracking_of(o)})
        if path == "/orders/invoices/summary":
            i = self.invoices
            count = lambda s: sum(1 for r in i if r["status"] == s)
            return httpx.Response(200, json={"data": {"total": len(i), "issue": count("issue"), "paid": count("paid"),
                                                      "partial_paid": count("partial_paid"), "over_due": count("over_due"),
                                                      "total_paid": sum(r["paid_amount"] for r in i)}})
        if path == "/orders/invoices/list":
            rows = self._dates(self.invoices, q, "invoice_date")
            if q.get("status"):
                rows = [r for r in rows if r["status"] == q["status"]]
            return self._page(rows, q)
        m = re.fullmatch(r"/orders/invoices/by-order/(.+)", path)
        if m:
            return httpx.Response(200, json={"data": next(r for r in self.invoices if r["order_id"] == m.group(1))})
        m = re.fullmatch(r"/orders/invoices/(.+)", path)
        if m:
            inv = next(r for r in self.invoices if r["invoice_id"] == m.group(1))
            return httpx.Response(200, json={"data": {**inv, "credit_notes": []}})
        if path == "/returns/list-returns":
            rows = self.returns
            for key in ("status", "return_reason"):
                if q.get(key):
                    rows = [r for r in rows if r[key] == q[key]]
            if q.get("date_from"):
                rows = [r for r in rows if r["created_on"][:10] >= q["date_from"]]
            if q.get("date_to"):
                rows = [r for r in rows if r["created_on"][:10] < q["date_to"]]    # the real route reads date_to as midnight
            return self._page(rows, q)
        m = re.fullmatch(r"/returns/get-return/(.+)", path)
        if m:
            return httpx.Response(200, json={"data": next(r for r in self.returns if r["return_id"] == m.group(1))})
        return httpx.Response(404, json={"detail": "not found"})

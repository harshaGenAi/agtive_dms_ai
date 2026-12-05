"""A small, made-up FPO purchase book and a fake backend that serves it, shaped like the real routes (order_service/router.py `_fmt`,
invoice_router.py `_fmt`, indent_service/router.py `_fmt`, for org_type FPO). "Today" is 2026-12-04.

Green Valley FPO is always the buyer. Its own name, phone and address sit on every order, invoice and indent as the real backend sends
them (farmer_name = dealer_name = fpo_name, farmer_mobile, contact_person_mobile, dealer_info, gst_number...), so the tests can check they
never reach the model. The order and invoice routes never name the supplier (seller_* is empty), as for a real FPO; only the indent routes
do (parent_name, parent_code, parent_type), and every order carries its source_indent_id.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 4)
FPO_NAME, FPO_PHONE, FPO_EMAIL, FPO_GST = "Green Valley FPO", "9876501234", "gv@example.com", "36AAAAA0000A1Z5"
SUPPLIERS = {"Geetha Agro Partner": ("PARTNER", "PRT00001", "PRT00001"), "Mahesh Agro": ("DEALER", "dlr-uuid-1", "DLR001")}
PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}

# indent id, supplier, status, priority, created, updated, expected, items [(name, requested, approved)], remarks
INDENT_SPECS = [
    ("IND-2026-101", "Geetha Agro Partner", "Completed", "High", "2026-10-01", "2026-10-20", "2026-10-15", [("Urea", 100, 100), ("DAP", 20, 20)], None),
    ("IND-2026-102", "Geetha Agro Partner", "Approved", "Medium", "2026-11-20", "2026-11-22", "2026-12-01", [("Urea", 200, 150)], None),
    ("IND-2026-103", "Mahesh Agro", "Approved", "Medium", "2026-11-05", "2026-11-07", "2026-11-20", [("DAP", 40, 40)], None),
    ("IND-2026-104", "Geetha Agro Partner", "Pending", "High", "2026-11-30", "2026-11-30", "2026-12-12", [("Zinc", 60, None)], None),
    ("IND-2026-105", "Geetha Agro Partner", "Pending Dealer Response", "Low", "2026-11-10", "2026-11-18", "2026-12-02", [("Zinc", 80, 40)], None),
    ("IND-2026-106", "Mahesh Agro", "Rejected", "Low", "2026-10-10", "2026-10-12", "2026-10-30", [("Urea", 500, None)], "Out of stock"),
    ("IND-2026-107", "Geetha Agro Partner", "Cancelled", "Medium", "2026-09-15", "2026-09-16", "2026-10-01", [("DAP", 10, None)], None),
    ("IND-2026-108", "Geetha Agro Partner", "Approved", "High", "2026-12-01", "2026-12-02", "2026-12-15", [("Urea", 30, 30)], None),
    ("IND-2026-109", "Geetha Agro Partner", "Approved", "Low", "2026-11-25", "2026-11-26", "2026-12-08", [("Zinc", 10, 10)], None),
    ("IND-2026-110", "Mahesh Agro", "Completed", "Medium", "2026-09-01", "2026-09-30", "2026-09-20", [("Urea", 50, 50)], None),
]
# order number, indent, status, created, updated, delivered qty per item (None = not delivered), shortage per item, dispatch details?
ORDER_SPECS = [
    ("SO-F-1", "IND-2026-101", "Delivered", "2026-10-02", "2026-10-14", [100, 20], [0, 0]),
    ("SO-F-2", "IND-2026-102", "In Transit", "2026-11-22", "2026-11-25", [None], [None]),
    ("SO-F-3", "IND-2026-103", "Delivered", "2026-11-07", "2026-11-19", [30], [10]),
    ("SO-F-4", "IND-2026-108", "Sales Order Created", "2026-12-02", "2026-12-02", [None], [None]),
    ("SO-F-5", "IND-2026-109", "CANCELLED", "2026-11-26", "2026-11-27", [None], [None]),
    ("SO-F-6", "IND-2026-110", "Order Closed", "2026-09-02", "2026-09-30", [50], [0]),
]
# invoice number, order, status, paid, due date
INVOICE_SPECS = [
    ("INV-F-1", "SO-F-1", "paid", "full", "2026-11-14"),
    ("INV-F-2", "SO-F-2", "issue", 0.0, "2026-12-20"),
    ("INV-F-3", "SO-F-3", "partial_paid", 10000.0, "2026-11-25"),
    ("INV-F-6", "SO-F-6", "over_due", 0.0, "2026-10-15"),
]


def build_indents() -> list[dict]:
    rows = []
    order_of = {o[1]: o[0] for o in ORDER_SPECS}
    for i, (iid, who, status, prio, created, updated, expected, items, remarks) in enumerate(INDENT_SPECS, 1):
        ptype, pid, pcode = SUPPLIERS[who]
        lines, subtotal = [], 0.0
        for n, (pname, rq, ap) in enumerate(items, 1):
            amount = round(PRICE[pname] * (ap if ap is not None else rq), 2)
            subtotal += amount
            lines.append({"item_id": f"item-{i}-{n}", "sku_id": f"sku-{pname}", "product_name": pname, "category": "Fertiliser",
                          "category_id": "c1", "requested_qty": float(rq), "approved_qty": float(ap) if ap is not None else 0.0,
                          "sales_qty": float(rq) / 10, "sales_uom_id": "UOM-MT", "sales_uom_name": "MT", "unit_price": PRICE[pname] * 1.1,
                          "gst_rate": 5.0, "gst_amount": round(PRICE[pname] * 0.05, 2), "dealer_price": PRICE[pname],
                          "total_amount": round(amount * 1.05, 2), "available_qty": 999.0})
        gst = round(subtotal * 0.05, 2)
        order = order_of.get(iid)
        rows.append({
            "indent_id": iid, "request_id": f"REQ-{i}", "dealer_id": "fpo-user-1", "dealer_code": "FPO-0013", "dealer_name": FPO_NAME,
            "sale_order_id": order, "order_id": f"order-{order}" if order else None, "partner_id": pid, "partner_name": None,
            "partner_code": None, "requester_type": "FPO", "parent_type": ptype, "parent_id": pid, "parent_name": who, "parent_code": pcode,
            "status": status, "priority": prio, "expected_delivery_date": expected, "territory": None, "split_order": False,
            "total_qty": sum(rq for _, rq, _ in items), "subtotal": subtotal, "gst_total": gst, "grand_total": round(subtotal + gst, 2),
            "discount_amount": 0.0, "coupon_code": None, "points_to_redeem": None, "redemption_id": None,
            "delivery_address": {"city": "Nashik", "line1": "Plot 9 Farm Road"}, "shipment_type": None, "warehouse_id": None,
            "ship_to_id": None, "ship_to_type": None, "remarks": remarks, "total_products": len(items),
            "created_at": f"{created}T08:00:00", "updated_at": f"{updated}T09:00:00",
            "approved_date": f"{updated}T09:00:00" if status in ("Approved", "Partially Approved", "Completed") else None,
            "rejected_date": f"{updated}T09:00:00" if status == "Rejected" else None, "items": lines, "org_type": "FPO"})
    return rows


INDENTS = build_indents()
INDENT_BY_ID = {r["indent_id"]: r for r in INDENTS}


def build_orders() -> list[dict]:
    rows = []
    for i, (number, iid, status, created, updated, delivered, short) in enumerate(ORDER_SPECS, 1):
        ind = INDENT_BY_ID[iid]
        who = ind["parent_name"]
        ptype, pid, _ = SUPPLIERS[who]
        lines, subtotal = [], 0.0
        for n, it in enumerate(ind["items"], 1):
            qty = it["approved_qty"] or it["requested_qty"]
            amount = round(it["dealer_price"] * qty, 2)
            subtotal += amount
            lines.append({"item_id": f"oi-{i}-{n}", "sku_id": it["sku_id"], "sku_code": f"SKU-{n}", "uom": "UOM-BAG", "product_name": it["product_name"],
                          "category": "Fertiliser", "image": "https://img/x.png", "ordered_qty": qty, "sales_qty": qty / 10,
                          "sales_uom_id": "UOM-MT", "sales_uom_name": "MT",
                          "dispatched_qty": qty if status in ("Dispatched", "In Transit", "Delivered", "Order Closed") else None,
                          "delivered_qty": delivered[n - 1], "shortage_qty": short[n - 1] or None, "unit_price": it["dealer_price"],
                          "discount_percent": 0.0, "discount_amount": 0.0, "discount_total": 0.0, "amount": amount, "condition": "Good" if delivered[n - 1] else None,
                          "gst_rate": 5.0, "gst_amount": round(amount * 0.05, 2), "points_applied": 0.0, "redemption_request_id": None})
        tax = round(subtotal * 0.05, 2)
        inv = next((s for s in INVOICE_SPECS if s[1] == number), None)
        delivered_at = f"{updated}T12:00:00+00:00" if status in ("Delivered", "Order Closed") else None
        rows.append({
            "order_id": f"order-{number}", "order_number": number, "source_indent_id": iid, "order_status": status, "partner_id": pid,
            "requester_type": "FPO", "parent_type": ptype, "dealer_id": "fpo-user-1", "ordered_by": "u-1", "farmer_id": "fpo-user-1",
            "farmer_code": "FPO-0013", "farmer_name": FPO_NAME, "farmer_mobile": FPO_PHONE, "fpo_id": "fpo-user-1", "fpo_code": "FPO-0013",
            "fpo_name": FPO_NAME, "fpo_contact_person": "Sita Devi", "contact_person_mobile": FPO_PHONE, "dealer_code": "FPO-0013",
            "dealer_name": FPO_NAME, "territory": None, "dealer_territory": None, "dealer_credit_period": None, "priority": ind["priority"],
            "expected_delivery_date": ind["expected_delivery_date"], "payment_terms": None, "total_amount": subtotal,
            "subtotal_amount": subtotal, "discount_amount": 0.0, "product_discount": 0.0, "coupon_discount": 0.0, "tax_amount": tax,
            "net_amount": round(subtotal + tax, 2), "coupon_code": None, "coupon_source": None, "points_discount": 0.0, "total_discount": 0.0,
            "total_products": len(lines), "total_quantity": sum(l["ordered_qty"] for l in lines), "orderedQuantity": sum(l["ordered_qty"] for l in lines),
            "isShortDispatched": any(short), "invoice_id": f"inv-{inv[0]}" if inv else None, "invoice_number": inv[0] if inv else None,
            "invoice_details": {"invoice_date": created, "due_date": inv[4] if inv else None, "billing_address": "Plot 9 Farm Road, Nashik"} if inv else {},
            "dispatch_details": {"dispatch_datetime": f"{created}T10:00:00", "transport_partner": "Fast Logistics", "vehicle_number": "MH15AB1234",
                                 "driver_mobile": "9000000001"} if status in ("In Transit", "Delivered", "Order Closed") else {},
            "delivery_details": {"ship_to_address": {"city": "Nashik", "line1": "Plot 9 Farm Road"}, "delivered_at": delivered_at,
                                 "delivery_status": "Delivered", "received_by": {"name": "Ganesh", "mobile": "9000000002"},
                                 "mobile_number": "9000000002", "designation": "Manager"} if delivered_at else {"ship_to_address": {"city": "Nashik"}},
            "order_type": "B2B", "closed_at": f"{updated}T11:00:00" if status == "Order Closed" else None, "closed_by": "admin", "progress": ["x"],
            "created_at": f"{created}T08:00:00+00:00", "updated_at": f"{updated}T09:00:00+00:00", "items": lines})
    return rows


ORDERS = build_orders()
ORDER_BY_ID = {r["order_id"]: r for r in ORDERS}
COMPLETED = ("Delivered", "Collected", "Order Closed")


def build_invoices() -> list[dict]:
    rows = []
    for number, order, status, paid, due in INVOICE_SPECS:
        o = next(r for r in ORDERS if r["order_number"] == order)
        total = o["net_amount"]
        paid_amount = total if paid == "full" else float(paid)
        payments = [{"payment_id": f"p-{number}", "amount_paid": paid_amount, "payment_date": o["updated_at"][:10], "payment_mode": "NEFT",
                     "reference_number": "UTR123", "remarks": "call 9876543210", "created_at": o["updated_at"]}] if paid_amount else []
        rows.append({
            "invoice_id": f"inv-{number}", "invoice_number": number, "order_id": o["order_id"], "order_number": order,
            "dealer_name": FPO_NAME, "dealer_code": "FPO-0013", "dealer_mobile": FPO_PHONE, "seller_name": None, "seller_code": None,
            "seller_type": o["parent_type"], "credit_summary": None, "requester_type": "FPO", "parent_type": o["parent_type"],
            "invoice_date": o["created_at"][:10], "due_date": due, "subtotal_amount": o["total_amount"], "discount_amount": 0.0,
            "tax_amount": o["tax_amount"], "total_amount": total, "paid_amount": paid_amount, "credited_amount": 0.0, "settled_amount": paid_amount,
            "balance_amount": round(total - paid_amount, 2), "status": status, "status_label": status, "is_overdue": status == "over_due",
            "payment_method": "NEFT" if payments else None, "payment_terms": None, "gst_number": FPO_GST, "billing_address": "Plot 9 Farm Road",
            "created_at": o["created_at"], "updated_at": o["updated_at"],
            "items": [{"item_id": l["item_id"], "sku_id": l["sku_id"], "product_name": l["product_name"], "category": "Fertiliser",
                       "hsn_code": "3102", "uom": "UOM-BAG", "ordered_qty": l["ordered_qty"], "billedQty": l["ordered_qty"],
                       "unit_price": l["unit_price"], "amount": l["amount"], "line_total": l["amount"], "gst_rate": 5.0, "gst_amount": l["gst_amount"]}
                      for l in o["items"]],
            "payments": payments, "credit_notes": []})
    return rows


INVOICES = build_invoices()
INVOICE_BY_ID = {r["invoice_id"]: r for r in INVOICES}

AUDIT = [
    {"log_id": "a1", "entity_id": "IND-2026-106", "action": "REJECT", "action_label": "Rejected", "description": "Rejected indent IND-2026-106 - reason: Out of stock",
     "performed_by": "Asha Rao", "performed_by_role": "Partner Admin", "created_at": "2026-10-12 09:00:00"},
]


def _day(r: dict, key: str = "created_at") -> str:
    return r[key][:10]


def _filter(rows: list, q: dict, text_keys: tuple, status_key: str, day_key: str = "created_at") -> list:
    out = list(rows)
    if q.get("status"):
        want = q["status"]
        if want == "completed":
            out = [r for r in out if r[status_key] in COMPLETED]
        elif want == "processing":
            out = [r for r in out if r[status_key] not in COMPLETED + ("CANCELLED",)]
        else:
            out = [r for r in out if r[status_key] == want]
    if q.get("priority"):
        out = [r for r in out if r.get("priority") == q["priority"]]
    if q.get("search"):
        s = q["search"].lower()
        out = [r for r in out if any(s in str(r.get(k) or "").lower() for k in text_keys)]
    if q.get("date_from"):
        out = [r for r in out if _day(r, day_key) >= q["date_from"]]
    if q.get("date_to"):
        out = [r for r in out if _day(r, day_key) <= q["date_to"]]
    return sorted(out, key=lambda r: r[day_key], reverse=q.get("sort_dir", "desc") == "desc")


def history_of(order: dict) -> list:
    """status_history as the backend writes it (note text, UTC stamps)."""
    steps = ["Sales Order Created", "Invoice", "Dispatched", "In Transit", "Delivered", "Order Closed"]
    stop = steps.index(order["order_status"]) if order["order_status"] in steps else 0
    start = date.fromisoformat(order["created_at"][:10])
    out = []
    for n, status in enumerate(steps[:stop + 1]):
        out.append({"status": status, "label": "Approved by Retailer" if status == "Invoice" else status,
                    "note": "Order created from approved indent" if n == 0 else f"{status} done",
                    "timestamp": f"{date.fromordinal(start.toordinal() + n * 2).isoformat()}T09:00:00+00:00"})
    if order["order_status"] == "CANCELLED":
        out.append({"status": "CANCELLED", "label": "Cancelled", "note": "Cancelled by Asha Rao — out of stock", "timestamp": order["updated_at"]})
    return out


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    def page(rows):
        first = int(q.get("skip", 0))
        return ok(rows[first:first + int(q.get("limit", 10))], len(rows))

    missing = httpx.Response(404, json={"detail": "not found"})
    if path.endswith("/orders/order-summary"):
        n = lambda s: sum(r["order_status"] == s for r in ORDERS)
        return ok({"total": len(ORDERS), "sales_order": n("Sales Order Created"), "invoice": n("Invoice"), "dispatch": n("Dispatched"),
                   "in_transit": n("In Transit"), "delivered": n("Delivered"), "order_closed": n("Order Closed"), "collected": n("Collected"),
                   "total_value": round(sum(r["net_amount"] for r in ORDERS), 2)})
    if path.endswith("/orders/list-orders"):
        return page(_filter(ORDERS, q, ("order_number", "source_indent_id", "dealer_name"), "order_status"))
    if path.endswith("/orders/order-history"):
        return page(_filter(ORDERS, {**q, "status": "completed"}, ("order_number", "source_indent_id", "dealer_name"), "order_status"))
    if "/orders/get-order/" in path:
        r = ORDER_BY_ID.get(path.rsplit("/", 1)[1])
        if not r:
            return missing
        d = dict(r)
        d["dealer_info"] = {"name": FPO_NAME, "mobile": FPO_PHONE, "email": FPO_EMAIL, "gst_number": FPO_GST, "dealer_otp": "4321"}
        d["dispatch_warehouse_info"] = {"warehouse_id": "W1", "name": "Hyderabad Main WH", "location_id": "LOC-1"}
        return ok(d)
    if "/orders/tracking/" in path:
        r = ORDER_BY_ID.get(path.rsplit("/", 1)[1])
        if not r:
            return missing
        return ok({"order_id": r["order_id"], "order_number": r["order_number"], "order_status": r["order_status"],
                   "current_step": {"status": r["order_status"]}, "steps": [{"status": "Invoice", "label": "Approved by Retailer"}],
                   "status_history": history_of(r), "dealer_info": {"name": FPO_NAME, "mobile": FPO_PHONE}, "created_at": r["created_at"],
                   "updated_at": r["updated_at"], "closed_at": r["closed_at"], "poll_interval_seconds": 15,
                   "is_terminal": r["order_status"] in ("Order Closed", "CANCELLED", "Delivered")})
    if path.endswith("/orders/invoices/summary"):
        rows = _filter(INVOICES, {k: v for k, v in q.items() if k in ("date_from", "date_to")}, (), "status", "invoice_date")
        n = lambda s: sum(r["status"] == s for r in rows)
        return ok({"total": len(rows), "issue": n("issue"), "paid": n("paid"), "partial_paid": n("partial_paid"), "over_due": n("over_due"),
                   "total_paid": round(sum(r["paid_amount"] for r in rows), 2)})
    if path.endswith("/orders/invoices/list"):
        rows = list(INVOICES)
        if q.get("status"):
            rows = [r for r in rows if r["status"] == q["status"]]
        if q.get("search"):
            rows = [r for r in rows if q["search"].lower() in r["invoice_number"].lower()]
        if q.get("date_from"):
            rows = [r for r in rows if r["invoice_date"] >= q["date_from"]]
        if q.get("date_to"):
            rows = [r for r in rows if r["invoice_date"] <= q["date_to"]]
        return page(sorted(rows, key=lambda r: r["invoice_date"], reverse=True))
    if "/orders/invoices/" in path:
        r = INVOICE_BY_ID.get(path.rsplit("/", 1)[1])
        return ok(r) if r else missing
    route = path.split("/indents", 1)[1] if "/indents" in path else ""
    if route == "/indent-summary":
        rows = _filter(INDENTS, {k: v for k, v in q.items() if k in ("date_from", "date_to")}, (), "status")
        n = lambda s: sum(r["status"] == s for r in rows)
        return ok({"total": len(rows), "pending": n("Pending"), "partially_approved": n("Partially Approved"),
                   "pending_dealer_response": n("Pending Dealer Response"), "approved": n("Approved"), "rejected": n("Rejected"),
                   "modified": n("Modified"), "cancelled": n("Cancelled"), "completed": n("Completed")})
    if route == "/list-indents":
        rows = _filter(INDENTS, q, ("indent_id", "territory", "dealer_name"), "status")
        return page(rows)
    if route.startswith("/get-indent/"):
        r = INDENT_BY_ID.get(route.rsplit("/", 1)[1])
        if not r:
            return missing
        d = dict(r)
        d["dealer_info"] = {"dealer_id": r["dealer_id"], "name": FPO_NAME, "mobile": FPO_PHONE, "email": FPO_EMAIL}
        d["parent_info"] = {"name": r["parent_name"], "dealer_code": r["parent_code"], "mobile": "9222222222", "gst_number": "29BBBBB1111B1Z5"}
        d["ship_to_info"], d["warehouse_info"] = {}, {}
        return ok(d)
    if route == "/audit-logs":
        return ok(AUDIT, len(AUDIT))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

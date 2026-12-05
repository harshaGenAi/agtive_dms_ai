"""A small, made-up dealer indent book and a fake backend that serves it (indent_service/router.py `_fmt` was read).

The dealer DLR00007 raised some indents to its partner and had others raised to it by a sub-dealer, a retailer and an FPO. The list
route narrows by requester_type like the real one (DEALER, REQUESTED, SUB_DEALER, RETAILER, FPO). "Today" is 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)
ME = {"id": "dealer-DLR00007", "code": "DLR00007", "name": "Mahesh Agro"}
PARTNER = {"id": "PRT00001", "code": "PRT00001", "name": "Geetha Partner"}
REQUESTERS = {"Ravi Sub-Dealer": ("SUB_DEALER", "SD001"), "Kisan Retail": ("RETAILER", "RT001"), "Shiva FPO": ("FPO", "FPO001")}
PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}

# id, requester ("me" or a name), status, priority, created, updated, expected, items [(name, requested, approved)], order number
SPECS = [
    ("IND-2026-101", "me", "Pending", "High", "2026-11-28", "2026-11-28", "2026-12-10", [("Urea", 100, None), ("DAP", 5, None)], None),
    ("IND-2026-102", "me", "Pending Dealer Response", "Medium", "2026-11-12", "2026-11-18", "2026-12-01", [("Zinc", 60, 30)], None),
    ("IND-2026-103", "me", "Approved", "High", "2026-11-01", "2026-11-03", "2026-11-15", [("Urea", 100, 100), ("Zinc", 20, 20)], "SO-2026-00010"),
    ("IND-2026-104", "me", "Approved", "Low", "2026-11-24", "2026-11-26", "2026-12-08", [("Urea", 50, 50)], None),
    ("IND-2026-105", "me", "Rejected", "Low", "2026-10-20", "2026-10-22", "2026-11-01", [("Urea", 500, None)], None),
    ("IND-2026-201", "Ravi Sub-Dealer", "Pending", "High", "2026-11-10", "2026-11-10", "2026-11-25", [("DAP", 10, None)], None),
    ("IND-2026-202", "Ravi Sub-Dealer", "Modified", "Medium", "2026-11-15", "2026-11-22", "2026-12-05", [("Urea", 200, 150)], None),
    ("IND-2026-203", "Kisan Retail", "Pending", "Low", "2026-11-20", "2026-11-20", "2026-12-20", [("Zinc", 40, None)], None),
    ("IND-2026-204", "Kisan Retail", "Approved", "Medium", "2026-11-05", "2026-11-07", "2026-11-20", [("DAP", 8, 8)], "SO-2026-00011"),
    ("IND-2026-205", "Ravi Sub-Dealer", "Partially Approved", "Medium", "2026-11-22", "2026-11-25", "2026-12-12", [("DAP", 20, 12), ("Zinc", 10, 0)], None),
    ("IND-2026-206", "Shiva FPO", "Cancelled", "Low", "2026-10-25", "2026-10-26", "2026-11-05", [("Zinc", 5, None)], None),
    ("IND-2026-207", "Kisan Retail", "Rejected", "Low", "2026-10-02", "2026-10-04", "2026-10-15", [("Urea", 30, None)], None),
]


def build() -> list[dict]:
    rows = []
    for i, (iid, who, status, prio, created, updated, expected, items, order) in enumerate(SPECS, 1):
        mine = who == "me"
        if mine:
            req_type, code, name, did = "DEALER", ME["code"], ME["name"], ME["id"]
            parent = dict(parent_type="PARTNER", parent_id=PARTNER["id"], parent_name=PARTNER["name"], parent_code=PARTNER["code"])
        else:
            req_type, code = REQUESTERS[who]
            name, did = who, f"id-{code}"
            parent = dict(parent_type="DEALER", parent_id=ME["id"], parent_name=ME["name"], parent_code=ME["code"])
        lines, subtotal = [], 0.0
        for n, (pname, rq, ap) in enumerate(items, 1):
            amount = round(PRICE[pname] * (ap if ap is not None else rq), 2)
            subtotal += amount
            lines.append({"item_id": f"item-{i}-{n}", "sku_id": f"sku-{pname}", "product_name": pname, "category": "Fertiliser", "category_id": "cat-1",
                          "requested_qty": float(rq), "approved_qty": float(ap) if ap is not None else None, "sales_qty": float(rq),
                          "sales_uom_id": "UOM-BAG", "sales_uom_name": "Bag", "unit_price": PRICE[pname], "gst_rate": 5.0,
                          "gst_amount": round(amount * 0.05, 2), "dealer_price": PRICE[pname] * 0.95, "total_amount": round(amount * 1.05, 2),
                          "available_qty": 120.0 if pname == "Urea" else 6.0})
        gst = round(subtotal * 0.05, 2)
        rows.append({
            "indent_id": iid, "request_id": f"REQ-{i}", "dealer_id": did, "dealer_code": code, "dealer_name": name,
            "sale_order_id": order, "order_id": f"order-{i}" if order else None, "partner_id": PARTNER["id"], "partner_name": PARTNER["name"],
            "partner_code": PARTNER["code"], "requester_type": req_type, **parent, "status": status, "priority": prio,
            "expected_delivery_date": expected, "territory": "North", "split_order": False, "total_qty": sum(rq for _, rq, _ in items),
            "subtotal": subtotal, "gst_total": gst, "grand_total": round(subtotal + gst, 2), "discount_amount": 0.0, "coupon_code": None,
            "points_to_redeem": None, "redemption_id": None, "delivery_address": {"city": "Pune", "line1": "x" * 40}, "shipment_type": "SELF",
            "warehouse_id": "W1", "ship_to_id": None, "ship_to_type": None, "remarks": "Rate too high" if status == "Rejected" else None,
            "total_products": len(items), "created_at": f"{created}T08:00:00", "updated_at": f"{updated}T09:00:00",
            "approved_date": f"{updated}T09:00:00" if status in ("Approved", "Partially Approved", "Completed") else None,
            "rejected_date": f"{updated}T09:00:00" if status == "Rejected" else None, "items": lines, "org_type": req_type,
        })
    return rows


INDENTS = build()
BY_ID = {r["indent_id"]: r for r in INDENTS}

PARTNERS = [{"partner_id": "PRT00001", "name": "Geetha Partner", "city": "Pune", "state": "MH", "requester_name": "Mahesh Agro",
             "approved_credit_limit": 100000.0, "partner_code": "PRT00001", "available_credit": 60000.0},
            {"partner_id": "PRT00002", "name": "Second Partner", "city": "Nashik", "state": "MH", "requester_name": "Mahesh Agro",
             "approved_credit_limit": None, "partner_code": "PRT00002", "available_credit": 0.0}]
PRODUCTS = [
    {"sku_id": "s1", "sku_code": "U-50", "product_name": "Urea", "category": "Fertiliser", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Bag",
     "pack_size": 50.0, "content_conversion_factor": 1.0, "sale_conversion_factor": 50.0, "image_url": "https://img/x.png", "mrp": 320.0,
     "dealer_price": 288.0, "discount_percentage": 10.0, "min_order_qty": 10, "gst_percentage": 5.0, "available_qty": 120.0, "catalog_source": "x"},
    {"sku_id": "s2", "sku_code": "D-50", "product_name": "DAP", "category": "Fertiliser", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Bag",
     "pack_size": 50.0, "image_url": None, "mrp": 1200.0, "dealer_price": 1100.0, "discount_percentage": None, "min_order_qty": 5,
     "gst_percentage": 5.0, "available_qty": 0.0, "catalog_source": "x"},
    {"sku_id": "s3", "sku_code": "Z-1", "product_name": "Zinc", "category": "Micro", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Pack",
     "pack_size": 1.0, "image_url": None, "mrp": None, "dealer_price": 150.0, "discount_percentage": None, "min_order_qty": 1,
     "gst_percentage": 5.0, "available_qty": None, "catalog_source": "x"},
]
AUDIT = [
    {"log_id": "a1", "entity_id": "IND-2026-103", "action": "APPROVE", "action_label": "Approved", "description": "Approved indent IND-2026-103",
     "performed_by": "Asha Rao", "performed_by_role": "Partner Admin", "created_at": "2026-11-03 09:00:00"},
    {"log_id": "a2", "entity_id": "IND-2026-105", "action": "REJECT", "action_label": "Rejected",
     "description": "Rejected indent IND-2026-105 - reason: Quantity too high", "performed_by": {"name": "Asha Rao", "email": "a@example.com"},
     "performed_by_role": "Partner Admin", "created_at": "2026-10-22 09:00:00"},
]


def _day(r: dict) -> str:
    return r["created_at"][:10]


def _scoped(q: dict) -> list:
    rt = q.get("requester_type")
    rows = list(INDENTS)
    if rt == "DEALER":
        rows = [r for r in rows if r["requester_type"] == "DEALER"]
    elif rt == "REQUESTED":
        rows = [r for r in rows if r["requester_type"] in ("SUB_DEALER", "FPO", "RETAILER")]
    elif rt in ("SUB_DEALER", "FPO", "RETAILER"):
        rows = [r for r in rows if r["requester_type"] == rt]
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    if q.get("priority"):
        rows = [r for r in rows if r["priority"] == q["priority"]]
    if q.get("parent_id"):
        rows = [r for r in rows if r["parent_id"] == q["parent_id"]]
    if q.get("search"):
        s = q["search"].lower()
        rows = [r for r in rows if any(s in str(r[k] or "").lower() for k in ("indent_id", "dealer_name", "dealer_code"))]
    if q.get("date_from"):
        rows = [r for r in rows if _day(r) >= q["date_from"]]
    if q.get("date_to"):
        rows = [r for r in rows if _day(r) <= q["date_to"]]
    key = q.get("sort_by", "created_at")
    if not rows or key not in rows[0]:
        key = "created_at"
    return sorted(rows, key=lambda r: (r.get(key) is None, r.get(key)), reverse=q.get("sort_dir", "desc") == "desc")


def detail_of(r: dict) -> dict:
    d = dict(r)
    d["dealer_info"] = {"dealer_id": r["dealer_id"], "dealer_code": r["dealer_code"], "name": r["dealer_name"], "dealer_type": r["requester_type"],
                        "contact_person": "Owner", "mobile": "9111111111", "email": "x@example.com", "gst_number": "36AAAAA0000A1Z5",
                        "approved_credit_limit": 50000.0, "outstanding_amount": 9000.0, "available_credit": 41000.0}
    d["parent_info"] = {"dealer_id": r["parent_id"], "name": r["parent_name"], "dealer_code": r["parent_code"], "mobile": "9222222222"}
    d["ship_to_info"] = {}
    d["warehouse_info"] = {"warehouse_id": "W1", "name": "Main Warehouse", "location_id": "LOC-1"}
    return d


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    route = path.split("/indents", 1)[1] if "/indents" in path else ""
    if route == "/indent-summary":
        rows = _scoped({k: v for k, v in q.items() if k in ("date_from", "date_to")})
        n = lambda s: sum(r["status"] == s for r in rows)
        return ok({"total": len(rows), "pending": n("Pending"), "partially_approved": n("Partially Approved"), "pending_dealer_response": n("Pending Dealer Response"),
                   "approved": n("Approved"), "rejected": n("Rejected"), "modified": n("Modified"), "cancelled": n("Cancelled"), "completed": n("Completed")})
    if route == "/list-indents":
        rows = _scoped(q)
        return ok(rows[int(q.get("skip", 0)): int(q.get("skip", 0)) + int(q.get("limit", 10))], len(rows))
    if route.startswith("/get-indent/"):
        r = BY_ID.get(route.rsplit("/", 1)[1])
        return ok(detail_of(r)) if r else httpx.Response(404, json={"detail": "not found"})
    if route == "/audit-logs":
        rows = [a for a in AUDIT if not q.get("action") or a["action"] == q["action"]]
        return ok(rows, len(rows))
    if route == "/analytics":
        return ok({"summary": {"total_indents": 5}, "indent_trend": [], "indent_status_share": {}, "top_indented_products": [], "pending_indent_aging": []})
    if route in ("/my-partners", "/my-parents"):
        return ok(PARTNERS)
    if route == "/partner-products":
        return ok(PRODUCTS)
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

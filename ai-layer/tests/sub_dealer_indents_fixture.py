"""A small, made-up sub-dealer indent book and a fake backend that serves it (indent_service/router.py `_fmt` and repository.py `list` were read).

The sub-dealer SDL00007 raised some indents UP to its parent dealer and had others raised to it by two retailers. The list route narrows by
requester_type like the real one for a SUB_DEALER: SUB_DEALER (mine) or RETAILER (raised to me); anything else gives both. "Today" is
2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)
ME = {"id": "sd-SDL00007", "code": "SDL00007", "name": "Ravi Sub-Dealer"}
PARENT = {"id": "dealer-DLR00001", "code": "DLR00001", "name": "Mahesh Agro"}
OTHER_PARENT = {"id": "dealer-DLR00002", "code": "DLR00002", "name": "Second Dealer"}
RETAILERS = {"Kisan Retail": ("RETAILER", "RT001"), "Shiva Stores": ("RETAILER", "RT002")}
PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}

# id, requester ("me" or a retailer name), status, priority, created, updated, expected, items [(name, requested, approved)], order number, parent
SPECS = [
    ("IND-2026-101", "me", "Pending", "High", "2026-11-28", "2026-11-28", "2026-12-10", [("Urea", 100, None), ("DAP", 5, None)], None, PARENT),
    ("IND-2026-102", "me", "Pending Dealer Response", "Medium", "2026-11-12", "2026-11-18", "2026-12-01", [("Zinc", 60, 30)], None, PARENT),
    ("IND-2026-103", "me", "Approved", "High", "2026-11-01", "2026-11-03", "2026-11-15", [("Urea", 100, 100), ("Zinc", 20, 20)], "SO-2026-00010", PARENT),
    ("IND-2026-104", "me", "Approved", "Low", "2026-11-24", "2026-11-26", "2026-12-08", [("Urea", 50, 50)], None, OTHER_PARENT),
    ("IND-2026-105", "me", "Rejected", "Low", "2026-10-20", "2026-10-22", "2026-11-01", [("Urea", 500, None)], None, PARENT),
    ("IND-2026-201", "Kisan Retail", "Pending", "High", "2026-11-10", "2026-11-10", "2026-11-25", [("DAP", 10, None)], None, ME),
    ("IND-2026-202", "Kisan Retail", "Modified", "Medium", "2026-11-15", "2026-11-22", "2026-12-05", [("Urea", 200, 150)], None, ME),
    ("IND-2026-203", "Shiva Stores", "Pending", "Low", "2026-11-20", "2026-11-20", "2026-12-20", [("Zinc", 40, None)], None, ME),
    ("IND-2026-204", "Shiva Stores", "Approved", "Medium", "2026-11-05", "2026-11-07", "2026-11-20", [("DAP", 8, 8)], "SO-2026-00011", ME),
    ("IND-2026-205", "Kisan Retail", "Partially Approved", "Medium", "2026-11-22", "2026-11-25", "2026-12-12", [("DAP", 20, 12), ("Zinc", 10, 0)], None, ME),
    ("IND-2026-206", "Shiva Stores", "Cancelled", "Low", "2026-10-25", "2026-10-26", "2026-11-05", [("Zinc", 5, None)], None, ME),
    ("IND-2026-207", "Kisan Retail", "Rejected", "Low", "2026-10-02", "2026-10-04", "2026-10-15", [("Urea", 30, None)], None, ME),
]


def build() -> list[dict]:
    rows = []
    for i, (iid, who, status, prio, created, updated, expected, items, order, parent) in enumerate(SPECS, 1):
        mine = who == "me"
        if mine:
            req_type, code, name, did = "SUB_DEALER", ME["code"], ME["name"], ME["id"]
            parent_row = dict(parent_type="DEALER", parent_id=parent["id"], parent_name=parent["name"], parent_code=parent["code"])
        else:
            req_type, code = RETAILERS[who]
            name, did = who, f"id-{code}"
            parent_row = dict(parent_type="SUB_DEALER", parent_id=ME["id"], parent_name=ME["name"], parent_code=ME["code"])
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
            "sale_order_id": order, "order_id": f"order-{i}" if order else None, "partner_id": "PRT00001", "partner_name": "Geetha Partner",
            "partner_code": "PRT00001", "requester_type": req_type, **parent_row, "status": status, "priority": prio,
            "expected_delivery_date": expected, "territory": "North", "split_order": False, "total_qty": sum(rq for _, rq, _ in items),
            "subtotal": subtotal, "gst_total": gst, "grand_total": round(subtotal + gst, 2), "discount_amount": 0.0, "coupon_code": None,
            "points_to_redeem": None, "redemption_id": None, "delivery_address": {"city": "Pune", "line1": "x" * 40}, "shipment_type": "SELF",
            "warehouse_id": "W1", "ship_to_id": None, "ship_to_type": None,
            "remarks": "Rate too high, call 9876543210 or a@example.com" if status == "Rejected" else None,
            "total_products": len(items), "created_at": f"{created}T08:00:00", "updated_at": f"{updated}T09:00:00",
            "approved_date": f"{updated}T09:00:00" if status in ("Approved", "Partially Approved", "Completed") else None,
            "rejected_date": f"{updated}T09:00:00" if status == "Rejected" else None, "items": lines, "org_type": req_type,
        })
    return rows


INDENTS = build()
BY_ID = {r["indent_id"]: r for r in INDENTS}

# /my-parents: the sub-dealer's own credit is repeated on every row (requester_*)
PARENTS = [
    {"parent_id": PARENT["id"], "parent_type": "DEALER", "name": PARENT["name"], "dealer_code": PARENT["code"], "city": "Pune", "state": "MH",
     "requester_name": ME["name"], "requester_approved_credit_limit": 100000.0, "requester_available_credit": 60000.0, "mobile": "9000000001"},
    {"parent_id": OTHER_PARENT["id"], "parent_type": "DEALER", "name": OTHER_PARENT["name"], "dealer_code": OTHER_PARENT["code"], "city": "Nashik",
     "state": "MH", "requester_name": ME["name"], "requester_approved_credit_limit": 100000.0, "requester_available_credit": 60000.0},
]
PRODUCTS = [
    {"sku_id": "s1", "sku_code": "U-50", "product_name": "Urea", "category": "Fertiliser", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Bag",
     "pack_size": 50.0, "image_url": "https://img/x.png", "mrp": 320.0, "dealer_price": 288.0, "discount_percentage": 10.0, "min_order_qty": 10,
     "gst_percentage": 5.0, "available_qty": 120.0, "catalog_source": "x"},
    {"sku_id": "s2", "sku_code": "D-50", "product_name": "DAP", "category": "Fertiliser", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Bag",
     "pack_size": 50.0, "image_url": None, "mrp": 1200.0, "dealer_price": 1100.0, "discount_percentage": None, "min_order_qty": 5,
     "gst_percentage": 5.0, "available_qty": 0.0, "catalog_source": "x"},
    {"sku_id": "s3", "sku_code": "Z-1", "product_name": "Zinc", "category": "Micro", "uom": "Kg", "sale_uom_id": "u", "sale_uom_name": "Pack",
     "pack_size": 1.0, "image_url": None, "mrp": 90.0, "dealer_price": None, "discount_percentage": None, "min_order_qty": 1,
     "gst_percentage": 5.0, "available_qty": None, "catalog_source": "x"},
]
AUDIT = [
    {"log_id": "a1", "entity_id": "IND-2026-103", "action": "APPROVE", "action_label": "Approved", "description": "Approved indent IND-2026-103",
     "performed_by": "Asha Rao", "performed_by_role": "Dealer Admin", "created_at": "2026-11-03 09:00:00"},
    {"log_id": "a2", "entity_id": "IND-2026-207", "action": "REJECT", "action_label": "Rejected",
     "description": "Rejected indent IND-2026-207 - reason: Quantity too high, ring 9876543210", "performed_by": {"name": "Asha Rao", "email": "a@example.com"},
     "performed_by_role": "Sub-Dealer Admin", "created_at": "2026-10-04 09:00:00"},
]


def _day(r: dict) -> str:
    return r["created_at"][:10]


def _scoped(q: dict) -> list:
    rt = q.get("requester_type")
    rows = list(INDENTS)
    if rt == "SUB_DEALER":
        rows = [r for r in rows if r["requester_type"] == "SUB_DEALER"]
    elif rt == "RETAILER":
        rows = [r for r in rows if r["requester_type"] == "RETAILER"]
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
                        "pan_number": "AAAAA0000A", "approved_credit_limit": 50000.0, "outstanding_amount": 9000.0, "available_credit": 41000.0}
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
    if route == "/my-parents":
        return ok(PARENTS)
    if route == "/parent-products":
        return ok(PRODUCTS if q.get("parent_id") in (PARENT["id"], OTHER_PARENT["id"]) else [])
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

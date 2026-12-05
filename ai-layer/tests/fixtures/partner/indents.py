"""A small, made-up partner indent book and a fake backend that serves it.

Rows have every field the real routes send (router.py `_fmt` was read), so what a tool keeps and drops is tested against the
full shape. The list route behaves like the real one: its `sort_by=total_value` is not a column and falls back to the
creation date, like the backend does. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date, datetime

import httpx

TODAY = date(2026, 12, 1)

DEALERS = {
    "Green Agro": ("DC001", "9111111111"),
    "Sunrise Traders": ("DC002", "9222222222"),
    "Kisan Mart": ("DC003", "9333333333"),
    "Shiva FPO": ("FPO001", "9444444444"),
}
PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}

# id, dealer, status, priority, created, updated, expected, items [(name, requested, approved)], order number, territory, requester
SPECS = [
    ("IND-2026-001", "Green Agro", "Pending", "High", "2026-11-28", "2026-11-28", "2026-12-10", [("Urea", 100, None), ("DAP", 5, None)], None, "North", "DEALER"),
    ("IND-2026-002", "Sunrise Traders", "Pending", "Medium", "2026-11-10", "2026-11-10", "2026-11-25", [("DAP", 10, None)], None, "South", "DEALER"),
    ("IND-2026-003", "Kisan Mart", "Pending", "Low", "2026-11-20", "2026-11-20", "2026-12-20", [("Zinc", 40, None)], None, "North", "DEALER"),
    ("IND-2026-004", "Green Agro", "Modified", "High", "2026-11-15", "2026-11-22", "2026-12-05", [("Urea", 200, 150)], None, "North", "DEALER"),
    ("IND-2026-005", "Sunrise Traders", "Pending Dealer Response", "Medium", "2026-11-12", "2026-11-18", "2026-12-01", [("Zinc", 60, 30)], None, "South", "DEALER"),
    ("IND-2026-006", "Green Agro", "Approved", "High", "2026-11-01", "2026-11-03", "2026-11-15", [("Urea", 100, 100), ("Zinc", 20, 20)], "SO-2026-00010", "North", "DEALER"),
    ("IND-2026-007", "Kisan Mart", "Approved", "Medium", "2026-11-05", "2026-11-07", "2026-11-20", [("DAP", 8, 8)], "SO-2026-00011", "North", "DEALER"),
    ("IND-2026-008", "Sunrise Traders", "Approved", "Low", "2026-11-24", "2026-11-26", "2026-12-08", [("Urea", 50, 50)], None, "South", "DEALER"),
    ("IND-2026-009", "Kisan Mart", "Partially Approved", "Medium", "2026-11-22", "2026-11-25", "2026-12-12", [("DAP", 20, 12), ("Zinc", 10, 0)], None, "North", "DEALER"),
    ("IND-2026-010", "Green Agro", "Rejected", "Low", "2026-10-20", "2026-10-22", "2026-11-01", [("Urea", 500, None)], None, "North", "DEALER"),
    ("IND-2026-011", "Shiva FPO", "Cancelled", "Low", "2026-10-25", "2026-10-26", "2026-11-05", [("Zinc", 5, None)], None, "West", "FPO"),
    ("IND-2026-012", "Green Agro", "Completed", "High", "2026-10-01", "2026-10-15", "2026-10-12", [("Urea", 80, 80)], "SO-2026-00004", "North", "DEALER"),
    ("IND-2026-013", "Kisan Mart", "Draft", "Low", "2026-11-29", "2026-11-29", "2026-12-15", [("DAP", 2, None)], None, "North", "DEALER"),
]


def build_indents() -> list[dict]:
    rows = []
    for i, (iid, dealer, status, prio, created, updated, expected, items, order, territory, req) in enumerate(SPECS, 1):
        code, _ = DEALERS[dealer]
        lines, subtotal = [], 0.0
        for n, (name, rq, ap) in enumerate(items, 1):
            amount = round(PRICE[name] * (ap if ap is not None else rq), 2)
            subtotal += amount
            lines.append({"item_id": f"item-{i}-{n}", "sku_id": f"sku-{name}", "product_name": name, "category": "Fertiliser", "category_id": "cat-1",
                          "requested_qty": float(rq), "approved_qty": float(ap) if ap is not None else None, "sales_qty": float(rq), "sales_uom_id": "UOM-BAG",
                          "sales_uom_name": "Bag", "unit_price": PRICE[name], "gst_rate": 5.0, "gst_amount": round(amount * 0.05, 2),
                          "dealer_price": PRICE[name] * 0.95, "total_amount": round(amount * 1.05, 2), "available_qty": 120.0 if name == "Urea" else 6.0})
        gst = round(subtotal * 0.05, 2)
        rows.append({
            "indent_id": iid, "request_id": f"REQ-{i}", "dealer_id": f"dealer-{code}", "dealer_code": code, "dealer_name": dealer,
            "sale_order_id": order, "order_id": f"order-{i}" if order else None, "partner_id": "PRT00001", "partner_name": "Geetha Partner",
            "partner_code": "PRT00001", "requester_type": req, "parent_type": "PARTNER", "parent_id": "PRT00001", "parent_name": "Geetha Partner",
            "parent_code": "PRT00001", "status": status, "priority": prio, "expected_delivery_date": expected, "territory": territory,
            "split_order": False, "total_qty": sum(rq for _, rq, _ in items), "subtotal": subtotal, "gst_total": gst,
            "grand_total": round(subtotal + gst, 2), "discount_amount": 0.0, "coupon_code": "WELCOME" if i == 1 else None,
            "points_to_redeem": None, "redemption_id": None, "delivery_address": {"city": "Pune", "line1": "x" * 40}, "shipment_type": "SELF",
            "warehouse_id": "W1", "ship_to_id": None, "ship_to_type": None, "remarks": "Rate too high" if status == "Rejected" else None,
            "total_products": len(items), "created_at": f"{created}T08:00:00", "updated_at": f"{updated}T09:00:00",
            "approved_date": f"{updated}T09:00:00" if status in ("Approved", "Partially Approved", "Completed") else None,
            "rejected_date": f"{updated}T09:00:00" if status == "Rejected" else None, "items": lines, "org_type": req,
        })
    return rows


INDENTS = build_indents()
BY_ID = {r["indent_id"]: r for r in INDENTS}


def detail_of(r: dict) -> dict:
    d = dict(r)
    code, mobile = DEALERS[r["dealer_name"]]
    d["dealer_info"] = {"dealer_id": r["dealer_id"], "dealer_code": code, "name": r["dealer_name"], "dealer_type": r["requester_type"],
                        "contact_person": "Owner", "mobile": mobile, "email": f"{code.lower()}@example.com", "gst_number": "36AAAAA0000A1Z5",
                        "company_address": "12 Mill Road, Pune", "credit_limits_data": {"x": 1}, "deposit_amount": 1000.0,
                        "approved_credit_limit": 50000.0, "outstanding_amount": 9000.0, "available_credit": 41000.0}
    d["parent_info"] = {"dealer_id": "PRT00001", "name": "Geetha Partner", "dealer_code": None}
    d["ship_to_info"] = {}
    d["warehouse_info"] = {"warehouse_id": "W1", "name": "Main Warehouse", "location_id": "LOC-1"}
    return d


AUDIT = [
    {"log_id": "a1", "entity_id": "IND-2026-006", "action": "CREATE", "action_label": "Raised", "description": "Raised indent IND-2026-006",
     "performed_by": {"name": "Meena Rao", "email": "meena@example.com", "avatar_url": "https://img.example.com/m.png"},
     "performed_by_role": "Dealer", "created_at": "2026-11-01 08:00:00"},
    {"log_id": "a2", "entity_id": "IND-2026-006", "action": "APPROVE", "action_label": "Approved", "description": "Approved indent IND-2026-006",
     "performed_by": "Asha Rao", "performed_by_role": "Partner Admin", "created_at": "2026-11-03 09:00:00"},
    {"log_id": "a3", "entity_id": "IND-2026-010", "action": "REJECT", "action_label": "Rejected",
     "description": "Rejected indent IND-2026-010 - reason: Quantity too high for the season", "performed_by": "Asha Rao",
     "performed_by_role": "Partner Admin", "created_at": "2026-10-22 09:00:00"},
    {"log_id": "a4", "entity_id": "IND-2026-007", "action": "APPROVE", "action_label": "Approved", "description": "Approved indent IND-2026-007",
     "performed_by": "Ravi Patil", "performed_by_role": "Partner Admin", "created_at": "2026-11-07 09:00:00"},
]


def _day(r: dict) -> str:
    return r["created_at"][:10]


def _filtered(q: dict) -> list:
    rows = list(INDENTS)
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    if q.get("priority"):
        rows = [r for r in rows if r["priority"] == q["priority"]]
    if q.get("territory"):
        rows = [r for r in rows if q["territory"].lower() in (r["territory"] or "").lower()]
    if q.get("dealer_id"):
        rows = [r for r in rows if r["dealer_id"] == q["dealer_id"]]
    if q.get("search"):
        s = q["search"].lower()
        rows = [r for r in rows if any(s in str(r[k] or "").lower() for k in ("indent_id", "dealer_name", "dealer_code", "territory"))]
    if q.get("date_from"):
        rows = [r for r in rows if _day(r) >= q["date_from"]]
    if q.get("date_to"):
        rows = [r for r in rows if _day(r) <= q["date_to"]]
    key = q.get("sort_by", "created_at")
    if not rows or key not in rows[0]:
        key = "created_at"                                   # total_value is not a column: the backend falls back to the date
    return sorted(rows, key=lambda r: (r.get(key) is None, r.get(key)), reverse=q.get("sort_dir", "desc") == "desc")


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    route = path.split("/indents", 1)[1] if "/indents" in path else ""
    if route == "/indent-summary":
        rows = [r for r in INDENTS if (not q.get("date_from") or _day(r) >= q["date_from"]) and (not q.get("date_to") or _day(r) <= q["date_to"])]
        n = lambda s: sum(r["status"] == s for r in rows)
        return ok({"total": len(rows), "pending": n("Pending"), "partially_approved": n("Partially Approved"), "pending_dealer_response": n("Pending Dealer Response"),
                   "approved": n("Approved"), "rejected": n("Rejected"), "modified": n("Modified"), "cancelled": n("Cancelled"), "completed": n("Completed")})
    if route == "/list-indents":
        rows = _filtered(q)
        return ok(rows[int(q.get("skip", 0)): int(q.get("skip", 0)) + int(q.get("limit", 10))], len(rows))
    if route.startswith("/get-indent/"):
        r = BY_ID.get(route.rsplit("/", 1)[1])
        return ok(detail_of(r)) if r else httpx.Response(404, json={"detail": "not found"})
    if route == "/audit-logs":
        rows = [a for a in AUDIT if (not q.get("action") or a["action"] == q["action"])]
        rows = sorted(rows, key=lambda a: a["created_at"], reverse=True)
        return ok(rows[int(q.get("skip", 0)): int(q.get("skip", 0)) + int(q.get("limit", 20))], len(rows))
    if route == "/analytics":
        return httpx.Response(403, json={"detail": "Only Dealer/Sub-Dealer/Retailer users can access indent analytics"})
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

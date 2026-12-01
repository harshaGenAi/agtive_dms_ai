"""A small, made-up partner order book and a fake backend that serves it.

Used by test_partner_order_questions.py to ask every order question of the real tools. The fake backend
filters, sorts and pages the way the real routes do (the router and repository code was read for each one), and
it never exposes more than the real response would. It writes nothing to anyone.

"Today" is Monday 2026-11-30.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import httpx

TODAY = date(2026, 11, 30)
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}

DEALERS = {
    "d1": {"name": "Green Agro", "code": "DC001", "territory": "North", "mobile": "9111111111"},
    "d2": {"name": "Sunrise Traders", "code": "DC002", "territory": "South", "mobile": "9222222222"},
    "d3": {"name": "Kisan Mart", "code": "DC003", "territory": "North", "mobile": "9333333333"},
    "f1": {"name": "Ravi Patil", "code": "FRM001", "territory": "West", "mobile": "9444444444"},
}

TERMINAL = {"Delivered", "Order Closed", "CANCELLED", "Collected"}
LABEL = {"Sales Order Created": "Request Submitted", "APPROVED": "Approved", "CANCELLED": "Cancelled",
         "Invoice": "Approved by Retailer", "Dispatched": "Packed", "In Transit": "Out for Delivery",
         "Ready for Pickup": "Ready for Pickup", "Collected": "Collected", "Delivered": "Delivered",
         "Order Closed": "Completed"}


def ts(day: str, hour: int = 9) -> str:
    return f"{day}T{hour:02d}:00:00+00:00"


# number, status, buyer, placed, expected, priority, items [(name, qty, shortage)], discount, terms, indent,
# history [(status, day, note)], delivered day, closed day, requester
SPECS = [
    ("SO-001", "Sales Order Created", "d1", "2026-11-28", "2026-12-05", "High", [("Urea", 10, 0)], 100, "Credit", "IND-11",
     [("Sales Order Created", "2026-11-28", None)], None, None, "DEALER"),
    ("SO-002", "Sales Order Created", "d2", "2026-11-10", "2026-11-20", "Medium", [("DAP", 2, 0)], 0, "Cash", None,
     [("Sales Order Created", "2026-11-10", None)], None, None, "DEALER"),
    ("SO-003", "APPROVED", "d1", "2026-11-25", "2026-12-03", "Low", [("Zinc", 20, 0)], 0, "Credit", "IND-12",
     [("Sales Order Created", "2026-11-25", None), ("APPROVED", "2026-11-26", "Approved by 5a3c9d1e-1111-2222-3333-444455556666")],
     None, None, "DEALER"),
    ("SO-004", "Invoice", "d3", "2026-11-18", "2026-11-27", "High", [("Urea", 30, 0), ("DAP", 1, 0)], 200, "Credit", None,
     [("Sales Order Created", "2026-11-18", None), ("APPROVED", "2026-11-19", "Approved by u1"), ("Invoice", "2026-11-20", "Invoice created")],
     None, None, "DEALER"),
    ("SO-005", "Dispatched", "d2", "2026-11-15", "2026-11-24", "Medium", [("DAP", 3, 0)], 0, "Credit", None,
     [("Sales Order Created", "2026-11-15", None), ("APPROVED", "2026-11-16", "Approved by u1"),
      ("Invoice", "2026-11-17", "Invoice created"), ("Dispatched", "2026-11-18", "Order dispatched")], None, None, "DEALER"),
    ("SO-006", "In Transit", "d1", "2026-11-20", "2026-12-02", "High", [("Urea", 50, 0)], 0, "Credit", "IND-13",
     [("Sales Order Created", "2026-11-20", None), ("APPROVED", "2026-11-21", "Approved by u1"),
      ("Invoice", "2026-11-21", "Invoice created"), ("Dispatched", "2026-11-22", "Order dispatched"),
      ("In Transit", "2026-11-23", "Marked in transit")], None, None, "DEALER"),
    ("SO-007", "Ready for Pickup", "f1", "2026-11-22", "2026-12-01", "Low", [("Zinc", 5, 0)], 0, "Cash", None,
     [("Sales Order Created", "2026-11-22", None), ("APPROVED", "2026-11-23", "Approved by u1"),
      ("Ready for Pickup", "2026-11-24", "Order ready for pickup")], None, None, "FARMER"),
    ("SO-008", "Delivered", "d1", "2026-10-28", "2026-11-04", "High", [("Urea", 100, 2), ("DAP", 5, 0)], 500, "Credit", "IND-8",
     [("Sales Order Created", "2026-10-28", None), ("APPROVED", "2026-10-29", "Approved by u1"),
      ("Invoice", "2026-10-30", "Invoice created"), ("Dispatched", "2026-11-01", "Order dispatched"),
      ("In Transit", "2026-11-02", "Marked in transit"), ("Delivered", "2026-11-05", "Order delivered")], "2026-11-05", None, "DEALER"),
    ("SO-009", "Delivered", "d2", "2026-11-01", "2026-11-10", "Medium", [("DAP", 4, 0)], 0, "Cash", None,
     [("Sales Order Created", "2026-11-01", None), ("APPROVED", "2026-11-02", "Approved by u1"),
      ("Invoice", "2026-11-03", "Invoice created"), ("Dispatched", "2026-11-05", "Order dispatched"),
      ("In Transit", "2026-11-06", "Marked in transit"), ("Delivered", "2026-11-08", "Order delivered")], "2026-11-08", None, "DEALER"),
    ("SO-010", "Order Closed", "d3", "2026-11-02", "2026-11-09", "Low", [("Zinc", 40, 0)], 0, "Credit", None,
     [("Sales Order Created", "2026-11-02", None), ("APPROVED", "2026-11-03", "Approved by u1"),
      ("Invoice", "2026-11-04", "Invoice created"), ("Dispatched", "2026-11-06", "Order dispatched"),
      ("Delivered", "2026-11-09", "Order delivered"), ("Order Closed", "2026-11-12", "Order closed")], "2026-11-09", "2026-11-12", "DEALER"),
    ("SO-011", "Collected", "f1", "2026-11-12", "2026-11-14", "Low", [("Urea", 2, 0)], 0, "Cash", None,
     [("Sales Order Created", "2026-11-12", None), ("Ready for Pickup", "2026-11-13", "Order ready for pickup"),
      ("Collected", "2026-11-14", "Collected")], None, None, "FARMER"),
    ("SO-012", "CANCELLED", "d2", "2026-11-14", "2026-11-22", "Medium", [("DAP", 1, 0)], 0, "Credit", None,
     [("Sales Order Created", "2026-11-14", None),
      ("CANCELLED", "2026-11-16", "Cancelled by 5a3c9d1e-1111-2222-3333-444455556666 — Ordered by mistake")], None, None, "DEALER"),
    ("SO-013", "CANCELLED", "d1", "2026-11-26", "2026-12-04", "Low", [("Urea", 6, 0)], 0, "Credit", None,
     [("Sales Order Created", "2026-11-26", None),
      ("CANCELLED", "2026-11-27", "Auto-cancelled because expected delivery date expired")], None, None, "DEALER"),
    ("SO-014", "Delivered", "d3", "2026-10-15", "2026-10-24", "Medium", [("Urea", 20, 0)], 0, "Credit", None,
     [("Sales Order Created", "2026-10-15", None), ("Delivered", "2026-10-25", "Order delivered")], "2026-10-25", None, "DEALER"),
]


def build_orders() -> list[dict]:
    out = []
    for i, (num, status, buyer, placed, expected, prio, items, discount, terms, indent, hist, delivered, closed, req) in enumerate(SPECS, 1):
        b = DEALERS[buyer]
        lines, total = [], 0.0
        reached_dispatch = any(h[0] in ("Dispatched", "In Transit", "Delivered", "Order Closed") for h in hist)
        for name, qty, short in items:
            amount = PRICE[name] * qty
            total += amount
            lines.append({
                "item_id": f"i{i}-{name}", "sku_id": f"sku-{name}", "sku_code": name[:3].upper(), "product_name": name,
                "category": "Fertiliser", "ordered_qty": qty, "dispatched_qty": qty - short if reached_dispatch else None,
                "delivered_qty": qty - short if delivered else None, "shortage_qty": short or None,
                "unit_price": PRICE[name], "discount_percent": 0.0, "amount": amount, "image": "https://img/x.png",
            })
        tax = round(0.05 * (total - discount), 2)
        net = round(total - discount + tax, 2)
        order_id = f"11111111-0000-0000-0000-{i:012d}"
        row = {
            "order_id": order_id, "order_number": num, "source_indent_id": indent, "order_status": status,
            "partner_id": "PRT1", "requester_type": req, "parent_type": "PARTNER", "dealer_id": buyer,
            "ordered_by": "u1", "farmer_id": buyer if req == "FARMER" else None, "farmer_name": b["name"] if req == "FARMER" else None,
            "farmer_mobile": b["mobile"] if req == "FARMER" else None, "dealer_code": b["code"], "dealer_name": b["name"],
            "territory": b["territory"], "priority": prio, "expected_delivery_date": expected, "payment_terms": terms,
            "total_amount": total, "discount_amount": float(discount), "coupon_discount": 0.0, "points_discount": 0.0,
            "total_discount": float(discount), "tax_amount": tax, "net_amount": net, "total_products": len(items),
            "total_quantity": float(sum(q for _, q, _ in items)), "isShortDispatched": any(s for *_, s in items) and reached_dispatch,
            "invoice_id": f"inv-{i}" if any(h[0] == "Invoice" for h in hist) else None,
            "invoice_number": f"INV-{i:03d}" if any(h[0] == "Invoice" for h in hist) else None,
            "order_type": "B2B", "closed_at": ts(closed) if closed else None,
            "created_at": ts(placed, 8), "updated_at": ts(hist[-1][1]),
            "invoice_details": {"billing_address": "x" * 80, "invoice_date": placed},
            "dispatch_details": {"lr_number": "LR1", "driver_number": "9000000000"},
            "delivery_details": {"delivered_at": ts(delivered, 10), "delivery_status": "Delivered", "mobile_number": "9555555555"} if delivered else {},
            "items": lines, "progress": [],
            "status_history": [{"status": s, "label": LABEL[s], "done": True, "current": j == len(hist) - 1,
                                "timestamp": ts(day, 9), "note": note} for j, (s, day, note) in enumerate(hist)],
            "cancellation_reason": None,
        }
        out.append(row)
    return out


ORDERS = build_orders()
BY_ID = {o["order_id"]: o for o in ORDERS}
BY_NUMBER = {o["order_number"]: o for o in ORDERS}

# Audit entries the way the backend writes them: approve, dispatch, in transit, ready, collect, deliver, close.
# Never a CANCEL and never an order CREATE.
_AUDIT = [
    ("SO-003", "APPROVE", "2026-11-26", "Asha", "Partner Admin", "Approved order SO-003"),
    ("SO-004", "APPROVE", "2026-11-19", "Asha", "Partner Admin", "Approved order SO-004"),
    ("SO-005", "APPROVE", "2026-11-16", "Asha", "Partner Admin", "Approved order SO-005"),
    ("SO-005", "DISPATCH", "2026-11-18", "Ravi", "Warehouse Manager", "Dispatched order SO-005"),
    ("SO-006", "APPROVE", "2026-11-21", "Asha", "Partner Admin", "Approved order SO-006"),
    ("SO-006", "DISPATCH", "2026-11-22", "Ravi", "Warehouse Manager", "Dispatched order SO-006"),
    ("SO-006", "IN_TRANSIT", "2026-11-23", "Ravi", "Warehouse Manager", "Marked order SO-006 as In Transit"),
    ("SO-007", "READY_FOR_PICKUP", "2026-11-24", "Ravi", "Warehouse Manager", "Marked order SO-007 as Ready for Pickup"),
    ("SO-008", "DELIVER", "2026-11-05", "Ravi", "Warehouse Manager", "Delivered order SO-008"),
    ("SO-009", "DELIVER", "2026-11-08", "Ravi", "Warehouse Manager", "Delivered order SO-009"),
    ("SO-010", "CLOSE", "2026-11-12", "Asha", "Partner Admin", "Closed order SO-010"),
]
LABELS = {"CREATE": "Order Placed", "APPROVE": "Approved", "DISPATCH": "Dispatched", "IN_TRANSIT": "In Transit",
          "READY_FOR_PICKUP": "Ready for Pickup", "COLLECT": "Collected", "DELIVER": "Delivered", "CLOSE": "Order Closed",
          "CANCEL": "Cancelled"}
AUDIT = [{"log_id": f"l{i}", "entity_id": BY_NUMBER[n]["order_id"], "action": a, "action_label": LABELS[a],
          "description": desc, "performed_by": who, "performed_by_role": role, "created_at": f"{day} 09:30:00+00:00"}
         for i, (n, a, day, who, role, desc) in enumerate(_AUDIT, 1)]

# Customers the picker can offer
CUSTOMERS = [
    {"id": "d1", "name": "Green Agro", "customer_type": "DEALER", "code": "DC001", "mobile": "9111111111", "email": None,
     "address": {"street_address": "12 Mill Rd", "city": "Pune", "state": "MH", "pincode": "411001"}, "order_via": "INDENT"},
    {"id": "d2", "name": "Sunrise Traders", "customer_type": "RETAILER", "code": "DC002", "mobile": "9222222222", "email": None,
     "address": {"street_address": "3 Fort St", "city": "Nashik", "state": "MH", "pincode": "422001"}, "order_via": "INDENT"},
    {"id": "f1", "name": "Ravi Patil", "customer_type": "FARMER", "code": "FRM001", "mobile": "9444444444", "email": "ravi@x.com",
     "address": {"street_address": "Farm 9", "city": "Satara", "state": "MH", "pincode": "415001"}, "order_via": "DIRECT"},
    {"id": "f2", "name": "Meena Kale", "customer_type": "FARMER", "code": "FRM002", "mobile": "9666666666", "email": "m@x.com",
     "address": {"street_address": "Farm 3", "city": "Latur", "state": "MH", "pincode": "413512"}, "order_via": "DIRECT"},
]
OTHER_ORG_ACCOUNT = {"mobile": "9777777777", "name": "Someone Elsewhere", "customer_type": "FARMER"}

# Purchase returns (created date, value, product, qty)
RETURNS = [("2026-11-12", 1000.0, "Zinc", 4), ("2026-11-20", 200.0, "Urea", 1), ("2026-10-15", 500.0, "DAP", 1)]
# Indent value raised per ISO week start
INDENTS = {"2026-11-02": 6000.0, "2026-11-09": 0.0, "2026-11-16": 9000.0, "2026-11-23": 4000.0}


def day_of(o: dict) -> date:
    return date.fromisoformat(o["created_at"][:10])


def _page(rows: list, q: dict, default_limit: int):
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", default_limit))
    return rows[skip:skip + limit]


def _sort(rows: list, q: dict) -> list:
    key = q.get("sort_by", "created_at")
    if not rows or key not in rows[0]:
        key = "created_at"
    rev = q.get("sort_dir", "desc") == "desc"
    return sorted(rows, key=lambda r: (r.get(key) is None, r.get(key)), reverse=rev)


def _filter_orders(q: dict, completed_only: bool = False) -> list:
    rows = list(ORDERS)
    if completed_only:
        rows = [o for o in rows if o["order_status"] in ("Delivered", "Collected", "Order Closed")]
    st = q.get("status")
    if st:
        low = st.lower()
        if low == "processing":
            rows = [o for o in rows if o["order_status"] not in ("Delivered", "Collected", "Order Closed", "CANCELLED")]
        elif low in ("completed", "history"):
            rows = [o for o in rows if o["order_status"] in ("Delivered", "Collected", "Order Closed")]
        else:
            rows = [o for o in rows if o["order_status"] == st]
    if q.get("priority"):
        rows = [o for o in rows if o["priority"] == q["priority"]]
    if q.get("dealer_id"):
        rows = [o for o in rows if o["dealer_id"] == q["dealer_id"]]
    if q.get("territory"):
        rows = [o for o in rows if q["territory"].lower() in (o["territory"] or "").lower()]
    if q.get("requester_type"):
        types = [t.strip().upper() for t in q["requester_type"].split(",")]
        rows = [o for o in rows if o["requester_type"] in types]
    if q.get("search"):   # order number, indent id, buyer name or code -- never a product
        s = q["search"].lower()
        rows = [o for o in rows if any(s in str(v or "").lower() for v in
                                       (o["order_number"], o["source_indent_id"], o["dealer_name"], o["dealer_code"]))]
    if q.get("date_from"):
        rows = [o for o in rows if day_of(o) >= date.fromisoformat(q["date_from"])]
    if q.get("date_to"):
        rows = [o for o in rows if day_of(o) <= date.fromisoformat(q["date_to"])]
    return rows


def _summary() -> dict:
    n = lambda s: sum(o["order_status"] == s for o in ORDERS)
    return {"total": len(ORDERS), "sales_order": n("Sales Order Created"), "invoice": n("Invoice"), "dispatch": n("Dispatched"),
            "in_transit": n("In Transit"), "delivered": n("Delivered"), "order_closed": n("Order Closed"),
            "collected": n("Collected"), "total_value": sum(o["net_amount"] for o in ORDERS)}


def _weeks(start: date, end: date) -> list[date]:
    wk = start - timedelta(days=start.weekday())
    out = []
    while wk <= end:
        out.append(wk)
        wk += timedelta(days=7)
    return out


def _window(q: dict):
    end = date.fromisoformat(q["date_to"]) if q.get("date_to") else TODAY
    start = date.fromisoformat(q["date_from"]) if q.get("date_from") else end - timedelta(days=29)
    return start, end


def _kpis(orders: list, start: date, end: date) -> dict:
    rows = [o for o in orders if start <= day_of(o) <= end]
    done = sum(o["order_status"] in ("Delivered", "Collected", "Order Closed") for o in rows)
    canc = sum(o["order_status"] == "CANCELLED" for o in rows)
    return {"total": len(rows), "completed": done, "cancelled": canc, "pending": len(rows) - done - canc}


def _chg(cur: float, prev: float) -> float:
    return round((cur - prev) / prev * 100, 1) if prev else 0.0


def _products(orders: list, start: date, end: date, limit: int) -> list:
    acc: dict[str, list] = {}
    for o in orders:
        if start <= day_of(o) <= end:
            for it in o["items"]:
                a = acc.setdefault(it["product_name"], [0.0, 0.0])
                a[0] += it["ordered_qty"]
                a[1] += it["amount"]
    ranked = sorted(acc.items(), key=lambda kv: -kv[1][0])[:limit]
    return [{"sku_id": f"sku-{n}", "product_name": n, "quantity": q, "amount": a} for n, (q, a) in ranked]


def _analytics(q: dict) -> dict:
    start, end = _window(q)
    days = (end - start).days + 1
    p_end = start - timedelta(days=1)
    p_start = p_end - timedelta(days=days - 1)
    orders = [o for o in ORDERS if not q.get("dealer_id") or o["dealer_id"] == q["dealer_id"]]
    cur, prev = _kpis(orders, start, end), _kpis(orders, p_start, p_end)
    ret = lambda a, b: [r for r in RETURNS if a <= date.fromisoformat(r[0]) <= b]
    rc, rp = ret(start, end), ret(p_start, p_end)
    rate = lambda k: round(k["completed"] / k["total"] * 100, 1) if k["total"] else 0.0
    weeks = _weeks(start, end)
    in_week = lambda wk: [o for o in orders if wk <= day_of(o) <= wk + timedelta(days=6) and start <= day_of(o) <= end]
    limit = int(q.get("top_products_limit", 5))
    return {
        "summary": {
            "total_orders": cur["total"], "total_orders_change_pct": _chg(cur["total"], prev["total"]),
            "pending_orders": cur["pending"], "pending_orders_change_pct": _chg(cur["pending"], prev["pending"]),
            "completed_orders": cur["completed"], "completed_orders_change_pct": _chg(cur["completed"], prev["completed"]),
            "cancelled_orders": cur["cancelled"], "cancelled_orders_change_pct": _chg(cur["cancelled"], prev["cancelled"]),
            "order_conversion_rate": rate(cur), "order_conversion_rate_change": round(rate(cur) - rate(prev), 1),
            "purchase_returns_count": len(rc), "purchase_returns_count_change_pct": _chg(len(rc), len(rp)),
            "purchase_returns_value": sum(r[1] for r in rc), "purchase_returns_value_change_pct": _chg(sum(r[1] for r in rc), sum(r[1] for r in rp)),
        },
        "order_trend": [{"week": f"W{i + 1}", "week_start": str(wk), "order_count": len(in_week(wk))} for i, wk in enumerate(weeks)],
        "order_status": {k: {"count": cur[k], "pct": round(cur[k] / cur["total"] * 100, 1) if cur["total"] else 0.0}
                         for k in ("completed", "pending", "cancelled")},
        "indent_vs_order_conversion": [{"week": f"W{i + 1}", "week_start": str(wk), "indent_value": INDENTS.get(str(wk), 0.0),
                                        "order_value": sum(o["net_amount"] for o in in_week(wk))} for i, wk in enumerate(weeks)],
        "top_ordered_products": _products(orders, start, end, limit),
        "purchase_returns": [{"sku_id": f"sku-{n}", "product_name": n, "quantity": float(qty), "amount": v}
                             for _, v, n, qty in sorted(rc, key=lambda r: -r[3])][:limit],
    }


def _tracking(o: dict) -> dict:
    return {"order_id": o["order_id"], "order_number": o["order_number"], "order_status": o["order_status"],
            "current_step": None, "steps": [], "status_history": o["status_history"],
            "dealer_info": {"dealer_id": o["dealer_id"], "name": o["dealer_name"], "dealer_code": o["dealer_code"],
                            "mobile": DEALERS[o["dealer_id"]]["mobile"], "dealer_otp": "4321", "territory": o["territory"]},
            "created_at": o["created_at"], "updated_at": o["updated_at"], "closed_at": o["closed_at"],
            "poll_interval_seconds": 15, "is_terminal": o["order_status"] in TERMINAL}


def _audit(q: dict) -> list:
    rows = list(AUDIT)
    if q.get("action"):
        rows = [r for r in rows if r["action"] == q["action"]]
    if q.get("date_from"):
        rows = [r for r in rows if r["created_at"][:10] >= q["date_from"][:10]]
    if q.get("date_to"):
        rows = [r for r in rows if r["created_at"][:10] <= q["date_to"][:10]]
    return sorted(rows, key=lambda r: r["created_at"], reverse=True)


def backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path.split("/orders", 1)[1]
    q = dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if path == "/order-summary":
        return ok(_summary())
    if path in ("/list-orders", "/order-history"):
        rows = _sort(_filter_orders(q, completed_only=path == "/order-history"), q)
        return ok(_page(rows, q, 10), len(rows))
    if path.startswith("/get-order/"):
        o = BY_ID.get(path.rsplit("/", 1)[1])
        if not o:
            return httpx.Response(404, json={"detail": "Order not found"})
        d = {k: v for k, v in o.items() if k != "status_history"}
        d["dealer_info"] = {"dealer_id": o["dealer_id"], "user_id": "u9", "dealer_code": o["dealer_code"], "name": o["dealer_name"],
                            "mobile": DEALERS[o["dealer_id"]]["mobile"], "dealer_otp": "4321", "credit_limits_data": {}, "territory": o["territory"]}
        d["dispatch_warehouse_info"] = {"warehouse_id": "W1", "name": "Main", "location_id": "L1"}
        return ok(d)
    if path.startswith("/tracking/"):
        o = BY_ID.get(path.rsplit("/", 1)[1])
        return ok(_tracking(o)) if o else httpx.Response(404, json={"detail": "Order not found"})
    if path == "/analytics":
        return ok(_analytics(q))
    if path == "/audit-logs":
        rows = _audit(q)
        return ok(_page(rows, q, 20), len(rows))
    if path == "/manual-order-customers":
        s = (q.get("search") or "").lower()
        rows = [c for c in CUSTOMERS if not s or any(s in str(c[k] or "").lower() for k in ("name", "code", "mobile"))]
        return ok(rows[:int(q.get("limit", 20))])
    if path == "/manual-order-customers/lookup":
        digits = "".join(ch for ch in q.get("mobile", "") if ch.isdigit())[-10:]
        email = (q.get("email") or "").lower()
        for c in CUSTOMERS:
            if (digits and c["mobile"] == digits) or (email and (c["email"] or "").lower() == email):
                return ok(c)
        if digits == OTHER_ORG_ACCOUNT["mobile"]:
            return ok({"id": None, "name": OTHER_ORG_ACCOUNT["name"], "customer_type": OTHER_ORG_ACCOUNT["customer_type"], "order_via": None})
        return ok(None)
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

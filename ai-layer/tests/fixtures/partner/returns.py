"""A small, made-up partner purchase-return book (returns, audit trail, category coverage) and a fake backend that serves it.

Rows have every field the real routes send (returns_service/router.py `_fmt`, audit_log_repository and the coverage query
were read), so what a tool keeps and drops is tested against the full shape. The fake backend filters, sorts and pages the
way the real list route does, including its quirk: `date_to` is compared with a timestamp as midnight, so a return raised
on date_to itself is left out. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

import httpx

TODAY = date(2026, 12, 1)

DEALERS = {
    "Green Agro": ("DC001", "DEALER", "Pune"),
    "Sunrise Traders": ("DC002", "DEALER", "Nashik"),
    "Kisan Mart": ("DC003", "DEALER", "Latur"),
}
PRICE = {"Urea": 300.0, "DAP": 1100.0, "Zinc": 150.0}


def ts(day: str, hour: int = 9) -> str:
    return f"{day} {hour:02d}:00:00"


def rid(n: int) -> str:
    return str(uuid.UUID(int=n))


# number, dealer, reason, mode, status, created, items [(product, qty, batch, expiry, damage type, severity)], order index,
# history [(status, day, remarks)], approved day, rejection reason, evidence files, credit note (number, status)
SPECS = [
    (1, "Green Agro", "EXPIRED", "CREDIT_NOTE", "COMPLETED", "2026-11-02", [("Urea", 10, "B1", "2026-10-20", None, None)], None,
     [("DRAFT", "2026-11-02", None), ("SUBMITTED", "2026-11-02", None), ("APPROVED", "2026-11-04", "ok"), ("COMPLETED", "2026-11-06", None)],
     "2026-11-04", None, [], ("CN-2026-00011", "Applied")),
    (2, "Sunrise Traders", "DAMAGED", "REPLACEMENT", "APPROVED", "2026-11-10", [("DAP", 2, "B2", "2027-05-01", "Torn bag", "MEDIUM")], 2,
     [("SUBMITTED", "2026-11-10", None), ("APPROVED", "2026-11-12", None)], "2026-11-12", None, ["a.jpg", "b.jpg"], None),
    (3, "Green Agro", "DAMAGED", "CREDIT_NOTE", "SUBMITTED", "2026-11-20", [("Zinc", 20, "B3", "2027-01-01", "Leaking", "HIGH")], 3,
     [("SUBMITTED", "2026-11-20", None)], None, None, ["c.jpg"], None),
    (4, "Kisan Mart", "OTHER", "CREDIT_NOTE", "REJECTED", "2026-11-15", [("Urea", 5, "B4", "2027-02-01", None, None)], None,
     [("SUBMITTED", "2026-11-15", None), ("REJECTED", "2026-11-17", "Not eligible")], None, "Not eligible", [], None),
    (5, "Sunrise Traders", "EXPIRED", "CREDIT_NOTE", "SUBMITTED", "2026-11-28",
     [("DAP", 1, "B5", "2026-11-01", None, None), ("Zinc", 4, "B6", "2026-11-10", None, None)], 5,
     [("SUBMITTED", "2026-11-28", None)], None, None, [], None),
    (6, "Green Agro", "DAMAGED", "REPLACEMENT", "DRAFT", "2026-11-30", [("Urea", 2, "B7", "2027-03-01", "Wet", "LOW")], None,
     [("DRAFT", "2026-11-30", None)], None, None, [], None),
    (7, "Kisan Mart", "DAMAGED", "CREDIT_NOTE", "COMPLETED", "2026-10-10", [("DAP", 3, "B8", "2027-04-01", "Crushed", "CRITICAL")], 7,
     [("SUBMITTED", "2026-10-10", None), ("APPROVED", "2026-10-12", None), ("COMPLETED", "2026-10-15", None)], "2026-10-12", None, ["d.jpg"],
     ("CN-2026-00012", "Applied")),
    (8, "Green Agro", "EXPIRED", "CREDIT_NOTE", "CANCELLED", "2026-10-20", [("Zinc", 10, "B9", "2026-09-01", None, None)], None,
     [("DRAFT", "2026-10-20", None), ("CANCELLED", "2026-10-21", None)], None, None, [], None),
    (9, "Sunrise Traders", "DAMAGED", "CREDIT_NOTE", "APPROVED", "2026-11-25", [("Urea", 8, "B10", "2027-02-01", "Torn bag", "LOW")], 2,
     [("SUBMITTED", "2026-11-25", None), ("APPROVED", "2026-11-27", None)], "2026-11-27", None, [], None),
    (10, "Green Agro", "OTHER", "REPLACEMENT", "SUBMITTED", "2026-11-05", [("Zinc", 6, "B11", "2027-01-01", None, None)], 3,
     [("SUBMITTED", "2026-11-05", None)], None, None, [], None),
]
ORDER_NUMBERS = {2: "SO-2026-00002", 3: "SO-2026-00003", 5: "SO-2026-00005", 7: "SO-2026-00007"}
TOTAL_ORDERS = 40


def build_returns() -> list[dict]:
    rows = []
    for n, dealer, reason, mode, status, created, items, order_idx, hist, approved, rejection, files, cn in SPECS:
        code, dealer_type, city = DEALERS[dealer]
        lines, total_qty, total = [], 0.0, 0.0
        for j, (product, qty, batch, expiry, dmg, sev) in enumerate(items):
            amount = PRICE[product] * qty
            total_qty, total = total_qty + qty, total + amount
            lines.append({"return_item_id": rid(1000 * n + j), "sku_id": rid(5000 + list(PRICE).index(product)), "product_name": product,
                          "item_code": product[:3].upper(), "category_name": "Fertiliser", "pack_size": "50 kg", "batch_number": batch,
                          "expiry_date": expiry, "quantity": float(qty), "unit_price": PRICE[product], "total_amount": amount,
                          "damage_type": dmg, "damage_severity": sev, "remarks": None})
        order_id = rid(9000 + order_idx) if order_idx else None
        rows.append({
            "return_id": rid(n), "return_number": f"RET-2026-{n:03d}", "return_type": "PURCHASE_RETURN", "return_reason": reason,
            "return_mode": mode, "status": status, "from_entity_id": f"dealer-{code}", "to_entity_id": "PRT00001", "dealer_name": dealer,
            "dealer_code": code, "dealer_type": dealer_type, "dealer_location": city, "partner_name": "Geetha Partner",
            "partner_code": "PRT00001", "from_warehouse_id": "WH001", "to_warehouse_id": "WH010", "order_id": order_id,
            "indent_id": None, "invoice_id": rid(7000 + n) if order_idx else None, "delivery_id": None, "grn_id": None,
            "purchase_order_id": None, "total_quantity": total_qty, "total_amount": total, "remarks": None,
            "rejection_reason": rejection, "approved_by": rid(1) if approved else None,
            "approved_by_name": "Asha Rao" if approved else None, "approved_on": ts(approved) if approved else None, "created_by": rid(2),
            "created_by_name": f"{dealer} user", "created_on": ts(created), "total_products": len(items), "requester_type": "DEALER",
            "parent_type": "PARTNER", "items": lines,
            "status_history": [{"status": s, "remarks": r, "changed_by": rid(3), "changed_by_name": "Asha Rao", "changed_on": ts(d, 10)}
                               for s, d, r in hist],
            "attachments": [{"attachment_id": rid(300 + k), "file_name": f, "url": f"https://files.example.com/{f}?sig=secret",
                             "uploaded_by": rid(2), "uploaded_by_name": f"{dealer} user", "uploaded_on": ts(created, 11)}
                            for k, f in enumerate(files)],
            "credit_note": ({"credit_note_id": rid(600 + n), "credit_note_number": cn[0], "total_amount": total, "status": cn[1],
                             "status_label": "Approved" if cn[1] == "Applied" else cn[1]} if cn else None),
        })
    return rows


RETURNS = build_returns()
BY_ID = {r["return_id"]: r for r in RETURNS}
BY_NUMBER = {r["return_number"]: r for r in RETURNS}


def person(name: str) -> dict:
    return {"name": name, "email": f"{name.split()[0].lower()}@example.com", "avatar_url": "https://img.example.com/a.png"}


def audit(n: int, number: str, action: str, day: str, who, frm: str | None = None, to: str | None = None, product: str | None = None,
          qty: float | None = None, remarks: str | None = None, tier: str = "PARTNER", wh_from: str | None = None, wh_to: str | None = None) -> dict:
    return {"audit_id": rid(20000 + n), "return_id": BY_NUMBER[number]["return_id"], "return_number": number, "action_type": action,
            "from_status": frm, "to_status": to, "product_name": product, "batch_number": "B1" if product else None, "quantity": qty,
            "from_warehouse_name": wh_from, "to_warehouse_name": wh_to, "remarks": remarks, "performed_by_name": who,
            "entity_type": tier, "entity_id": "PRT00001" if tier == "PARTNER" else "dealer-x", "created_at": f"{day}T10:00:00+00:00"}


AUDIT = [
    audit(1, "RET-2026-001", "SAVED_DRAFT", "2026-11-02", "Green Agro user", to="DRAFT", tier="DEALER"),
    audit(2, "RET-2026-001", "SUBMITTED", "2026-11-02", "Green Agro user", "DRAFT", "SUBMITTED", tier="DEALER"),
    audit(3, "RET-2026-001", "APPROVED", "2026-11-04", person("Asha Rao"), "SUBMITTED", "APPROVED", remarks="ok"),
    audit(4, "RET-2026-001", "INVENTORY_DEDUCTED", "2026-11-04", person("Asha Rao"), product="Urea", qty=10.0, wh_from="Green WH", wh_to="Main WH"),
    audit(5, "RET-2026-001", "INVENTORY_RECEIVED", "2026-11-04", person("Asha Rao"), product="Urea", qty=10.0, wh_from="Green WH", wh_to="Main WH"),
    audit(6, "RET-2026-002", "SUBMITTED", "2026-11-10", "Sunrise Traders user", "DRAFT", "SUBMITTED", tier="DEALER"),
    audit(7, "RET-2026-002", "ATTACHMENT_UPLOADED", "2026-11-10", "Sunrise Traders user", remarks="a.jpg", tier="DEALER"),
    audit(8, "RET-2026-002", "APPROVED", "2026-11-12", person("Asha Rao"), "SUBMITTED", "APPROVED"),
    audit(9, "RET-2026-002", "REPLACEMENT_ORDER_CREATED", "2026-11-12", person("Asha Rao"), remarks="Replacement order SO-2026-00099 generated"),
    audit(10, "RET-2026-003", "SUBMITTED", "2026-11-20", "Green Agro user", "DRAFT", "SUBMITTED", tier="DEALER"),
    audit(11, "RET-2026-004", "SUBMITTED", "2026-11-15", "Kisan Mart user", "DRAFT", "SUBMITTED", tier="DEALER"),
    audit(12, "RET-2026-004", "REJECTED", "2026-11-17", person("Asha Rao"), "SUBMITTED", "REJECTED", remarks="Not eligible"),
    audit(13, "RET-2026-009", "APPROVED", "2026-11-27", person("Ravi Patil"), "SUBMITTED", "APPROVED"),
    audit(14, "RET-2026-007", "INVENTORY_DEDUCTED", "2026-10-12", person("Asha Rao"), product="DAP", qty=3.0, wh_from="Kisan WH", wh_to="Main WH"),
]
COVERAGE = [
    {"category": "Fertiliser", "returned_qty": 70.0, "sold_qty": 700.0, "returns_amount": 21000.0, "sales_amount": 210000.0, "coverage_pct": 10.0},
    {"category": "Seeds", "returned_qty": 5.0, "sold_qty": 50.0, "returns_amount": 1000.0, "sales_amount": 10000.0, "coverage_pct": 10.0},
    {"category": None, "returned_qty": 3.0, "sold_qty": 0.0, "returns_amount": 300.0, "sales_amount": 0.0, "coverage_pct": 0.0},
    {"category": "Pesticide", "returned_qty": 20.0, "sold_qty": 100.0, "returns_amount": 4000.0, "sales_amount": 20000.0, "coverage_pct": 20.0},
]
COVERAGE.sort(key=lambda c: -c["coverage_pct"])


def _stamp(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "")).replace(tzinfo=None)


def _list_returns(q: dict) -> list:
    rows = list(RETURNS)
    if q.get("search"):
        rows = [r for r in rows if q["search"].lower() in r["return_number"].lower()]
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    if q.get("return_reason"):
        rows = [r for r in rows if r["return_reason"] == q["return_reason"]]
    if q.get("requester_type"):
        types = [t.strip().upper() for t in q["requester_type"].split(",")]
        rows = [r for r in rows if r["requester_type"] in types]
    if q.get("date_from"):
        rows = [r for r in rows if _stamp(r["created_on"]) >= datetime.fromisoformat(q["date_from"])]
    if q.get("date_to"):                                          # the real route's quirk: a date is read as midnight
        rows = [r for r in rows if _stamp(r["created_on"]) <= datetime.fromisoformat(q["date_to"])]
    key = {"return_number": "return_number", "created_on": "created_on", "total_amount": "total_amount", "status": "status"}.get(q.get("sort_by"))
    if key:
        return sorted(rows, key=lambda r: r[key], reverse=q.get("sort_dir", "desc").lower() != "asc")
    return sorted(rows, key=lambda r: r["created_on"], reverse=True)


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    def page(rows, default):
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", default))
        return rows[skip:skip + limit]

    if "/orders/get-order/" in path:
        oid = path.rsplit("/", 1)[1]
        for idx, number in ORDER_NUMBERS.items():
            if rid(9000 + idx) == oid:
                return ok({"order_id": oid, "order_number": number, "order_status": "Delivered"})
        return httpx.Response(404, json={"detail": "not found"})
    if path.endswith("/orders/list-orders"):
        return ok([{"order_id": "x"}][:int(q.get("limit", 10))], TOTAL_ORDERS)
    if "/returns/" not in path:
        return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
    route = path.split("/returns/", 1)[1]
    if route == "list-returns":
        rows = _list_returns(q)
        return ok(page(rows, 10), len(rows))
    if route.startswith("get-return/"):
        r = BY_ID.get(route.rsplit("/", 1)[1])
        return ok(r) if r else httpx.Response(404, json={"detail": "not found"})
    if route == "audit-logs":
        rows = sorted([a for a in AUDIT if not q.get("entity_type") or a["entity_type"] == q["entity_type"]], key=lambda a: a["created_at"], reverse=True)
        return ok(page(rows, 20), len(rows))
    if route.endswith("/audit-logs"):
        try:
            uuid.UUID(route.split("/")[0])
        except ValueError:
            return httpx.Response(400, json={"detail": "Invalid return_id"})
        rows = sorted([{k: v for k, v in a.items() if k not in ("return_id", "return_number")} for a in AUDIT if a["return_id"] == route.split("/")[0]],
                      key=lambda a: a["created_at"])
        return ok(page(rows, 20), len(rows))
    if route.endswith("category-coverage"):
        return ok(COVERAGE)
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

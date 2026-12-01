"""A small, made-up partner invoice book (invoices, credit notes, debit notes, audit trail) and a fake backend that serves it.

Rows have every field the real routes send (the router code was read for each route), so what a tool keeps and drops is
tested against the full shape. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

DEALERS = {
    "Green Agro": ("DC001", "9111111111", "36AAAAA0000A1Z5"),
    "Sunrise Traders": ("DC002", "9222222222", "36BBBBB0000B1Z5"),
    "Kisan Mart": ("DC003", "9333333333", "36CCCCC0000C1Z5"),
}


def pay(day: str, amount: float, mode: str, ref: str | None = None) -> dict:
    return {"payment_id": f"p-{day}-{amount}", "amount_paid": amount, "payment_date": day, "payment_mode": mode,
            "reference_number": ref, "remarks": None, "created_at": f"{day}T10:00:00+00:00"}


# number, dealer, invoice date, due date, total, paid, credited, status, payments
SPECS = [
    ("INV-2026-00001", "Green Agro", "2026-11-01", "2026-11-16", 1000.0, 1000.0, 0.0, "paid", [pay("2026-11-10", 1000.0, "UPI", "UTR1")]),
    ("INV-2026-00002", "Sunrise Traders", "2026-11-05", "2026-11-20", 2000.0, 500.0, 0.0, "partial_paid", [pay("2026-11-12", 500.0, "NEFT", "UTR2")]),
    ("INV-2026-00003", "Kisan Mart", "2026-10-01", "2026-10-16", 5000.0, 0.0, 0.0, "over_due", []),
    ("INV-2026-00004", "Green Agro", "2026-11-25", "2026-12-10", 3000.0, 0.0, 0.0, "issue", []),
    ("INV-2026-00005", "Sunrise Traders", "2026-11-28", "2026-12-13", 800.0, 0.0, 0.0, "issue", []),
    ("INV-2026-00006", "Kisan Mart", "2026-09-10", "2026-09-25", 4000.0, 1000.0, 1500.0, "over_due", [pay("2026-09-20", 1000.0, "Cheque")]),
    ("INV-2026-00007", "Green Agro", "2026-09-02", "2026-09-17", 2500.0, 2500.0, 0.0, "paid", [pay("2026-09-15", 1500.0, "Cheque"), pay("2026-09-30", 1000.0, "Cash")]),
    ("INV-2026-00008", "Kisan Mart", "2026-10-20", "2026-11-04", 1200.0, 0.0, 0.0, "over_due", []),
]
STATUS_LABELS = {"issue": "Issued", "paid": "Paid", "partial_paid": "Partially Paid", "over_due": "Overdue"}


def build_invoices() -> list[dict]:
    rows = []
    for i, (num, dealer, inv_date, due, total, paid, credited, status, payments) in enumerate(SPECS, 1):
        code, mobile, gst = DEALERS[dealer]
        balance = round(total - paid - credited, 2)
        rows.append({
            "invoice_id": f"aaaaaaaa-0000-0000-0000-{i:012d}", "invoice_number": num, "order_id": f"bbbbbbbb-0000-0000-0000-{i:012d}",
            "order_number": f"SO-2026-{i:05d}", "dealer_name": dealer, "dealer_code": code, "dealer_mobile": mobile,
            "seller_name": None, "seller_code": None, "seller_type": "PARTNER", "credit_summary": None,
            "requester_type": "DEALER", "parent_type": "PARTNER", "invoice_date": inv_date, "due_date": due,
            "subtotal_amount": round(total / 1.05, 2), "discount_amount": 0.0, "tax_amount": round(total - total / 1.05, 2),
            "total_amount": total, "paid_amount": paid, "credited_amount": credited, "settled_amount": round(paid + credited, 2),
            "balance_amount": balance, "status": status, "status_label": STATUS_LABELS[status], "is_overdue": status == "over_due",
            "payment_method": payments[-1]["payment_mode"] if payments else None, "payment_terms": "15 days", "gst_number": gst,
            "billing_address": {"city": "Pune", "line": "x" * 60}, "created_at": f"{inv_date}T08:00:00+00:00",
            "updated_at": f"{inv_date}T09:00:00+00:00", "items": [], "payments": payments,
        })
    return rows


INVOICES = build_invoices()
BY_ID = {r["invoice_id"]: r for r in INVOICES}
BY_ORDER = {r["order_id"]: r for r in INVOICES}


def items_of(inv: dict) -> list[dict]:
    ordered = 10.0
    billed = 8.0 if inv["invoice_number"].endswith("00002") else 10.0      # one invoice billed short
    return [{"item_id": "i1", "sku_id": "sku-urea", "product_name": "Urea", "category": "Fertiliser", "hsn_code": "3102",
             "uom": "BAG", "ordered_qty": ordered, "billedQty": billed, "unit_price": 100.0, "amount": billed * 105.0,
             "line_total": billed * 100.0, "gst_rate": 5.0, "gst_amount": billed * 5.0}]


def detail_of(inv: dict) -> dict:
    keep = ("invoice_id", "invoice_number", "order_number", "dealer_name", "dealer_code", "dealer_mobile", "gst_number",
            "billing_address", "credit_summary", "requester_type", "parent_type", "invoice_date", "due_date", "payment_terms",
            "subtotal_amount", "discount_amount", "tax_amount", "total_amount", "paid_amount", "credited_amount",
            "settled_amount", "balance_amount", "status", "status_label", "payments")
    d = {k: inv[k] for k in keep}
    d["credit_summary"] = {"overall_credit_limit": 50000.0, "outstanding_amount": 9000.0, "available_credit": 41000.0, "utilization_pct": 18.0}
    d["items"] = items_of(inv)
    d["credit_notes"] = ([{"credit_note_id": "cn-2", "credit_note_number": "CN-2026-00002", "amount": 1500.0,
                           "applied_at": "2026-11-03T10:00:00+00:00"}] if inv["credited_amount"] else [])
    d["seller_info"] = {"name": "Geetha Partner", "partner_code": "PRT00001", "gst_number": "36PPPPP0000P1Z5"}
    return d


def by_order_of(inv: dict) -> dict:
    d = dict(inv)
    d["items"] = items_of(inv)
    d["credit_summary"] = {"overall_credit_limit": 50000.0, "outstanding_amount": 9000.0, "available_credit": 41000.0, "utilization_pct": 18.0}
    return d


# ---- credit notes ----------------------------------------------------------------------------------
def credit_note(n: int, dealer: str, status: str, total: float, issued: str, applied: str | None, invoice: str | None,
                return_no: str | None, reason: str) -> dict:
    code = DEALERS[dealer][0]
    return {
        "credit_note_id": f"cccccccc-0000-0000-0000-{n:012d}", "credit_note_number": f"CN-2026-{n:05d}",
        "return_id": f"rrrrrrrr-0000-0000-0000-{n:012d}" if return_no else None, "return_number": return_no,
        "invoice_id": f"aaaaaaaa-0000-0000-0000-{int(invoice[-5:]):012d}" if invoice else None, "invoice_number": invoice,
        "dealer_id": f"dd-{code}", "dealer_name": dealer, "dealer_code": code, "partner_id": "PRT00001", "issuer_name": "Geetha Partner",
        "issuer_code": "PRT00001", "requester_type": "DEALER", "parent_type": "PARTNER", "reason": reason,
        "subtotal_amount": round(total / 1.05, 2), "tax_amount": round(total - total / 1.05, 2), "total_amount": total,
        "status": status, "status_label": {"Issued": "Issued", "Applied": "Approved", "Cancelled": "Cancelled"}[status],
        "issued_by": "user-1", "issued_at": f"{issued}T09:00:00+00:00", "applied_at": f"{applied}T09:00:00+00:00" if applied else None,
        "redeemed_invoice_id": "inv-id" if applied else None, "redeemed_invoice_number": invoice if applied else None,
        "redeemed_by": "user-1" if applied else None, "remarks": None,
        "items": [{"credit_note_item_id": "x", "sku_id": "sku-urea", "product_name": "Urea", "item_code": "UREA50", "return_item_id": "ri",
                   "quantity": 5.0, "unit_price": 100.0, "gst_percentage": 5.0, "gst_amount": 25.0, "total_amount": total}],
    }


CREDIT_NOTES = [
    credit_note(1, "Green Agro", "Issued", 500.0, "2026-11-20", None, None, "RET-2026-001", "Damaged goods"),
    credit_note(2, "Kisan Mart", "Applied", 1500.0, "2026-11-01", "2026-11-03", "INV-2026-00006", "RET-2026-002", "Wrong product"),
    credit_note(3, "Sunrise Traders", "Cancelled", 700.0, "2026-10-10", None, None, None, "Issued by mistake"),
    credit_note(4, "Kisan Mart", "Issued", 300.0, "2026-11-28", None, None, "RET-2026-004", "Short supply"),
]


# ---- debit notes -----------------------------------------------------------------------------------
def debit_note(n: int, dealer: str, status: str, total: float, paid: float, issued: str, invoice: str, reason: str, payments: list) -> dict:
    code = DEALERS[dealer][0]
    return {
        "debit_note_id": f"dddddddd-0000-0000-0000-{n:012d}", "debit_note_number": f"DN-2026-{n:05d}", "invoice_id": f"inv-{n}",
        "invoice_number": invoice, "dealer_id": f"dd-{code}", "dealer_name": dealer, "dealer_code": code, "partner_id": "PRT00001",
        "issuer_name": "Geetha Partner", "issuer_code": "PRT00001", "requester_type": "DEALER", "parent_type": "PARTNER", "reason": reason,
        "particulars": "Late payment charge", "subtotal_amount": round(total / 1.18, 2), "tax_amount": round(total - total / 1.18, 2),
        "total_amount": total, "paid_amount": paid, "balance_amount": round(total - paid, 2), "status": status, "status_label": status,
        "issued_by": "user-1", "issued_at": f"{issued}T09:00:00+00:00", "remarks": None, "created_at": f"{issued}T09:00:00+00:00",
        "can_record_payment": status != "Paid", "payments": payments,
    }


DEBIT_NOTES = [
    debit_note(1, "Sunrise Traders", "Issued", 600.0, 0.0, "2026-11-22", "INV-2026-00002", "Late payment", []),
    debit_note(2, "Kisan Mart", "Partially Paid", 1000.0, 400.0, "2026-11-10", "INV-2026-00003", "Late payment", [pay("2026-11-18", 400.0, "UPI")]),
    debit_note(3, "Green Agro", "Paid", 300.0, 300.0, "2026-10-05", "INV-2026-00001", "Freight", [pay("2026-10-12", 300.0, "Cash")]),
]
LINKED_KEYS = ("debit_note_id", "debit_note_number", "invoice_id", "invoice_number", "dealer_name", "dealer_code", "issuer_name",
               "issuer_code", "reason", "particulars", "total_amount", "paid_amount", "balance_amount", "status", "status_label",
               "issued_at", "can_record_payment")

# ---- audit trail (performed_by is an object on the deployed backend) -----------------------------------
def person(name: str) -> dict:
    return {"name": name, "email": f"{name.split()[0].lower()}@example.com", "avatar_url": "https://img.example.com/a.png"}


AUDIT = [
    {"log_id": "l1", "entity_type": "INVOICE", "entity_type_label": "Invoice", "entity_id": "x1", "action": "PAYMENT_RECORDED", "action_label": "Payment Recorded",
     "description": "Recorded payment of 1000.0 on invoice INV-2026-00001", "amount": 1000.0, "performed_by": person("Asha Rao"),
     "performed_by_role": "Partner Admin", "created_at": "2026-11-10 10:00:00+00:00"},
    {"log_id": "l2", "entity_type": "INVOICE", "entity_type_label": "Invoice", "entity_id": "x2", "action": "PAYMENT_RECORDED", "action_label": "Payment Recorded",
     "description": "Recorded payment of 500.0 on invoice INV-2026-00002", "amount": 500.0, "performed_by": person("Asha Rao"),
     "performed_by_role": "Partner Admin", "created_at": "2026-11-12 10:00:00+00:00"},
    {"log_id": "l3", "entity_type": "CREDIT_NOTE", "entity_type_label": "Credit Note", "entity_id": "cn2", "action": "APPLIED", "action_label": "Credit Note Applied",
     "description": "Credit note used to pay 1500.0 on invoice INV-2026-00006", "amount": 1500.0, "performed_by": person("Ravi Patil"),
     "performed_by_role": "Accountant", "created_at": "2026-11-03 10:00:00+00:00"},
    {"log_id": "l4", "entity_type": "CREDIT_NOTE", "entity_type_label": "Credit Note", "entity_id": "cn3", "action": "CANCEL", "action_label": "Cancelled",
     "description": "Cancelled credit note CN-2026-00003", "amount": None, "performed_by": person("Asha Rao"),
     "performed_by_role": "Partner Admin", "created_at": "2026-10-11 10:00:00+00:00"},
]
AVAILABLE = [
    {"credit_note_id": "cn-1", "credit_note_number": "CN-2026-00001", "total_amount": 500.0, "issued_at": "2026-11-20T09:00:00+00:00",
     "reason": "Damaged goods", "can_apply": True},
    {"credit_note_id": "cn-4", "credit_note_number": "CN-2026-00004", "total_amount": 6000.0, "issued_at": "2026-11-28T09:00:00+00:00",
     "reason": "Short supply", "can_apply": False},
]
ANALYTICS = {
    "summary": {"total_invoiced_value": 19500.0, "paid_amount": 5500.0, "pending_amount": 7300.0, "overdue_amount": 6700.0,
                "credited_amount": 1500.0, "collection_rate": 28.2},
    "invoice_trend": [{"month": f"2026-{m:02d}-01", "label": lab, "invoiced_value": v}
                      for m, lab, v in ((7, "Jul", 0.0), (8, "Aug", 0.0), (9, "Sep", 6500.0), (10, "Oct", 6200.0), (11, "Nov", 6800.0), (12, "Dec", 0.0))],
    "invoice_status": {"paid": {"amount": 5500.0, "pct": 28.2}, "pending": {"amount": 7300.0, "pct": 37.4},
                       "overdue": {"amount": 6700.0, "pct": 34.4}, "credited": {"amount": 1500.0, "pct": 7.7}},
    "outstanding_aging": [{"bucket": "0-30 Days", "outstanding_amount": 4800.0}, {"bucket": "31-60 Days", "outstanding_amount": 5000.0},
                          {"bucket": "61-90 Days", "outstanding_amount": 1500.0}, {"bucket": "90+ Days", "outstanding_amount": 0.0}],
    "dealer_outstanding": [
        {"dealer_id": "d3", "dealer_name": "Kisan Mart", "dealer_code": "DC003", "gst_number": "36CCCCC0000C1Z5", "billing_city": "Pune",
         "outstanding_amount": 7700.0, "invoice_count": 3},
        {"dealer_id": "d2", "dealer_name": "Sunrise Traders", "dealer_code": "DC002", "gst_number": "36BBBBB0000B1Z5", "billing_city": "Nashik",
         "outstanding_amount": 2300.0, "invoice_count": 2}],
    "receivables_vs_payables": {"receivables": 14000.0, "payables": 0.0, "receivables_pct": 100.0, "payables_pct": 0.0, "net_position": 14000.0},
}


def _page(rows: list, q: dict, default: int) -> list:
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", default))
    return rows[skip:skip + limit]


def _list_invoices(q: dict) -> list:
    rows = list(INVOICES)
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    if q.get("search"):
        rows = [r for r in rows if q["search"].lower() in r["invoice_number"].lower()]
    if q.get("dealer_id"):
        rows = [r for r in rows if r["dealer_name"] == q["dealer_id"]]
    if q.get("payment_mode"):
        rows = [r for r in rows if any(p["payment_mode"] == q["payment_mode"] for p in r["payments"])]
    if q.get("date_from"):
        rows = [r for r in rows if r["invoice_date"] >= q["date_from"]]
    if q.get("date_to"):
        rows = [r for r in rows if r["invoice_date"] <= q["date_to"]]
    key = q.get("sort_by", "created_at")
    if rows and key not in rows[0]:
        key = "created_at"
    return sorted(rows, key=lambda r: (r.get(key) is None, r.get(key)), reverse=q.get("sort_dir", "desc") == "desc")


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/orders/invoices" in path:
        route = path.split("/orders/invoices", 1)[1]
        if route == "/summary":
            rows = [r for r in INVOICES if (not q.get("date_from") or r["invoice_date"] >= q["date_from"]) and (not q.get("date_to") or r["invoice_date"] <= q["date_to"])]
            n = lambda s: sum(r["status"] == s for r in rows)
            return ok({"total": len(rows), "issue": n("issue"), "paid": n("paid"), "partial_paid": n("partial_paid"), "over_due": n("over_due"),
                       "total_paid": sum(r["paid_amount"] for r in rows)})
        if route == "/list":
            rows = _list_invoices(q)
            return ok(_page(rows, q, 10), len(rows))
        if route == "/analytics":
            return ok(ANALYTICS)
        if route == "/audit-logs":
            rows = [a for a in AUDIT if (not q.get("action") or a["action"] == q["action"]) and (not q.get("entity_type") or a["entity_type"] == q["entity_type"])]
            return ok(_page(rows, q, 20), len(rows))
        if route.startswith("/by-order/"):
            inv = BY_ORDER.get(route.rsplit("/", 1)[1])
            return ok(by_order_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})
        if route.endswith("/available-credit-notes"):
            return ok(AVAILABLE)
        inv = BY_ID.get(route.strip("/"))
        return ok(detail_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})

    if "/credit-notes" in path:
        route = path.split("/credit-notes", 1)[1].strip("/")
        view_rows = CREDIT_NOTES
        if route == "summary":
            return ok({"total_count": len(view_rows), "total_value": sum(n["total_amount"] for n in view_rows)})
        if route.startswith("by-return/"):
            rid = route.rsplit("/", 1)[1]
            note = next((n for n in CREDIT_NOTES if n["return_id"] == rid), None)
            return ok(note)
        if route:
            note = next((n for n in CREDIT_NOTES if n["credit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in CREDIT_NOTES if not q.get("status") or n["status"] == q["status"]]
        return ok(_page(rows, q, 20), len(rows))

    if "/debit-notes" in path:
        route = path.split("/debit-notes", 1)[1].strip("/")
        if route == "summary":
            return ok({"total_count": len(DEBIT_NOTES), "total_value": sum(n["total_amount"] for n in DEBIT_NOTES)})
        if route:
            note = next((n for n in DEBIT_NOTES if n["debit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in DEBIT_NOTES if (not q.get("status") or n["status"] == q["status"]) and (not q.get("invoice_id") or n["invoice_number"] == q["invoice_id"])]
        if q.get("invoice_id"):                                     # the invoice page gets the narrower shape
            rows = [{k: n[k] for k in LINKED_KEYS} for n in rows]
        return ok(_page(rows, q, 20), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

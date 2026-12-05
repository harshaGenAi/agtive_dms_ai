"""A small, made-up retailer invoice book and a fake backend that serves it, for the retailer invoice tools (RET004).

Route shapes come from the partner and dealer fixtures (read from the router code). What is retailer-specific, read from
the backend: the list and summary routes return only the RECEIVED documents (the retailer is the buyer, `view` is ignored);
an invoice the retailer raised to a farmer (parent_type RETAILER) is not in the list but is reachable by id or by order;
the list rows name the seller (seller_name is filled for a retailer); the by-order route does not; the debit-note summary
route always answers zero for a retailer. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from unittest import mock

import httpx

from tests.fixtures.partner import invoices as P

TODAY = P.TODAY
ME = ("My Retail Shop", "RTL001")
DEALER = ("Sunrise Dealer", "DLR001", "DEALER")
SUB = ("Hill Sub-Dealer", "SDL001", "SUB_DEALER")
FARMER = ("Ramesh Farmer", "FRM001")
pay = P.pay

# number, supplier, invoice date, due, total, paid, credited, status, payments
SPECS = [
    ("INV-2026-00001", DEALER, "2026-11-01", "2026-11-16", 10000.0, 10000.0, 0.0, "paid", [pay("2026-11-10", 10000.0, "NEFT", "U1")]),
    ("INV-2026-00002", DEALER, "2026-10-01", "2026-10-16", 8000.0, 2000.0, 0.0, "over_due", [pay("2026-10-10", 2000.0, "UPI")]),
    ("INV-2026-00003", SUB, "2026-11-25", "2026-12-05", 5000.0, 0.0, 0.0, "issue", []),
    ("INV-2026-00004", SUB, "2026-11-05", "2026-11-20", 3000.0, 1000.0, 0.0, "partial_paid", [pay("2026-11-12", 1000.0, "Cash")]),
    ("INV-2026-00005", DEALER, "2026-09-10", "2026-09-25", 4000.0, 0.0, 1500.0, "over_due", []),
    ("INV-2026-00006", DEALER, "2026-11-28", "2026-12-13", 800.0, 0.0, 0.0, "issue", []),
]
# the one invoice the retailer raised to a farmer: not in the list
ISSUED_SPEC = ("INV-2026-00007", FARMER, "2026-11-20", "2026-12-05", 2000.0, 500.0, 0.0, "partial_paid",
               [pay("2026-11-22", 500.0, "UPI")])


def _row(i, spec, issued=False):
    num, party, inv_date, due, total, paid, credited, status, payments = spec
    balance = round(total - paid - credited, 2)
    buyer, seller = (party, ME) if issued else (ME, party)
    return {
        "invoice_id": f"aaaaaaaa-0000-0000-0000-{i:012d}", "invoice_number": num, "order_id": f"bbbbbbbb-0000-0000-0000-{i:012d}",
        "order_number": f"SO-2026-{i:05d}", "dealer_name": buyer[0], "dealer_code": buyer[1], "dealer_mobile": "9111111111",
        "seller_name": None if issued else seller[0], "seller_code": None if issued else seller[1],
        "seller_type": "RETAILER" if issued else seller[2], "credit_summary": None,
        "requester_type": "FARMER" if issued else "RETAILER", "parent_type": "RETAILER" if issued else seller[2],
        "invoice_date": inv_date, "due_date": due, "subtotal_amount": round(total / 1.05, 2), "discount_amount": 0.0,
        "tax_amount": round(total - total / 1.05, 2), "total_amount": total, "paid_amount": paid, "credited_amount": credited,
        "settled_amount": round(paid + credited, 2), "balance_amount": balance, "status": status,
        "status_label": P.STATUS_LABELS[status], "is_overdue": status == "over_due",
        "payment_method": payments[-1]["payment_mode"] if payments else None, "payment_terms": "15 days",
        "gst_number": "36AAAAA0000A1Z5", "billing_address": {"city": "Pune"}, "created_at": f"{inv_date}T08:00:00+00:00",
        "updated_at": f"{inv_date}T09:00:00+00:00", "items": [], "payments": payments,
    }


RECEIVED = [_row(i, s) for i, s in enumerate(SPECS, 1)]
ISSUED = [_row(len(SPECS) + 1, ISSUED_SPEC, issued=True)]
INVOICES = RECEIVED + ISSUED
BY_ID = {r["invoice_id"]: r for r in INVOICES}
BY_ORDER = {r["order_id"]: r for r in INVOICES}


def list_invoices(q: dict, book=None) -> list:
    with mock.patch.object(P, "INVOICES", RECEIVED if book is None else book):
        return P._list_invoices(q)


def detail_of(inv: dict) -> dict:
    d = P.detail_of(inv)
    if inv["parent_type"] == "RETAILER":                  # no seller_info for a retailer's own sale
        d.pop("seller_info", None)
    else:
        d["seller_info"] = {"name": inv["seller_name"], "dealer_code": inv["seller_code"], "partner_code": None,
                            "gst_number": "36PPPPP0000P1Z5"}
    return d


def by_order_of(inv: dict) -> dict:
    d = P.by_order_of(inv)
    d["seller_name"] = d["seller_code"] = None            # the by-order route does not name the seller
    return d


def credit_note(n, supplier, status, total, issued, applied, invoice, ret, reason):
    row = P.credit_note(n, "Green Agro", status, total, issued, applied, invoice, ret, reason)
    row.update(dealer_name=ME[0], dealer_code=ME[1], issuer_name=supplier[0], issuer_code=supplier[1],
               requester_type="RETAILER", parent_type=supplier[2])
    return row


CREDIT_NOTES = [
    credit_note(1, DEALER, "Issued", 500.0, "2026-11-20", None, None, "RET-1", "Damaged goods"),
    credit_note(2, DEALER, "Applied", 1500.0, "2026-11-01", "2026-11-03", "INV-2026-00005", "RET-2", "Wrong product"),
    credit_note(3, SUB, "Cancelled", 700.0, "2026-10-10", None, None, None, "Issued by mistake"),
    credit_note(4, SUB, "Issued", 300.0, "2026-11-28", None, None, "RET-4", "Short supply"),
]


def debit_note(n, supplier, status, total, paid, issued, invoice, reason, payments):
    row = P.debit_note(n, "Green Agro", status, total, paid, issued, invoice, reason, payments)
    row.update(dealer_name=ME[0], dealer_code=ME[1], issuer_name=supplier[0], issuer_code=supplier[1],
               requester_type="RETAILER", parent_type=supplier[2],
               status_label="Pending Payment" if status == "Issued" else status)
    return row


DEBIT_NOTES = [
    debit_note(1, DEALER, "Issued", 600.0, 0.0, "2026-11-22", "INV-2026-00002", "Late payment", []),
    debit_note(2, DEALER, "Partially Paid", 1000.0, 400.0, "2026-11-10", "INV-2026-00002", "Late payment",
               [pay("2026-11-18", 400.0, "UPI")]),
    debit_note(3, SUB, "Paid", 300.0, 300.0, "2026-10-05", "INV-2026-00004", "Freight", [pay("2026-10-12", 300.0, "Cash")]),
    debit_note(4, SUB, "Issued", 900.0, 0.0, "2026-11-01", "INV-2026-00003", "Late payment", []),
]

# analytics are the retailer's OWN SALES (issuer side): the farmer invoice above
RECEIVABLES = 1500.0
PAYABLES = 600.0 + 600.0 + 900.0       # unpaid debit notes
ANALYTICS = {
    "summary": {"total_invoiced_value": 2000.0, "paid_amount": 500.0, "pending_amount": 1500.0, "overdue_amount": 0.0,
                "credited_amount": 0.0, "collection_rate": 25.0},
    "invoice_trend": [{"month": f"2026-{m:02d}-01", "label": lab, "invoiced_value": v}
                      for m, lab, v in ((7, "Jul", 0.0), (8, "Aug", 0.0), (9, "Sep", 0.0), (10, "Oct", 0.0),
                                        (11, "Nov", 2000.0), (12, "Dec", 0.0))],
    "invoice_status": {"paid": {"amount": 500.0, "pct": 25.0}, "pending": {"amount": 1500.0, "pct": 75.0},
                       "overdue": {"amount": 0.0, "pct": 0.0}, "credited": {"amount": 0.0, "pct": 0.0}},
    "outstanding_aging": [{"bucket": "0-30 Days", "outstanding_amount": 1500.0}, {"bucket": "31-60 Days", "outstanding_amount": 0.0},
                          {"bucket": "61-90 Days", "outstanding_amount": 0.0}, {"bucket": "90+ Days", "outstanding_amount": 0.0}],
    "dealer_outstanding": [{"dealer_id": "f1", "dealer_name": "Ramesh Farmer", "dealer_code": "FRM001", "gst_number": "x",
                            "billing_city": "Pune", "outstanding_amount": 1500.0, "invoice_count": 1}],
    "receivables_vs_payables": {"receivables": RECEIVABLES, "payables": PAYABLES, "receivables_pct": 41.7,
                                "payables_pct": 58.3, "net_position": RECEIVABLES - PAYABLES},
}


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/orders/invoices" in path:
        route = path.split("/orders/invoices", 1)[1]
        if route == "/summary":                                 # received only, whatever `view` says
            rows = [r for r in RECEIVED if (not q.get("date_from") or r["invoice_date"] >= q["date_from"])
                    and (not q.get("date_to") or r["invoice_date"] <= q["date_to"])]
            n = lambda s: sum(r["status"] == s for r in rows)
            return ok({"total": len(rows), "issue": n("issue"), "paid": n("paid"), "partial_paid": n("partial_paid"),
                       "over_due": n("over_due"), "total_paid": sum(r["paid_amount"] for r in rows)})
        if route == "/list":
            rows = list_invoices(q)
            return ok(P._page(rows, q, 10), len(rows))
        if route == "/analytics":
            return ok(ANALYTICS)
        if route.startswith("/by-order/"):
            inv = BY_ORDER.get(route.rsplit("/", 1)[1])
            return ok(by_order_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})
        if route.endswith("/available-credit-notes"):
            return httpx.Response(403, json={"detail": "Only approvers can record invoice payments"})
        inv = BY_ID.get(route.strip("/"))
        return ok(detail_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})

    if "/credit-notes" in path:
        route = path.split("/credit-notes", 1)[1].strip("/")
        if route == "summary":
            return ok({"total_count": len(CREDIT_NOTES), "total_value": sum(n["total_amount"] for n in CREDIT_NOTES)})
        if route.startswith("by-return/"):
            rid = route.rsplit("/", 1)[1]
            return ok(next((n for n in CREDIT_NOTES if n["return_id"] == rid), None))
        if route:
            note = next((n for n in CREDIT_NOTES if n["credit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in CREDIT_NOTES if not q.get("status") or n["status"] == q["status"]]
        return ok(P._page(rows, q, 20), len(rows))

    if "/debit-notes" in path:
        route = path.split("/debit-notes", 1)[1].strip("/")
        if route == "summary":                                  # zero for a retailer (a pure receiver)
            return ok({"total_count": 0, "total_value": 0})
        if route:
            note = next((n for n in DEBIT_NOTES if n["debit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in DEBIT_NOTES if (not q.get("status") or n["status"] == q["status"])
                and (not q.get("invoice_id") or n["invoice_number"] == q["invoice_id"])]
        if q.get("invoice_id"):                                 # the invoice page gets the narrower shape (no parent_type)
            rows = [{k: n[k] for k in P.LINKED_KEYS} for n in rows]
        return ok(P._page(rows, q, 20), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

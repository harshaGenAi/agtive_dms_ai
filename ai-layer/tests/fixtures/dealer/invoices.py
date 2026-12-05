"""A small, made-up dealer invoice book (both directions) and a fake backend that serves it, for the dealer invoice tools.

Reuses the partner fixture's route shapes (read from the router code) and adds what is dealer-specific: each invoice,
credit note and debit note is either RECEIVED (my partner raised it to me: requester DEALER, parent PARTNER, seller named)
or ISSUED (I raised it to a sub-dealer: parent DEALER, buyer is the sub-dealer), and the `view` parameter filters them.
"Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

import httpx

from tests.fixtures.partner import invoices as P

TODAY = P.TODAY
ME = ("My Dealer Co", "DLR001")
PARTNER = ("Geetha Partner", "PRT00001")
SUBS = {"Sub One": "SDL001", "Sub Two": "SDL002"}
pay = P.pay

# number, direction, sub-dealer (issued only), invoice date, due, total, paid, credited, status, payments
SPECS = [
    ("INV-2026-00001", "received", None, "2026-11-01", "2026-11-16", 10000.0, 10000.0, 0.0, "paid", [pay("2026-11-10", 10000.0, "NEFT", "U1")]),
    ("INV-2026-00002", "received", None, "2026-10-01", "2026-10-16", 8000.0, 2000.0, 0.0, "over_due", [pay("2026-10-10", 2000.0, "UPI")]),
    ("INV-2026-00003", "received", None, "2026-11-25", "2026-12-10", 5000.0, 0.0, 0.0, "issue", []),
    ("INV-2026-00004", "issued", "Sub One", "2026-11-05", "2026-11-20", 3000.0, 1000.0, 0.0, "partial_paid", [pay("2026-11-12", 1000.0, "Cash")]),
    ("INV-2026-00005", "issued", "Sub Two", "2026-09-10", "2026-09-25", 4000.0, 0.0, 1500.0, "over_due", []),
    ("INV-2026-00006", "issued", "Sub Two", "2026-11-28", "2026-12-13", 800.0, 0.0, 0.0, "issue", []),
    ("INV-2026-00007", "issued", "Sub One", "2026-10-20", "2026-11-04", 1200.0, 1200.0, 0.0, "paid", [pay("2026-10-30", 1200.0, "Cheque")]),
]


def build_invoices() -> list[dict]:
    rows = []
    for i, (num, direction, sub, inv_date, due, total, paid, credited, status, payments) in enumerate(SPECS, 1):
        recv = direction == "received"
        buyer = ME if recv else (sub, SUBS[sub])
        seller = PARTNER if recv else ME
        balance = round(total - paid - credited, 2)
        rows.append({
            "invoice_id": f"aaaaaaaa-0000-0000-0000-{i:012d}", "invoice_number": num, "order_id": f"bbbbbbbb-0000-0000-0000-{i:012d}",
            "order_number": f"SO-2026-{i:05d}", "dealer_name": buyer[0], "dealer_code": buyer[1], "dealer_mobile": "9111111111",
            "seller_name": seller[0], "seller_code": seller[1], "seller_type": "PARTNER" if recv else "DEALER", "credit_summary": None,
            "requester_type": "DEALER" if recv else "SUB_DEALER", "parent_type": "PARTNER" if recv else "DEALER",
            "invoice_date": inv_date, "due_date": due, "subtotal_amount": round(total / 1.05, 2), "discount_amount": 0.0,
            "tax_amount": round(total - total / 1.05, 2), "total_amount": total, "paid_amount": paid, "credited_amount": credited,
            "settled_amount": round(paid + credited, 2), "balance_amount": balance, "status": status,
            "status_label": P.STATUS_LABELS[status], "is_overdue": status == "over_due",
            "payment_method": payments[-1]["payment_mode"] if payments else None, "payment_terms": "15 days",
            "gst_number": "36AAAAA0000A1Z5", "billing_address": {"city": "Pune"}, "created_at": f"{inv_date}T08:00:00+00:00",
            "updated_at": f"{inv_date}T09:00:00+00:00", "items": [], "payments": payments,
        })
    return rows


INVOICES = build_invoices()
BY_ID = {r["invoice_id"]: r for r in INVOICES}
BY_ORDER = {r["order_id"]: r for r in INVOICES}


def in_view(row: dict, view: str | None) -> bool:
    return not view or (row["parent_type"] == "DEALER") == (view == "issued")


def list_invoices(q: dict) -> list:
    """The partner fixture's filtering and sorting, over this book."""
    from unittest import mock
    with mock.patch.object(P, "INVOICES", INVOICES):
        return P._list_invoices(q)


def detail_of(inv: dict) -> dict:
    d = P.detail_of(inv)
    d["seller_info"] = {"name": inv["seller_name"], "partner_code": "PRT00001" if inv["parent_type"] == "PARTNER" else None,
                        "dealer_code": inv["seller_code"] if inv["parent_type"] == "DEALER" else None, "gst_number": "36PPPPP0000P1Z5"}
    return d


def by_order_of(inv: dict) -> dict:
    d = P.by_order_of(inv)
    if inv["parent_type"] == "PARTNER":                  # the by-order route does not name the seller
        d["seller_name"] = d["seller_code"] = None
    return d


def _party(direction, sub):
    recv = direction == "received"
    return (ME if recv else (sub, SUBS[sub])), (PARTNER if recv else ME), recv


def credit_note(n, direction, sub, status, total, issued, applied, invoice, ret, reason):
    buyer, seller, recv = _party(direction, sub)
    row = P.credit_note(n, "Green Agro", status, total, issued, applied, invoice, ret, reason)
    row.update(dealer_name=buyer[0], dealer_code=buyer[1], issuer_name=seller[0], issuer_code=seller[1],
               requester_type="DEALER" if recv else "SUB_DEALER", parent_type="PARTNER" if recv else "DEALER")
    return row


CREDIT_NOTES = [
    credit_note(1, "received", None, "Issued", 500.0, "2026-11-20", None, None, "RET-1", "Damaged goods"),
    credit_note(2, "received", None, "Applied", 1500.0, "2026-11-01", "2026-11-03", "INV-2026-00002", "RET-2", "Wrong product"),
    credit_note(3, "issued", "Sub One", "Cancelled", 700.0, "2026-10-10", None, None, None, "Issued by mistake"),
    credit_note(4, "issued", "Sub Two", "Issued", 300.0, "2026-11-28", None, None, "RET-4", "Short supply"),
    credit_note(5, "issued", "Sub Two", "Applied", 1500.0, "2026-09-12", "2026-09-14", "INV-2026-00005", "RET-5", "Wrong product"),
]


def debit_note(n, direction, sub, status, total, paid, issued, invoice, reason, payments):
    buyer, seller, recv = _party(direction, sub)
    row = P.debit_note(n, "Green Agro", status, total, paid, issued, invoice, reason, payments)
    row.update(dealer_name=buyer[0], dealer_code=buyer[1], issuer_name=seller[0], issuer_code=seller[1],
               requester_type="DEALER" if recv else "SUB_DEALER", parent_type="PARTNER" if recv else "DEALER",
               status_label="Pending Payment" if recv and status == "Issued" else status)
    return row


DEBIT_NOTES = [
    debit_note(1, "received", None, "Issued", 600.0, 0.0, "2026-11-22", "INV-2026-00002", "Late payment", []),
    debit_note(2, "received", None, "Partially Paid", 1000.0, 400.0, "2026-11-10", "INV-2026-00002", "Late payment", [pay("2026-11-18", 400.0, "UPI")]),
    debit_note(3, "issued", "Sub One", "Paid", 300.0, 300.0, "2026-10-05", "INV-2026-00004", "Freight", [pay("2026-10-12", 300.0, "Cash")]),
    debit_note(4, "issued", "Sub Two", "Issued", 900.0, 0.0, "2026-11-01", "INV-2026-00005", "Late payment", []),
]

ANALYTICS = dict(P.ANALYTICS)


def _notes_in_view(notes, view):
    return [n for n in notes if in_view(n, view)]


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)
    view = q.get("view")

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/orders/invoices" in path:
        route = path.split("/orders/invoices", 1)[1]
        if route == "/summary":
            rows = [r for r in INVOICES if in_view(r, view) and (not q.get("date_from") or r["invoice_date"] >= q["date_from"])
                    and (not q.get("date_to") or r["invoice_date"] <= q["date_to"])]
            n = lambda s: sum(r["status"] == s for r in rows)
            return ok({"total": len(rows), "issue": n("issue"), "paid": n("paid"), "partial_paid": n("partial_paid"),
                       "over_due": n("over_due"), "total_paid": sum(r["paid_amount"] for r in rows)})
        if route == "/list":
            rows = [r for r in list_invoices(q) if in_view(r, view)]
            return ok(P._page(rows, q, 10), len(rows))
        if route == "/analytics":
            return ok(ANALYTICS)
        if route.startswith("/by-order/"):
            inv = BY_ORDER.get(route.rsplit("/", 1)[1])
            return ok(by_order_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})
        if route.endswith("/available-credit-notes"):
            inv = BY_ID.get(route.split("/")[1])
            if not inv or inv["parent_type"] != "DEALER":
                return httpx.Response(403, json={"detail": "Access denied"})
            return ok(P.AVAILABLE)
        inv = BY_ID.get(route.strip("/"))
        return ok(detail_of(inv)) if inv else httpx.Response(404, json={"detail": "not found"})

    if "/credit-notes" in path:
        route = path.split("/credit-notes", 1)[1].strip("/")
        side = view or "received"                                    # the backend's default for a dealer
        if route == "summary":
            rows = _notes_in_view(CREDIT_NOTES, side)
            return ok({"total_count": len(rows), "total_value": sum(n["total_amount"] for n in rows)})
        if route.startswith("by-return/"):
            rid = route.rsplit("/", 1)[1]
            return ok(next((n for n in CREDIT_NOTES if n["return_id"] == rid), None))
        if route:
            note = next((n for n in CREDIT_NOTES if n["credit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in _notes_in_view(CREDIT_NOTES, side) if not q.get("status") or n["status"] == q["status"]]
        return ok(P._page(rows, q, 20), len(rows))

    if "/debit-notes" in path:
        route = path.split("/debit-notes", 1)[1].strip("/")
        if route == "summary":
            rows = _notes_in_view(DEBIT_NOTES, view or "issued")     # the backend's default here is the issuer side
            return ok({"total_count": len(rows), "total_value": sum(n["total_amount"] for n in rows)})
        if route:
            note = next((n for n in DEBIT_NOTES if n["debit_note_id"] == route), None)
            return ok(note) if note else httpx.Response(404, json={"detail": "not found"})
        rows = [n for n in _notes_in_view(DEBIT_NOTES, view or "received")
                if (not q.get("status") or n["status"] == q["status"]) and (not q.get("invoice_id") or n["invoice_number"] == q["invoice_id"])]
        if q.get("invoice_id"):                                      # the invoice page gets the narrower shape (no parent_type)
            rows = [{k: n[k] for k in P.LINKED_KEYS} for n in rows]
        return ok(P._page(rows, q, 20), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

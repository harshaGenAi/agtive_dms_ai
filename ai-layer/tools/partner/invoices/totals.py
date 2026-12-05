"""Totals and groupings over a set of invoices: what the invoice routes cannot return on their own.

Pure functions over rows already read (see order_scan.py, which reads every page of a list route). Nothing here calls the
backend. Rules are the ones in invoice_metrics.py: unpaid means a balance above zero, past due means unpaid and past the
due date (the backend's own overdue flag lags by up to a day), money is as on the invoice.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.invoices.metrics import add_invoice_flags
from tools.partner.orders.metrics import _day, _money, _pct
from tools.partner.orders.scan import PAGE

_TOP_DEALERS = 10
_BUCKETS = ("Not yet due", "1-30 days", "31-60 days", "61-90 days", "90+ days")

# The scan reads the list fields plus the payment lines, which the modes and the days to pay come from.
INVOICE_SCAN_FIELDS: list[Any] = [
    "invoice_id", "invoice_number", "order_number", "dealer_name", "dealer_code", "dealer_id", "invoice_date", "due_date",
    "subtotal_amount", "discount_amount", "tax_amount", "total_amount", "paid_amount", "credited_amount", "settled_amount",
    "balance_amount", "status", "status_label",
    ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"]),
]
CREDIT_NOTE_SCAN_FIELDS: list[Any] = ["credit_note_number", "status", "total_amount", "issued_at", "applied_at"]
DEBIT_NOTE_SCAN_FIELDS: list[Any] = ["debit_note_number", "status", "total_amount", "paid_amount", "balance_amount", "issued_at"]

assert PAGE == 100


def _dealers(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        name = str(r.get("dealer_name") or "Unknown")
        g = groups.setdefault(name, {"dealer": name, "dealer_code": r.get("dealer_code"), "invoices": 0, "invoiced": 0.0,
                                     "outstanding": 0.0, "past_due_amount": 0.0, "oldest_days_overdue": None,
                                     "last_invoice_on": None})
        g["invoices"] += 1
        g["invoiced"] = round(g["invoiced"] + _money(r.get("total_amount")), 2)
        if r["is_unpaid"]:
            g["outstanding"] = round(g["outstanding"] + _money(r.get("balance_amount")), 2)
        if r["is_past_due"]:
            g["past_due_amount"] = round(g["past_due_amount"] + _money(r.get("balance_amount")), 2)
            g["oldest_days_overdue"] = max(g["oldest_days_overdue"] or 0, r["days_overdue"])
        d = _day(r.get("invoice_date"))
        if d and (g["last_invoice_on"] is None or d.isoformat() > g["last_invoice_on"]):
            g["last_invoice_on"] = d.isoformat()
    ranked = sorted(groups.values(), key=lambda g: (-g["outstanding"], g["dealer"]))

    def most(key: str) -> dict[str, Any] | None:
        best = max(groups.values(), key=lambda g: (g[key] or 0, g["outstanding"]), default=None)
        return {"dealer": best["dealer"], key: best[key]} if best and best[key] else None

    return {"dealers": len(groups), "top_by_outstanding": ranked[:_TOP_DEALERS], "most_outstanding": most("outstanding"),
            "most_past_due": most("past_due_amount"), "longest_overdue": most("oldest_days_overdue")}


def summarise_invoices(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Everything the totals tool reports for one set of invoices."""
    today = today or om._today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_invoice_flags(probe, today)
        flagged.append(probe)

    invoiced = sum(_money(r.get("total_amount")) for r in flagged)
    settled = sum(_money(r.get("settled_amount")) or _money(r.get("paid_amount")) + _money(r.get("credited_amount")) for r in flagged)
    unpaid = [r for r in flagged if r["is_unpaid"]]
    past_due = [r for r in flagged if r["is_past_due"]]
    aging = {b: 0.0 for b in _BUCKETS}
    for r in unpaid:
        aging[r["aging_bucket"]] = round(aging[r["aging_bucket"]] + _money(r.get("balance_amount")), 2)

    by_status: dict[str, dict[str, Any]] = {}
    by_month: dict[str, dict[str, Any]] = {}
    modes: dict[str, dict[str, Any]] = {}
    for r in flagged:
        s = by_status.setdefault(str(r.get("status_label") or r.get("status") or "Unknown"), {"invoices": 0, "amount": 0.0})
        s["invoices"] += 1
        s["amount"] = round(s["amount"] + _money(r.get("total_amount")), 2)
        d = _day(r.get("invoice_date"))
        m = by_month.setdefault(d.strftime("%Y-%m") if d else "unknown", {"month": d.strftime("%Y-%m") if d else "unknown",
                                                                          "invoices": 0, "invoiced": 0.0, "paid": 0.0, "outstanding": 0.0})
        m["invoices"] += 1
        m["invoiced"] = round(m["invoiced"] + _money(r.get("total_amount")), 2)
        m["paid"] = round(m["paid"] + _money(r.get("paid_amount")), 2)
        if r["is_unpaid"]:
            m["outstanding"] = round(m["outstanding"] + _money(r.get("balance_amount")), 2)
        for p in r.get("payments") or []:
            if isinstance(p, dict) and p.get("payment_mode"):
                pm = modes.setdefault(str(p["payment_mode"]), {"payments": 0, "amount": 0.0})
                pm["payments"] += 1
                pm["amount"] = round(pm["amount"] + _money(p.get("amount_paid")), 2)

    days_to_pay = [r["days_to_pay"] for r in flagged if r["days_to_pay"] is not None]
    return {
        "invoices": {
            "count": len(flagged), "invoiced": round(invoiced, 2), "avg_invoice_value": round(invoiced / len(flagged), 2) if flagged else None,
            "tax": round(sum(_money(r.get("tax_amount")) for r in flagged), 2),
            "discount": round(sum(_money(r.get("discount_amount")) for r in flagged), 2),
            "paid_in_cash": round(sum(_money(r.get("paid_amount")) for r in flagged), 2),
            "settled_by_credit_notes": round(sum(_money(r.get("credited_amount")) for r in flagged), 2),
            "collection_rate_pct": _pct(settled, invoiced),
        },
        "unpaid": {"count": len(unpaid), "outstanding": round(sum(_money(r.get("balance_amount")) for r in unpaid), 2)},
        "past_due": {
            "count": len(past_due), "amount": round(sum(_money(r.get("balance_amount")) for r in past_due), 2),
            "not_yet_flagged_overdue": len([r for r in past_due if str(r.get("status")) != "over_due"]),
            "oldest_days_overdue": max((r["days_overdue"] for r in past_due), default=None),
        },
        "aging": [{"bucket": b, "outstanding": aging[b]} for b in _BUCKETS],
        "avg_days_to_pay": round(sum(days_to_pay) / len(days_to_pay), 1) if days_to_pay else None,
        "by_status": by_status, "by_month": [by_month[k] for k in sorted(by_month)],
        "by_payment_mode": modes, "by_dealer": _dealers(flagged),
    }


def compare(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How one period moved against another. A change is empty, not 0, when the earlier value is zero."""
    def move(now: Any, before: Any) -> dict[str, Any]:
        change = None if not before or now is None else round((now - before) * 100 / before, 1)
        return {"now": now, "before": before, "change_pct": change}

    return {
        "invoices": move(current["invoices"]["count"], earlier["invoices"]["count"]),
        "invoiced": move(current["invoices"]["invoiced"], earlier["invoices"]["invoiced"]),
        "paid_in_cash": move(current["invoices"]["paid_in_cash"], earlier["invoices"]["paid_in_cash"]),
        "outstanding": move(current["unpaid"]["outstanding"], earlier["unpaid"]["outstanding"]),
        "past_due_amount": move(current["past_due"]["amount"], earlier["past_due"]["amount"]),
    }

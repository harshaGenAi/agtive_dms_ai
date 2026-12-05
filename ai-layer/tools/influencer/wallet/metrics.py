"""What the influencer wallet tools return, and the figures worked out for them (campaign_service /wallet/my-* routes).

Every route is scoped to the caller's own influencer id. The rows are rebuilt from whitelists, so a bank account id, a settlement
reference (a bank transfer reference), internal wallet and user ids and the reviewer's id never reach the model. Free text a
partner writes (review remarks) is masked for phone numbers, emails, PAN and GST.

How the ledger works (campaign_service/services/wallet_service.py): a commission credit is a WTT001 "Earn" entry with the
amount; a cancelled order books a NEGATIVE WTT001 entry (commission reversed); a payout request writes a WTT002 "Redeem" entry
("Payout requested") that leaves the balance as it was, and settling writes a second WTT002 entry ("Payout settled") that takes the
money out. Adding up every WTT002 entry would count a settled payout twice, so each entry gets an `entry_type`:
commission, commission_reversal, payout_requested (no balance change) or payout_settled, and `balance_effect` (the signed change
to the balance).
Every field left out is listed in tasks/2026-12-04/influencer-wallet-infwallet/. Nothing here calls the backend.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.fpo.members.metrics import _day_iso, _days_ago
from tools.fpo.profile.metrics import _record, _replace, _text
from tools.partner.orders import metrics as om
from tools.partner.employees.metrics import scrub_text

EARN, REDEEM = "WTT001", "WTT002"

SUMMARY_FIELDS: list[Any] = ["available_balance", "total_earnings", "total_withdrawn", "pending_payouts",
                             "balance_after_pending_payouts", "withdrawn_pct_of_earnings", "means"]
WALLET_FIELDS: list[Any] = ["partner_id", "partner_name", "balance", "updated_on", "days_since_update"]
TOTAL_FIELDS: list[Any] = ["total_paid_out"]
LEDGER_FIELDS: list[Any] = ["ledger_id", "partner_id", "partner_name", "entry_type", "amount", "balance_effect", "closing_balance",
                            "remarks", "date", "order_id"]
DETAIL_FIELDS: list[Any] = ["transaction_id", "partner", "date", "closing_balance", "remark", "order_id",
                            "lifetime_commission_with_partner", "current_commission_tier", "means"]
PAYOUT_FIELDS: list[Any] = ["payout_request_id", "partner_id", "partner_name", "campaign_name", "requested_amount",
                            "available_balance_at_request", "receivable_amount", "status", "requested_on", "reviewed_on",
                            "review_remarks", "settled_on", "days_waiting", "days_to_review", "days_to_settle"]

STATUS_NAMES = {"PENDING": "Pending review", "APPROVED": "Approved, not yet paid", "REJECTED": "Rejected", "SETTLED": "Paid"}


def money(value: Any) -> float | None:
    """A backend amount (a number or a numeric text) as a rounded number; None when it is neither."""
    try:
        return round(float(value), 2) if value not in (None, "") and not isinstance(value, bool) else None
    except (TypeError, ValueError):
        return None


def _m(value: Any) -> float:
    return money(value) or 0.0


def _num(rec: dict[str, Any], *keys: str) -> float | None:
    for k in keys:
        if k in rec and money(rec[k]) is not None:
            return money(rec[k])
    return None


# ---- summary, wallets, total paid ------------------------------------------------------------------

def add_summary_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    bal, earn, out, pend = (_num(rec, k) for k in ("available_balance", "total_earnings", "total_withdrawn", "pending_payouts"))
    return _replace(rec, {
        "available_balance": bal, "total_earnings": earn, "total_withdrawn": out, "pending_payouts": pend,
        "balance_after_pending_payouts": round(bal - (pend or 0), 2) if bal is not None else None,
        "withdrawn_pct_of_earnings": round(100 * out / earn, 1) if earn and out is not None else None,
        "means": "all partners together; total_earnings is net of commissions reversed for cancelled orders; pending_payouts are "
                 "requests waiting for review and are not yet taken out of available_balance"})


def wallet_row(raw: dict[str, Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    pid = _text(raw.get("partner_id"))
    return {"partner_id": pid, "partner_name": (names or {}).get(pid or "") or _text(raw.get("partner_name")),
            "balance": money(raw.get("balance")), "updated_on": _day_iso(raw.get("updated_at")),
            "days_since_update": _days_ago(raw.get("updated_at"))}


def make_wallets_enrich(names: dict[str, str] | None = None):
    def enrich(rows: list[Any]) -> dict[str, Any]:
        rows[:] = [r for r in rows if isinstance(r, dict)]
        slim = [wallet_row(r, names) for r in rows]
        for raw, fresh in zip(rows, slim):
            _replace(raw, fresh)
        bals = [r["balance"] or 0 for r in slim]
        top = max(slim, key=lambda r: r["balance"] or 0, default=None)
        return {"wallet_totals": {"scope": "every partner wallet", "partners": len(slim), "total_balance": round(sum(bals), 2),
                                  "partners_with_balance": sum(b > 0 for b in bals),
                                  "largest_balance": {"partner_name": top["partner_name"], "partner_id": top["partner_id"],
                                                      "balance": top["balance"]} if top and (top["balance"] or 0) > 0 else None}}
    return enrich


def make_wallet_enrich(names: dict[str, str] | None = None):
    def enrich(rows: list[Any]) -> dict[str, Any]:
        rec = _record(rows)
        return _replace(rec, wallet_row(rec, names)) if rec is not None else {}
    return enrich


def add_total_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    return _replace(rec, {"total_paid_out": _num(rec, "total_amount")}) if rec is not None else {}


# ---- ledger ----------------------------------------------------------------------------------------

def entry_type(raw: dict[str, Any]) -> str:
    """commission, commission_reversal, payout_requested (no balance change) or payout_settled, from the ledger entry's type, reference
    and remark."""
    ttype = str(raw.get("transaction_type_id") or "").upper()
    ref = str(raw.get("reference_type") or "").upper()
    remark = str(raw.get("remarks") or "").lower()
    amount = _m(raw.get("amount"))
    if ttype == EARN or (not ttype and ref == "COMMISSION"):
        return "commission_reversal" if amount < 0 or "revers" in remark else "commission"
    if ttype == REDEEM or ref == "PAYOUT":
        return "payout_requested" if "request" in remark else "payout_settled"
    return "other"


def balance_effect(kind: str, amount: float) -> float:
    if kind in ("commission", "commission_reversal"):
        return amount
    if kind == "payout_settled":
        return -abs(amount)
    return 0.0


def ledger_row(raw: dict[str, Any]) -> dict[str, Any]:
    kind = entry_type(raw)
    amount = _m(raw.get("amount"))
    return {"ledger_id": _text(raw.get("ledger_id")), "partner_id": _text(raw.get("partner_id")),
            "partner_name": _text(raw.get("partner_name")), "entry_type": kind, "amount": amount,
            "balance_effect": round(balance_effect(kind, amount), 2), "closing_balance": money(raw.get("closing_balance")),
            "remarks": scrub_text(raw.get("remarks")), "date": _day_iso(raw.get("transaction_date") or raw.get("created_at")),
            "order_id": _text(raw.get("order_id"))}


def add_ledger_figures(rows: list[Any]) -> dict[str, Any]:
    """Slim every ledger entry in place; this page's totals go in the tool note."""
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [ledger_row(r) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the entries on this page, not every match; use rows_total for the full count, "
                                     "get_influencer_wallet_totals for a period", **tally(slim)}}


def tally(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Money by entry type for slim ledger rows."""
    def total(kind: str) -> float:
        return round(sum(r["amount"] for r in rows if r["entry_type"] == kind), 2)
    return {"entries": len(rows), "commission_earned": total("commission"), "commission_reversed": total("commission_reversal"),
            "net_commission": round(total("commission") + total("commission_reversal"), 2),
            "payouts_paid": round(sum(abs(r["amount"]) for r in rows if r["entry_type"] == "payout_settled"), 2),
            "payout_requests": round(sum(r["amount"] for r in rows if r["entry_type"] == "payout_requested"), 2),
            "net_balance_change": round(sum(r["balance_effect"] for r in rows), 2)}


def summarise_ledger(rows: list[dict[str, Any]], date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    """Totals over slim ledger rows in a period: by type, month and partner, the biggest credits and the latest closing balance."""
    inside = [r for r in rows if _in_period(r, date_from, date_to)]
    months: dict[str, dict[str, Any]] = {}
    partners: dict[str, dict[str, Any]] = {}
    for r in inside:
        day = om._day(r["date"])
        key = day.strftime("%Y-%m") if day else "unknown"
        for table, name in ((months, key), (partners, r["partner_name"] or r["partner_id"] or "Unknown")):
            g = table.setdefault(name, {"commission": 0.0, "paid_out": 0.0, "entries": 0})
            g["entries"] += 1
            if r["entry_type"] in ("commission", "commission_reversal"):
                g["commission"] = round(g["commission"] + r["amount"], 2)
            elif r["entry_type"] == "payout_settled":
                g["paid_out"] = round(g["paid_out"] + abs(r["amount"]), 2)
    credits = sorted((r for r in inside if r["entry_type"] == "commission"), key=lambda r: -r["amount"])[:5]
    dated = sorted((r for r in inside if r["date"]), key=lambda r: r["date"])
    last_credit = max((r["date"] for r in inside if r["entry_type"] == "commission" and r["date"]), default=None)
    last_payout = max((r["date"] for r in inside if r["entry_type"] == "payout_settled" and r["date"]), default=None)
    counts = tally(inside)
    return {
        **counts,
        "credits": sum(r["entry_type"] == "commission" for r in inside),
        "avg_commission": round(counts["commission_earned"] / max(sum(r["entry_type"] == "commission" for r in inside), 1), 2)
        if any(r["entry_type"] == "commission" for r in inside) else None,
        "by_month": {k: months[k] for k in sorted(months)},
        "by_partner": dict(sorted(partners.items(), key=lambda kv: (-kv[1]["commission"], kv[0]))),
        "biggest_credits": [{"date": r["date"], "partner_name": r["partner_name"], "amount": r["amount"]} for r in credits],
        "last_credit_on": last_credit, "last_payout_on": last_payout,
        "closing_balance_at_end": dated[-1]["closing_balance"] if dated else None,
    }


def _in_period(row: dict[str, Any], date_from: date | None, date_to: date | None) -> bool:
    if not (date_from or date_to):
        return True
    day = om._day(row.get("date"))
    return bool(day) and (not date_from or day >= date_from) and (not date_to or day <= date_to)


def add_detail_figures(rows: list[Any]) -> dict[str, Any]:
    """One entry. The backend calls the lifetime commission with the partner `total_order_commission_earned`; it is not the
    commission of this order, so it is renamed here."""
    rec = _record(rows)
    if rec is None:
        return {}
    return _replace(rec, {
        "transaction_id": _text(rec.get("transaction_id")), "partner": _text(rec.get("partner")),
        "date": _day_iso(rec.get("transaction_date")), "closing_balance": money(rec.get("closing_balance")),
        "remark": scrub_text(rec.get("remark")), "order_id": _text(rec.get("order_id")),
        "lifetime_commission_with_partner": _num(rec, "total_order_commission_earned"),
        "current_commission_tier": _text(rec.get("current_commission_tier")),
        "means": "lifetime_commission_with_partner is everything earned under this partner so far, not the commission of this one "
                 "order (the backend calls it total_order_commission_earned)"})


# ---- payout requests -------------------------------------------------------------------------------

def payout_row(raw: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    status = str(raw.get("status_id") or raw.get("status") or "").upper()
    asked, reviewed, settled = (om._day(raw.get(k)) for k in ("requested_at", "reviewed_at", "settled_at"))
    waiting = status in ("PENDING", "APPROVED")
    return {
        "payout_request_id": _text(raw.get("payout_request_id")), "partner_id": _text(raw.get("partner_id")),
        "partner_name": _text(raw.get("partner_name")), "campaign_name": _text(raw.get("campaign_name")),
        "requested_amount": money(raw.get("requested_amount")),
        "available_balance_at_request": money(raw.get("available_balance_at_request")),
        "receivable_amount": money(raw.get("receivable_amount")), "status": STATUS_NAMES.get(status, status or None),
        "status_code": status or None, "requested_on": asked.isoformat() if asked else None,
        "reviewed_on": reviewed.isoformat() if reviewed else None, "review_remarks": scrub_text(raw.get("review_remarks")),
        "settled_on": settled.isoformat() if settled else None,
        "days_waiting": (today - asked).days if waiting and asked else None,
        "days_to_review": (reviewed - asked).days if reviewed and asked else None,
        "days_to_settle": (settled - asked).days if settled and asked else None,
    }


def summarise_payouts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts and amounts by status over slim payout rows."""
    def of(code: str) -> list[dict[str, Any]]:
        return [r for r in rows if r["status_code"] == code]
    out: dict[str, Any] = {"requests": len(rows)}
    for code, label in (("PENDING", "pending"), ("APPROVED", "approved_not_paid"), ("SETTLED", "paid"), ("REJECTED", "rejected")):
        out[label] = {"count": len(of(code)), "amount": round(sum(r["requested_amount"] or 0 for r in of(code)), 2)}
    out["still_to_receive"] = round(out["pending"]["amount"] + out["approved_not_paid"]["amount"], 2)
    waits = [r["days_waiting"] for r in rows if r["days_waiting"] is not None]
    out["oldest_waiting_days"] = max(waits, default=None)
    return out


def add_payout_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [payout_row(r) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"payout_totals": {"scope": "every payout request of the influencer", **summarise_payouts(slim)}}


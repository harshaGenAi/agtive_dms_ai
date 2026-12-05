"""What the Super Admin influencer tools return, and the figures worked out for them.

Backend: influencer_service /admin/influencers (list, summary), /admin/influencer-activity/* (profile, financials, campaigns, orders,
earning trackers, timelines, audit logs, top earners), campaign_service /campaigns/admin/* and /wallet/admin/transactions. All are
Super Admin / Admin only and platform-wide.

These rows are KYC, bank and wallet data of individuals, so every answer is rebuilt from a whitelist: no phone, email, WhatsApp or
alternate number, Aadhaar or PAN number, bank account, IFSC or UPI id, document link, address, GPS, date of birth or signature is
returned, only yes/no facts and counts (the profile reuses influencer_profile_metrics.add_profile_figures). The audit log is the
sharpest case: its old and new values hold Aadhaar and PAN numbers and bank details, so the tools return only the NAMES of the
fields that changed and the new value of a few harmless ones (status, document type). Payout settlement references and reviewer ids
are dropped. Free text is masked (super_admin_end_users_metrics.safe_text).
Money rules reused from the influencer wallet (influencer_wallet_metrics): a ledger entry is typed commission, commission_reversal,
payout_requested (no balance change) or payout_settled, so a payout is never counted twice.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
The fields left out, and why, are in tasks/2026-12-04/super_admin-influencers-adminfluencers/.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.fpo.profile.metrics import _record, _replace, _text
from tools.influencer.profile import metrics as ipm
from tools.influencer.wallet import metrics as wm
from tools.partner.orders import metrics as om
from tools.partner.campaigns.metrics import COMMISSION_STATUS_LABEL
from tools.partner.orders.metrics import _money, _pct
from tools.super_admin.end_users import metrics as em
from tools.super_admin.end_users.metrics import day_iso, safe_text

DEFAULT_PAGE = 25
TOP = 10
SAFE_CHANGE_KEYS = ("status", "doc_type", "onboarding_status", "kyc_status", "is_active", "action")

# ---- field lists -----------------------------------------------------------------------------------------
LIST_FIELDS: list[Any] = ["influencer_id", "name", "status", "onboarding_status", "awaiting_approval", "state", "city", "member_since", "member_days"]
LIST_SCAN_FIELDS: list[Any] = ["influencer_id", "name", "status", "onboarding_status", "state", "city", "created_at"]
SUMMARY_FIELDS: list[Any] = ["total_influencers", "active_influencers", "not_active_influencers", "active_pct", "total_payout_value",
                             "pending_payout_value", "payout_commitment", "paid_share_pct", "means"]
PROFILE_FIELDS: list[Any] = ["influencer_id", *ipm.PROFILE_FIELDS, "status_last_changed_on", "national_id_verified", "tax_id_verified",
                             "documents_verified", "documents_pending", "bank_accounts_verified", "bank_accounts_unverified", "needs_attention"]
PARTNER_MONEY_FIELDS: list[Any] = ["partner_id", "partner_name", "available_balance", "pending_commission", "payout_in_transit", "total_settled"]
LEDGER_ROW_FIELDS: list[Any] = ["date", "partner_name", "entry_type", "amount", "balance_effect", "closing_balance", "remarks"]
PAYOUT_ROW_FIELDS: list[Any] = ["partner_name", "requested_amount", "status", "requested_on", "reviewed_on", "settled_on", "days_waiting",
                                "days_to_review", "days_to_settle"]
FINANCIALS_FIELDS: list[Any] = [("per_partner", PARTNER_MONEY_FIELDS), "totals", "ledger_totals", ("recent_ledger", LEDGER_ROW_FIELDS),
                                "payout_totals", ("payouts", PAYOUT_ROW_FIELDS), "means"]
CAMPAIGN_FIELDS: list[Any] = ["campaign_id", "campaign_name", "campaign_status", "partner_name", "join_type", "tier_name", "commission_rate",
                              "order_count", "total_order_value", "total_commission", "pending_approval", "approved", "rejected_or_other",
                              "avg_order_value", "commission_pct", "value_share_pct"]
ORDER_FIELDS: list[Any] = ["order_number", "order_status", "farmer_name", "campaign_name", "influencer_name", "product_name", "order_value",
                           "commission_amount", "commission_status", "ordered_on", "commission_pct", "is_pending", "days_pending"]
ORDER_SCAN_FIELDS: list[Any] = ["order_number", "order_status", "campaign_name", "influencer_name", "product_name", "order_value",
                                "commission_amount", "commission_status_id", "commission_status", "created_at"]
ALL_ORDER_FIELDS: list[Any] = ["order_id", "ordered_on", "days_since_order", "farmer_name", "product_name", "quantity", "purchase_value",
                               "commission_earned", "commission_pct", "fulfilled_by", "order_status"]
TRACKER_FIELDS: list[Any] = ["partner_name", "available_earnings", "payout_amount", "requested_on", "payment_method", "status", "status_code",
                             "days_waiting", "payout_pct_of_available"]
WALLET_TXN_FIELDS: list[Any] = ["influencer_id", "influencer_name", "date", "partner_name", "entry_type", "amount", "balance_effect",
                                "closing_balance", "remarks", "order_id"]
AUDIT_FIELDS: list[Any] = ["event_date", "event_time", "actor_name", "actor_type", "action", "entity_type", "description", "changed_fields",
                           "change", "days_ago"]
AUDIT_ALL_FIELDS: list[Any] = ["influencer_id", *AUDIT_FIELDS]
ONBOARDING_FIELDS: list[Any] = ["step", "event_date", "event_time", "actor_name", "actor_type", "action", "description", "changed_fields",
                                "change", "days_since_previous"]
TOP_EARNER_FIELDS: list[Any] = ["rank", "influencer_id", "influencer_name", "total_payouts", "total_commission_earned", "avg_per_payout",
                                "share_of_page_pct", "means"]
TOP_SALES_FIELDS: list[Any] = ["rank", "influencer_id", "influencer_name", "total_orders", "total_sales_value", "total_commission_earned",
                               "avg_order_value", "commission_pct", "share_of_page_pct"]


def _top(counts: dict[str, Any], limit: int = TOP) -> dict[str, Any]:
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit])


def _months(table: dict[str, Any], keep: int = 12) -> dict[str, Any]:
    return {k: table[k] for k in sorted(table)[-keep:]}


def _month(value: Any) -> str:
    day = om._day(value)
    return day.strftime("%Y-%m") if day else "unknown"


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


# ---- the list and its totals ------------------------------------------------------------------------------

def influencer_row(raw: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    created = om._day(raw.get("created_at"))
    onboarding = _text(raw.get("onboarding_status"))
    return {"influencer_id": _text(raw.get("influencer_id")), "name": safe_text(_text(raw.get("name")), 120), "status": _text(raw.get("status")),
            "onboarding_status": onboarding, "awaiting_approval": str(onboarding or "").upper() == "PENDING",
            "state": _text(raw.get("state")), "city": _text(raw.get("city")), "member_since": created.isoformat() if created else None,
            "member_days": (today - created).days if created and created <= today else None}


def tally_influencers(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_onb: dict[str, int] = {}
    for r in rows:
        by_status[str(r["status"] or "unknown").lower()] = by_status.get(str(r["status"] or "unknown").lower(), 0) + 1
        by_onb[str(r["onboarding_status"] or "none").lower()] = by_onb.get(str(r["onboarding_status"] or "none").lower(), 0) + 1
    return {"influencers": len(rows), "by_status": dict(sorted(by_status.items())), "by_onboarding_status": dict(sorted(by_onb.items())),
            "awaiting_approval": sum(bool(r["awaiting_approval"]) for r in rows),
            "joined_last_30_days": sum(1 for r in rows if r["member_days"] is not None and r["member_days"] <= 30)}


def add_list_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [influencer_row(r) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the influencers on this page, not every match; use rows_total for the full count and "
                                     "admin_get_influencer_totals for counts over every influencer", **tally_influencers(slim)}}


def summarise_influencers(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    slim = [influencer_row(r, today) for r in rows]
    out = tally_influencers(slim)
    states: dict[str, int] = {}
    cities: dict[str, int] = {}
    months: dict[str, int] = {}
    for r in slim:
        if r["state"]:
            states[r["state"]] = states.get(r["state"], 0) + 1
        if r["city"]:
            cities[r["city"]] = cities.get(r["city"], 0) + 1
        months[_month(r["member_since"])] = months.get(_month(r["member_since"]), 0) + 1
    waiting = sorted((r for r in slim if r["awaiting_approval"] and r["member_days"] is not None), key=lambda r: -r["member_days"])
    out.update(active_pct=_pct(out["by_status"].get("active", 0), len(slim)), without_state=sum(1 for r in slim if not r["state"]),
               by_state=_top(states, 15), top_cities=_top(cities), joined_this_month=months.get(today.strftime("%Y-%m"), 0),
               joined_by_month=_months(months),
               oldest_awaiting_approval=[{"name": r["name"], "influencer_id": r["influencer_id"], "days_waiting": r["member_days"]} for r in waiting[:5]],
               longest_wait_days=waiting[0]["member_days"] if waiting else None)
    return out


# ---- summary -----------------------------------------------------------------------------------------------

def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    rec = _record(records)
    if rec is None:
        return {}
    total, active = (_int(rec.get(k)) for k in ("total_influencers", "active_influencers"))
    paid, pending = (wm.money(rec.get(k)) for k in ("total_payout_value", "pending_payout_value"))
    _replace(rec, {
        "total_influencers": total, "active_influencers": active,
        "not_active_influencers": total - active if total is not None and active is not None else None,
        "active_pct": _pct(active, total) if total and active is not None else None,
        "total_payout_value": paid, "pending_payout_value": pending,
        "payout_commitment": round((paid or 0) + (pending or 0), 2) if paid is not None or pending is not None else None,
        "paid_share_pct": _pct(paid or 0, (paid or 0) + (pending or 0)) if (paid or 0) + (pending or 0) else None,
        "means": "total_influencers counts every influencer ever created, deactivated ones included, while active_influencers does not; "
                 "total_payout_value is payouts already settled and pending_payout_value is requests still waiting (pending or approved, "
                 "not yet paid); payout_commitment is both together"})
    return {}


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


# ---- profile -------------------------------------------------------------------------------------------------

def _verified(entry: Any) -> bool:
    return isinstance(entry, dict) and str(entry.get("status") or "").upper() in ("VERIFIED", "APPROVED")


def add_profile_figures(records: list[Any]) -> dict[str, Any]:
    """The influencer profile figures (influencer_profile_metrics) plus the admin's view: verification of each document and bank account."""
    rec = _record(records)
    if rec is None:
        return {}
    docs = ipm._d(rec.get("documents"))
    banks = ipm._rows(rec.get("bank_facilities_data"))
    present = {k: v for k, v in docs.items() if ipm._has(v)}
    extra = {
        "influencer_id": _text(rec.get("influencer_id")), "status_last_changed_on": day_iso(rec.get("status_last_changed_at")),
        "national_id_verified": _verified(docs.get("aadhaar")), "tax_id_verified": _verified(docs.get("pan")),
        "documents_verified": sum(_verified(v) for v in present.values()),
        "documents_pending": sum(not _verified(v) for v in present.values()),
        "bank_accounts_verified": sum(str(b.get("status") or "").upper() in ("VERIFIED", "APPROVED") or b.get("is_verified") is True for b in banks),
    }
    extra["bank_accounts_unverified"] = len(banks) - extra["bank_accounts_verified"]
    ipm.add_profile_figures([rec])
    rec.update(extra)
    issues = []
    if not rec.get("kyc_complete"):
        issues.append("KYC not complete")
    if extra["documents_pending"]:
        issues.append("documents waiting for verification")
    if rec.get("bank_account_on_file") and extra["bank_accounts_verified"] == 0:
        issues.append("bank account not verified")
    if not rec.get("bank_account_on_file"):
        issues.append("no bank account on file")
    rec["needs_attention"] = issues
    return {}


# ---- financials -----------------------------------------------------------------------------------------------

def add_financials_figures(records: list[Any]) -> dict[str, Any]:
    rec = _record(records)
    if rec is None:
        return {}
    today = om._today()
    partners = [r for r in ipm._rows(rec.get("per_partner"))]
    by_wallet = {_text(r.get("wallet_id")): r for r in partners if _text(r.get("wallet_id"))}
    money_rows = [{"partner_id": _text(r.get("partner_id")), "partner_name": _text(r.get("partner_name")),
                   "available_balance": wm.money(r.get("available_balance")), "pending_commission": wm.money(r.get("pending_commission")),
                   "payout_in_transit": wm.money(r.get("payout_in_transit")), "total_settled": wm.money(r.get("total_settled"))} for r in partners]

    def total(key: str) -> float:
        return round(sum(r[key] or 0 for r in money_rows), 2)

    ledger = []
    for raw in ipm._rows(rec.get("ledger")):
        owner = by_wallet.get(_text(raw.get("wallet_id")), {})
        ledger.append(wm.ledger_row({**raw, "partner_id": owner.get("partner_id"), "partner_name": owner.get("partner_name")}))
    ledger.sort(key=lambda r: r["date"] or "", reverse=True)
    summary = wm.summarise_ledger(ledger)
    summary.pop("closing_balance_at_end", None)
    payouts = []
    for raw in ipm._rows(rec.get("payouts")):
        owner = next((p for p in partners if _text(p.get("partner_id")) == _text(raw.get("partner_id"))), {})
        payouts.append(wm.payout_row({**raw, "partner_name": owner.get("partner_name")}, today))
    payouts.sort(key=lambda r: r["requested_on"] or "", reverse=True)
    in_transit = total("payout_in_transit")
    _replace(rec, {
        "per_partner": money_rows,
        "totals": {"partners": len(money_rows), "available_balance": total("available_balance"), "pending_commission": total("pending_commission"),
                   "payout_in_transit": in_transit, "total_settled": total("total_settled"),
                   "balance_after_payouts_in_transit": round(total("available_balance") - in_transit, 2)},
        "ledger_totals": {"scope": "every ledger entry of this influencer", **summary},
        "recent_ledger": [{k: r[k] for k in LEDGER_ROW_FIELDS} for r in ledger[:10]],
        "payout_totals": {"scope": "every payout request of this influencer", **wm.summarise_payouts(payouts)},
        "payouts": [{k: r[k] for k in PAYOUT_ROW_FIELDS} for r in payouts[:10]],
        "means": "available_balance is what the partners still owe the influencer; pending_commission is commission not yet approved by the "
                 "partner (not in the balance); payout_in_transit is payout requests waiting or approved; total_settled is paid out. "
                 "recent_ledger and payouts show the newest 10, the totals cover all. Settlement references and reviewer ids are not returned"})
    return {}


# ---- campaigns of one influencer -------------------------------------------------------------------------------

def add_campaign_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = []
    for r in rows:
        orders, value, commission = _int(r.get("order_count")) or 0, _money(r.get("total_order_value")), _money(r.get("total_commission"))
        pending, approved = _int(r.get("pending_approval")) or 0, _int(r.get("approved")) or 0
        slim.append({"campaign_id": _text(r.get("campaign_id")), "campaign_name": safe_text(r.get("campaign_name"), 150),
                     "campaign_status": _text(r.get("campaign_status")), "partner_name": _text(r.get("partner_name")),
                     "join_type": _text(r.get("join_type")), "tier_name": _text(r.get("tier_name")), "commission_rate": r.get("commission_rate"),
                     "order_count": orders, "total_order_value": value, "total_commission": commission, "pending_approval": pending,
                     "approved": approved, "rejected_or_other": max(orders - pending - approved, 0),
                     "avg_order_value": round(value / orders, 2) if orders else None, "commission_pct": _pct(commission, value)})
    all_value = sum(r["total_order_value"] for r in slim)
    for r in slim:
        r["value_share_pct"] = _pct(r["total_order_value"], all_value)
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    by_status: dict[str, int] = {}
    for r in slim:
        by_status[str(r["campaign_status"] or "unknown")] = by_status.get(str(r["campaign_status"] or "unknown"), 0) + 1
    top = max(slim, key=lambda r: r["total_order_value"], default=None)
    return {"campaign_totals": {
        "scope": "every campaign of this influencer", "campaigns": len(slim), "by_campaign_status": dict(sorted(by_status.items())),
        "orders": sum(r["order_count"] for r in slim), "order_value": round(all_value, 2),
        "commission": round(sum(r["total_commission"] for r in slim), 2),
        "commission_pending_approval_orders": sum(r["pending_approval"] for r in slim),
        "self_joined": sum(r["join_type"] == "Self-joined" for r in slim), "assigned": sum(r["join_type"] == "Assigned" for r in slim),
        "campaigns_without_orders": sum(r["order_count"] == 0 for r in slim),
        "best_campaign": {"campaign_name": top["campaign_name"], "order_value": top["total_order_value"]} if top and top["total_order_value"] else None}}


# ---- orders attributed to influencers ----------------------------------------------------------------------------

def attribution_row(raw: dict[str, Any], today: date) -> dict[str, Any]:
    placed = om._day(raw.get("created_at"))
    cid = str(raw.get("commission_status_id") or "")
    pending = cid == "CS001"
    value, commission = _money(raw.get("order_value")), _money(raw.get("commission_amount"))
    return {"order_number": _text(raw.get("order_number")), "order_status": _text(raw.get("order_status")),
            "farmer_name": safe_text(_text(raw.get("farmer_name")), 120), "campaign_name": safe_text(raw.get("campaign_name"), 150),
            "influencer_name": safe_text(_text(raw.get("influencer_name")), 120), "product_name": safe_text(raw.get("product_name"), 120),
            "order_value": value, "commission_amount": commission,
            "commission_status": COMMISSION_STATUS_LABEL.get(cid) or _text(raw.get("commission_status")),
            "ordered_on": placed.isoformat() if placed else None, "commission_pct": _pct(commission, value), "is_pending": pending,
            "days_pending": (today - placed).days if pending and placed else None}


def add_attribution_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [attribution_row(r, today) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    by: dict[str, dict[str, Any]] = {}
    for r in slim:
        g = by.setdefault(r["commission_status"] or "Unknown", {"orders": 0, "commission": 0.0})
        g["orders"] += 1
        g["commission"] = round(g["commission"] + r["commission_amount"], 2)
    return {"page_totals": {"scope": "only the orders on this page, not every match; use rows_total for the full count and "
                                     "admin_get_influencer_order_totals for totals over every order", "orders": len(slim),
                            "order_value": round(sum(r["order_value"] for r in slim), 2),
                            "commission": round(sum(r["commission_amount"] for r in slim), 2), "by_commission_status": by}}


def summarise_attributions(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    slim = [attribution_row(r, today) for r in rows]
    value = round(sum(r["order_value"] for r in slim), 2)
    commission = round(sum(r["commission_amount"] for r in slim), 2)
    tables: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in ("commission_status", "order_status", "campaign", "month", "product")}
    for r in slim:
        keys = {"commission_status": r["commission_status"] or "Unknown", "order_status": r["order_status"] or "Unknown",
                "campaign": r["campaign_name"] or "Unknown", "month": _month(r["ordered_on"]), "product": r["product_name"] or "Unknown"}
        for table, key in keys.items():
            g = tables[table].setdefault(key, {"orders": 0, "order_value": 0.0, "commission": 0.0})
            g["orders"] += 1
            g["order_value"] = round(g["order_value"] + r["order_value"], 2)
            g["commission"] = round(g["commission"] + r["commission_amount"], 2)

    def ranked(table: str) -> dict[str, Any]:
        return dict(sorted(tables[table].items(), key=lambda kv: (-kv[1]["order_value"], kv[0]))[:TOP])
    dates = [r["ordered_on"] for r in slim if r["ordered_on"]]
    pending = tables["commission_status"].get("Pending", {"orders": 0, "commission": 0.0})
    return {"orders": len(slim), "order_value": value, "commission": commission, "avg_order_value": round(value / len(slim), 2) if slim else None,
            "commission_pct": _pct(commission, value), "pending_commission": pending, "by_commission_status": dict(sorted(tables["commission_status"].items())),
            "by_order_status": dict(sorted(tables["order_status"].items())), "by_campaign": ranked("campaign"), "top_products": ranked("product"),
            "by_month": _months(tables["month"]), "first_order_on": min(dates, default=None), "last_order_on": max(dates, default=None),
            "orders_last_30_days": sum(1 for r in slim if r["ordered_on"] and (om._day(r["ordered_on"]) and (today - om._day(r["ordered_on"])).days <= 30))}


def make_all_orders_enrich(limit: int, date_from: str | None, date_to: str | None, status: str | None, product: str | None):
    """The platform-wide order list has no paging and no filters: read whole, filter here, total over every match, show `limit`."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today = om._today()
        slim = []
        for r in (r for r in rows if isinstance(r, dict)):
            placed = om._day(r.get("created_date"))
            value, commission = _money(r.get("purchase_value")), _money(r.get("commission_earned"))
            slim.append({"order_id": _text(r.get("order_id")), "ordered_on": placed.isoformat() if placed else None,
                         "days_since_order": (today - placed).days if placed and placed <= today else None,
                         "farmer_name": safe_text(_text(r.get("farmer_name")), 120), "product_name": safe_text(r.get("product_name"), 120),
                         "quantity": _money(r.get("quantity")), "purchase_value": value, "commission_earned": commission,
                         "commission_pct": _pct(commission, value), "fulfilled_by": safe_text(_text(r.get("fulfilled_by")), 100),
                         "order_status": _text(r.get("order_status"))})
        want_status, want_product = (status or "").strip().lower(), (product or "").strip().lower()
        kept = [r for r in slim if (not date_from or (r["ordered_on"] or "") >= date_from) and (not date_to or (r["ordered_on"] or "9") <= date_to)
                and (not want_status or str(r["order_status"] or "").lower() == want_status)
                and (not want_product or want_product in str(r["product_name"] or "").lower())]
        tables: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in ("status", "fulfilled_by", "month", "product")}
        for r in kept:
            for table, key in (("status", r["order_status"] or "Unknown"), ("fulfilled_by", r["fulfilled_by"] or "Unknown"),
                               ("month", _month(r["ordered_on"])), ("product", r["product_name"] or "Unknown")):
                g = tables[table].setdefault(key, {"orders": 0, "sales_value": 0.0, "commission": 0.0})
                g["orders"] += 1
                g["sales_value"] = round(g["sales_value"] + r["purchase_value"], 2)
                g["commission"] = round(g["commission"] + r["commission_earned"], 2)
        sales = round(sum(r["purchase_value"] for r in kept), 2)
        commission = round(sum(r["commission_earned"] for r in kept), 2)
        rows[:] = kept[:limit]
        return {"rows_total": len(kept), "all_orders_totals": {
            "scope": "every attributed order that matches, not only the rows shown", "orders": len(kept), "sales_value": sales,
            "commission": commission, "avg_order_value": round(sales / len(kept), 2) if kept else None, "commission_pct": _pct(commission, sales),
            "by_status": dict(sorted(tables["status"].items())), "by_fulfilled_by": dict(sorted(tables["fulfilled_by"].items())),
            "by_month": _months(tables["month"]),
            "top_products": dict(sorted(tables["product"].items(), key=lambda kv: (-kv[1]["sales_value"], kv[0]))[:TOP])}}
    return enrich


# ---- payout requests of one influencer (earning trackers) -----------------------------------------------------

def tracker_row(raw: dict[str, Any], today: date) -> dict[str, Any]:
    code = str(raw.get("status") or raw.get("status_id") or "").upper()
    asked = om._day(raw.get("request_date"))
    amount, available = wm.money(raw.get("payout_amount")), wm.money(raw.get("available_earnings"))
    return {"partner_name": _text(raw.get("partner_name")), "available_earnings": available, "payout_amount": amount,
            "requested_on": asked.isoformat() if asked else None, "payment_method": _text(raw.get("payment_method")),
            "status": wm.STATUS_NAMES.get(code, code or None), "status_code": code or None,
            "days_waiting": (today - asked).days if code in ("PENDING", "APPROVED") and asked and asked <= today else None,
            "payout_pct_of_available": _pct(amount or 0, available) if available else None}


def make_trackers_enrich(limit: int):
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today = om._today()
        slim = [tracker_row(r, today) for r in rows if isinstance(r, dict)]
        totals = wm.summarise_payouts([{"status_code": r["status_code"], "requested_amount": r["payout_amount"], "days_waiting": r["days_waiting"]}
                                       for r in slim])
        methods: dict[str, int] = {}
        for r in slim:
            methods[r["payment_method"] or "unknown"] = methods.get(r["payment_method"] or "unknown", 0) + 1
        rows[:] = slim[:limit]
        return {"rows_total": len(slim), "payout_totals": {"scope": "every payout request of this influencer", **totals,
                                                          "by_payment_method": dict(sorted(methods.items()))}}
    return enrich


# ---- audit and timelines ------------------------------------------------------------------------------------------

def _short(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (str, int, float)):
        text = safe_text(value, 40)
        return text if text and "***" not in text else None
    return None


def changes(old: Any, new: Any) -> tuple[list[str], dict[str, Any]]:
    """The names of the fields that differ between the old and new value, and the new value of the harmless ones. Never any other value."""
    old, new = ipm._d(old), ipm._d(new)
    keys = sorted(k for k in {*old, *new} if old.get(k) != new.get(k))
    shown = {k: {"from": _short(old.get(k)), "to": _short(new.get(k))} for k in keys if k in SAFE_CHANGE_KEYS}
    return [str(k) for k in keys], shown


def audit_row(raw: dict[str, Any], today: date) -> dict[str, Any]:
    stamp = _text(raw.get("event_time"))
    day = om._day(stamp)
    names, shown = changes(raw.get("old_value"), raw.get("new_value"))
    return {"influencer_id": _text(raw.get("influencer_id")), "event_date": day.isoformat() if day else None,
            "event_time": stamp[:19] if stamp else None, "actor_name": safe_text(_text(ipm._text(raw.get("actor_name"))), 100),
            "actor_type": _text(raw.get("actor_type")), "action": _text(raw.get("action")), "entity_type": _text(raw.get("entity_type")),
            "description": safe_text(raw.get("description"), 200), "changed_fields": names, "change": shown,
            "days_ago": (today - day).days if day and day <= today else None}


def add_audit_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [audit_row(r, today) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    actions: dict[str, int] = {}
    actors: dict[str, int] = {}
    for r in slim:
        actions[r["action"] or "unknown"] = actions.get(r["action"] or "unknown", 0) + 1
        actors[r["actor_name"] or "unknown"] = actors.get(r["actor_name"] or "unknown", 0) + 1
    return {"page_totals": {"scope": "only the events on this page; use rows_total for the full count", "events": len(slim),
                            "by_action": _top(actions, 15), "by_actor": _top(actors)}}


def add_onboarding_figures(rows: list[Any]) -> dict[str, Any]:
    """Oldest first, as the route sends them. Each step gets its number and the days since the step before."""
    today = om._today()
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [audit_row(r, today) for r in rows]
    previous: date | None = None
    for i, r in enumerate(slim, 1):
        day = om._day(r["event_date"])
        r["step"] = i
        r["days_since_previous"] = (day - previous).days if day and previous else None
        previous = day or previous
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    actions = [str(r["action"] or "") for r in slim]
    days = [d for d in (om._day(r["event_date"]) for r in slim) if d]

    def when(name: str) -> str | None:
        return next((r["event_date"] for r in reversed(slim) if r["action"] == name), None)
    state = "approved" if "ONBOARDING_APPROVED" in actions else ("rejected" if "ONBOARDING_REJECTED" in actions else "in progress")
    if "ONBOARDING_APPROVED" in actions and "ONBOARDING_REJECTED" in actions:
        state = "approved" if (when("ONBOARDING_APPROVED") or "") >= (when("ONBOARDING_REJECTED") or "") else "rejected"
    return {"onboarding_summary": {
        "events": len(slim), "started_on": min(days).isoformat() if days else None, "last_event_on": max(days).isoformat() if days else None,
        "days_from_first_to_last": (max(days) - min(days)).days if days else None, "state": state, "approved_on": when("ONBOARDING_APPROVED"),
        "rejected_on": when("ONBOARDING_REJECTED"), "document_events": sum(a.startswith("DOCUMENT_") for a in actions),
        "bank_events": sum(a.startswith("BANK_") for a in actions), "days_since_last_event": (om._today() - max(days)).days if days else None}}


# ---- platform wallet ledger -----------------------------------------------------------------------------------------

def make_wallet_txn_enrich(names: dict[str, str], limit: int, date_from: str | None, date_to: str | None, entry_type: str | None):
    """The platform ledger route has no paging: read whole, filter here, total over every match, show `limit`."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        slim = []
        for raw in (r for r in rows if isinstance(r, dict)):
            row = wm.ledger_row(raw)
            iid = _text(raw.get("influencer_id"))
            row["influencer_id"] = iid
            row["influencer_name"] = safe_text(names.get(iid or ""), 120)
            slim.append(row)
        kept = [r for r in slim if (not date_from or (r["date"] or "") >= date_from) and (not date_to or (r["date"] or "9") <= date_to)
                and (not entry_type or r["entry_type"] == entry_type)]
        kept.sort(key=lambda r: r["date"] or "", reverse=True)
        summary = wm.summarise_ledger(kept)
        summary.pop("closing_balance_at_end", None)
        people: dict[str, dict[str, Any]] = {}
        for r in kept:
            g = people.setdefault(r["influencer_name"] or r["influencer_id"] or "Unknown", {"commission": 0.0, "paid_out": 0.0, "entries": 0})
            g["entries"] += 1
            if r["entry_type"] in ("commission", "commission_reversal"):
                g["commission"] = round(g["commission"] + r["amount"], 2)
            elif r["entry_type"] == "payout_settled":
                g["paid_out"] = round(g["paid_out"] + abs(r["amount"]), 2)
        rows[:] = kept[:limit]
        return {"rows_total": len(kept), "all_entries_totals": {
            "scope": "every ledger entry that matches, across all influencers and partners, not only the rows shown", **summary,
            "by_influencer": dict(sorted(people.items(), key=lambda kv: (-kv[1]["commission"], kv[0]))[:TOP])}}
    return enrich


# ---- rankings ------------------------------------------------------------------------------------------------------

def add_top_earner_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    total = sum(_money(r.get("total_commission_earned")) for r in rows)
    slim = []
    for r in rows:
        amount, n = _money(r.get("total_commission_earned")), _int(r.get("total_payouts")) or 0
        slim.append({"rank": r.get("rank"), "influencer_id": _text(r.get("influencer_id")), "influencer_name": safe_text(_text(r.get("influencer_name")), 120),
                     "total_payouts": n, "total_commission_earned": amount, "avg_per_payout": round(amount / n, 2) if n else None,
                     "share_of_page_pct": _pct(amount, total),
                     "means": "total_payouts is the number of settled payouts; total_commission_earned is their amount (what was paid out)"})
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the influencers on this page", "influencers": len(slim), "total_commission_earned": round(total, 2),
                            "settled_payouts": sum(r["total_payouts"] for r in slim)}}


def add_top_sales_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    total = sum(_money(r.get("total_sales_value")) for r in rows)
    slim = []
    for r in rows:
        value, commission, n = _money(r.get("total_sales_value")), _money(r.get("total_commission_earned")), _int(r.get("total_orders")) or 0
        slim.append({"rank": r.get("rank"), "influencer_id": _text(r.get("influencer_id")), "influencer_name": safe_text(_text(r.get("influencer_name")), 120),
                     "total_orders": n, "total_sales_value": value, "total_commission_earned": commission,
                     "avg_order_value": round(value / n, 2) if n else None, "commission_pct": _pct(commission, value),
                     "share_of_page_pct": _pct(value, total)})
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the influencers on this page", "influencers": len(slim), "total_sales_value": round(total, 2),
                            "orders": sum(r["total_orders"] for r in slim),
                            "commission": round(sum(r["total_commission_earned"] for r in slim), 2)}}

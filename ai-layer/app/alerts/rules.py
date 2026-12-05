"""Alert rules: what is worth telling a user about, per portal, built on the existing read tools.

A rule names one tool and its arguments, and has a pure function that turns the parsed tool result
({"ok", "data", "note"}) into an alert or None. Every figure in an alert is copied from the tool output. Alerts
never carry names or contacts of people, only counts, amounts and days.

Thresholds are the constants below. A rule fires from one item up on purpose: these are things somebody has to act
on (an order is stuck, a payout waits), unlike the insight cards where a tiny base is noise.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

STUCK_MIN_DAYS = 5          # an open order that has sat in one status this long
STUCK_ALERT_DAYS = 14       # ...and this long is an alert, not a warning
WAIT_ALERT_DAYS = 14        # a request, payout or return waiting this long is an alert
PAYOUT_ALERT_DAYS = 7
OVERDUE_ALERT_DAYS = 30     # an invoice this many days past due is an alert
SHARE_ALERT_PCT = 50        # past due is at least this share of what is unpaid: an alert
PICKUP_WAIT_DAYS = 3        # a customer order ready for pickup this long
UNREAD_MIN = 5              # unread notifications worth a card
KYC_MIN = 10                # active users still needing KYC worth a card
SHOWN_ROWS = 100            # the most rows a list tool returns, so the counts below are exact up to this

SEVERITY_RANK = {"alert": 0, "warning": 1, "info": 2}


@dataclass(frozen=True)
class Rule:
    id: str
    portals: tuple[str, ...]
    title: str
    tool: str                     # as registered in tools.REGISTRY
    args: dict[str, Any] = field(default_factory=dict)
    check: Callable[[dict[str, Any]], dict[str, Any] | None] = lambda parsed: None

    def evaluate(self, parsed: dict[str, Any]) -> dict[str, Any] | None:
        """The alert for a parsed tool result, or None. Never raises on an odd shape."""
        try:
            hit = self.check(parsed) if parsed.get("ok") else None
        except (TypeError, ValueError, KeyError, AttributeError, IndexError):
            return None
        if not hit:
            return None
        return {"rule_id": self.id, "severity": hit["severity"], "title": self.title, "detail": hit["detail"],
                "count": hit["count"], "figures": hit["figures"]}


# ---- reading a parsed result ------------------------------------------------------------------------
def _n(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _int(value: Any) -> int:
    return int(_n(value))


def _data(parsed: dict[str, Any]) -> dict[str, Any]:
    d = parsed.get("data")
    return d if isinstance(d, dict) else {}


def _rows(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    d = parsed.get("data")
    if isinstance(d, dict):  # a list inside an object, such as {"items": [...]}
        d = next((v for v in d.values() if isinstance(v, list)), [])
    return [r for r in d or [] if isinstance(r, dict)] if isinstance(d, list) else []


def _total(parsed: dict[str, Any]) -> int:
    note = parsed.get("note") if isinstance(parsed.get("note"), dict) else {}
    return _int(note["rows_total"]) if "rows_total" in note else len(_rows(parsed))


def _longest(parsed: dict[str, Any], key: str) -> int | None:
    """The biggest `key` among the rows shown. Exact only when every row was shown, so callers check that."""
    values = [_n(r.get(key)) for r in _rows(parsed) if r.get(key) is not None]
    return int(max(values)) if values else None


def _complete(parsed: dict[str, Any]) -> bool:
    return len(_rows(parsed)) >= _total(parsed)


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ---- checks: each returns {"severity", "detail", "count", "figures"} or None ---------------------------
def stuck_orders(parsed: dict[str, Any]) -> dict[str, Any] | None:
    total = _total(parsed)
    if total < 1:
        return None
    longest = _longest(parsed, "days_in_current_status")
    figures: dict[str, Any] = {"orders": total, "min_days": STUCK_MIN_DAYS}
    tail = ""
    if longest is not None:
        figures["longest_days"] = longest
        tail = f"; the longest has waited {longest} days"
    sev = "alert" if (longest or 0) >= STUCK_ALERT_DAYS else "warning"
    return {"severity": sev, "count": total, "figures": figures,
            "detail": f"{_plural(total, 'open order')} {'has' if total == 1 else 'have'} been in the same status "
                      f"for {STUCK_MIN_DAYS} days or more{tail}."}


def low_stock(parsed: dict[str, Any]) -> dict[str, Any] | None:
    total = _total(parsed)
    if total < 1:
        return None
    figures: dict[str, Any] = {"alerts": total}
    out = None
    if _complete(parsed):
        out = sum(1 for r in _rows(parsed) if r.get("alert_type") == "Out of Stock")
        figures["out_of_stock"] = out
    tail = f", {out} of them out of stock" if out else ""
    return {"severity": "alert" if out else "warning", "count": total, "figures": figures,
            "detail": f"{_plural(total, 'product')} in a warehouse {'is' if total == 1 else 'are'} low or out of "
                      f"stock{tail}."}


def expiring_stock(parsed: dict[str, Any]) -> dict[str, Any] | None:
    totals = (parsed.get("note") or {}).get("totals") or {}
    by_status = totals.get("by_status") or {}
    expired = _int((by_status.get("EXPIRED") or {}).get("batches"))
    soon = _int((by_status.get("EXPIRING SOON") or {}).get("batches"))
    at_risk = _n(totals.get("value_at_risk"))
    if expired + soon < 1:
        return None
    return {"severity": "alert" if expired else "warning", "count": expired + soon,
            "figures": {"expired_batches": expired, "expiring_soon_batches": soon, "value_at_risk": at_risk},
            "detail": f"{_plural(expired, 'batch', 'batches')} expired and {soon} expire within 30 days; "
                      f"{at_risk:,.0f} of stock value is at risk."}


def _past_due(summary: dict[str, Any], noun: str) -> dict[str, Any] | None:
    pd = summary.get("past_due") or {}
    count, amount = _int(pd.get("count")), _n(pd.get("amount"))
    if count < 1:
        return None
    oldest = pd.get("oldest_days_overdue")
    unpaid = _n((summary.get("unpaid") or {}).get("outstanding"))
    share = round(amount * 100 / unpaid, 1) if unpaid else None
    figures: dict[str, Any] = {"invoices": count, "amount": amount}
    if oldest is not None:
        figures["oldest_days_overdue"] = _int(oldest)
    if share is not None:
        figures["share_of_unpaid_pct"] = share
    severe = _n(oldest) >= OVERDUE_ALERT_DAYS or (share or 0) >= SHARE_ALERT_PCT
    tail = f", the oldest {_int(oldest)} days overdue" if oldest is not None else ""
    return {"severity": "alert" if severe else "warning", "count": count, "figures": figures,
            "detail": f"{_plural(count, noun)} past due, {amount:,.0f} in total{tail}."}


def overdue_invoices(parsed: dict[str, Any]) -> dict[str, Any] | None:
    return _past_due(_data(parsed), "invoice")


def overdue_received(parsed: dict[str, Any]) -> dict[str, Any] | None:
    """Dealer and sub-dealer invoice totals have two sides; `received` is what the user owes."""
    return _past_due(_data(parsed).get("received") or {}, "invoice")


def overdue_issued(parsed: dict[str, Any]) -> dict[str, Any] | None:
    return _past_due(_data(parsed).get("issued") or {}, "invoice")


def payouts_waiting(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    count = _int(d.get("open_requests"))
    if count < 1:
        return None
    oldest = d.get("oldest_open_days")
    figures: dict[str, Any] = {"requests": count, "amount": _n(d.get("open_amount"))}
    if oldest is not None:
        figures["oldest_days"] = _int(oldest)
    return {"severity": "alert" if _n(oldest) >= PAYOUT_ALERT_DAYS else "warning", "count": count, "figures": figures,
            "detail": f"{_plural(count, 'payout request')} waiting, {figures['amount']:,.0f} in total"
                      + (f", the oldest for {_int(oldest)} days." if oldest is not None else ".")}


def returns_waiting(parsed: dict[str, Any]) -> dict[str, Any] | None:
    w = _data(parsed).get("waiting_for_decision") or {}
    count = _int(w.get("count"))
    if count < 1:
        return None
    oldest = w.get("oldest_days")
    figures: dict[str, Any] = {"returns": count, "value": _n(w.get("value"))}
    if oldest is not None:
        figures["oldest_days"] = _int(oldest)
    return {"severity": "alert" if _n(oldest) >= PAYOUT_ALERT_DAYS else "warning", "count": count, "figures": figures,
            "detail": f"{_plural(count, 'return')} waiting for a decision"
                      + (f", the oldest for {_int(oldest)} days." if oldest is not None else ".")}


def _waiting(noun: str, verb_tail: str, days_key: str, alert_days: int) -> Callable[[dict[str, Any]], dict[str, Any] | None]:
    """A list of things waiting on the user: the count is the tool's exact total, the longest wait is read from the
    rows and only given when every row was shown."""
    def check(parsed: dict[str, Any]) -> dict[str, Any] | None:
        total = _total(parsed)
        if total < 1:
            return None
        longest = _longest(parsed, days_key) if _complete(parsed) else None
        figures: dict[str, Any] = {"items": total}
        if longest is not None:
            figures["longest_days"] = longest
        tail = f", the longest for {longest} days" if longest is not None else ""
        return {"severity": "alert" if (longest or 0) >= alert_days else "warning", "count": total, "figures": figures,
                "detail": f"{_plural(total, noun)} {verb_tail}{tail}."}
    return check


def orders_awaiting_approval(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    count = _int(d.get("pending_approval"))
    if count < 1:
        return None
    return {"severity": "warning", "count": count, "figures": {"orders": count, "open_orders": _int(d.get("open_orders"))},
            "detail": f"{_plural(count, 'order')} still waiting for approval."}


def retailer_stock(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    low = _int((d.get("low_stock") or {}).get("count"))
    out = _int((d.get("not_in_stock") or {}).get("count"))
    if low + out < 1:
        return None
    return {"severity": "alert" if out else "warning", "count": low + out,
            "figures": {"low_stock": low, "not_in_stock": out, "below_units": _int((d.get("low_stock") or {}).get("below_units"))},
            "detail": f"{_plural(low, 'product')} low on stock and {out} not in stock."}


def ready_for_pickup(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    count = _int(d.get("ready_for_pickup"))
    if count < 1:
        return None
    return {"severity": "info", "count": count, "figures": {"orders": count},
            "detail": f"{_plural(count, 'order')} ready for you to collect."}


def indents_to_receive(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    count = _int(d.get("still_to_receive"))
    if count < 1:
        return None
    short = _int(d.get("with_shortage"))
    return {"severity": "warning" if short else "info", "count": count,
            "figures": {"indents": count, "units_to_arrive": _n(d.get("units_to_arrive")), "with_shortage": short},
            "detail": f"{_plural(count, 'approved indent')} not fully received yet"
                      + (f", {short} with a shortage." if short else ".")}


def influencer_payouts(parsed: dict[str, Any]) -> dict[str, Any] | None:
    t = (parsed.get("note") or {}).get("payout_totals") or {}
    pending = _int((t.get("pending") or {}).get("count"))
    approved = _int((t.get("approved_not_paid") or {}).get("count"))
    if pending + approved < 1:
        return None
    oldest = t.get("oldest_waiting_days")
    figures: dict[str, Any] = {"pending": pending, "approved_not_paid": approved, "still_to_receive": _n(t.get("still_to_receive"))}
    if oldest is not None:
        figures["oldest_days"] = _int(oldest)
    return {"severity": "warning" if _n(oldest) >= WAIT_ALERT_DAYS else "info", "count": pending + approved, "figures": figures,
            "detail": f"{pending} payout request(s) awaiting review and {approved} approved but not yet paid"
                      f", {figures['still_to_receive']:,.0f} still to receive."}


def unread_notifications(parsed: dict[str, Any]) -> dict[str, Any] | None:
    count = _int(_data(parsed).get("unread_count"))
    if count < UNREAD_MIN:
        return None
    return {"severity": "info", "count": count, "figures": {"unread": count},
            "detail": f"You have {count} unread notifications."}


def pending_platform_payouts(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    pending = _n(d.get("pending_payout_value"))
    if pending <= 0:
        return None
    return {"severity": "info", "count": 1,
            "figures": {"pending_payout_value": pending, "total_payout_value": _n(d.get("total_payout_value"))},
            "detail": f"{pending:,.0f} of influencer payouts is requested and not yet paid."}


def users_needing_kyc(parsed: dict[str, Any]) -> dict[str, Any] | None:
    d = _data(parsed)
    count = _int(d.get("active_needing_kyc"))
    if count < KYC_MIN:
        return None
    return {"severity": "warning", "count": count, "figures": {"users": count, "farmers": _int(d.get("users"))},
            "detail": f"{count} active farmers still need to complete KYC."}


# ---- the rules, per portal ----------------------------------------------------------------------------
def _stuck(rule_id: str, portal: str, tool: str) -> Rule:
    return Rule(rule_id, (portal,), "Orders stuck in a status", tool, {"min_days": STUCK_MIN_DAYS, "limit": 5}, stuck_orders)


def _low(rule_id: str, portal: str, tool: str) -> Rule:
    return Rule(rule_id, (portal,), "Stock is running low", tool, {"limit": SHOWN_ROWS}, low_stock)


def _expiring(rule_id: str, portal: str, tool: str) -> Rule:
    return Rule(rule_id, (portal,), "Stock is expired or about to expire", tool, {"expiring_within_days": 30, "limit": 1},
                expiring_stock)


RULES: tuple[Rule, ...] = (
    # partner
    _stuck("partner.stuck_orders", "PARTNER", "list_stuck_orders"),
    _low("partner.low_stock", "PARTNER", "get_critical_stock_alerts"),
    _expiring("partner.expiring_stock", "PARTNER", "get_stock_aging"),
    Rule("partner.overdue_invoices", ("PARTNER",), "Invoices are past due", "get_invoice_totals", {}, overdue_invoices),
    Rule("partner.payouts_waiting", ("PARTNER",), "Influencer payouts are waiting", "get_payout_request_summary", {},
         payouts_waiting),
    Rule("partner.returns_waiting", ("PARTNER",), "Returns are waiting for a decision", "get_return_totals", {},
         returns_waiting),
    Rule("partner.onboarding_waiting", ("PARTNER",), "Onboarding requests are waiting", "list_dealer_onboarding_requests",
         {"tab": "under_review", "limit": SHOWN_ROWS},
         _waiting("onboarding request", "waiting for approval", "days_waiting", WAIT_ALERT_DAYS)),
    Rule("partner.orders_awaiting_approval", ("PARTNER",), "Orders are waiting for approval", "get_order_summary", {},
         orders_awaiting_approval),
    # dealer
    _stuck("dealer.stuck_orders", "DEALER", "list_my_stuck_orders"),
    _low("dealer.low_stock", "DEALER", "get_my_critical_stock_alerts"),
    _expiring("dealer.expiring_stock", "DEALER", "get_my_stock_aging"),
    Rule("dealer.invoices_i_owe_overdue", ("DEALER",), "Invoices you owe are past due", "get_my_invoice_totals", {},
         overdue_received),
    Rule("dealer.invoices_owed_to_me_overdue", ("DEALER",), "Invoices owed to you are past due", "get_my_invoice_totals",
         {}, overdue_issued),
    Rule("dealer.sub_dealer_requests", ("DEALER",), "Sub-dealer requests are waiting", "list_my_sub_dealer_requests",
         {"pending_only": True, "older_than_days": 3, "limit": SHOWN_ROWS},
         _waiting("sub-dealer request", "waiting for you for more than 3 days", "days_since_requested", WAIT_ALERT_DAYS)),
    # sub-dealer
    _stuck("sub_dealer.stuck_orders", "SUB_DEALER", "list_sub_dealer_stuck_orders"),
    _low("sub_dealer.low_stock", "SUB_DEALER", "get_sub_dealer_critical_stock_alerts"),
    _expiring("sub_dealer.expiring_stock", "SUB_DEALER", "get_sub_dealer_stock_aging"),
    Rule("sub_dealer.invoices_i_owe_overdue", ("SUB_DEALER",), "Invoices you owe are past due",
         "get_sub_dealer_invoice_totals", {}, overdue_received),
    Rule("sub_dealer.invoices_owed_to_me_overdue", ("SUB_DEALER",), "Invoices owed to you are past due",
         "get_sub_dealer_invoice_totals", {}, overdue_issued),
    Rule("sub_dealer.retailer_onboarding_overdue", ("SUB_DEALER",), "Retailer applications are past their SLA",
         "list_sub_dealer_retailer_onboarding_requests", {"overdue_only": True, "limit": SHOWN_ROWS},
         _waiting("retailer application", "past the approval deadline", "days_waiting", WAIT_ALERT_DAYS)),
    # retailer
    Rule("retailer.low_stock", ("RETAILER",), "Stock is running low", "get_retailer_stock_summary", {}, retailer_stock),
    Rule("retailer.orders_awaiting_approval", ("RETAILER",), "Customer orders are waiting for your approval",
         "list_retailer_customer_orders", {"awaiting_my_approval": True, "limit": SHOWN_ROWS},
         _waiting("customer order", "waiting for your approval", "days_open", WAIT_ALERT_DAYS)),
    Rule("retailer.pickup_waiting", ("RETAILER",), "Customer orders are waiting to be collected",
         "list_retailer_customer_orders",
         {"ready_for_pickup": True, "min_days_waiting": PICKUP_WAIT_DAYS, "limit": SHOWN_ROWS},
         _waiting("customer order", f"ready for pickup for {PICKUP_WAIT_DAYS} days or more", "days_waiting_for_pickup",
                  WAIT_ALERT_DAYS)),
    Rule("retailer.overdue_invoices", ("RETAILER",), "Invoices are past due", "get_retailer_invoice_totals", {},
         overdue_invoices),
    # farmer
    Rule("farmer.ready_for_pickup", ("FARMER",), "An order is ready to collect", "get_my_farmer_order_summary", {},
         ready_for_pickup),
    Rule("farmer.overdue_invoices", ("FARMER",), "Invoices are past due", "get_my_farmer_invoice_totals", {},
         overdue_invoices),
    # FPO
    Rule("fpo.overdue_orders", ("FPO",), "Orders are late", "list_my_fpo_orders", {"overdue_only": True, "limit": SHOWN_ROWS},
         _waiting("order", "past the expected delivery date", "days_late", WAIT_ALERT_DAYS)),
    Rule("fpo.indents_to_receive", ("FPO",), "Approved indents have not fully arrived", "get_my_fpo_indent_fulfilment",
         {"pending_only": True, "limit": 1}, indents_to_receive),
    Rule("fpo.overdue_invoices", ("FPO",), "Invoices are past due", "get_my_fpo_invoice_totals", {}, overdue_invoices),
    # influencer
    Rule("influencer.payouts", ("INFLUENCER",), "Payouts are waiting", "list_influencer_payout_requests", {},
         influencer_payouts),
    Rule("influencer.unread_notifications", ("INFLUENCER",), "Unread notifications",
         "get_influencer_unread_notification_count", {}, unread_notifications),
    # super admin (org type PLATFORM)
    Rule("super_admin.pending_payouts", ("PLATFORM",), "Influencer payouts are pending", "admin_get_influencer_summary", {},
         pending_platform_payouts),
    Rule("super_admin.kyc_pending", ("PLATFORM",), "Farmers still need KYC", "admin_get_end_user_totals",
         {"type_name": "Farmer"}, users_needing_kyc),
)

RULES_BY_ID = {r.id: r for r in RULES}
assert len(RULES_BY_ID) == len(RULES), "duplicate alert rule id"


def rules_for(org_type: str | None) -> list[Rule]:
    org = (org_type or "").upper()
    return [r for r in RULES if org in r.portals]

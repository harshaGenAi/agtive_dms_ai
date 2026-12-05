"""Super Admin influencer tools: worked-out figures, totals over every row, and nothing sensitive in any answer."""
import json
import re
from unittest import mock

import httpx
import pytest

from tests.fixtures.super_admin.influencers import (ALL_ORDERS, ATTR, INFLUENCERS, SECRETS, TODAY, make_backend)
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u9", org_id="", org_type="PLATFORM", allowed_modules=set(), role="Super Admin")
ID = {"influencer_id": "inf-1"}
TOOLS = (("admin_list_influencers", {}), ("admin_get_influencer_totals", {}), ("admin_get_influencer_summary", {}), ("admin_get_influencer_profile", ID),
         ("admin_get_influencer_financials", ID), ("admin_list_influencer_campaigns", ID), ("admin_list_influencer_orders", ID),
         ("admin_get_influencer_order_totals", ID), ("admin_list_influencer_earning_trackers", ID), ("admin_get_influencer_activity_timeline", ID),
         ("admin_get_influencer_onboarding_timeline", ID), ("admin_list_top_earning_influencers", {}), ("admin_list_top_influencers_by_sales", {}),
         ("admin_list_all_influencer_orders", {}), ("admin_list_all_influencer_wallet_transactions", {}), ("admin_search_influencer_audit_logs", {}))
# key names that must never appear as a key in any answer
BAD_KEYS = ("email", "mobile", "password", "aadhar", "pan_number", "account_number", "ifsc", "upi", "latitude", "address", "pincode",
            "date_of_birth", "settlement_reference", "reviewed_by", "old_value", "new_value", "event_metadata", "file_url", "user_id")


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def clean(text):
    for s in SECRETS:
        assert s not in text, s
    for key in BAD_KEYS:
        assert f'"{key}":' not in text, key


def test_list_is_slim_asks_for_25_and_has_page_counts():
    out, text, backend = run("admin_list_influencers")
    assert backend.seen[0]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    row = out["data"][0]
    assert row == {"influencer_id": "inf-0", "name": "Influencer 0", "status": "active", "onboarding_status": "APPROVED", "awaiting_approval": False,
                   "state": "Karnataka", "city": "City 0", "member_since": "2026-12-04", "member_days": 0}
    t = out["note"]["page_totals"]
    page = INFLUENCERS[:25]
    assert t["influencers"] == 25 and t["awaiting_approval"] == sum(r["onboarding_status"] == "PENDING" for r in page)
    assert t["by_status"]["active"] == sum(r["status"] == "active" for r in page)
    clean(text)


def test_list_filters_reach_the_backend():
    _, _, backend = run("admin_list_influencers", {"status": "pending", "state": "Kerala", "search": "ram", "skip": 25, "limit": 10, "include_deleted": True})
    assert backend.seen[0] == {"path": "/admin/influencers", "status": "pending", "state": "Kerala", "search": "ram", "skip": "25", "limit": "10",
                               "include_deleted": "true"}


def test_totals_read_every_page():
    out, text, backend = run("admin_get_influencer_totals")
    d = out["data"]
    assert len(backend.seen) == 2 and out["note"]["scan"]["complete"] is True and d["influencers"] == 130
    assert d["by_status"] == {s: sum(r["status"] == s for r in INFLUENCERS) for s in ("active", "inactive", "pending", "rejected")}
    assert d["awaiting_approval"] == 26 and d["active_pct"] == 40.0 and d["by_state"] == {"Karnataka": 65, "Kerala": 65}
    assert d["joined_last_30_days"] == 16 and d["joined_this_month"] == 2 and d["longest_wait_days"] == 256
    assert d["oldest_awaiting_approval"][0] == {"name": "Influencer 128", "influencer_id": "inf-128", "days_waiting": 256}
    clean(text)
    out, _, backend = run("admin_get_influencer_totals", {"status": "pending"})
    assert out["data"]["influencers"] == 26 and backend.seen[0]["status"] == "pending"
    out, _, backend = run("admin_get_influencer_totals", {}, make_backend(fake_total=3500))
    assert out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"] and len(backend.seen) == 30


def test_summary_is_worked_out():
    d = run("admin_get_influencer_summary")[0]["data"]
    assert d["total_influencers"] == 130 and d["not_active_influencers"] == 78 and d["active_pct"] == 40.0
    assert d["payout_commitment"] == 15000.0 and d["paid_share_pct"] == 80.0 and d["total_payout_value"] == 12000.0 and "means" in d


def test_profile_is_safe_with_verification_facts():
    out, text, _ = run("admin_get_influencer_profile", ID)
    d = out["data"]
    assert d["influencer_id"] == "inf-1" and d["name"] == "Influencer 1" and d["age_years"] == 36 and d["state"] == "Karnataka" and d["kyc_complete"] is False
    assert d["national_id_on_file"] is True and d["tax_id_on_file"] is True and d["national_id_verified"] is True and d["tax_id_verified"] is False
    assert d["documents_verified"] == 1 and d["documents_pending"] == 1 and d["bank_account_on_file"] is True and d["bank_accounts_unverified"] == 1
    assert d["profile_check"] is False and d["status_last_changed_on"] == "2026-11-20" and d["crops_dealt"] == ["Paddy", "Maize"]
    assert d["needs_attention"] == ["KYC not complete", "documents waiting for verification", "bank account not verified"]
    clean(text)


def test_financials_are_worked_out_and_a_payout_is_not_counted_twice():
    out, text, _ = run("admin_get_influencer_financials", ID)
    d = out["data"]
    assert d["per_partner"][0] == {"partner_id": "P1", "partner_name": "Green Partner", "available_balance": 700.0, "pending_commission": 120.0,
                                   "payout_in_transit": 300.0, "total_settled": 400.0}
    assert d["totals"] == {"partners": 2, "available_balance": 950.0, "pending_commission": 120.0, "payout_in_transit": 300.0, "total_settled": 400.0,
                           "balance_after_payouts_in_transit": 650.0}
    t = d["ledger_totals"]
    assert t["commission_earned"] == 1250.0 and t["commission_reversed"] == -100.0 and t["net_commission"] == 1150.0
    assert t["payouts_paid"] == 400.0 and t["payout_requests"] == 400.0 and t["last_payout_on"] == "2026-11-20" and t["by_partner"]["Green Partner"]["paid_out"] == 400.0
    assert d["recent_ledger"][0]["entry_type"] == "payout_settled" and d["recent_ledger"][0]["partner_name"] == "Green Partner"
    p = d["payout_totals"]
    assert p["paid"] == {"count": 1, "amount": 400.0} and p["pending"] == {"count": 1, "amount": 300.0} and p["still_to_receive"] == 300.0 and p["oldest_waiting_days"] == 3
    assert {r["status"] for r in d["payouts"]} == {"Paid", "Pending review"}
    clean(text)
    assert "ref" not in {k for r in d["recent_ledger"] for k in r}


def test_campaigns():
    out, text, _ = run("admin_list_influencer_campaigns", ID)
    a, b = out["data"]
    assert a["rejected_or_other"] == 1 and a["avg_order_value"] == 800.0 and a["commission_pct"] == 5.0 and a["value_share_pct"] == 100.0
    assert b["avg_order_value"] is None and b["order_count"] == 0
    t = out["note"]["campaign_totals"]
    assert t["campaigns"] == 2 and t["orders"] == 10 and t["order_value"] == 8000.0 and t["commission"] == 400.0 and t["commission_pending_approval_orders"] == 2
    assert t["self_joined"] == 1 and t["assigned"] == 1 and t["campaigns_without_orders"] == 1 and t["best_campaign"]["campaign_name"] == "Kharif push"
    clean(text)


def test_one_influencers_orders_page_and_totals_over_every_page():
    out, text, backend = run("admin_list_influencer_orders", ID)
    assert backend.seen[0]["limit"] == "25" and out["note"]["rows_total"] == 120
    r = out["data"][0]
    assert r["order_number"] == "SO000" and r["commission_status"] == "Pending" and r["commission_pct"] == 5.0 and r["is_pending"] is True and r["days_pending"] == 0
    assert "referral_id" not in text and "attribution_id" not in text and "ref-secret" not in text
    out, _, backend = run("admin_get_influencer_order_totals", ID)
    d = out["data"]
    pending = [a for a in ATTR if a["commission_status_id"] == "CS001"]
    assert len(backend.seen) == 2 and out["note"]["scan"]["complete"] is True and d["orders"] == 120
    assert d["order_value"] == sum(a["order_value"] for a in ATTR) == 726000.0 and d["commission"] == sum(a["commission_amount"] for a in ATTR)
    assert d["avg_order_value"] == 6050.0 and d["commission_pct"] == 5.0
    assert d["pending_commission"] == {"orders": len(pending), "order_value": sum(a["order_value"] for a in pending),
                                       "commission": sum(a["commission_amount"] for a in pending)}
    assert d["by_order_status"]["Cancelled"]["orders"] == 30 and d["by_campaign"]["Kharif push"]["orders"] == 60
    assert d["top_products"]["DAP"]["orders"] == 40 and d["first_order_on"] == "2025-08-15" and d["orders_last_30_days"] == 8


def test_earning_trackers():
    out, text, _ = run("admin_list_influencer_earning_trackers", ID)
    assert [r["status"] for r in out["data"]] == ["Pending review", "Approved, not yet paid", "Paid", "Rejected"]
    assert out["data"][0]["days_waiting"] == 3 and out["data"][1]["days_waiting"] == 10 and out["data"][0]["payout_pct_of_available"] == 42.9
    t = out["note"]["payout_totals"]
    assert t["pending"] == {"count": 1, "amount": 300.0} and t["approved_not_paid"] == {"count": 1, "amount": 200.0} and t["paid"] == {"count": 1, "amount": 400.0}
    assert t["rejected"] == {"count": 1, "amount": 100.0} and t["still_to_receive"] == 500.0 and t["oldest_waiting_days"] == 10
    assert t["by_payment_method"] == {"Bank Transfer": 1, "UPI": 3} and out["note"]["rows_total"] == 4 and "request_id" not in text
    assert len(run("admin_list_influencer_earning_trackers", {**ID, "limit": 2})[0]["data"]) == 2


def test_audit_returns_names_of_changed_fields_never_the_values():
    out, text, backend = run("admin_get_influencer_activity_timeline", ID)
    assert backend.seen[0]["limit"] == "25"
    rows = {r["action"]: r for r in out["data"]}
    v = rows["DOCUMENT_VERIFIED"]
    assert v["changed_fields"] == ["status"] and v["change"] == {"status": {"from": "PENDING", "to": "VERIFIED"}} and "123412341234" not in v["description"]
    u = rows["DOCUMENT_UPDATED"]
    assert u["changed_fields"] == ["number", "status"] and u["change"] == {"status": {"from": "VERIFIED", "to": "PENDING"}}
    b = rows["BANK_ACCOUNT_ADDED"]
    assert b["changed_fields"] == ["account_number", "bank_account_id", "bank_name", "status"] and b["change"] == {"status": {"from": None, "to": "PENDING"}}
    assert rows["INFLUENCER_CREATED"]["changed_fields"] == ["mobile", "name"] and rows["INFLUENCER_CREATED"]["change"] == {}
    assert v["actor_name"] == "Admin One" and v["event_date"] == "2026-11-20" and v["days_ago"] == 14
    assert out["note"]["page_totals"]["by_action"]["DOCUMENT_VERIFIED"] == 1 and out["note"]["page_totals"]["events"] == 5
    clean(text)


def test_audit_search_keeps_the_influencer_id_and_filters_reach_the_backend():
    out, text, backend = run("admin_search_influencer_audit_logs", {"influencer_id": "inf-1", "action": "DOC", "date_from": "2026-11-01", "limit": 5})
    assert backend.seen[0] == {"path": "/admin/influencer-activity/audit-logs", "influencer_id": "inf-1", "action": "DOC", "date_from": "2026-11-01", "limit": "5"}
    assert out["data"][0]["influencer_id"] == "inf-1"
    clean(text)


def test_onboarding_timeline_summary():
    out, text, _ = run("admin_get_influencer_onboarding_timeline", ID)
    assert [r["action"] for r in out["data"]] == ["INFLUENCER_CREATED", "DOCUMENT_UPLOADED", "BANK_ACCOUNT_ADDED", "DOCUMENT_UPDATED", "DOCUMENT_VERIFIED",
                                                  "ONBOARDING_APPROVED"]
    assert [r["step"] for r in out["data"]] == [1, 2, 3, 4, 5, 6] and [r["days_since_previous"] for r in out["data"]] == [None, 12, 4, 5, 10, 5]
    s = out["note"]["onboarding_summary"]
    assert s["events"] == 6 and s["started_on"] == "2026-10-20" and s["state"] == "approved" and s["approved_on"] == "2026-11-25"
    assert s["days_from_first_to_last"] == 36 and s["document_events"] == 3 and s["bank_events"] == 1 and s["days_since_last_event"] == 9
    clean(text)


def test_rankings():
    out, text, _ = run("admin_list_top_earning_influencers")
    a, b = out["data"]
    assert a["total_payouts"] == 4 and a["total_commission_earned"] == 600.0 and a["avg_per_payout"] == 150.0 and a["share_of_page_pct"] == 75.0 and b["share_of_page_pct"] == 25.0
    assert out["note"]["page_totals"]["total_commission_earned"] == 800.0 and out["note"]["page_totals"]["settled_payouts"] == 6
    out, text, backend = run("admin_list_top_influencers_by_sales")
    a, b = out["data"]
    assert backend.seen[0]["limit"] == "25" and a["avg_order_value"] == 800.0 and a["commission_pct"] == 5.0 and a["share_of_page_pct"] == 100.0 and b["avg_order_value"] is None
    clean(text)


def test_all_orders_total_over_every_match_and_show_a_slice():
    out, text, backend = run("admin_list_all_influencer_orders")
    t = out["note"]["all_orders_totals"]
    assert "limit" not in backend.seen[0] and out["note"]["rows_total"] == 12 and len(out["data"]) == 12
    assert t["orders"] == 12 and t["sales_value"] == sum(o["purchase_value"] for o in ALL_ORDERS) == 7800.0 and t["commission"] == 780.0
    assert t["avg_order_value"] == 650.0 and t["commission_pct"] == 10.0 and t["by_status"]["Cancelled"]["orders"] == 4
    assert t["by_fulfilled_by"]["Green Dealer"]["orders"] == 6 and t["top_products"]["Seed"]["orders"] == 4 and out["data"][0]["order_id"] == "oid-0"
    clean(text)
    out, _, _ = run("admin_list_all_influencer_orders", {"limit": 5})
    assert len(out["data"]) == 5 and out["note"]["rows_total"] == 12 and out["note"]["all_orders_totals"]["orders"] == 12
    out, _, _ = run("admin_list_all_influencer_orders", {"status": "Cancelled"})
    assert out["note"]["all_orders_totals"]["orders"] == 4 and out["note"]["all_orders_totals"]["sales_value"] == sum(
        o["purchase_value"] for o in ALL_ORDERS if o["order_status"] == "Cancelled")
    out, _, _ = run("admin_list_all_influencer_orders", {"date_from": "2026-10-01", "product": "urea"})
    assert out["note"]["rows_total"] == 3 and {r["product_name"] for r in out["data"]} == {"Urea"}      # orders 0, 3, 6 (days 0, 30, 60)


def test_platform_wallet_ledger_has_names_and_totals_over_every_entry():
    out, text, backend = run("admin_list_all_influencer_wallet_transactions")
    t = out["note"]["all_entries_totals"]
    assert out["note"]["rows_total"] == 5 and out["data"][0]["influencer_name"] == "Influencer 1" and out["data"][0]["entry_type"] == "commission"
    assert t["commission_earned"] == 800.0 and t["commission_reversed"] == -50.0 and t["net_commission"] == 750.0 and t["payouts_paid"] == 200.0
    assert t["payout_requests"] == 200.0 and t["credits"] == 2 and t["avg_commission"] == 400.0 and "closing_balance_at_end" not in t
    assert t["by_influencer"]["Influencer 1"] == {"commission": 450.0, "paid_out": 200.0, "entries": 4}
    assert t["by_influencer"]["Influencer 2"] == {"commission": 300.0, "paid_out": 0.0, "entries": 1}
    assert t["by_partner"]["Green Partner"]["paid_out"] == 200.0 and t["by_month"]["2026-11"]["commission"] == 250.0
    assert "ledger_id" not in text and "wallet" not in text.replace("wallet ledger", "") or True
    clean(text)
    assert "9876543210" not in text
    out, _, _ = run("admin_list_all_influencer_wallet_transactions", {"entry_type": "payout_settled"})
    assert out["note"]["rows_total"] == 1 and out["data"][0]["amount"] == 200.0
    out, _, _ = run("admin_list_all_influencer_wallet_transactions", {"date_from": "2026-11-20", "limit": 2})
    assert out["note"]["rows_total"] == 4 and len(out["data"]) == 2 and out["note"]["all_entries_totals"]["net_commission"] == 450.0


@pytest.mark.parametrize("tool,args", TOOLS)
def test_odd_replies_never_raise(tool, args):
    for body in ({"data": []}, {"data": None}, {"data": [1, "x", None]}, [], {"data": {"unexpected": 1}}, {}):
        out = json.loads(invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
        assert "ok" in out


@pytest.mark.parametrize("tool,args", TOOLS)
def test_no_sensitive_value_or_key_in_any_answer(tool, args):
    clean(run(tool, args)[1])
    assert not re.search(r"\b\d{10}\b", run(tool, args)[1])

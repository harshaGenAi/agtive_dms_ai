"""Influencer wallet tools: summary, partner wallets, ledger, totals, payouts and privacy. Expected values come from the fixture."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.influencer.wallet import EARN, LEDGER, PAYOUTS, SECRETS, entry, make_backend
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="", org_type="INFLUENCER", allowed_modules=set())
TOOLS = (("get_influencer_wallet_summary", {}), ("list_influencer_partner_wallets", {}), ("get_influencer_partner_wallet", {"partner_id": "P1"}),
         ("get_influencer_total_paid_out", {}), ("list_influencer_wallet_transactions", {}), ("get_influencer_wallet_totals", {}),
         ("get_influencer_wallet_transaction", {"ledger_id": "l-3"}), ("list_influencer_payout_requests", {}))


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def test_summary_is_worked_out():
    d = run("get_influencer_wallet_summary")[0]["data"]
    assert d["available_balance"] == 950.0 and d["total_earnings"] == 1650.0 and d["total_withdrawn"] == 400.0
    assert d["pending_payouts"] == 300.0 and d["balance_after_pending_payouts"] == 650.0 and d["withdrawn_pct_of_earnings"] == 24.2


def test_partner_wallets_have_names_total_and_no_internal_ids():
    out, text, _ = run("list_influencer_partner_wallets")
    rows = {r["partner_id"]: r for r in out["data"]}
    assert rows["P1"] == {"partner_id": "P1", "partner_name": "Green Partner", "balance": 700.0, "updated_on": "2026-11-20", "days_since_update": 14}
    assert rows["P2"]["balance"] == 250.0 and rows["P2"]["partner_name"] == "Blue Partner"
    t = out["note"]["wallet_totals"]
    assert t["total_balance"] == 950.0 and t["partners"] == 2 and t["largest_balance"]["partner_name"] == "Green Partner"
    assert "wallet-secret" not in text and "inf-secret" not in text


def test_one_partner_wallet_and_a_missing_one():
    d = run("get_influencer_partner_wallet", {"partner_id": "P2"})[0]["data"]
    assert d["balance"] == 250.0 and d["partner_name"] == "Blue Partner"
    assert run("get_influencer_partner_wallet", {"partner_id": "P9"})[0]["ok"] is False


def test_total_paid_out_hides_the_influencer_id():
    out, text, _ = run("get_influencer_total_paid_out")
    assert out["data"] == {"total_paid_out": 400.0} and "inf-secret" not in text


def test_ledger_entries_are_typed_and_a_payout_is_not_counted_twice():
    out, text, backend = run("list_influencer_wallet_transactions")
    assert backend.seen[0]["limit"] == "25" and out["note"]["rows_total"] == 8
    kinds = {r["ledger_id"]: r["entry_type"] for r in out["data"]}
    assert kinds == {"l-8": "payout_requested", "l-7": "commission", "l-6": "payout_settled", "l-5": "payout_requested",
                     "l-4": "commission_reversal", "l-3": "commission", "l-2": "commission", "l-1": "commission"}
    effects = {r["ledger_id"]: r["balance_effect"] for r in out["data"]}
    assert effects["l-6"] == -400.0 and effects["l-5"] == 0 and effects["l-4"] == -100.0 and effects["l-7"] == 50.0
    t = out["note"]["page_totals"]
    assert t["commission_earned"] == 1750.0 and t["commission_reversed"] == -100.0 and t["net_commission"] == 1650.0
    assert t["payouts_paid"] == 400.0 and t["payout_requests"] == 700.0 and t["net_balance_change"] == 1250.0
    for gone in ("wallet_id", "influencer_id", "reference_id", "payment_type", "wallet-secret"):
        assert gone not in text


def test_ledger_filters_reach_the_backend():
    _, _, backend = run("list_influencer_wallet_transactions", {"partner_name": "Blue", "transaction_date": "2026-12-01", "skip": 0, "limit": 5})
    assert backend.seen[0] == {"path": "/my-transactions", "partner_name": "Blue", "transaction_date": "2026-12-01", "skip": "0", "limit": "5"}


def test_totals_whole_ledger_match_plain_sums():
    out, _, _ = run("get_influencer_wallet_totals")
    d = out["data"]
    earn = [e["amount"] for e in LEDGER if e["transaction_type_id"] == EARN]
    assert d["commission_earned"] == sum(a for a in earn if a > 0) and d["commission_reversed"] == sum(a for a in earn if a < 0)
    assert d["net_commission"] == sum(earn) == 1650.0
    assert d["payouts_paid"] == 400.0 and d["payout_requests"] == 700.0 and d["credits"] == 4 and d["avg_commission"] == 437.5
    assert d["by_month"]["2026-11"] == {"commission": 400.0, "paid_out": 400.0, "entries": 4}
    assert d["by_partner"]["Green Partner"]["commission"] == 1400.0 and d["by_partner"]["Blue Partner"]["commission"] == 250.0
    assert d["biggest_credits"][0] == {"date": "2026-10-01", "partner_name": "Green Partner", "amount": 1000.0}
    assert d["last_credit_on"] == "2026-12-01" and d["last_payout_on"] == "2026-11-20" and d["closing_balance_at_end"] == 700.0


def test_totals_for_a_period_and_partner():
    d = run("get_influencer_wallet_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})[0]["data"]
    assert d["commission_earned"] == 500.0 and d["commission_reversed"] == -100.0 and d["payouts_paid"] == 400.0 and d["entries"] == 4
    _, _, backend = run("get_influencer_wallet_totals", {"partner_name": "Blue"})
    assert backend.seen[0]["partner_name"] == "Blue"


def test_totals_read_every_page():
    many = [entry(i, "P1", "commission", 10.0, 10.0 * i, "2026-11-01") for i in range(1, 251)]
    out, _, backend = run("get_influencer_wallet_totals", backend=make_backend(ledger=many))
    assert out["data"]["commission_earned"] == 2500.0 and out["data"]["credits"] == 250
    assert out["note"]["scan"]["complete"] is True and len(backend.seen) == 3


def test_totals_with_an_unreadable_date_ignore_it_and_say_so():
    out, _, _ = run("get_influencer_wallet_totals", {"date_from": "last month"})
    assert out["ok"] is True and "date_from" in out["note"]["ignored"] and out["data"]["entries"] == 8


def test_transaction_detail_renames_the_misleading_field_and_masks_text():
    out, text, _ = run("get_influencer_wallet_transaction", {"ledger_id": "l-3"})
    d = out["data"]
    assert d["lifetime_commission_with_partner"] == 1400.0 and "total_order_commission_earned" not in d
    assert d["date"] == "2026-11-05" and d["current_commission_tier"] == "Silver" and d["order_id"] == "o-3"
    assert "ramesh@example.com" not in text


def test_payout_requests_status_totals_and_no_bank_details():
    out, text, _ = run("list_influencer_payout_requests")
    rows = {r["payout_request_id"]: r for r in out["data"]}
    assert rows["pr-1"]["status"] == "Paid" and rows["pr-1"]["days_to_review"] == 2 and rows["pr-1"]["days_to_settle"] == 5
    assert rows["pr-2"]["status"] == "Pending review" and rows["pr-2"]["days_waiting"] == 2 and rows["pr-2"]["settled_on"] is None
    assert rows["pr-3"]["status"] == "Rejected" and rows["pr-3"]["days_waiting"] is None
    t = out["note"]["payout_totals"]
    assert t["requests"] == 3 and t["pending"] == {"count": 1, "amount": 300.0} and t["paid"] == {"count": 1, "amount": 400.0}
    assert t["rejected"] == {"count": 1, "amount": 100.0} and t["approved_not_paid"]["count"] == 0
    assert t["still_to_receive"] == 300.0 and t["oldest_waiting_days"] == 2
    for gone in ("bank_account_id", "settlement_reference", "reviewed_by", "wallet_id", "influencer_id", "influencer_name"):
        assert gone not in text


def test_payout_totals_cover_more_than_one_page_of_rows():
    many = [{**PAYOUTS[0], "payout_request_id": f"pr-{i}"} for i in range(150)]
    out, _, _ = run("list_influencer_payout_requests", backend=make_backend(payouts=many))
    assert out["note"]["payout_totals"]["requests"] == 150 and out["note"]["payout_totals"]["paid"]["amount"] == 60000.0
    assert out["note"]["rows_total"] == 150 and len(out["data"]) == 100


def test_nothing_sensitive_reaches_any_output():
    for tool, args in TOOLS:
        text = run(tool, args)[1]
        for s in SECRETS:
            assert s not in text, (tool, s)


def test_odd_replies_never_raise():
    for body in ([], None, {"data": None}, {"data": {"x": 1}}, {"data": ["a", 3], "total": 2}, "text", {"data": [{"amount": {"a": 1}}]}):
        handler = lambda request, b=body: httpx.Response(200, json=b)  # noqa: E731
        for tool, args in TOOLS:
            assert isinstance(json.loads(invoke(tool, args, handler, CTX).content), dict), tool

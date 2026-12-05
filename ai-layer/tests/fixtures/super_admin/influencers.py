"""Made-up influencer admin routes for tests/test_super_admin_influencers.py. Today is 2026-12-04."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx

TODAY = date(2026, 12, 4)
SECRETS = ("9876543210", "ramesh@example.com", "ABCDE1234F", "123412341234", "HDFC0001234", "HDFC0001", "upi-secret", "UTR998877",
           "reviewer-secret", "12.9716", "Plot 7 Main Road", "http://docs/", "sig-secret", "1990-05-01", "wallet-secret", "user-secret",
           "560001", "metadata-secret")
STATUSES = ["active", "active", "inactive", "pending", "rejected"]
ONBOARDING = ["APPROVED", "APPROVED", "APPROVED", "PENDING", "REJECTED"]


def make_influencer(i: int) -> dict[str, Any]:
    return {"influencer_id": f"inf-{i}", "user_id": f"user-secret-{i}", "name": f"Influencer {i}", "email": f"i{i}@example.com", "mobile": f"98765{i:05d}",
            "status": STATUSES[i % 5], "onboarding_status": ONBOARDING[i % 5], "state": ["Karnataka", "Kerala"][i % 2], "city": f"City {i % 3}",
            "created_at": (TODAY - timedelta(days=2 * i)).isoformat() + "T08:00:00+00:00"}


INFLUENCERS = [make_influencer(i) for i in range(130)]
SUMMARY = {"total_influencers": 130, "active_influencers": 52, "total_payout_value": 12000.0, "pending_payout_value": 3000.0}

PROFILE = {
    "influencer_id": "inf-1", "user_id": "user-secret-1", "name": "Influencer 1", "email": "ramesh@example.com", "mobile": "9876543210",
    "status": "active", "onboarding_status": "PENDING", "onboarding_source": "self", "created_at": "2026-06-04T08:00:00+00:00", "gender": "Male",
    "date_of_birth": "1990-05-01", "address": "Plot 7 Main Road", "city": "Hosur", "state": "Karnataka", "pincode": "560001", "district": "Krishnagiri",
    "latitude": 12.9716, "longitude": 77.5, "kyc_status": "pending", "aadhar_number": "123412341234", "pan_number": "ABCDE1234F",
    "documents": {"aadhaar": {"number": "123412341234", "file_url": "http://docs/a", "status": "VERIFIED"},
                  "pan": {"number": "ABCDE1234F", "file_url": "http://docs/p", "status": "PENDING"}},
    "bank_facilities_data": [{"account_number": "HDFC0001234", "ifsc": "HDFC0001", "upi_id": "upi-secret", "status": "pending", "bank_name": "HDFC"}],
    "signature_image": "sig-secret", "working_area": "Hosur block", "farmers_supported_count": 40, "crops_dealt": ["Paddy", "Maize"],
    "languages_spoken": ["Kannada"], "linked_dealer": "Green Dealer", "status_last_changed_at": "2026-11-20T10:00:00+00:00"}

FINANCIALS = {
    "per_partner": [
        {"wallet_id": "wallet-secret-1", "partner_id": "P1", "partner_name": "Green Partner", "available_balance": 700.0, "pending_commission": 120.0,
         "payout_in_transit": 300.0, "total_settled": 400.0},
        {"wallet_id": "wallet-secret-2", "partner_id": "P2", "partner_name": "Blue Partner", "available_balance": 250.0, "pending_commission": 0,
         "payout_in_transit": 0, "total_settled": 0}],
    "ledger": [
        {"ledger_id": "l1", "wallet_id": "wallet-secret-1", "transaction_type_id": "WTT001", "reference_type": "COMMISSION", "reference_id": "r", "amount": 1000.0,
         "closing_balance": 1000.0, "remarks": "Commission credited", "transaction_date": "2026-10-01T10:00:00+00:00"},
        {"ledger_id": "l2", "wallet_id": "wallet-secret-2", "transaction_type_id": "WTT001", "reference_type": "COMMISSION", "reference_id": "r", "amount": 250.0,
         "closing_balance": 250.0, "remarks": "Commission, call 9876543210", "transaction_date": "2026-11-01T10:00:00+00:00"},
        {"ledger_id": "l3", "wallet_id": "wallet-secret-1", "transaction_type_id": "WTT001", "reference_type": "COMMISSION", "reference_id": "r", "amount": -100.0,
         "closing_balance": 900.0, "remarks": "Commission reversed - order cancelled", "transaction_date": "2026-11-05T10:00:00+00:00"},
        {"ledger_id": "l4", "wallet_id": "wallet-secret-1", "transaction_type_id": "WTT002", "reference_type": "PAYOUT", "reference_id": "r", "amount": 400.0,
         "closing_balance": 900.0, "remarks": "Payout requested", "transaction_date": "2026-11-10T10:00:00+00:00"},
        {"ledger_id": "l5", "wallet_id": "wallet-secret-1", "transaction_type_id": "WTT002", "reference_type": "PAYOUT", "reference_id": "r", "amount": 400.0,
         "closing_balance": 500.0, "remarks": "Payout settled", "transaction_date": "2026-11-20T10:00:00+00:00"}],
    "payouts": [
        {"payout_request_id": "pr1", "partner_id": "P1", "requested_amount": 400.0, "status_id": "SETTLED", "requested_at": "2026-11-10T10:00:00+00:00",
         "reviewed_by": "reviewer-secret", "reviewed_at": "2026-11-12T10:00:00+00:00", "settlement_reference": "UTR998877", "settled_at": "2026-11-20T10:00:00+00:00"},
        {"payout_request_id": "pr2", "partner_id": "P1", "requested_amount": 300.0, "status_id": "PENDING", "requested_at": "2026-12-01T10:00:00+00:00",
         "reviewed_by": None, "reviewed_at": None, "settlement_reference": None, "settled_at": None}]}

CAMPAIGNS = [
    {"campaign_id": "c1", "campaign_name": "Kharif push", "campaign_status": "ACTIVE", "partner_name": "Green Partner", "join_type": "Self-joined",
     "tier_name": "Silver", "commission_rate": 5, "order_count": 10, "total_order_value": 8000.0, "total_commission": 400.0, "pending_approval": 2, "approved": 7},
    {"campaign_id": "c2", "campaign_name": "Rabi", "campaign_status": "ENDED", "partner_name": "Blue Partner", "join_type": "Assigned",
     "tier_name": None, "commission_rate": None, "order_count": 0, "total_order_value": 0, "total_commission": 0, "pending_approval": 0, "approved": 0}]

CS = ["CS001", "CS002", "CS002", "CS003"]
ATTR = [{"attribution_id": f"a{i}", "order_id": f"o{i}", "order_number": f"SO{i:03d}", "order_status": "Delivered" if i % 4 else "Cancelled",
         "farmer_name": f"Farmer {i}", "campaign_id": "c1", "campaign_name": "Kharif push" if i % 2 else "Rabi", "influencer_id": "inf-1",
         "influencer_name": "Influencer 1", "referral_id": "ref-secret", "product_name": "Urea" if i % 3 else "DAP", "order_value": 100.0 * (i + 1),
         "commission_amount": 5.0 * (i + 1), "commission_status_id": CS[i % 4], "commission_status": "x",
         "created_at": (TODAY - timedelta(days=4 * i)).isoformat() + "T10:00:00+00:00"} for i in range(120)]

TRACKERS = [
    {"request_id": "pr2", "partner_name": "Green Partner", "available_earnings": 700.0, "payout_amount": 300.0, "request_date": "2026-12-01T10:00:00+00:00",
     "payment_method": "UPI", "status": "PENDING"},
    {"request_id": "prx", "partner_name": "Blue Partner", "available_earnings": 500.0, "payout_amount": 200.0, "request_date": "2026-11-24T10:00:00+00:00",
     "payment_method": "UPI", "status": "APPROVED"},
    {"request_id": "pr1", "partner_name": "Green Partner", "available_earnings": 1400.0, "payout_amount": 400.0, "request_date": "2026-11-10T10:00:00+00:00",
     "payment_method": "Bank Transfer", "status": "SETTLED"},
    {"request_id": "pr0", "partner_name": "Blue Partner", "available_earnings": 200.0, "payout_amount": 100.0, "request_date": "2026-10-10T10:00:00+00:00",
     "payment_method": "UPI", "status": "REJECTED"}]


def audit(i: int, action: str, old, new, day: str, who="Admin One", desc="x") -> dict[str, Any]:
    return {"log_id": f"log-{i}", "event_time": f"{day}T10:00:00+00:00", "actor_id": "actor-secret", "actor_type": "ADMIN", "actor_name": who, "action": action,
            "entity_type": "DOCUMENT", "entity_id": "ent-secret", "influencer_id": "inf-1", "old_value": old, "new_value": new, "description": desc,
            "event_metadata": {"ip": "metadata-secret"}}


AUDIT = [
    audit(5, "DOCUMENT_VERIFIED", {"doc_type": "aadhaar", "status": "PENDING"}, {"doc_type": "aadhaar", "status": "VERIFIED"}, "2026-11-20",
          desc="aadhaar document verified for 123412341234"),
    audit(4, "DOCUMENT_UPDATED", {"doc_type": "pan", "number": "ABCDE1234F", "status": "VERIFIED"}, {"doc_type": "pan", "number": "ABCDE9999Z", "status": "PENDING"},
          "2026-11-10"),
    audit(3, "BANK_ACCOUNT_ADDED", None, {"bank_account_id": "b1", "bank_name": "HDFC", "status": "PENDING", "account_number": "HDFC0001234"}, "2026-11-05"),
    audit(2, "DOCUMENT_UPLOADED", None, {"doc_type": "pan", "number": "ABCDE1234F"}, "2026-11-01"),
    audit(1, "INFLUENCER_CREATED", None, {"name": "Influencer 1", "mobile": "9876543210"}, "2026-10-20")]
ONBOARDING_TL = list(reversed(AUDIT)) + [audit(6, "ONBOARDING_APPROVED", {"status": "PENDING"}, {"status": "APPROVED"}, "2026-11-25", who="Admin Two")]
ONBOARDING_TL.sort(key=lambda r: r["event_time"])

TOP_EARNERS = [{"rank": 1, "influencer_id": "inf-1", "influencer_name": "Influencer 1", "total_payouts": 4, "total_commission_earned": 600.0},
               {"rank": 2, "influencer_id": "inf-2", "influencer_name": "Influencer 2", "total_payouts": 2, "total_commission_earned": 200.0}]
TOP_SALES = [{"rank": 1, "influencer_id": "inf-1", "influencer_name": "Influencer 1", "total_orders": 10, "total_sales_value": 8000.0, "total_commission_earned": 400.0},
             {"rank": 2, "influencer_id": "inf-2", "influencer_name": "Influencer 2", "total_orders": 0, "total_sales_value": 0, "total_commission_earned": 0}]
ALL_ORDERS = [{"order_id": f"oid-{i}", "created_date": (TODAY - timedelta(days=10 * i)).isoformat() + "T10:00:00+00:00", "farmer_name": f"Farmer {i}",
               "product_name": ["Urea", "DAP", "Seed"][i % 3], "quantity": i + 1, "pincode": "560001", "purchase_value": 100.0 * (i + 1),
               "commission_earned": 10.0 * (i + 1), "fulfilled_by": ["Green Dealer", "Blue Dealer"][i % 2],
               "order_status": ["Delivered", "Cancelled", "Processing"][i % 3]} for i in range(12)]
WALLET_TXNS = [
    {"ledger_id": "w1", "wallet_id": "wallet-secret", "influencer_id": "inf-1", "partner_id": "P1", "partner_name": "Green Partner", "transaction_type_id": "WTT001",
     "reference_type": "COMMISSION", "reference_id": "r", "amount": 500.0, "closing_balance": 500.0, "remarks": "Commission credited", "transaction_date": "2026-12-01T10:00:00+00:00",
     "created_at": "2026-12-01T10:00:00+00:00", "payment_type": "UPI", "order_id": "o1"},
    {"ledger_id": "w2", "wallet_id": "wallet-secret", "influencer_id": "inf-2", "partner_id": "P2", "partner_name": "Blue Partner", "transaction_type_id": "WTT001",
     "reference_type": "COMMISSION", "reference_id": "r", "amount": 300.0, "closing_balance": 300.0, "remarks": "Commission, call 9876543210",
     "transaction_date": "2026-11-15T10:00:00+00:00", "created_at": "2026-11-15T10:00:00+00:00", "payment_type": "UPI", "order_id": "o2"},
    {"ledger_id": "w3", "wallet_id": "wallet-secret", "influencer_id": "inf-1", "partner_id": "P1", "partner_name": "Green Partner", "transaction_type_id": "WTT001",
     "reference_type": "COMMISSION", "reference_id": "r", "amount": -50.0, "closing_balance": 450.0, "remarks": "Commission reversed", "transaction_date": "2026-11-20T10:00:00+00:00",
     "created_at": "2026-11-20T10:00:00+00:00", "payment_type": "UPI", "order_id": "o3"},
    {"ledger_id": "w4", "wallet_id": "wallet-secret", "influencer_id": "inf-1", "partner_id": "P1", "partner_name": "Green Partner", "transaction_type_id": "WTT002",
     "reference_type": "PAYOUT", "reference_id": "r", "amount": 200.0, "closing_balance": 250.0, "remarks": "Payout settled", "transaction_date": "2026-11-25T10:00:00+00:00",
     "created_at": "2026-11-25T10:00:00+00:00", "payment_type": "UPI", "order_id": None},
    {"ledger_id": "w5", "wallet_id": "wallet-secret", "influencer_id": "inf-1", "partner_id": "P1", "partner_name": "Green Partner", "transaction_type_id": "WTT002",
     "reference_type": "PAYOUT", "reference_id": "r", "amount": 200.0, "closing_balance": 450.0, "remarks": "Payout requested", "transaction_date": "2026-11-22T10:00:00+00:00",
     "created_at": "2026-11-22T10:00:00+00:00", "payment_type": "UPI", "order_id": None}]


def _page(rows, p):
    skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 20)), 200)
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def make_backend(influencers=None, fake_total=None):
    people = INFLUENCERS if influencers is None else influencers
    seen: list[dict[str, str]] = []

    def backend(request):
        path = request.url.path
        p = dict(request.url.params)
        seen.append({"path": path.split("/api/v1")[-1], **p})
        if path.endswith("/admin/influencers/summary"):
            return httpx.Response(200, json={"data": SUMMARY})
        if path.endswith("/admin/influencers"):
            out = list(people)
            if p.get("status"):
                out = [r for r in out if r["status"] == p["status"]]
            skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 20)), 200)
            return httpx.Response(200, json={"data": out[skip:skip + limit], "total": fake_total or len(out)})
        if path.endswith("/analytics/top-earners"):
            return _page(TOP_EARNERS, p)
        if path.endswith("/audit-logs"):
            return _page(AUDIT, p)
        if path.endswith("/profile"):
            return httpx.Response(200, json={"data": PROFILE})
        if path.endswith("/financials"):
            return httpx.Response(200, json={"data": FINANCIALS})
        if path.endswith("/campaigns"):
            return httpx.Response(200, json={"data": CAMPAIGNS})
        if path.endswith("/earning-trackers"):
            return httpx.Response(200, json={"data": TRACKERS})
        if path.endswith("/activity-timeline"):
            return _page(AUDIT, p)
        if path.endswith("/onboarding-timeline"):
            return httpx.Response(200, json={"data": ONBOARDING_TL})
        if "/admin/influencer-activity/" in path and path.endswith("/orders"):
            return _page(ATTR, p)
        if path.endswith("/analytics/top-influencers"):
            return _page(TOP_SALES, p)
        if path.endswith("/campaigns/admin/influencer-orders"):
            return httpx.Response(200, json={"data": ALL_ORDERS})
        if path.endswith("/wallet/admin/transactions"):
            return httpx.Response(200, json={"data": WALLET_TXNS})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend

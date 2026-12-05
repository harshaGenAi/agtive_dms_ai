"""Made-up influencer wallet routes (/wallet/my-*) for tests/test_influencer_wallet.py. Today is 2026-12-04."""
from __future__ import annotations

from typing import Any

import httpx

SECRETS = ("bank-secret", "UTR998877", "9876543210", "ramesh@example.com", "wallet-secret", "inf-secret", "reviewer-secret",
           "HDFC0001", "ABCDE1234F")
EARN, REDEEM = "WTT001", "WTT002"


def entry(n: int, partner: str, kind: str, amount: float, closing: float, day: str, remarks=None) -> dict[str, Any]:
    ttype, ref, text = {
        "commission": (EARN, "COMMISSION", "Commission credited"),
        "reversal": (EARN, "COMMISSION", "Commission reversed - order cancelled"),
        "requested": (REDEEM, "PAYOUT", "Payout requested"),
        "settled": (REDEEM, "PAYOUT", "Payout settled"),
    }[kind]
    return {"ledger_id": f"l-{n}", "wallet_id": "wallet-secret", "influencer_id": "inf-secret", "partner_id": partner,
            "partner_name": {"P1": "Green Partner", "P2": "Blue Partner"}[partner], "transaction_type_id": ttype, "reference_type": ref,
            "reference_id": "ref-1", "amount": amount, "closing_balance": closing, "remarks": remarks or text,
            "transaction_date": f"{day}T10:00:00+00:00", "created_at": f"{day}T10:00:00+00:00", "payment_type": "UPI",
            "order_id": f"o-{n}" if kind in ("commission", "reversal") else None}


# newest first, like the backend
LEDGER = [
    entry(8, "P1", "requested", 300.0, 700.0, "2026-12-02"),
    entry(7, "P2", "commission", 50.0, 250.0, "2026-12-01"),
    entry(6, "P1", "settled", 400.0, 1000.0, "2026-11-20"),
    entry(5, "P1", "requested", 400.0, 1400.0, "2026-11-15"),
    entry(4, "P1", "reversal", -100.0, 1400.0, "2026-11-10"),
    entry(3, "P1", "commission", 500.0, 1500.0, "2026-11-05"),
    entry(2, "P2", "commission", 200.0, 200.0, "2026-10-12"),
    entry(1, "P1", "commission", 1000.0, 1000.0, "2026-10-01"),
]

WALLETS = [
    {"wallet_id": "wallet-secret", "influencer_id": "inf-secret", "partner_id": "P1", "balance": 700.0, "updated_at": "2026-11-20T10:00:00+00:00"},
    {"wallet_id": "wallet-secret", "influencer_id": "inf-secret", "partner_id": "P2", "balance": "250.00", "updated_at": "2026-12-01T10:00:00+00:00"},
]

PAYOUTS = [
    {"payout_request_id": "pr-1", "wallet_id": "wallet-secret", "influencer_id": "inf-secret", "influencer_name": "Me", "partner_id": "P1",
     "partner_name": "Green Partner", "campaign_name": None, "bank_account_id": "bank-secret", "requested_amount": 400.0,
     "available_balance_at_request": 1400.0, "receivable_amount": 400.0, "status_id": "SETTLED", "requested_at": "2026-11-15T10:00:00+00:00",
     "reviewed_by": "reviewer-secret", "reviewed_at": "2026-11-17T10:00:00+00:00", "review_remarks": "Paid, call 9876543210 if issue",
     "settlement_reference": "UTR998877", "settled_at": "2026-11-20T10:00:00+00:00"},
    {"payout_request_id": "pr-2", "wallet_id": "wallet-secret", "influencer_id": "inf-secret", "influencer_name": "Me", "partner_id": "P1",
     "partner_name": "Green Partner", "campaign_name": None, "bank_account_id": "bank-secret", "requested_amount": 300.0,
     "available_balance_at_request": 700.0, "receivable_amount": 300.0, "status_id": "PENDING", "requested_at": "2026-12-02T10:00:00+00:00",
     "reviewed_by": None, "reviewed_at": None, "review_remarks": None, "settlement_reference": None, "settled_at": None},
    {"payout_request_id": "pr-3", "wallet_id": "wallet-secret", "influencer_id": "inf-secret", "influencer_name": "Me", "partner_id": "P2",
     "partner_name": "Blue Partner", "campaign_name": None, "bank_account_id": "bank-secret", "requested_amount": 100.0,
     "available_balance_at_request": 200.0, "receivable_amount": 100.0, "status_id": "REJECTED", "requested_at": "2026-10-20T10:00:00+00:00",
     "reviewed_by": "reviewer-secret", "reviewed_at": "2026-10-22T10:00:00+00:00", "review_remarks": "Below minimum, mail ramesh@example.com",
     "settlement_reference": None, "settled_at": None},
]


def make_backend(ledger=None, wallets=None, payouts=None):
    rows = LEDGER if ledger is None else ledger
    seen: list[dict[str, str]] = []

    def backend(request):
        seen.append({"path": request.url.path.split("/wallet")[-1], **dict(request.url.params)})
        path = request.url.path
        if path.endswith("/wallet/my-wallet-summary"):
            return httpx.Response(200, json={"data": {"available_balance": "950.00", "total_earnings": "1650.00", "total_withdrawn": 400,
                                                      "pending_payouts": 300.0}})
        if path.endswith("/wallet/my-wallets"):
            return httpx.Response(200, json={"data": WALLETS if wallets is None else wallets})
        if "/wallet/my-wallets/" in path:
            pid = path.rsplit("/", 1)[-1]
            hit = [w for w in WALLETS if w["partner_id"] == pid]
            return httpx.Response(200, json={"data": hit[0]}) if hit else httpx.Response(404, json={"detail": "No wallet found"})
        if path.endswith("/wallet/my-total-amount"):
            return httpx.Response(200, json={"data": {"influencer_id": "inf-secret", "total_amount": 400.0}})
        if path.endswith("/wallet/my-transactions"):
            p = request.url.params
            out = list(rows)
            if p.get("partner_name"):
                out = [r for r in out if p["partner_name"].lower() in r["partner_name"].lower()]
            if p.get("transaction_date"):
                out = [r for r in out if r["transaction_date"][:10] == p["transaction_date"]]
            skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 10)), 100)
            return httpx.Response(200, json={"data": out[skip:skip + limit], "total": len(out)})
        if "/wallet/my-transactions/" in path:
            return httpx.Response(200, json={"data": {
                "transaction_id": "l-3", "partner": "Green Partner", "transaction_date": "2026-11-05T10:00:00+00:00", "closing_balance": 1500.0,
                "remark": "Commission credited, contact ramesh@example.com", "order_id": "o-3", "total_order_commission_earned": 1400.0,
                "current_commission_tier": "Silver"}})
        if path.endswith("/wallet/my-payout-requests"):
            return httpx.Response(200, json={"data": PAYOUTS if payouts is None else payouts})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend

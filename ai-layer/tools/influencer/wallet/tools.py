"""Influencer earnings, wallet and payouts: campaign_service/wallet_router.py, the /wallet/my-* routes.

All use _influencer_svc (org_type INFLUENCER, influencer resolved from the caller's own user_id)
and filter by that influencer id; ledger detail is fetched by (ledger_id, own influencer id).

Privacy: every answer is rebuilt from a whitelist (influencer_wallet_metrics.py). A payout request's bank account id, the
settlement reference (a bank transfer reference), the reviewer's id and internal wallet ids are never returned, and the
partner's review remarks are masked for phone numbers, emails, PAN and GST.

Totals: the ledger route returns at most 100 entries a page, so get_influencer_wallet_totals reads every page inside the tool (up
to 20 pages of 100) and says when the cap is hit. The ledger has two "payout" entries for one payout (requested, then settled),
so each entry is typed (commission, commission_reversal, payout_requested, payout_settled) and only settled ones move the balance.

Not exposed: POST /wallet/payout-requests (write), and the partner and Super Admin wallet routes.
There is no influencer-side tier route in the backend (tier_router is partner-only), so the tier
is not available as a tool.
The fields left out, and why, are in tasks/2026-12-04/influencer-wallet-infwallet/.
"""
import asyncio
import json
from datetime import date
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Limit, Required, Skip, Text, call, influencer_tool, package_result
from tools.fpo.profile.metrics import _text
from tools.retailer.support.metrics import safe_scan
from tools.influencer.wallet import metrics as wm

ROLES = ("Influencer",)
DEFAULT_PAGE = 25
_LEDGER_RAW = ["ledger_id", "partner_id", "partner_name", "transaction_type_id", "reference_type", "amount", "closing_balance",
               "remarks", "transaction_date", "created_at", "order_id"]


async def _names(config: RunnableConfig) -> dict[str, str]:
    """partner_id -> partner name, from the payout requests and the newest ledger entries (the wallet routes carry only the id)."""
    payouts, ledger = await asyncio.gather(
        call(config, "/wallet/my-payout-requests", fields=["partner_id", "partner_name"]),
        call(config, "/wallet/my-transactions", dict(skip=0, limit=100), fields=["partner_id", "partner_name"]))
    names: dict[str, str] = {}
    for result in (payouts, ledger):
        try:
            body = json.loads(result[0])
        except (TypeError, ValueError, IndexError):
            continue
        data = body.get("data") if body.get("ok") else None
        for r in data if isinstance(data, list) else []:
            if isinstance(r, dict) and _text(r.get("partner_id")) and _text(r.get("partner_name")):
                names[_text(r["partner_id"])] = _text(r["partner_name"])
    return names


def _day(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_summary(config: RunnableConfig):
    """Returns the influencer's wallet card summed over all partners: available_balance, total_earnings (net of commissions reversed for cancelled orders), total_withdrawn and pending_payouts (requests waiting for review). Already worked out: balance_after_pending_payouts and withdrawn_pct_of_earnings. Use for "how much have I earned" or "what is my balance". For each partner use list_influencer_partner_wallets; for earnings in a period use get_influencer_wallet_totals."""
    return await call(config, "/wallet/my-wallet-summary", fields=wm.SUMMARY_FIELDS, enrich=wm.add_summary_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_partner_wallets(config: RunnableConfig):
    """Lists the influencer's wallet balance with each partner: partner name and id, balance, when it was last updated and days since. The note has wallet_totals: partners, total_balance, partners_with_balance and the largest balance. Use for "how much does each partner owe me". For the combined total use get_influencer_wallet_summary; for one partner use get_influencer_partner_wallet."""
    return await call(config, "/wallet/my-wallets", fields=wm.WALLET_FIELDS, enrich=wm.make_wallets_enrich(await _names(config)))


@influencer_tool(roles=ROLES)
async def get_influencer_partner_wallet(
    config: RunnableConfig, partner_id: Required("Partner id as shown in list_influencer_partner_wallets"),
):
    """Returns the influencer's wallet balance with one partner: partner name and id, balance, when it was last updated and days since. Needs the partner id from list_influencer_partner_wallets. Use for "my balance with this partner". For all partners use list_influencer_partner_wallets."""
    return await call(config, "/wallet/my-wallets/{partner_id}", dict(partner_id=partner_id), fields=wm.WALLET_FIELDS,
                      enrich=wm.make_wallet_enrich(await _names(config)), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_total_paid_out(config: RunnableConfig):
    """Returns total_paid_out: the total amount ever paid out to the influencer across all partners, as one number. Use for "how much has been paid to me so far". For payout requests and their status use list_influencer_payout_requests."""
    return await call(config, "/wallet/my-total-amount", fields=wm.TOTAL_FIELDS, enrich=wm.add_total_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_wallet_transactions(
    config: RunnableConfig,
    search: Text("Ledger id or partner name") = None,
    partner_name: Text("Partner name") = None,
    transaction_date: Text("Exact date, YYYY-MM-DD") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the influencer's own wallet ledger, newest first, 25 entries unless you pass a limit (at most 100), with the total. Each entry has ledger_id, partner, entry_type (commission, commission_reversal for a cancelled order, payout_requested which does not change the balance, payout_settled which does), amount, balance_effect (the signed change to the balance), closing_balance, remarks, date and order_id. The note has this page's totals. Filter by search, partner or one exact date. Use for "show my transactions". For totals over a period or by month or partner use get_influencer_wallet_totals; for one entry's detail use get_influencer_wallet_transaction."""
    return await call(config, "/wallet/my-transactions", dict(
        search=search, partner_name=partner_name, transaction_date=transaction_date, skip=skip, limit=limit or DEFAULT_PAGE),
        fields=wm.LEDGER_FIELDS, enrich=wm.add_ledger_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    partner_name: Text("Only this partner's entries") = None,
):
    """Totals over ALL the influencer's wallet ledger entries in a period (not one page): commission_earned, commission_reversed (cancelled orders), net_commission, payouts_paid (money actually paid out), payout_requests (asked for, not a balance change), net_balance_change, the number of commission credits and the average, by month and by partner, the five biggest credits, the dates of the last credit and last payout and the closing balance at the end of the period. Use for "how much did I earn last month", "which partner paid me most" or "when was I last paid". Without dates it covers the whole ledger. If note.scan.complete is false only the newest entries were read and the figures are partial."""
    start, end = _day(date_from), _day(date_to)
    ignored = [n for n, given, ok in (("date_from", date_from, start), ("date_to", date_to, end)) if given and not ok]
    scan, failure = await safe_scan(config, "/wallet/my-transactions", dict(partner_name=partner_name), fields=_LEDGER_RAW)
    if failure:
        return failure
    rows = [wm.ledger_row(r) for r in scan.rows if isinstance(r, dict)]
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, partner_name=partner_name).items() if v},
                            **wm.summarise_ledger(rows, start, end)}
    return package_result({"data": data}, scan.source, record=True, note={
        **({"ignored": f"{' and '.join(ignored)} not read: dates must be YYYY-MM-DD"} if ignored else {}),
        "scan": {"entries_read": len(scan.rows), "entries_matching": scan.total, "complete": scan.complete,
                 **({} if scan.complete else {"warning": f"only the newest {len(scan.rows)} of {scan.total} entries were read, "
                                                         "so the figures are partial"})}})


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_transaction(
    config: RunnableConfig, ledger_id: Required("Ledger id (UUID) from list_influencer_wallet_transactions"),
):
    """Returns one wallet transaction of the influencer: partner, date, closing balance, remark, order id, lifetime_commission_with_partner (everything earned under that partner so far, not the commission of this order) and the current commission tier. Needs the ledger id from list_influencer_wallet_transactions."""
    return await call(config, "/wallet/my-transactions/{ledger_id}", dict(ledger_id=ledger_id), fields=wm.DETAIL_FIELDS,
                      enrich=wm.add_detail_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_payout_requests(config: RunnableConfig):
    """Lists the influencer's own payout (withdrawal) requests with partner, requested amount, status (Pending review, Approved not yet paid, Rejected, Paid), the dates requested, reviewed and paid, the review remarks and days_waiting for those still open. The note has payout_totals over every request: counts and amounts pending, approved_not_paid, paid and rejected, still_to_receive and the oldest wait. No bank details. Use for "was my payout approved", "pending withdrawals" or "how long has my payout been waiting". For money already paid use get_influencer_total_paid_out."""
    return await call(config, "/wallet/my-payout-requests", fields=wm.PAYOUT_FIELDS, enrich=wm.add_payout_figures)

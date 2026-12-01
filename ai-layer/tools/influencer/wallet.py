"""Influencer earnings, wallet and payouts: campaign_service/wallet_router.py, the /wallet/my-* routes.

All use _influencer_svc (org_type INFLUENCER, influencer resolved from the caller's own user_id)
and filter by that influencer id; ledger detail is fetched by (ledger_id, own influencer id).

Not exposed: POST /wallet/payout-requests (write), and the partner and Super Admin wallet routes.
There is no influencer-side tier route in the backend (tier_router is partner-only), so the tier
is not available as a tool.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_summary(config: RunnableConfig):
    """Returns the influencer's wallet card summed over all partners: available balance, total earnings, total withdrawn and payouts pending review. Use for "how much have I earned" or "what is my balance". For each partner use list_influencer_partner_wallets."""
    return await call(config, "/wallet/my-wallet-summary")


@influencer_tool(roles=ROLES)
async def list_influencer_partner_wallets(config: RunnableConfig):
    """Lists the influencer's wallet balance with each partner, with the last update time. Use for "how much does each partner owe me". For the combined total use get_influencer_wallet_summary; for one partner use get_influencer_partner_wallet."""
    return await call(config, "/wallet/my-wallets")


@influencer_tool(roles=ROLES)
async def get_influencer_partner_wallet(
    config: RunnableConfig, partner_id: Required("Partner id as shown in list_influencer_partner_wallets"),
):
    """Returns the influencer's wallet balance with one partner and when it was last updated. Needs the partner id from list_influencer_partner_wallets. Use for "my balance with this partner". For all partners use list_influencer_partner_wallets."""
    return await call(config, "/wallet/my-wallets/{partner_id}", dict(partner_id=partner_id))


@influencer_tool(roles=ROLES)
async def get_influencer_total_paid_out(config: RunnableConfig):
    """Returns the total amount ever paid out to the influencer across all partners, as one number. Use for "how much has been paid to me so far". For payout requests and their status use list_influencer_payout_requests."""
    return await call(config, "/wallet/my-total-amount")


@influencer_tool(roles=ROLES)
async def list_influencer_wallet_transactions(
    config: RunnableConfig,
    search: Text("Ledger id or partner name") = None,
    partner_name: Text("Partner name") = None,
    transaction_date: Text("Exact date, YYYY-MM-DD") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the influencer's own wallet ledger: every commission credit and payout debit with partner, amount, closing balance and date. Use for "show my transactions". Filter by search, partner or date. For one entry's detail use get_influencer_wallet_transaction."""
    return await call(config, "/wallet/my-transactions", dict(
            search=search, partner_name=partner_name, transaction_date=transaction_date, skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_transaction(
    config: RunnableConfig, ledger_id: Required("Ledger id (UUID) from list_influencer_wallet_transactions"),
):
    """Returns one wallet transaction of the influencer: partner, date, closing balance, remark, order id, total commission earned on the order and the current commission tier. Needs the ledger id from list_influencer_wallet_transactions."""
    return await call(config, "/wallet/my-transactions/{ledger_id}", dict(ledger_id=ledger_id))


@influencer_tool(roles=ROLES)
async def list_influencer_payout_requests(config: RunnableConfig):
    """Lists the influencer's own payout (withdrawal) requests with partner, campaign, requested amount, status and review remarks. Use for "was my payout approved" or "pending withdrawals". For money already paid use get_influencer_total_paid_out."""
    return await call(config, "/wallet/my-payout-requests")

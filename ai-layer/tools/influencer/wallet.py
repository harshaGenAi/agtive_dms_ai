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
    """The influencer's wallet card: available balance, total earnings, total withdrawn and payouts
    pending review, summed over all partners."""
    return await call(config, "/wallet/my-wallet-summary")


@influencer_tool(roles=ROLES)
async def list_influencer_partner_wallets(config: RunnableConfig):
    """The influencer's wallet balance with each partner."""
    return await call(config, "/wallet/my-wallets")


@influencer_tool(roles=ROLES)
async def get_influencer_partner_wallet(
    config: RunnableConfig, partner_id: Required("Partner id as shown in list_influencer_partner_wallets"),
):
    """The influencer's wallet balance with one partner. Needs the partner id."""
    return await call(config, "/wallet/my-wallets/{partner_id}", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_total_paid_out(config: RunnableConfig):
    """The total amount ever paid out to the influencer, across all partners."""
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
    """The influencer's own wallet ledger: every commission credit and payout debit with closing balance."""
    return await call(config, "/wallet/my-transactions", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_wallet_transaction(
    config: RunnableConfig, ledger_id: Required("Ledger id (UUID) from list_influencer_wallet_transactions"),
):
    """One wallet transaction of the influencer with partner, tier and totals. Needs the ledger id."""
    return await call(config, "/wallet/my-transactions/{ledger_id}", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_payout_requests(config: RunnableConfig):
    """The influencer's own payout request history with status, amount and review remarks."""
    return await call(config, "/wallet/my-payout-requests")

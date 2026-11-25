"""Dealer network (DLR008): dealer_service/router.py.

NOT used here: GET /dealers/ and GET /dealers/{id}. For any caller that is not a Partner they
are unscoped and return PAN, Aadhaar and bank details of every dealer (doc 12 finding 1).
The tools below take the dealer's own id from the login instead.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR008")
async def list_my_sub_dealers(
    config: RunnableConfig,
    network_type: Choice("Which child tier to list (default Sub-Dealer)", "Sub-Dealer", "Retailer") = None,
    search: Text("Name or code") = None,
    status: Choice("Onboarding status", "pending", "approved", "rejected") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The sub-dealers or retailers under this dealer, with counts by status. Use for "how many
    sub-dealers do I have" or "which are still pending approval"."""
    return await call(config, "/dealers/sub-dealer-summary", locals(), context_query={"parent_dealer_id": "org_id"})


@dealer_tool(module="DLR008")
async def get_my_network_summary(config: RunnableConfig):
    """Counts of the dealer's own network (sub-dealers and retailers) by status."""
    return await call(config, "/dealers/{org_id}/network-summary")


@dealer_tool(module="DLR008")
async def list_my_sub_dealer_requests(config: RunnableConfig):
    """Sub-dealer onboarding and parent-mapping requests waiting on this dealer."""
    return await call(config, "/dealers/{org_id}/sub-dealer-requests")

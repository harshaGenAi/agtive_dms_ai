"""Sub-Dealer network (SDL004): dealer_service/router.py. A sub-dealer's network is its retailers.

Roles: no role check on these GET routes, so both Sub-Dealer roles are listed.

NOT used here: GET /dealers/ and GET /dealers/{id}. For any caller that is not a Partner they are
unscoped or take a caller-supplied id (dealer_service/router.py:596, :977) and return PAN, Aadhaar
and bank details. /dealers/sub-dealer-summary and /{id}/network-summary only check that you are
logged in (router.py:880, :1359) and take any parent id, so the id comes from the login.

Not exposed: create/update/bulk-upload/credit-limit/status routes (writes); /dealers/audit-logs;
/{id}/mapping*, /{id}/entity-product-mapping (caller-supplied child id; mapping is a write flow);
/dealers/{id}/sub-dealer-requests (public-registration requests addressed to a dealer, always empty
for a sub-dealer); /network-users, /network-map/* and /partner/* (partner-wide); /export (download).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL004", roles=BOTH)
async def list_my_retailers(
    config: RunnableConfig,
    search: Text("Name, code, mobile or email") = None,
    status: Choice("Onboarding status", "pending", "approved", "rejected") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The retailers under this sub-dealer with name, code and status, plus counts by status (total,
    pending, active, inactive, rejected). Use for "how many retailers do I have" or "which are still
    pending". Search by name, code, mobile or email. For top retailers use
    get_sub_dealer_network_summary."""
    args = dict(search=search, status=status, skip=skip, limit=limit,
                network_type="Retailer")  # a sub-dealer's children are always retailers
    return await call(config, "/dealers/sub-dealer-summary", args, context_query={"parent_dealer_id": "org_id"})


@sub_dealer_tool(module="SDL004", roles=BOTH)
async def get_sub_dealer_network_summary(config: RunnableConfig):
    """Counts of the sub-dealer's own network (retailers) by status, and its top retailers. Use for
    "how big is my network" or "who are my top retailers". To list or search retailers by name use
    list_my_retailers."""
    return await call(config, "/dealers/{org_id}/network-summary")

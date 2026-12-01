"""Sub-Dealer onboarding (SDL007): dealer_service/approval_router.py, parent_mapping_router.py.

Roles: retailer onboarding requests are for "Sub-Dealer Admin" only (approval_router.py:80-84 rejects
every other role). The own-onboarding progress and own parent-mapping requests have no role check.

Not exposed: approve/reject/submit/resubmit and the mapping approve/reject routes (writes);
/dealer/approvals/pending, /list, /sla-dashboard, /config (partner workflow screens) and
/dealer/approvals/{request_id} (caller-supplied request id, no ownership check, approval_router.py:
180); registration document upload/view routes (binary); public registration routes.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Skip, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
ADMIN = ("Sub-Dealer Admin",)


@sub_dealer_tool(module="SDL007", roles=ADMIN)
async def list_sub_dealer_retailer_onboarding_requests(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """Retailer onboarding requests waiting under this sub-dealer's own account, with retailer name,
    code and approval step. Use for "which retailers are waiting for approval". For the sub-dealer's
    own onboarding use get_sub_dealer_onboarding_progress."""
    return await call(config, "/dealer/approvals/parent-pending", dict(skip=skip, limit=limit))


@sub_dealer_tool(module="SDL007", roles=BOTH)
async def get_sub_dealer_onboarding_progress(config: RunnableConfig):
    """The sub-dealer's own onboarding approval progress: each approval step, who approved it, the
    documents and what is still pending. The dealer id comes from the login. Use for "where is my
    onboarding". For retailers' requests use list_sub_dealer_retailer_onboarding_requests."""
    return await call(config, "/dealer/approvals/by-dealer/{org_id}/workflow-detail")


@sub_dealer_tool(module="SDL007", roles=BOTH)
async def list_sub_dealer_parent_mapping_requests(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """The requests this sub-dealer made to be mapped to an additional parent dealer, with the parent
    name and status (pending, approved, rejected). Use for "did my request to add another dealer get
    approved"."""
    return await call(config, "/dealer/parent-mapping-requests/me", dict(skip=skip, limit=limit))

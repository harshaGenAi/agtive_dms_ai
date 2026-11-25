"""Dealer onboarding requests (PRT007): dealer_service/approval_router.py GET /dealer/approvals/list.
For a PARTNER caller the backend forces partner_id to the caller's own org_id (approval_router.py:120-121),
so the queue only ever shows the partner's own network.

Not exposed: GET /dealer/approvals/{request_id}, /{request_id}/workflow-detail, /{request_id}/history,
/{request_id}/rejection-detail and /by-dealer/{dealer_id}/workflow-detail (login-only, caller-supplied id,
no ownership check: approval_router.py:130-137, 180+, 337-364); /pending, /sla-dashboard and /config take
a caller-supplied partner_id (approval_router.py:55-66, 140-158); /parent-pending is Dealer-only.
GET /partners/{partner_id}/documents has no ownership check (partner_service/router.py:218) and
/partners/{partner_id}/profile returns the user's own record for partner staff, not onboarding status.
Loyalty and Tasks: see the report; nothing safe to expose.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Num, Skip, Text, call, partner_tool


@partner_tool(module="PRT007")
async def list_dealer_onboarding_requests(
    config: RunnableConfig,
    tab: Choice("Queue: under_review = still in the approval workflow, rejected = turned down", "under_review", "rejected"),
    search: Text("Dealer name or request id") = None,
    partner_type: Text("Network type filter, for example Dealer, Sub-Dealer or Retailer") = None,
    month: Num("Month 1 to 12", ge=1, le=12) = None,
    year: Num("Year, for example 2026", ge=2000, le=2100) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The partner's dealer, sub-dealer and retailer onboarding requests by approval stage: which
    applications are under review or rejected. Use for "which dealers are waiting for onboarding
    approval" or "which applications were rejected"."""
    return await call(config, "/dealer/approvals/list", locals())

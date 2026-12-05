"""Dealer onboarding requests (PRT007): dealer_service/approval_router.py GET /dealer/approvals/list.
For a PARTNER caller the backend forces partner_id to the caller's own org_id (approval_router.py:120-121),
so the queue only ever shows the partner's own network.

The tool keeps the request, the dealer's name, code, tier and territory, and works out how far each request has got and how
long it has waited (see network_metrics.py). The dealer's email, which the backend puts on every row, is not returned. The
fields left out are listed in tasks/2026-12-01/partner-dealer-network-prt007/.

Not exposed: GET /dealer/approvals/{request_id}, /{request_id}/workflow-detail, /{request_id}/history,
/{request_id}/rejection-detail and /by-dealer/{dealer_id}/workflow-detail (login-only, caller-supplied id,
no ownership check: approval_router.py:130-137, 180+, 337-364); /pending, /sla-dashboard and /config take
a caller-supplied partner_id (approval_router.py:55-66, 140-158); /parent-pending is Dealer-only.
GET /partners/{partner_id}/documents has no ownership check (partner_service/router.py:218) and
/partners/{partner_id}/profile returns the user's own record for partner staff, not onboarding status.
Loyalty and Tasks: see the report; nothing safe to expose.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Num, Skip, Text, call, partner_tool
from tools.partner.network.metrics import ONBOARDING_FIELDS, add_onboarding_figures

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10.
DEFAULT_PAGE = 25


@partner_tool(module="PRT007")
async def list_dealer_onboarding_requests(
    config: RunnableConfig,
    tab: Choice("Queue: under_review = still in the approval workflow, rejected = turned down", "under_review", "rejected"),
    search: Text("Dealer name or request id") = None,
    partner_type: Text("Network type filter, for example Dealer, Sub-Dealer or Retailer") = None,
    month: Num("Month 1 to 12", ge=1, le=12) = None,
    year: Num("Year, for example 2026", ge=2000, le=2100) = None,
    sort_by: Choice("Sort column", "dealer_name", "partner_type", "requested_date", "rejected_date", "status") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the partner's dealer, sub-dealer and retailer onboarding requests by approval stage (newest first, 25 unless
    you pass a limit, at most 100, with the total): tab under_review for applications still in the approval workflow,
    rejected for turned-down ones. Each has the dealer's name and code, tier, territory and the date it was requested,
    plus steps_done, steps_total, current_step and progress_pct, days_waiting (under review) or days_since_rejected and
    onboard_type (rejected). The dealer's email is not returned. The note has page_totals (requests, by tier, longest and
    average wait) for this page only. Use for "which dealers are waiting for onboarding approval" or "which request has
    waited longest" (sort_by requested_date, sort_dir asc). For approved dealers use list_dealers."""
    return await call(config, "/dealer/approvals/list", dict(
            tab=tab, search=search, partner_type=partner_type, month=month, year=year, sort_by=sort_by, sort_dir=sort_dir,
            skip=skip, limit=limit or DEFAULT_PAGE), fields=ONBOARDING_FIELDS, enrich=add_onboarding_figures)

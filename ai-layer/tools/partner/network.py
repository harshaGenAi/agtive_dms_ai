"""Partner network (PRT007): dealer_service/router.py. GET /dealers/ is scoped to the partner.

Also scoped to the partner: /dealers/audit-logs (entity ownership), /dealers/network-users (partner
only) and /dealers/network-map/* (forced to the caller's own partner_id).

Not exposed: GET /dealers/{id} and the dealer performance, indents, network-summary and
sub-dealer-requests routes. They need only a login and return PAN, Aadhaar and bank data (doc 12).
Also left out: /dealers/sub-dealer-summary and /dealers/{id}/* (caller-supplied dealer id, no
ownership check), /dealers/applications and /dealers/territories (no partner filter, they list every
partner's dealers or territories), /dealers/linkable (lists dealers of other partners),
/dealers/license-types (onboarding form dropdown), /dealers/export and /bulk-upload/template
(files), /dealers/{id}/partner-mappings and the mapping, catalog and product-mapping routes
(per-dealer ids or catalog data that belongs to the catalog module).
Backend gaps: network-users and network-map return FPO, Farmer and Influencer rows platform-wide
(repository.py list_partner_network_users, network_map_repository.py fetch_fpo_rows), so the tools
below force the tier to Dealer, Sub-Dealer or Retailer.
"""
from typing import Annotated, Literal

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from .._base import Choice, DateFrom, DateTo, Flag, Limit, Skip, SortDir, Text, call, partner_tool

NetworkTier = Annotated[
    Literal["Dealer", "Sub-Dealer", "Retailer"],
    Field(description="Tier in the partner's network"),
]


@partner_tool(module="PRT007")
async def list_dealers(
    config: RunnableConfig,
    search: Text("Dealer name, code or contact") = None,
    status: Choice("Dealer status", "pending", "active", "inactive", "rejected") = None,
    network_type: Choice("Tier in the network", "Dealer", "Sub-Dealer", "Retailer") = None,
    territory: Text("Territory name") = None,
    unassigned: Flag("true = only dealers with no territory") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "name", "dealer_type", "status", "primary_contact_name", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealers, sub-dealers and retailers in the partner's network with status,
    territory and onboarding date. Use for network size, pending or inactive dealers, or
    dealers with no territory."""
    return await call(config, "/dealers/", locals())


@partner_tool(module="PRT007")
async def get_network_summary(config: RunnableConfig):
    """Counts of the partner's own network (dealers, sub-dealers, retailers) by status."""
    return await call(config, "/dealers/partner/{org_id}/summary")


@partner_tool(module="PRT007")
async def get_network_state_distribution(
    config: RunnableConfig,
    network_type: NetworkTier,
    onboarding_status: Choice("Onboarding status, default approved", "approved", "pending", "rejected", "inactive", "all") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """State-wise count of the partner's own dealers, sub-dealers or retailers (the network
    heatmap). Use for "which states is my network in" or "how many dealers in each state".
    Pick one tier; ask which if the user did not say."""
    return await call(config, "/dealers/network-map/state-distribution", locals())


@partner_tool(module="PRT007")
async def list_network_entities_in_state(
    config: RunnableConfig,
    state_id: Text("State id from get_network_state_distribution, for example STA-001"),
    network_type: NetworkTier,
    onboarding_status: Choice("Onboarding status, default approved", "approved", "pending", "rejected", "inactive", "all") = None,
    search: Text("Entity name or code") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's own dealers, sub-dealers or retailers onboarded in one state, with
    city, territory, contact and onboarding date. Needs the state id from
    get_network_state_distribution."""
    return await call(config, "/dealers/network-map/entities", locals())


@partner_tool(module="PRT007")
async def list_network_users(
    config: RunnableConfig,
    network_type: NetworkTier,
    search: Text("Name, email, mobile, dealer name or dealer code") = None,
):
    """Active portal login users of the partner's own dealers, sub-dealers or retailers (name,
    email, mobile, role, dealer). Use for "who can log in for dealer X"."""
    return await call(config, "/dealers/network-users", locals())


@partner_tool(module="PRT007")
async def list_dealer_audit_logs(
    config: RunnableConfig,
    action: Choice("Action", "CREATE", "UPDATE", "ACTIVATE", "DEACTIVATE", "RESTORE", "DELETE", "SUBMIT",
                   "APPROVE", "REJECT", "RETURN", "RESUBMIT", "OVERRIDE") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of onboarding, approval and changes for the partner's own network of dealers,
    sub-dealers and retailers (who did what, when). Use for "who approved dealer X" or
    "what changed in my network this week"."""
    return await call(config, "/dealers/audit-logs", locals())

"""Sub-Dealer network (SDL004): dealer_service/router.py. A sub-dealer's network is its retailers.

Roles: no role check on these GET routes, so both Sub-Dealer roles are listed.

Every tool keeps only the fields a question needs and adds worked-out ones (sub_dealer_network_metrics.py, which reuses the
dealer's network arithmetic). The retailer's mobile and email, and the onboarding request ids, do not reach the model. The fields
left out, and why, are listed in tasks/2026-12-04/sub_dealer-network-sdl004/.

NOT used here: GET /dealers/ and GET /dealers/{id}. For any caller that is not a Partner they are unscoped or take a
caller-supplied id (dealer_service/router.py:596, :977) and return PAN, Aadhaar and bank details. /dealers/sub-dealer-summary and
/{id}/network-summary only check that you are logged in (router.py:1038, :1589) and take any parent id, so the id comes from the
login, never from the model.

Not exposed: create/update/bulk-upload/credit-limit/status routes (writes); /dealers/audit-logs; /{id}/mapping*,
/{id}/entity-product-mapping (caller-supplied child id; mapping is a write flow); /dealers/{id}/sub-dealer-requests (requests
addressed to a dealer, always empty for a sub-dealer); /network-users, /network-map/* and /partner/* (partner-wide); /export
(download).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Num, Skip, Text, call, package_result, sub_dealer_tool
from tools.dealer.network.totals import read_pages
from tools.sub_dealer.network import metrics as nm

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_PAGE = 25
_SUMMARY = "/dealers/sub-dealer-summary"
_CTX = {"parent_dealer_id": "org_id"}
_TIER = "Retailer"       # a sub-dealer's children are always retailers


@sub_dealer_tool(module="SDL004", roles=BOTH)
async def list_my_retailers(
    config: RunnableConfig,
    search: Text("Name or code") = None,
    status: Choice("Display status: active, inactive, pending (still in onboarding), rejected, or live (active or inactive)",
                   "active", "inactive", "pending", "rejected", "live") = None,
    territory: Text("Only retailers in this territory (part of the name)") = None,
    pending_over_days: Num("Only pending retailers waiting for more than this many days", ge=0) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The retailers directly under this sub-dealer, one page (newest submission first, 25 unless you pass a limit, at most 100,
    with the total), each with code, name, contact name, territory, status (Active, Inactive, Rejected or Pending), submitted and
    created dates and worked-out figures: days_since_onboarded, days_pending (how long a pending retailer has waited) and
    has_territory. data.counts has the totals by status for the search (total, pending, active, inactive, rejected), whatever the
    status filter. The note has page_totals for this page only. territory and pending_over_days make the tool read every retailer
    and filter here, so the total is exact. Use for "how many retailers do I have", "which are still pending approval" or
    "retailers in Nashik". For the whole-network picture use get_sub_dealer_network_totals; for the top retailers by purchases use
    get_sub_dealer_network_summary."""
    base = dict(network_type=_TIER, search=search, status=status)
    if territory or pending_over_days is not None:
        pages, failure = await read_pages(config, _SUMMARY, base, "rows", nm.CHILD_SCAN_FIELDS, _CTX)
        if failure:
            return failure
        kept = [r for r in pages.rows if nm.child_matches(r, territory, pending_over_days)]
        first = skip or 0
        payload = {"data": {**pages.extra, "rows": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}}
        return package_result(payload, pages.source, nm.CHILD_LIST_FIELDS, nm.add_child_list_figures,
                              note=pages.note("retailers"))
    return await call(config, _SUMMARY, dict(**base, skip=skip, limit=limit or DEFAULT_PAGE), context_query=_CTX,
                      fields=nm.CHILD_LIST_FIELDS, enrich=nm.add_child_list_figures)


@sub_dealer_tool(module="SDL004", roles=BOTH)
async def get_sub_dealer_network_summary(config: RunnableConfig):
    """The count of the sub-dealer's own retailers (every status, so pending and rejected ones are in it) and the five top
    retailers by purchases, each with rank, sales_volume, growth_pct (this month against last) and share_of_top_pct, plus
    top_sales_total. Use for "how big is my network" or "who are my best retailers". For the list of retailers use
    list_my_retailers; for counts by status and territory use get_sub_dealer_network_totals."""
    return await call(config, "/dealers/{org_id}/network-summary", fields=nm.SUMMARY_FIELDS, enrich=nm.add_summary_figures,
                      record=True)


@sub_dealer_tool(module="SDL004", roles=BOTH)
async def get_sub_dealer_network_totals(config: RunnableConfig):
    """Totals over the sub-dealer's whole retailer network, read from every retailer (not one page): retailers by status
    (Active, Inactive, Pending, Rejected), with and without a territory and by territory, new retailers in the last 30 and 90
    days and by month, and pending ones (how many, how many for over 30 days, the longest wait and the five oldest). Use for "how
    is my network doing", "how many retailers are pending" or "which territories have most retailers". For the retailers
    themselves use list_my_retailers; for the top retailers by purchases use get_sub_dealer_network_summary."""
    pages, failure = await read_pages(config, _SUMMARY, dict(network_type=_TIER), "rows", nm.CHILD_SCAN_FIELDS, _CTX)
    if failure:
        return failure
    data = {"network": nm.summarise_children(pages.rows), "counts_from_backend": pages.extra.get("counts")}
    return package_result({"data": data}, pages.source, record=True, note=pages.note("retailers"))

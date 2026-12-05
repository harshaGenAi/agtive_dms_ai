"""Dealer network (DLR008): dealer_service/router.py.

NOT used here: GET /dealers/ and GET /dealers/{id}. For any caller that is not a Partner they
are unscoped and return PAN, Aadhaar and bank details of every dealer (doc 12 finding 1).
The tools below take the dealer's own id from the login instead.

Every tool keeps only the fields a question needs and adds worked-out ones (dealer_network_metrics.py). The child's
mobile and email, and the ids of onboarding requests, do not reach the model. The fields left out, and why, are listed in
tasks/2026-12-01/dealer-network-dlr008/.

Not exposed: the dealer detail, performance, product-stats and indents routes (they take a caller-supplied dealer id and
return the full dealer record), the territory counts and the writes (create a child, approve or reject).
"""
import json

from langchain_core.runnables import RunnableConfig

from app.core.trimmer import _project

from tools._base import Choice, Flag, Limit, Num, Skip, Text, call, dealer_tool, package_result
from tools.dealer.network.metrics import (CHILD_ID_LIST_FIELDS, CHILD_SCAN_FIELDS, REQUEST_KEPT, REQUEST_LIST_FIELDS,
                                      SUMMARY_FIELDS, add_child_list_figures, add_request_flags, add_request_list_figures,
                                      add_summary_figures, child_matches, summarise_children, summarise_requests)
from tools.dealer.network.totals import read_pages
from tools.partner.orders.metrics import _today

DEFAULT_PAGE = 25
_TIERS = {"both": "Sub-Dealer,Retailer"}
_SUMMARY = "/dealers/sub-dealer-summary"


@dealer_tool(module="DLR008")
async def list_my_sub_dealers(
    config: RunnableConfig,
    network_type: Choice("Which child tier to list (default Sub-Dealer); both = sub-dealers and the retailers that report "
                         "straight to the dealer", "Sub-Dealer", "Retailer", "both") = None,
    search: Text("Name or code") = None,
    status: Choice("Display status: active, inactive, pending (still in onboarding), rejected, or live (active or inactive)",
                   "active", "inactive", "pending", "rejected", "live") = None,
    territory: Text("Only children in this territory (part of the name)") = None,
    pending_over_days: Num("Only pending children waiting for more than this many days", ge=0) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The sub-dealers or retailers directly under this dealer, one page (newest submission first, 25 unless you pass a
    limit, at most 100, with the total), each with code, name, tier, contact name, territory, status (Active, Inactive,
    Rejected or Pending), submitted and created dates and worked-out figures: days_since_onboarded, days_pending
    (how long a pending child has waited) and has_territory. data.counts has the totals by status for the search (total,
    pending, active, inactive, rejected), whatever the status filter. The note has page_totals for this page only.
    territory and pending_over_days make the tool read every child and filter here, so the total is exact. Use for "how many
    sub-dealers do I have", "which are still pending approval" or "sub-dealers in Nashik". For the whole-network
    picture use get_my_network_totals; for onboarding requests use list_my_sub_dealer_requests."""
    tier = _TIERS.get(network_type, network_type)
    base = dict(network_type=tier, search=search, status=status)
    ctx = {"parent_dealer_id": "org_id"}
    if territory or pending_over_days is not None:
        pages, failure = await read_pages(config, _SUMMARY, base, "rows", CHILD_SCAN_FIELDS, ctx)
        if failure:
            return failure
        kept = [r for r in pages.rows if child_matches(r, territory, pending_over_days)]
        first = skip or 0
        payload = {"data": {**pages.extra, "rows": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}}
        return package_result(payload, pages.source, CHILD_ID_LIST_FIELDS, add_child_list_figures,
                              note=pages.note("children"))
    return await call(config, _SUMMARY, dict(**base, skip=skip, limit=limit or DEFAULT_PAGE),
                      context_query=ctx, fields=CHILD_ID_LIST_FIELDS, enrich=add_child_list_figures)


@dealer_tool(module="DLR008")
async def get_my_network_summary(config: RunnableConfig):
    """Counts of the dealer's own network: sub-dealers, the retailers under them, network_entities (both together), and
    the five top sub-dealers by purchases, each with rank, sales_volume, growth_pct (this month against last) and
    share_of_top_pct, plus top_sales_total. Every status is counted, so pending and rejected children are in it. Use
    for "how big is my network" or "who are my best sub-dealers". For the list of sub-dealers use list_my_sub_dealers;
    for counts by status and territory use get_my_network_totals."""
    return await call(config, "/dealers/{org_id}/network-summary", fields=SUMMARY_FIELDS, enrich=add_summary_figures,
                      record=True)


@dealer_tool(module="DLR008")
async def list_my_sub_dealer_requests(
    config: RunnableConfig,
    status: Text("Request status, for example Pending") = None,
    search: Text("Part of the requester or business name") = None,
    older_than_days: Num("Only requests made more than this many days ago", ge=0) = None,
    pending_only: Flag("Only requests not yet decided") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Sub-dealer onboarding requests made to this dealer, newest first, one page (25 unless you pass a limit, at most
    100, with the total): requester, business name, territory, status, remarks, request date and worked-out figures:
    is_pending and days_since_requested. The backend returns every request with no paging or filter, so the tool reads
    them all and filters here (status, search, older_than_days, pending_only); the total is exact. The note has
    page_totals (pending, by status, the oldest pending). Use for "who has asked to join my network" or "requests waiting
    more than a week". For existing sub-dealers use list_my_sub_dealers."""
    kept, source, failure = await _requests(config)
    if failure:
        return failure
    today, out = _today(), []
    for r in kept:
        add_request_flags(r, today)
        if status and status.strip().lower() != str(r.get("status") or "").lower():
            continue
        if search and search.strip().lower() not in f"{r.get('requester_name') or ''} {r.get('business_name') or ''}".lower():
            continue
        if pending_only and not r["is_pending"]:
            continue
        if older_than_days is not None and not ((r["days_since_requested"] or 0) > older_than_days):
            continue
        out.append(r)
    first = skip or 0
    return package_result({"data": out[first:first + (limit or DEFAULT_PAGE)], "total": len(out)}, source,
                          REQUEST_LIST_FIELDS, add_request_list_figures)


async def _requests(config):
    """Every sub-dealer request of the dealer, slimmed to the kept fields (the route has no paging)."""
    result = await call(config, "/dealers/{org_id}/sub-dealer-requests", record=True)
    body = json.loads(result[0])
    if not body.get("ok"):
        return None, None, result
    rows = body["data"] if isinstance(body["data"], list) else (body["data"] or {}).get("data") or []
    return [_project(r, REQUEST_KEPT) for r in rows if isinstance(r, dict)], result[1], None


@dealer_tool(module="DLR008")
async def get_my_network_totals(config: RunnableConfig):
    """Totals over the dealer's whole own network, read from every child (not one page): children by status (Active,
    Inactive, Pending, Rejected) and by tier, by tier and status together, children with and without a territory and
    by territory, new children in the last 30 and 90 days and by month, pending ones (how many, how many for over 30
    days, the longest wait and the five oldest), and the onboarding requests (how many, pending, the oldest waiting).
    Use for "how is my network doing", "how many sub-dealers are pending" or "which territories have most
    sub-dealers". For the children themselves use list_my_sub_dealers; for the top sub-dealers by purchases use
    get_my_network_summary."""
    pages, failure = await read_pages(config, _SUMMARY, dict(network_type="Sub-Dealer,Retailer"), "rows", CHILD_SCAN_FIELDS,
                                      {"parent_dealer_id": "org_id"})
    if failure:
        return failure
    data = {"network": summarise_children(pages.rows), "counts_from_backend": pages.extra.get("counts")}
    requests, _, req_failure = await _requests(config)
    if requests is not None:
        data["requests"] = summarise_requests(requests)
    else:
        data["requests"] = {"unavailable": "the onboarding requests could not be read"}
    return package_result({"data": data}, pages.source, record=True, note=pages.note("children"))

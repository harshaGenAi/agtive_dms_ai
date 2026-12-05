"""Partner network (PRT007): dealer_service/router.py. GET /dealers/ is scoped to the partner.

Also scoped to the partner: /dealers/audit-logs (entity ownership), /dealers/network-users (partner
only) and /dealers/network-map/* (forced to the caller's own partner_id).

Every tool keeps only the fields a question needs and adds worked-out ones (see network_metrics.py and
network_totals.py). A dealer row from the backend is 92 fields (PAN, Aadhaar, GST, bank, signature, persons, documents):
none of those reach the model. The fields left out, and why, are listed in
tasks/2026-12-01/partner-dealer-network-prt007/.

Not exposed: GET /dealers/{id} and the dealer performance, indents, network-summary and
sub-dealer-requests routes. They need only a login and return PAN, Aadhaar and bank data (doc 12).
Also left out: /dealers/sub-dealer-summary and /dealers/{id}/* (caller-supplied dealer id, no
ownership check), /dealers/applications and /dealers/territories (no partner filter, they list every
partner's dealers or territories), /dealers/linkable (lists dealers of other partners),
/dealers/license-types (onboarding form dropdown), /dealers/export and /bulk-upload/template
(files), /dealers/{id}/partner-mappings and the mapping, catalog and product-mapping routes
(per-dealer ids or catalog data that belongs to the catalog module), /dealers/check-identity and
/check-license (they confirm whether a person's email, mobile, PAN, GST or Aadhaar is registered).
Backend gaps: network-users and network-map return FPO, Farmer and Influencer rows platform-wide
(repository.py list_partner_network_users, network_map_repository.py fetch_fpo_rows), so the tools
below force the tier to Dealer, Sub-Dealer or Retailer (asking for each tier and adding them up when no tier is given).
"""
import asyncio
import json
from typing import Annotated, Any, Literal

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Skip, SortDir, Text, _fail, call, package_result,
                     partner_tool)
from tools.partner.orders import metrics as om
from tools.partner.network.metrics import (PARTNER_DEALER_AUDIT_FIELDS, PARTNER_DEALER_LIST_FIELDS, PARTNER_NETWORK_SUMMARY_FIELDS,
                              PARTNER_NETWORK_USER_FIELDS, PARTNER_STATE_DISTRIBUTION_FIELDS, PARTNER_STATE_ENTITY_FIELDS,
                              add_dealer_audit_figures, add_dealer_list_figures, add_network_summary_figures,
                              add_state_distribution_figures, add_state_entity_figures, dealer_matches,
                              make_user_figures, merge_state_distributions)
from tools.partner.network.totals import ORDER_BUYER_FIELDS, PARTNER_DEALER_SCAN_FIELDS, dealers_without_orders, summarise_dealers
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10 (20 for the audit and the map).
DEFAULT_PAGE = 25
TIERS = ("Dealer", "Sub-Dealer", "Retailer")

NetworkTier = Annotated[
    Literal["Dealer", "Sub-Dealer", "Retailer"],
    Field(description="Tier in the partner's network"),
]

_SILENT_FIELDS: list[Any] = ["dealer_id", "dealer_code", "name", "status", "state", "tsm_territory", "last_order_on",
                             "days_since_last_order", "total_orders", "never_ordered"]


@partner_tool(module="PRT007")
async def list_dealers(
    config: RunnableConfig,
    search: Text("Dealer name, code or contact") = None,
    status: Choice("Dealer status", "pending", "active", "inactive", "rejected") = None,
    network_type: Choice("Tier in the network", "Dealer", "Sub-Dealer", "Retailer") = None,
    territory: Text("Territory name, part of it is enough") = None,
    state: Text("State name, part of it is enough") = None,
    risk_level: Text("Risk level, for example Low, Medium or High") = None,
    no_credit_limit: Flag("true = only dealers with no approved credit limit") = None,
    unassigned: Flag("true = only dealers with no territory") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "name", "dealer_type", "network_type", "status", "primary_contact_name", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the dealers, sub-dealers and retailers in the partner's network, one page (newest first, 25 unless you pass
    a limit, at most 100, with the total). Each has name, code, tier, status, state, city, territory, contact name, credit
    limit (approved and recommended), credit period, credit score, risk level, parent and onboarding date, plus
    days_since_onboarded, has_territory and has_credit_limit. No PAN, Aadhaar, GST, bank, address, phone or email is
    returned. The note has page_totals (counts by status, tier and state, dealers without a territory or credit limit,
    credit limit total) for this page only. Without a status it shows active and inactive dealers only. territory, state,
    risk_level and no_credit_limit make the tool read every matching dealer and filter here, so the total is exact. Use for
    "show my inactive dealers", "dealers in Gujarat" or "dealers with no credit limit". For counts and groupings use
    get_network_totals; for onboarding queues use list_dealer_onboarding_requests."""
    base = dict(search=search, status=status, network_type=network_type, unassigned=unassigned, date_from=date_from,
                date_to=date_to, sort_by=sort_by, sort_dir=sort_dir)
    if territory or state or risk_level or no_credit_limit:
        scan, failure = await scan_orders(config, "/dealers/", base, fields=PARTNER_DEALER_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if dealer_matches(r, state, risk_level, territory, bool(no_credit_limit))]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_DEALER_LIST_FIELDS, add_dealer_list_figures, note=scan.note())
    return await call(config, "/dealers/", dict(base, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_DEALER_LIST_FIELDS, enrich=add_dealer_list_figures)


@partner_tool(module="PRT007")
async def get_network_summary(config: RunnableConfig):
    """Returns the size of the partner's own network: dealers, sub-dealers, retailers and influencers, with network_entities
    (the first three together) and the top dealers by sales (rank, sales, growth against last month, share of the listed
    dealers' sales). Careful: the counts are of everything linked to the partner, whatever its status, so they can be
    higher than the dealer list, which shows active and inactive dealers only; get_network_totals counts the same
    dealers the list shows. Use for "how big is my network" or "who are my top dealers". To see the dealers themselves
    use list_dealers."""
    return await call(config, "/dealers/partner/{org_id}/summary", fields=PARTNER_NETWORK_SUMMARY_FIELDS,
                      enrich=add_network_summary_figures, record=True)


@partner_tool(module="PRT007")
async def get_network_totals(
    config: RunnableConfig,
    network_type: Choice("Tier in the network", "Dealer", "Sub-Dealer", "Retailer") = None,
    status: Choice("Dealer status; leave out for active and inactive", "pending", "active", "inactive", "rejected") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Counts and groupings over ALL the partner's dealers (not one page): how many by status, tier and dealer type;
    new dealers in the last 30 and 90 days and by month; how many have a territory and how many dealers per territory;
    dealers per state; credit (how many have an approved limit, the total and average limit, the largest limits, and by
    risk level and credit period); sub-dealers and retailers per parent; and inactive dealers with the reasons. With no
    status it counts active and inactive dealers, the ones the dealer list shows. Use for "how many dealers are in each
    state", "how much credit have I approved", "which territory has the most dealers" or "how many are inactive and why".
    If the note says scan.complete is false, only the newest dealers were read and the figures are partial."""
    args = dict(network_type=network_type, status=status, date_from=date_from, date_to=date_to)
    scan, failure = await scan_orders(config, "/dealers/", args, fields=PARTNER_DEALER_SCAN_FIELDS)
    if failure:
        return failure
    data = {"scope": {k: v for k, v in args.items() if v}, **summarise_dealers(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())


@partner_tool(module="PRT007")
async def list_dealers_without_orders(
    config: RunnableConfig,
    days: Num("A dealer counts as silent if it has no order in this many days, 1 to 365 (default 30)", ge=1, le=365) = None,
    include_inactive: Flag("true = also look at inactive dealers") = None,
    state: Text("Only dealers in this state, part of the name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the partner's dealers that have placed no order in the last N days (default 30), with when they last ordered
    and how many orders they have ever placed; dealers that have never ordered come first. It reads the dealers and the
    partner's orders (up to 2,000, newest first; cancelled orders do not count) and matches them here. Only the Dealer
    tier orders from the partner: sub-dealers and retailers order from their own parent dealer, so they are not looked at.
    The note has the totals: dealers checked, how many ordered recently, how many are silent, how many never ordered. If
    the note says the orders were not all read, an old order may be missing and "never ordered" can be wrong. Use for "which
    dealers have not ordered in 60 days" or "which dealers have never ordered"."""
    n_days = days or 30
    dealer_scan, failure = await scan_orders(config, "/dealers/", dict(network_type="Dealer"), fields=PARTNER_DEALER_SCAN_FIELDS)
    if failure:
        return failure
    order_scan, failure = await scan_orders(config, "/orders/list-orders", {}, fields=ORDER_BUYER_FIELDS)
    if failure:
        return failure
    dealers = [d for d in dealer_scan.rows if not state or state.strip().lower() in str(d.get("state") or "").lower()]
    result = dealers_without_orders(dealers, order_scan.rows, n_days, om._today(), bool(include_inactive))
    note = {**{k: v for k, v in result.items() if k != "rows"}, "days": n_days, "dealers_scan": dealer_scan.note()["scan"],
            "orders_scan": order_scan.note()["scan"]}
    if not order_scan.complete:
        oldest = min((om._day(o.get("created_at")) for o in order_scan.rows if o.get("created_at")), default=None)
        note["warning"] = (f"only the newest {len(order_scan.rows)} of {order_scan.total} orders were read"
                           + (f" (back to {oldest.isoformat()})" if oldest else "") + ", so a dealer whose orders are older may be shown as never ordered")
    first = skip or 0
    return package_result({"data": result["rows"][first:first + (limit or DEFAULT_PAGE)], "total": len(result["rows"])},
                          dealer_scan.source, _SILENT_FIELDS, note=note)


@partner_tool(module="PRT007")
async def get_network_state_distribution(
    config: RunnableConfig,
    network_type: Choice("Tier in the network; leave out for all three added up", *TIERS) = None,
    onboarding_status: Choice("Onboarding status, default approved", "approved", "pending", "rejected", "inactive", "all") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Returns the state-wise count of the partner's dealers, sub-dealers and retailers, only the states that have any,
    ranked, each with its count by tier, its total and its share of the network, plus the total, the number of states and
    the top state. Leave network_type out for the three tiers added up. Use for "which states is my network in" or
    "how many dealers in each state". For the dealers in one state use list_network_entities_in_state."""
    base = dict(onboarding_status=onboarding_status, date_from=date_from, date_to=date_to)
    if network_type:
        return await call(config, "/dealers/network-map/state-distribution", dict(base, network_type=network_type),
                          fields=PARTNER_STATE_DISTRIBUTION_FIELDS, enrich=add_state_distribution_figures, record=True)
    results = await asyncio.gather(*(call(config, "/dealers/network-map/state-distribution", dict(base, network_type=t)) for t in TIERS))
    bodies = [json.loads(r[0]) for r in results]
    for body, result in zip(bodies, results):
        if not body.get("ok"):
            return result
    merged = merge_state_distributions([b["data"] for b in bodies])
    return package_result({"data": merged}, bodies[0]["source"], PARTNER_STATE_DISTRIBUTION_FIELDS,
                          add_state_distribution_figures, record=True)


@partner_tool(module="PRT007")
async def list_network_entities_in_state(
    config: RunnableConfig,
    network_type: NetworkTier,
    state_id: Text("State id from get_network_state_distribution, for example STA-001") = None,
    state_name: Text("State name, when the id is not known; the tool finds the id") = None,
    onboarding_status: Choice("Onboarding status, default approved", "approved", "pending", "rejected", "inactive", "all") = None,
    search: Text("Entity name or code") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the partner's dealers, sub-dealers or retailers in one state (25 unless you pass a limit, at most 100, with
    the total): name, code, tier, status, city, territory, contact name, onboarding date and days_since_onboarded. No
    phone number or email is returned. Give state_id, or just state_name (for example Gujarat) and the tool finds the id.
    The note has page_totals (by status, tier and city) for this page only. Use for "which dealers are in Gujarat"."""
    if not state_id:
        if not state_name:
            return _fail("Give state_id or state_name.", {})
        found = await call(config, "/dealers/network-map/state-distribution", dict(network_type=network_type, onboarding_status="all"))
        body = json.loads(found[0])
        if not body.get("ok"):
            return found
        wanted = state_name.strip().lower()
        states = [s for s in (body["data"].get("states") or []) if isinstance(s, dict)]
        hit = next((s for s in states if str(s.get("state_name") or "").lower() == wanted), None) or next(
            (s for s in states if wanted in str(s.get("state_name") or "").lower()), None)
        if not hit:
            return _fail(f"No state called '{state_name}' was found.", body.get("source") or {})
        state_id = hit["state_id"]
    return await call(config, "/dealers/network-map/entities", dict(
            state_id=state_id, network_type=network_type, onboarding_status=onboarding_status, search=search,
            date_from=date_from, date_to=date_to, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_STATE_ENTITY_FIELDS, enrich=add_state_entity_figures)


@partner_tool(module="PRT007")
async def list_network_users(
    config: RunnableConfig,
    network_type: Choice("Tier in the network; leave out for all three", *TIERS) = None,
    search: Text("Name, email, mobile, dealer name or dealer code") = None,
    role: Text("Only users with this role, part of the name") = None,
    active_only: Flag("true = only active users") = None,
):
    """Lists the active portal login users of the partner's dealers, sub-dealers or retailers: name, role, status, tier and
    dealer name and code, with the email and mobile masked to their last characters. The backend returns every user at
    once, so the note has totals over all of them (users, active, by role, by tier, how many dealers have a user). Leave
    network_type out for the three tiers together. Use for "who can log in for dealer X" or "how many users do my dealers
    have". For the partner's own staff use list_employees; for the dealers use list_dealers."""
    figures = make_user_figures(role, bool(active_only))
    if network_type:
        return await call(config, "/dealers/network-users", dict(network_type=network_type, search=search),
                          fields=PARTNER_NETWORK_USER_FIELDS, enrich=figures)
    results = await asyncio.gather(*(call(config, "/dealers/network-users", dict(network_type=t, search=search)) for t in TIERS))
    bodies = [json.loads(r[0]) for r in results]
    for body, result in zip(bodies, results):
        if not body.get("ok"):
            return result
    users = [u for b in bodies for u in (b.get("data") or []) if isinstance(u, dict)]
    return package_result({"data": users}, bodies[0]["source"], PARTNER_NETWORK_USER_FIELDS, figures)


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
    """Lists the audit trail of onboarding, approval and changes in the partner's dealer, sub-dealer and retailer
    network, newest first (25 unless you pass a limit, at most 100): dealer, action, the description, who did it (a name),
    their role and when, with created_on and days_ago. The note has page_totals (entries, dealers touched, counts by
    action, person and role, newest and oldest date) for this page only. It cannot be filtered by dealer, so narrow by
    date and action and match dealer_code. Use for "who approved dealer X" or "what changed in my network this week".
    For current status use list_dealers."""
    return await call(config, "/dealers/audit-logs", dict(
            action=action, date_from=date_from, date_to=date_to, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_DEALER_AUDIT_FIELDS, enrich=add_dealer_audit_figures)

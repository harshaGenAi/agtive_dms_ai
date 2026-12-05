"""Sub-Dealer onboarding (SDL007): dealer_service/approval_router.py, parent_mapping_router.py.

Roles: retailer onboarding requests are for "Sub-Dealer Admin" only (approval_router.py:74-90 rejects every other role). The
own-onboarding progress and own parent-mapping requests have no role check.
The retailer requests are scoped by hierarchy to the caller's own retailers (d.parent_dealer_id = own org id). The own-onboarding
route takes a dealer id in its path with no ownership check in the backend (approval_router.py:133); this tool always sends the
caller's own org id from the login, never one the model gives.

Not exposed: approve/reject/submit/resubmit and the mapping approve/reject routes (writes); /dealer/approvals/pending, /list,
/sla-dashboard, /config (partner workflow screens) and /dealer/approvals/{request_id}, /history, /workflow-detail,
/rejection-detail (caller-supplied request id, no ownership check); registration document upload/view routes (binary); public
registration routes.
Privacy: the own-onboarding reply holds the sub-dealer's PAN, Aadhaar, GST, bank facilities, mobile, email, addresses and
document links; only the approval chain, a few business facts and document type names are kept. The mapping rows' parent email
is dropped. Remarks are masked for contacts.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Flag, Limit, Num, Skip, Text, call, package_result, sub_dealer_tool
from tools.partner.orders import metrics as om
from tools.shared.scan import scan_dicts
from tools.sub_dealer.onboarding.metrics import (MAPPING_FIELDS, OWN_ONBOARDING_FIELDS, RETAILER_REQUEST_FIELDS, add_mapping_figures,
                                            add_own_onboarding_figures, add_request_figures, add_request_flags,
                                            summarise_requests)

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
ADMIN = ("Sub-Dealer Admin",)
DEFAULT_PAGE = 25
_MAPPING_RAW = ["parent_name", "status", "reviewed_by_name", "remarks", "created_at", "updated_at"]
_RAW = [f for f in RETAILER_REQUEST_FIELDS if f not in ("is_resubmitted", "days_waiting", "days_to_sla_due", "is_sla_overdue",
                                                        "days_since_last_action")]


@sub_dealer_tool(module="SDL007", roles=ADMIN)
async def list_sub_dealer_retailer_onboarding_requests(
    config: RunnableConfig,
    search: Text("Part of the retailer's name, code or application id") = None,
    status: Choice("UNDER_REVIEW = first review; RESUBMITTED = corrected and sent again", "UNDER_REVIEW", "RESUBMITTED") = None,
    overdue_only: Flag("Only requests past their SLA due date") = None,
    min_days_waiting: Num("Only requests waiting at least this many days", ge=0) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Retailer onboarding requests waiting under this sub-dealer's own account (oldest SLA due first, 25 unless you pass a
    limit, at most 100, with the total). Each has the retailer's name and code, application id, status (under review or
    resubmitted), the current step and who has to act (current_role), the SLA due date and worked-out figures:
    is_resubmitted, days_waiting, days_to_sla_due (negative once past), is_sla_overdue and days_since_last_action. The note has
    page_totals (requests, resubmitted, sla_overdue, longest and average wait) for this page only. search, status,
    overdue_only and min_days_waiting make the tool read every waiting request and filter here, so the total is exact. Use for
    "which retailers are waiting for approval" or "which applications are past their SLA". For counts and averages use
    get_sub_dealer_retailer_onboarding_totals; for the sub-dealer's own onboarding use get_sub_dealer_onboarding_progress."""
    if search or status or overdue_only or min_days_waiting is not None:
        scan, failure = await scan_dicts(config, "/dealer/approvals/parent-pending", {}, fields=_RAW)
        if failure:
            return failure
        today, kept = om._today(), []
        floor = min_days_waiting
        needle = (search or "").strip().lower()
        for row in scan.rows:
            probe = dict(row)
            add_request_flags(probe, today)
            if needle and needle not in " ".join(str(row.get(k) or "") for k in ("dealer_name", "dealer_code", "application_id")).lower():
                continue
            if status and str(row.get("status") or "").upper() != status:
                continue
            if overdue_only and not probe["is_sla_overdue"]:
                continue
            if floor is not None and (probe["days_waiting"] is None or probe["days_waiting"] < floor):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              RETAILER_REQUEST_FIELDS, add_request_figures, note=scan.note())
    return await call(config, "/dealer/approvals/parent-pending", dict(skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=RETAILER_REQUEST_FIELDS, enrich=add_request_figures)


@sub_dealer_tool(module="SDL007", roles=ADMIN)
async def get_sub_dealer_retailer_onboarding_totals(config: RunnableConfig):
    """Totals over ALL the retailer onboarding requests waiting under this sub-dealer, not one page: how many are waiting,
    resubmitted, past their SLA (with the share), waiting over 7 and over 14 days, average and longest wait, the oldest one
    (retailer name and code), and counts by who has to act, by step and by month submitted. Use for "how many retailers are
    waiting for approval", "how long has the oldest application waited" and "how many are past their SLA". For the requests
    themselves use list_sub_dealer_retailer_onboarding_requests. If note.scan.complete is false the figures are partial."""
    scan, failure = await scan_dicts(config, "/dealer/approvals/parent-pending", {}, fields=_RAW)
    if failure:
        return failure
    return package_result({"data": summarise_requests(scan.rows)}, scan.source, record=True, note=scan.note())


@sub_dealer_tool(module="SDL007", roles=BOTH)
async def get_sub_dealer_onboarding_progress(config: RunnableConfig):
    """The sub-dealer's own onboarding approval progress, from the login's own account: each approval step (label, approved,
    in progress or pending, the date, the approver's name and role, the remark), the document types uploaded, and a few
    facts (registered on, risk level, credit limit and score). Already worked out: steps_total, steps_approved,
    steps_pending, progress_pct, current_step_label, current_step_number, is_fully_approved, last_approved_on,
    last_approved_by, days_since_registered, days_in_current_step, documents_count and document_types. Contact, tax, bank and
    address details and document links are never shown. Use for "where is my onboarding" or "who has to approve next". For
    retailers' requests use list_sub_dealer_retailer_onboarding_requests."""
    return await call(config, "/dealer/approvals/by-dealer/{org_id}/workflow-detail",
                      fields=OWN_ONBOARDING_FIELDS, enrich=add_own_onboarding_figures, record=True)


@sub_dealer_tool(module="SDL007", roles=BOTH)
async def list_sub_dealer_parent_mapping_requests(
    config: RunnableConfig,
    status: Choice("Only requests in this status", "PENDING", "APPROVED", "REJECTED") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The requests this sub-dealer made to be mapped to an additional parent dealer (newest first, 25 unless you pass a
    limit), with the parent's name, status (pending, approved, rejected), who reviewed it and the remark (masked for
    contacts). Already worked out: is_pending, days_pending, decided_on and days_to_decide. The note has page_totals (pending,
    by status, longest pending) for this page only. Use for "did my request to add another dealer get approved". The parent's
    email is not shown. status makes the tool read every request and filter here."""
    if status:
        scan, failure = await scan_dicts(config, "/dealer/parent-mapping-requests/me", {}, fields=_MAPPING_RAW)
        if failure:
            return failure
        kept = [r for r in scan.rows if str(r.get("status") or "").upper() == status]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              MAPPING_FIELDS, add_mapping_figures, note=scan.note())
    return await call(config, "/dealer/parent-mapping-requests/me", dict(skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=MAPPING_FIELDS, enrich=add_mapping_figures)

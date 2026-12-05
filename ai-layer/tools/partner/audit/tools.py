"""Audit logs (PRT021): common/audit_log/router.py. The service derives its scope from the login
and ignores org and actor filters sent by the client (doc 18), so those filters are not exposed.

IMPORTANT: for every role except Super Admin the backend shows only the SIGNED-IN USER'S OWN actions (common/audit_log/service.py
get_visible_logs: visible_user_ids = [current_user.user_id]; the lines that would add a partner's dealer network are commented
out). The tools say so, so the model never presents this as the whole organisation's trail.

Each entry is cleaned before the model sees it (audit_metrics.py): the actor is a name only, personal data in the description and
the changed values is masked, the raw old and new values are replaced by the names of the changed fields and a short from-to for
up to six of them, and secret-looking fields are named but never shown. The fields left out, and why, are in
tasks/2026-12-01/partner-audit-prt021/.

Not exposed: /catalog/audit-logs (not partner-scoped, doc 7), audit export (binary),
/audit-logs/filters (Super Admin only), and the per-module audit routes (dealers, orders,
invoices, inventories, returns, loyalty, influencer) which belong to those modules.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Skip, Text, call, package_result, partner_tool
from tools.partner.audit.metrics import AUDIT_SCAN_FIELDS, PARTNER_AUDIT_FIELDS, add_audit_figures, summarise_audit
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit (the backend's own default is 20).
DEFAULT_PAGE = 25


@partner_tool(module="PRT021")
async def list_audit_logs(
    config: RunnableConfig,
    entity_type: Text("Kind of record, for example INDENT, ORDER, INVOICE") = None,
    entity_id: Text("Id of the record") = None,
    action: Text("Action name, for example CREATE or APPROVE") = None,
    status: Choice("Outcome", "SUCCESS", "FAILED", "PENDING") = None,
    search: Text("Free text over action, description, entity id and actor name") = None,
    role: Text("Only actions by users in this role, for example Partner Admin") = None,
    date_from: Text("Start, YYYY-MM-DD or ISO datetime") = None,
    date_to: Text("End, YYYY-MM-DD or ISO datetime") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the audit trail, newest first (25 unless you pass a limit, at most 100, with the total): what was done, to
    which record (type, id and name), whether it succeeded, failed or is pending, who did it and their role, and when. IT SHOWS
    ONLY THE SIGNED-IN USER'S OWN ACTIONS, not other employees' or dealers': say so when asked about someone else. Each entry has
    created_on, days_ago, is_failed, changed_fields (the fields an update changed) and changes (from-to for up to six; private
    fields are named but their values are hidden), and the note has page_totals (counts by action, record type, outcome and
    person) for this page only. Personal data in the text is masked. Use for "what did I change on this order" or "what
    failed today". For all-time counts and failures use get_audit_totals; for other people's actions use
    get_employee_audit_logs, list_order_audit_logs or list_invoice_audit_logs."""
    return await call(config, "/audit-logs/", dict(
            entity_type=entity_type, entity_id=entity_id, action=action, status=status, search=search, role=role,
            date_from=date_from, date_to=date_to, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_AUDIT_FIELDS, enrich=add_audit_figures)


@partner_tool(module="PRT021")
async def get_audit_totals(
    config: RunnableConfig,
    entity_type: Text("Kind of record, for example INDENT, ORDER, INVOICE") = None,
    action: Text("Action name, for example CREATE or APPROVE") = None,
    status: Choice("Outcome", "SUCCESS", "FAILED", "PENDING") = None,
    search: Text("Free text over action, description, entity id and actor name") = None,
    date_from: Text("Start, YYYY-MM-DD or ISO datetime") = None,
    date_to: Text("End, YYYY-MM-DD or ISO datetime") = None,
):
    """Totals over ALL the audit entries the signed-in user can see (their own actions), not one page: how many, how many failed
    (count, percentage and the latest five), counts by action, record type, outcome, person and role, the days covered, the
    busiest day and the last 14 days. Use for "how many actions did I take this month", "what failed", "which records do I change
    most" or "what was my busiest day". It covers only the signed-in user's own actions. If the note says scan.complete is
    false, only the newest entries were read and the figures are partial."""
    args = dict(entity_type=entity_type, action=action, status=status, search=search, date_from=date_from, date_to=date_to)
    scan, failure = await scan_orders(config, "/audit-logs/", args, fields=AUDIT_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, "covers": "the signed-in user's own actions",
                            **summarise_audit(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())

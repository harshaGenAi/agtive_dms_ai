"""Audit logs (PRT021): common/audit_log/router.py. The service derives its scope from the login
and ignores org and actor filters sent by the client (doc 18), so those filters are not exposed.

Not exposed: /catalog/audit-logs (not partner-scoped, doc 7), audit export (binary),
/audit-logs/filters (Super Admin only), and the per-module audit routes (dealers, orders,
invoices, inventories, returns, loyalty, influencer) which belong to those modules.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Skip, Text, call, partner_tool


@partner_tool(module="PRT021")
async def list_audit_logs(
    config: RunnableConfig,
    entity_type: Text("Kind of record, for example INDENT, ORDER, INVOICE") = None,
    entity_id: Text("Id of the record") = None,
    action: Text("Action name, for example CREATE or APPROVE") = None,
    status: Choice("Outcome", "SUCCESS", "FAILED", "PENDING") = None,
    search: Text("Free text over action, description, entity id and actor name") = None,
    date_from: Text("Start, YYYY-MM-DD or ISO datetime") = None,
    date_to: Text("End, YYYY-MM-DD or ISO datetime") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of actions visible to the partner (who did what, when, success or
    failure). Use for "who changed X" or "what failed today"."""
    return await call(config, "/audit-logs/", locals())

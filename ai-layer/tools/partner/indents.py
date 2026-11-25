"""Indent management (PRT005): indent_service/router.py. Scoped by org in the backend.

Not exposed: write routes (create/approve/reject/cancel/...); exports (binary downloads);
/indents/my-partners, /my-parents, /my-children, /parent-products, /partner-products,
/child-products (dealer/requester-only pickers that feed create-indent forms, not usable by a partner).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, partner_tool


@partner_tool(module="PRT005")
async def get_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of dealer indents by status (total, pending, approved, rejected and so on).
    Use for "how many indents are pending" style questions."""
    return await call(config, "/indents/indent-summary", locals())


@partner_tool(module="PRT005")
async def list_indents(
    config: RunnableConfig,
    search: Text("Indent id, dealer name or dealer code") = None,
    status: Choice("Indent status", "Pending", "Approved", "Rejected", "Modified",
                   "Partially Approved", "Pending Dealer Response") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    dealer_id: Text("Only indents raised by this dealer id") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List dealer indents with filters. Use to find indents by status, priority, dealer,
    territory or date, or to show the oldest or largest pending ones."""
    return await call(config, "/indents/list-indents", locals())


@partner_tool(module="PRT005")
async def get_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_indents")):
    """Full detail of one indent: items, quantities, values, dealer and status. Needs the indent id."""
    return await call(config, "/indents/get-indent/{indent_id}", locals())


@partner_tool(module="PRT009")
async def get_indent_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Indent analytics for a period: volumes, values, approval turnaround and status mix."""
    return await call(config, "/indents/analytics", locals())


@partner_tool(module="PRT005")
async def list_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE",
                   "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of indent events (raised, approved, rejected, cancelled and so on) for the
    partner's own network: who did what and when. Use for "who approved/rejected indent X" or
    "what happened to indents this week"."""
    return await call(config, "/indents/audit-logs", locals())

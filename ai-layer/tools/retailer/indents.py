"""Retailer indents (RET007): indent_service/router.py.

A retailer is a pure requester for indents: the backend lists only the indents it raised to its
parent, and get-indent checks that it is the requester or the addressed approver.

Not exposed: parent-products (a product picker for the create form), the dealer_id filter and
requester_type (ignored for a retailer), my-partners/my-children/child-products (other tiers),
export (binary), the audit-log route (network-wide), and create/update/submit/cancel (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns counts of the retailer's indents by status: total, pending, partially approved, pending dealer response, approved, rejected, modified, cancelled and completed, optionally for a date range. Use for "how many of my indents are pending". To see the indents themselves use list_retailer_indents."""
    return await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to))


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indents(
    config: RunnableConfig,
    search: Text("Indent id or territory") = None,
    status: Choice("Indent status", "Pending", "Approved", "Rejected", "Modified",
                   "Partially Approved", "Pending Dealer Response") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this approver id, from list_retailer_indent_approvers") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the indents the retailer raised to its supplier, one page with the total. Use to find indents by status, priority, territory, approver or date, or the oldest or largest pending ones, for example "my pending indents". For counts only use get_retailer_indent_summary; for one indent use get_retailer_indent."""
    return await call(config, "/indents/list-indents", dict(
            search=search, status=status, priority=priority, territory=territory, parent_id=parent_id,
            date_from=date_from, date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit))


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_retailer_indents")):
    """Returns the full detail of one of the retailer's indents: items, quantities, values, approver and status. Use for "show me the items in this indent". Needs the indent id from list_retailer_indents. For counts by status use get_retailer_indent_summary."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id))


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indent_approvers(config: RunnableConfig):
    """Returns the suppliers (sub-dealers) the retailer is approved to raise indents to: id, name, dealer code, city, state and the retailer's approved and available credit with each. Use for "who can I order from" or "what is my credit limit". Its ids feed list_retailer_parent_products and the parent filter of list_retailer_indents."""
    return await call(config, "/indents/my-parents")


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_parent_products(
    config: RunnableConfig,
    parent_id: Required("Id of the dealer or sub-dealer to order from, as shown in list_retailer_indent_approvers"),
):
    """Returns the products a dealer or sub-dealer has mapped to this retailer, with the retailer's own price, MRP, minimum order quantity, GST and available stock; unpriced products appear without a price. Use for "what can I order from my dealer" or "what is my price for X". Needs the dealer id from list_retailer_indent_approvers."""
    return await call(config, "/indents/parent-products", dict(parent_id=parent_id))

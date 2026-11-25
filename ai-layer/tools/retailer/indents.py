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
    """Counts of the retailer's indents by status (pending, approved, rejected and so on). Use for
    "how many of my indents are pending"."""
    return await call(config, "/indents/indent-summary", locals())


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
    """List the indents the retailer raised to its supplier, with filters. Use to find indents by
    status, priority or date, or to show the oldest or largest pending ones."""
    return await call(config, "/indents/list-indents", locals())


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_retailer_indents")):
    """Full detail of one of the retailer's indents: items, quantities, values, approver and
    status. Needs the indent id."""
    return await call(config, "/indents/get-indent/{indent_id}", locals())


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indent_approvers(config: RunnableConfig):
    """The suppliers (sub-dealers) the retailer is approved to raise indents to."""
    return await call(config, "/indents/my-parents")


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_parent_products(
    config: RunnableConfig,
    parent_id: Required("Id of the dealer or sub-dealer to order from, as shown in list_retailer_indent_approvers"),
):
    """Products the given dealer or sub-dealer has mapped to this retailer, with the retailer's own
    price, MRP, minimum order quantity, GST and available stock. Products not priced yet are listed
    too, without a price. Use for "what can I order from my dealer" or "what is my price for X".
    Needs the dealer or sub-dealer id."""
    return await call(config, "/indents/parent-products", locals())

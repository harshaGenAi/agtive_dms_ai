"""Dealer indents (DLR004): indent_service/router.py.

A dealer has a dual role: indents it raised to its partner, and indents raised to it by its
sub-dealers. The backend scopes both by the login. `requester_type` narrows to one of the two.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, dealer_tool


@dealer_tool(module="DLR004")
async def get_my_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the dealer's indents by status (pending, approved, rejected and so on), both
    the ones it raised and the ones raised to it. Use for "how many of my indents are pending"."""
    return await call(config, "/indents/indent-summary", locals())


@dealer_tool(module="DLR004")
async def list_my_indents(
    config: RunnableConfig,
    requester_type: Choice("DEALER = indents I raised to my partner, SUB_DEALER = indents my sub-dealers "
                           "raised to me. Omit for both.", "DEALER", "SUB_DEALER") = None,
    search: Text("Indent id or dealer name") = None,
    status: Choice("Indent status", "Pending", "Approved", "Rejected", "Modified",
                   "Partially Approved", "Pending Dealer Response") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this approver id") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealer's indents with filters: the ones it raised to its partner and the ones
    its sub-dealers raised to it. Use to find indents by status, priority or date, or to show the
    oldest or largest pending ones."""
    return await call(config, "/indents/list-indents", locals())


@dealer_tool(module="DLR004")
async def get_my_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_my_indents")):
    """Full detail of one indent: items, quantities, values, requester, approver and status.
    Needs the indent id."""
    return await call(config, "/indents/get-indent/{indent_id}", locals())


@dealer_tool(module="DLR004")
async def list_my_indent_approvers(config: RunnableConfig):
    """The partners (parents) the dealer can raise indents to."""
    return await call(config, "/indents/my-parents")


@dealer_tool(module="DLR010")
async def get_my_indent_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Indent analytics for a period: volumes, values, approval turnaround and status mix."""
    return await call(config, "/indents/analytics", locals())


@dealer_tool(module="DLR004")
async def list_my_partners(config: RunnableConfig):
    """The partners mapped to this dealer, with the credit side: approved credit limit and
    available credit left. Use for "how much credit do I have left" or "who are my partners"."""
    return await call(config, "/indents/my-partners")


@dealer_tool(module="DLR004")
async def list_my_partner_products(
    config: RunnableConfig,
    partner_id: Required("Partner id as shown in list_my_partners"),
):
    """Products a partner has mapped and priced to this dealer, so the dealer can order them:
    price, MRP, minimum order quantity, GST and stock. Use for "what can I order from my partner"
    or "what is the price of X for me". Needs the partner id."""
    return await call(config, "/indents/partner-products", locals())

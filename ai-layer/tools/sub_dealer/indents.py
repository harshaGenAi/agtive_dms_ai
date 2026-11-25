"""Sub-Dealer indents (SDL009): indent_service/router.py.

A sub-dealer has a dual role: indents it raised to its parent, and indents raised to it by its
retailers. The backend scopes both by the login. `requester_type` narrows to one of the two.
Roles: none of these GET routes has a role check (only an org-type check that SUB_DEALER passes), so
both Sub-Dealer roles are listed.

Not exposed: /partner-products, /my-partners,
/my-children and /child-products (create-form pickers for raising or placing orders). /indents/parent-products IS exposed: the backend filters it to what the parent mapped to the caller;
/indents/audit-logs; /export routes (downloads); all POST/PUT/DELETE routes (create, approve, reject,
cancel). Indent analytics is under Reports (SDL005).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def get_sub_dealer_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the sub-dealer's indents by status (pending, approved, rejected and so on), both the
    ones it raised and the ones its retailers raised to it. Use for "how many indents are pending"."""
    return await call(config, "/indents/indent-summary", locals())


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_indents(
    config: RunnableConfig,
    requester_type: Choice("SUB_DEALER = indents I raised to my parent, RETAILER = indents my retailers "
                           "raised to me. Omit for both.", "SUB_DEALER", "RETAILER") = None,
    search: Text("Indent id or requester name") = None,
    status: Choice("Indent status", "Pending", "Approved", "Rejected", "Modified",
                   "Partially Approved", "Pending Dealer Response") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this approver id, from list_sub_dealer_indent_approvers") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's indents with filters: the ones it raised to its parent and the ones its
    retailers raised to it. Use to find indents by status, priority or date, or to show the oldest or
    largest pending ones."""
    return await call(config, "/indents/list-indents", locals())


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def get_sub_dealer_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_sub_dealer_indents")):
    """Full detail of one indent: items, quantities, values, requester, approver and status.
    Needs the indent id."""
    return await call(config, "/indents/get-indent/{indent_id}", locals())


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_indent_approvers(config: RunnableConfig):
    """The parents (dealers) the sub-dealer can raise indents to."""
    return await call(config, "/indents/my-parents")


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_parent_products(
    config: RunnableConfig,
    parent_id: Required("Id of the dealer to order from, as shown in list_sub_dealer_indent_approvers"),
):
    """Products the given dealer has mapped to this sub-dealer, with the sub-dealer's own price,
    MRP, minimum order quantity, GST and available stock. Products the dealer has not priced yet
    are listed too, without a price. Use for "what can I order from my dealer" or "what is my price
    for X". Needs the dealer id."""
    return await call(config, "/indents/parent-products", locals())

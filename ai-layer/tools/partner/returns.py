"""Purchase returns (PRT008): returns_service/router.py and audit_log_router.py. The approver (the
partner) sees returns raised to them; the service checks requester-or-approver on every id.

Not exposed: PDF/CSV/Excel exports (binary); all create/update/approve/reject/complete/resubmit and
attachment routes (writes); the create-return pickers /returns/warehouses, /products, /orders and
/orders/{order_id} (only feed the create form; /products takes any warehouse_id with no ownership
check); /returns/influencer/* (farmer and influencer flow, not partners);
/returns/dealer/{dealer_id}/category-coverage and the partner/{partner_id} variant with a model
supplied id (login only, no ownership check, so the partner's own coverage uses {org_id} instead);
credit and debit notes (belong to invoices).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, Text, call, partner_tool


@partner_tool(module="PRT008")
async def list_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List purchase returns raised by the partner's dealers. Use to find returns by status
    or reason, for example submitted returns waiting for approval."""
    return await call(config, "/returns/list-returns", locals())


@partner_tool(module="PRT008")
async def get_return(config: RunnableConfig, return_id: Required("Return id as shown in list_returns")):
    """Full detail of one return: items, batches, quantities, reason, mode (credit note,
    replacement, refund) and status. Needs the return id."""
    return await call(config, "/returns/get-return/{return_id}", locals())


@partner_tool(module="PRT008")
async def get_return_audit_trail(
    config: RunnableConfig,
    return_id: Required("Return id (UUID) as shown in list_returns"),
    entity_type: Choice("Only actions by this org tier", "PARTNER", "DEALER", "SUB_DEALER", "RETAILER") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Action audit trail of one return: status changes, attachment uploads, stock deductions and
    replacement orders, with who did it and when. Needs the return id."""
    return await call(config, "/returns/{return_id}/audit-logs", locals())


@partner_tool(module="PRT008")
async def list_return_audit_logs(
    config: RunnableConfig,
    entity_type: Choice("Only actions by this org tier", "PARTNER", "DEALER", "SUB_DEALER", "RETAILER") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail across all returns raised to the partner (newest first): action, product, batch,
    quantity, warehouses and who performed it. Use for what happened recently across returns."""
    return await call(config, "/returns/audit-logs", locals())


@partner_tool(module="PRT008")
async def get_my_returns_category_coverage(config: RunnableConfig):
    """Category-wise returns coverage for the partner: per product category, units returned vs units
    sold and the return percentage (highest first). Use for which categories get returned most."""
    return await call(config, "/returns/partner/{org_id}/category-coverage")

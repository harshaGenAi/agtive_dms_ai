"""Retailer returns (RET008): returns_service/router.py.

A retailer has two roles here (repository.py list(), RETAILER branch): the returns it RAISED to its supplier
(requester_type RETAILER) and the returns farmers RECEIVED by it (parent_type RETAILER: it approves or rejects them and then
takes the goods in at a handover). The list route returns both; get-return allows the requester or the approver.
retailer_returns_metrics adds `direction`, `counterparty_name`, `awaiting_my_decision` and `awaiting_my_handover`; the
partner helpers (return_metrics, return_totals) do the arithmetic.

Not exposed: warehouses and products-by-warehouse (create-form pickers); orders-for-return IS exposed (scoped to the
caller, own purchase orders only), export (binary), the audit-log routes, the category-coverage routes that take a
partner or dealer id from the caller, the influencer routes, and create/update/resubmit/approve/reject/complete/
attachments (writes).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, call,
                     package_result, retailer_tool)
from tools.partner.orders import metrics as om
from tools.partner.returns.metrics import add_return_flags
from tools.partner.returns.totals import compare
from tools.partner.returns.tools import DEFAULT_PAGE, _name_the_orders, _through
from tools.retailer.returns.metrics import (RAISED, RECEIVED, RETAILER_LIST_SCAN, RETAILER_RETURN_DETAIL_FIELDS,
                                       RETAILER_RETURN_LIST_FIELDS, RETAILER_RETURN_SCAN_FIELDS,
                                       RETURNABLE_ORDER_DETAIL_FIELDS, RETURNABLE_ORDER_FIELDS,
                                       add_retailer_return_detail_figures, add_retailer_return_list_figures,
                                       add_returnable_order_detail_figures, add_returnable_order_figures,
                                       counterparty_of, direction_of, split_returns)
from tools.retailer.support.metrics import safe_scan

ROLES = ("Retailer Admin", "Retailer")

Direction = Choice("raised = returns the retailer raised to its supplier; received = returns farmers raised to the "
                   "retailer. Leave empty for both", RAISED, RECEIVED)


@retailer_tool(module="RET008", roles=ROLES)
async def list_retailer_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED",
                   "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    return_mode: Choice("What was asked for", "CREDIT_NOTE", "REPLACEMENT", "REFUND") = None,
    direction: Direction = None,
    counterparty: Text("Part of the supplier's or the farmer's name") = None,
    product: Text("Only returns with a line for this product (part of the name)") = None,
    awaiting_my_decision: Flag("Only farmer returns still waiting for the retailer to approve or reject") = None,
    awaiting_my_handover: Flag("Only approved farmer returns not yet taken in (handover pending)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "return_number", "created_on", "total_amount", "status") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the retailer's returns, one page (newest first, 25 unless you pass a limit, at most 100, with the total):
    those it raised to its supplier and those farmers raised to it, each with `direction`, `counterparty_name` (the
    supplier, or the farmer), number, reason, mode, status, amounts, lines, who approved it and when, and worked-out
    figures: is_open, is_waiting_for_decision, awaiting_my_decision (a farmer return waiting for the retailer),
    awaiting_my_handover (approved, goods not yet taken in), days_waiting, decision, days_to_decision, item_count and
    has_evidence. The note has page_totals (with by_direction, awaiting_my_decision, awaiting_my_handover) for this
    page only. return_mode, direction, counterparty, product and the two awaiting flags make the tool read every
    matching return and filter here, so the total is exact. Dates are the day the return was raised (date_to is
    included). Use for "my returns", "farmer returns waiting for my approval", "returns to take in" and "damaged
    returns". For counts and totals use get_retailer_return_totals; for one return use get_retailer_return."""
    base = dict(search=search, status=status, return_reason=return_reason, date_from=date_from,
                date_to=_through(date_to), sort_by=sort_by, sort_dir=sort_dir)
    if awaiting_my_decision or awaiting_my_handover:
        direction = RECEIVED
    if return_mode or direction or counterparty or product or awaiting_my_decision or awaiting_my_handover:
        scan, failure = await safe_scan(config, "/returns/list-returns", base, fields=RETAILER_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            if direction and direction_of(row) != direction:
                continue
            if return_mode and str(row.get("return_mode")) != return_mode:
                continue
            if counterparty and counterparty.strip().lower() not in str(counterparty_of(row) or "").lower():
                continue
            if product and not any(product.strip().lower() in str(i.get("product_name") or "").lower()
                                   for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            if awaiting_my_decision:
                probe = dict(row)
                add_return_flags(probe, today)
                if not probe["is_waiting_for_decision"]:
                    continue
            if awaiting_my_handover and str(row.get("status")) != "APPROVED":
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              RETAILER_RETURN_LIST_FIELDS, add_retailer_return_list_figures, note=scan.note())
    return await call(config, "/returns/list-returns", dict(**base, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=RETAILER_RETURN_LIST_FIELDS, enrich=add_retailer_return_list_figures)


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """Full detail of one return: lines (product, batch, expiry, quantity, price, damage), reason, mode, status, status
    history, evidence files, the credit note if one was issued, and worked-out figures: direction (raised or
    received), counterparty_name, awaiting_my_decision, awaiting_my_handover, is_open, is_waiting_for_decision,
    days_waiting, decision, decided_on, days_to_decision, submitted_on, days_in_current_status,
    highest_damage_severity, damage_types, batch_count and has_credit_note. Use for "what is in return X" and "why was
    it rejected". Needs the return id from list_retailer_returns. For its credit note use
    get_retailer_credit_note_by_return."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id),
                      fields=RETAILER_RETURN_DETAIL_FIELDS, enrich=add_retailer_return_detail_figures, record=True)


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_return_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    direction: Direction = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    product: Text("A product name, to also get its units and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the retailer's returns in a period (the day each was raised; date_to is included), not one page,
    kept apart for the returns it RAISED to its supplier and the ones farmers RECEIVED by it. Only returns that went
    through (submitted, approved, completed) are counted; drafts, rejected and cancelled ones are reported apart.
    Gives returns (count, units, value, average), waiting_for_decision (count, value, oldest days), decisions
    (approved, rejected, approval rate, average days to decide, approved_not_completed = farmer returns approved but
    goods not yet taken in), by status, reason, mode, month, damage severity, by counterparty (supplier or farmer, top
    10), by product (top 15 by units, plus the one asked for), by category and by order. For received returns,
    waiting_for_decision is what the retailer still has to decide. Give compare_from and compare_to for an earlier
    period. Use for "how much value did I return", "how many farmer returns are waiting", "approval rate". If
    note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    base = dict(status=status, return_reason=return_reason)

    async def read(start, end):
        scan, failure = await safe_scan(config, "/returns/list-returns", {**base, "date_from": start, "date_to": _through(end)},
                                        fields=RETAILER_RETURN_SCAN_FIELDS)
        if scan is not None and direction:
            scan.rows = [r for r in scan.rows if direction_of(r) == direction]
        return scan, failure

    scan, failure = await read(date_from, date_to)
    if failure:
        return failure
    split = split_returns(scan.rows, product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, direction=direction,
                                                            return_reason=return_reason, status=status).items() if v},
                            RAISED: split[RAISED], RECEIVED: split[RECEIVED]}
    note = scan.note()
    for d in (RAISED, RECEIVED):
        if d == RAISED:     # a farmer's order is not readable by the retailer's order route, so only own orders are named
            await _name_the_orders(config, data[d]["by_order"], whole_book=False)
    if compare_from:
        earlier, failure = await read(compare_from, compare_to)
        if failure:
            return failure
        before = split_returns(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **{d: {**compare(split[d], before[d]),
                                  "earlier": {"returns": before[d]["returns"],
                                              "waiting_for_decision": before[d]["waiting_for_decision"]}}
                              for d in (RAISED, RECEIVED)}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@retailer_tool(module="RET008", roles=ROLES)
async def list_retailer_returnable_orders(config: RunnableConfig):
    """The retailer's own delivered purchase orders that can still be returned (no active return against them), newest
    20 only, each with its products and batches (batch number, expiry date, quantity left, whether the batch is
    expired) and worked-out figures: item_count, expired_item_count, has_expired_batch, expired_batch_count,
    total_quantity. The note counts the orders with an expired batch. Farmer orders placed at the retailer are not in
    it. Use for "which orders can I return" or "which delivered batches have expired". For one order use
    get_retailer_returnable_order; for existing returns use list_retailer_returns."""
    return await call(config, "/returns/orders", fields=RETURNABLE_ORDER_FIELDS, enrich=add_returnable_order_figures)


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_retailer_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered purchase order with batches, quantities, prices and any return already raised
    against it, with item_count, expired_item_count, has_expired_batch, expired_batch_count, total_quantity and
    has_return. Pass return_reason EXPIRED to see only expired products. Needs the order id from
    list_retailer_returnable_orders. For order detail unrelated to returns use get_retailer_order."""
    return await call(config, "/returns/orders/{order_id}", dict(order_id=order_id, return_reason=return_reason),
                      fields=RETURNABLE_ORDER_DETAIL_FIELDS, enrich=add_returnable_order_detail_figures, record=True)

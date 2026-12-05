"""Dealer returns (DLR007): returns_service/router.py.

A requester sees the returns it raised; an approver sees the returns raised against it. A dealer is both: it
returns goods to its partner (direction "raised") and approves returns from its sub-dealers (direction "received").
The partner helpers do the arithmetic; dealer_return_metrics adds direction and awaiting_my_decision.

Not exposed: exports, writes (create, approve, reject, complete, resubmit, attachments), the audit-log routes, the
create-form pickers other than the returnable-orders pair, and the model-supplied-id category-coverage routes.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, call, dealer_tool,
                     package_result)
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders
from tools.partner.returns.metrics import add_return_flags
from tools.partner.returns.totals import RETURN_SCAN_FIELDS, compare
from tools.partner.returns.tools import DEFAULT_PAGE, _LIST_SCAN, _name_the_orders, _through
from tools.dealer.returns.metrics import (DEALER_RETURN_DETAIL_FIELDS, DEALER_RETURN_LIST_FIELDS, RAISED, RECEIVED,
                                     add_dealer_return_detail_figures, add_dealer_return_list_figures, direction_of,
                                     split_returns)

Direction = Choice("raised = returns the dealer raised to its partner; received = returns its sub-dealers raised to "
                   "it. Leave empty for both", RAISED, RECEIVED)


@dealer_tool(module="DLR007")
async def list_my_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    return_mode: Choice("What was asked for", "CREDIT_NOTE", "REPLACEMENT", "REFUND") = None,
    direction: Direction = None,
    product: Text("Only returns with a line for this product (part of the name)") = None,
    awaiting_my_decision: Flag("Only returns from sub-dealers still waiting for the dealer's decision") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "return_number", "created_on", "total_amount", "status") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the dealer's returns, one page (newest first, 25 unless you pass a limit, at most 100, with the total):
    those it raised to its partner and those its sub-dealers raised to it, each with `direction`, number, who raised
    it, reason, mode, status, amounts, lines, who approved it and when, and worked-out figures: is_open,
    is_waiting_for_decision, awaiting_my_decision (a received return waiting for the dealer), days_waiting,
    decision, days_to_decision, item_count and has_evidence. The note has page_totals (with by_direction and
    awaiting_my_decision) for this page only. return_mode, direction, product and awaiting_my_decision make the tool
    read every matching return and filter here, so the total is exact. Dates are the day the return was raised
    (date_to is included). Use for "my returns", "returns waiting for my approval" and "damaged returns". For counts
    and totals use get_my_return_totals; for one return use get_my_return."""
    base = dict(search=search, status=status, return_reason=return_reason, date_from=date_from,
                date_to=_through(date_to), sort_by=sort_by, sort_dir=sort_dir)
    if awaiting_my_decision:
        direction = RECEIVED
    if return_mode or direction or product or awaiting_my_decision:
        scan, failure = await scan_orders(config, "/returns/list-returns", base, fields=_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            if direction and direction_of(row) != direction:
                continue
            if return_mode and str(row.get("return_mode")) != return_mode:
                continue
            if product and not any(product.strip().lower() in str(i.get("product_name") or "").lower()
                                   for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            if awaiting_my_decision:
                probe = dict(row)
                add_return_flags(probe, today)
                if not probe["is_waiting_for_decision"]:
                    continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              DEALER_RETURN_LIST_FIELDS, add_dealer_return_list_figures, note=scan.note())
    return await call(config, "/returns/list-returns", dict(**base, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=DEALER_RETURN_LIST_FIELDS, enrich=add_dealer_return_list_figures)


@dealer_tool(module="DLR007")
async def get_my_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_returns")):
    """Full detail of one return: lines (product, batch, expiry, quantity, price, damage), reason, mode, status,
    status history, evidence files, the credit note if one was issued, and worked-out figures: direction,
    awaiting_my_decision, is_open, is_waiting_for_decision, days_waiting, decision, decided_on, days_to_decision,
    submitted_on, days_in_current_status, highest_damage_severity, damage_types, batch_count and has_credit_note.
    Use for "what is in return X", "why was it rejected". Needs the return id from list_my_returns."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id),
                      fields=DEALER_RETURN_DETAIL_FIELDS, enrich=add_dealer_return_detail_figures, record=True)


@dealer_tool(module="DLR007")
async def get_my_return_totals(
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
    """Totals over ALL the dealer's returns in a period (the day each was raised; date_to is included), not one page,
    kept apart for the returns it RAISED to its partner and the ones it RECEIVED from sub-dealers. Only returns that
    went through (submitted, approved, completed) are counted; drafts, rejected and cancelled ones are reported
    apart. Gives returns (count, units, value, average), waiting_for_decision (count, value, oldest days),
    decisions (approved, rejected, approval rate, average days to decide), by status, reason, mode, month, damage
    severity, by product (top 15 by units, plus the one asked for), by category and by order. For received returns,
    waiting_for_decision is what the dealer still has to decide. Give compare_from and compare_to for an earlier
    period. Use for "how much value did I return", "how many sub-dealer returns are waiting", "approval rate". If
    note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    base = dict(status=status, return_reason=return_reason)

    async def read(start, end):
        scan, failure = await scan_orders(config, "/returns/list-returns", {**base, "date_from": start, "date_to": _through(end)},
                                          fields=RETURN_SCAN_FIELDS)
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


@dealer_tool(module="DLR007")
async def list_my_returnable_orders(config: RunnableConfig):
    """The dealer's delivered orders, each with its products and batches (batch number, expiry
    date, quantity left, whether the batch is already expired). Use for "which orders can I
    return" or "which delivered batches have expired". For one order use
    get_my_returnable_order."""
    return await call(config, "/returns/orders")


@dealer_tool(module="DLR007")
async def get_my_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_my_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered order with batches, quantities, prices and any return already
    raised against it. Pass return_reason EXPIRED to see only expired products. Needs the order
    id from list_my_returnable_orders. For return requests use list_my_returns."""
    return await call(config, "/returns/orders/{order_id}", dict(order_id=order_id, return_reason=return_reason))

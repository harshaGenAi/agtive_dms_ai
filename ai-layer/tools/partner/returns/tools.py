"""Purchase returns (PRT008): returns_service/router.py and audit_log_router.py. The approver (the
partner) sees returns raised to them; the service checks requester-or-approver on every id.

Every tool keeps only the fields a question needs and adds worked-out ones (see return_metrics.py and return_totals.py). The
fields left out, and why, are listed in tasks/2026-12-01/partner-returns-prt008/.

Not exposed: PDF/CSV/Excel exports (binary); all create/update/approve/reject/complete/resubmit and
attachment routes (writes); the create-return pickers /returns/warehouses, /products, /orders and
/orders/{order_id} (only feed the create form; /products takes any warehouse_id with no ownership
check); /returns/influencer/* (farmer and influencer flow, not partners);
/returns/dealer/{dealer_id}/category-coverage and the partner/{partner_id} variant with a model
supplied id (login only, no ownership check, so the partner's own coverage uses {org_id} instead);
credit and debit notes (belong to invoices, see invoices.py: a return's credit note is shown inside get_return).
"""
import asyncio
import json
from datetime import date, timedelta
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Limit, Num, Required, Skip, SortDir, Text, _fail, call, package_result,
                     partner_tool)
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders
from tools.partner.returns.metrics import (CATEGORY_COVERAGE_FIELDS, PARTNER_RETURN_DETAIL_FIELDS, PARTNER_RETURN_LIST_FIELDS, RETURN_AUDIT_FIELDS,
                             RETURN_FLAG_FIELDS, RETURN_TRAIL_FIELDS, add_category_coverage_figures, add_return_audit_figures,
                             add_return_detail_figures, add_return_flags, add_return_list_figures)
from tools.partner.returns.totals import RETURN_SCAN_FIELDS, compare, summarise_returns

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10 (20 for the audit trail).
DEFAULT_PAGE = 25

# The scan keeps the list fields and the two nested lists the flags are worked out from.
_LIST_SCAN: list[Any] = [*[f for f in PARTNER_RETURN_LIST_FIELDS if f not in RETURN_FLAG_FIELDS],
                         ("status_history", ["status", "changed_on"]), ("attachments", ["file_name"])]

AUDIT_ACTIONS = ("SAVED_DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "ATTACHMENT_UPLOADED", "INVENTORY_DEDUCTED",
                 "INVENTORY_RECEIVED", "REPLACEMENT_ORDER_CREATED")


def _through(date_to: str | None) -> str | None:
    """The backend compares `created_on` (a timestamp) with `date_to` (a date, read as midnight), so a return raised on
    date_to itself is left out. Asking for the day after puts the whole of date_to in (PR2)."""
    try:
        return (date.fromisoformat(str(date_to)[:10]) + timedelta(days=1)).isoformat() if date_to else date_to
    except ValueError:
        return date_to


def _has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


@partner_tool(module="PRT008")
async def list_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    return_mode: Choice("What the dealer asked for", "CREDIT_NOTE", "REPLACEMENT", "REFUND") = None,
    requester_type: Text("Who raised it: DEALER, SUB_DEALER, RETAILER. Comma-separate several") = None,
    dealer: Text("Part of the dealer's name or code") = None,
    product: Text("Only returns with a line for this product (part of the name)") = None,
    min_days_waiting: Num("Only returns still waiting for a decision for at least this many days", ge=0) = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "return_number", "created_on", "total_amount", "status") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists purchase returns raised by the partner's dealers, one page (newest first, 25 unless you pass a limit, at most
    100, with the total), each with number, dealer, reason, mode, status, amounts, lines, who approved it and when, and
    worked-out figures: is_open, is_waiting_for_decision, days_since_raised, days_waiting, decision, decided_on,
    days_to_decision, item_count, attachment_count and has_evidence. The note has page_totals (returns, units, value,
    waiting, oldest waiting, by status and reason) for this page only. return_mode, dealer, product and min_days_waiting
    make the tool read every matching return and filter here, so the total is exact. Dates are the day the return was
    raised (date_to is included). Use for "returns waiting for approval" (status SUBMITTED, sort_by created_on and sort_dir
    asc for the longest waiting), "damaged returns" or "returns from dealer X". When more match than are shown, ask for a
    bigger limit or the next skip. For counts and totals use get_return_totals; for one return use get_return."""
    base = dict(search=search, status=status, return_reason=return_reason, requester_type=requester_type, date_from=date_from,
                date_to=_through(date_to), sort_by=sort_by, sort_dir=sort_dir)
    if return_mode or dealer or product or min_days_waiting is not None:
        scan, failure = await scan_orders(config, "/returns/list-returns", base, fields=_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            if return_mode and str(row.get("return_mode")) != return_mode:
                continue
            if not _has(row, dealer, "dealer_name", "dealer_code"):
                continue
            if product and not any(product.strip().lower() in str(i.get("product_name") or "").lower()
                                   for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            if min_days_waiting is not None:
                probe = dict(row)
                add_return_flags(probe, today)
                if probe["days_waiting"] is None or probe["days_waiting"] < min_days_waiting:
                    continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_RETURN_LIST_FIELDS, add_return_list_figures, note=scan.note())
    return await call(config, "/returns/list-returns", dict(**base, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_RETURN_LIST_FIELDS, enrich=add_return_list_figures)


@partner_tool(module="PRT008")
async def get_return(config: RunnableConfig, return_id: Required("Return id as shown in list_returns")):
    """Returns the full detail of one return: lines (product, batch, expiry, quantity, price, damage), reason, mode (credit
    note, replacement, refund), status, the status history, the evidence files, the credit note if one was issued, and
    worked-out figures: is_open, is_waiting_for_decision, days_waiting, decision, decided_on, days_to_decision,
    submitted_on, current_status_since, days_in_current_status, highest_damage_severity, damage_types, batch_count and
    has_credit_note. Use for "what is in return X", "why was it rejected" or "how long did it take". Needs the return id
    from list_returns."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id),
                      fields=PARTNER_RETURN_DETAIL_FIELDS, enrich=add_return_detail_figures, record=True)


@partner_tool(module="PRT008")
async def get_return_audit_trail(
    config: RunnableConfig,
    return_id: Required("Return id (UUID) as shown in list_returns"),
    entity_type: Choice("Only actions by this org tier", "PARTNER", "DEALER", "SUB_DEALER", "RETAILER") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the action audit trail of one return, oldest first: status changes, evidence uploads, stock deductions and
    receipts, and replacement orders, each with a readable action_label, the product, batch and quantity, the warehouses,
    who did it, when (created_on, days_ago) and which tier. The note has page_totals (counts by action, person and tier,
    units deducted and received). Use for "what happened to return X". Needs the return id from list_returns; for all
    returns use list_return_audit_logs."""
    return await call(config, "/returns/{return_id}/audit-logs", dict(
            return_id=return_id, entity_type=entity_type, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=RETURN_TRAIL_FIELDS, enrich=add_return_audit_figures)


@partner_tool(module="PRT008")
async def list_return_audit_logs(
    config: RunnableConfig,
    entity_type: Choice("Only actions by this org tier", "PARTNER", "DEALER", "SUB_DEALER", "RETAILER") = None,
    action: Choice("Only this action", *AUDIT_ACTIONS) = None,
    return_number: Text("Only this return (part of its number)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail across all returns raised to the partner, newest first: return number, a readable
    action_label, the product, batch and quantity, the warehouses, who did it, their tier and when (created_on,
    days_ago). The note has page_totals (counts by action, person and tier, returns touched, units deducted and
    received) for this page only. action, return_number, date_from and date_to make the tool read every entry and filter
    here (the backend has none of these), so the total is exact. Use for "what happened recently across returns", "who
    approved return X" or "how much stock was deducted this month". For one return use get_return_audit_trail."""
    if action or return_number or date_from or date_to:
        scan, failure = await scan_orders(config, "/returns/audit-logs", dict(entity_type=entity_type),
                                          fields=[f for f in RETURN_AUDIT_FIELDS if f not in ("action_label", "created_on", "days_ago")])
        if failure:
            return failure
        start, end = str(date_from or "")[:10], str(date_to or "")[:10]
        kept = []
        for row in scan.rows:
            day = str(row.get("created_at") or "")[:10]
            if action and str(row.get("action_type")) != action:
                continue
            if not _has(row, return_number, "return_number"):
                continue
            if (start and day < start) or (end and day > end):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              RETURN_AUDIT_FIELDS, add_return_audit_figures, note=scan.note())
    return await call(config, "/returns/audit-logs", dict(entity_type=entity_type, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=RETURN_AUDIT_FIELDS, enrich=add_return_audit_figures)


@partner_tool(module="PRT008")
async def get_my_returns_category_coverage(config: RunnableConfig):
    """Returns, per product category, the units returned against units sold, the return and sales amounts and the return
    percentage (coverage_pct), highest first, with rank, return_value_pct and each category's share of everything
    returned. The note has totals (units returned and sold overall, the overall return rate, the highest category). It
    counts every return the dealers ever raised, drafts, rejected and cancelled ones included, over all time; for returns
    that went through, by period, dealer or product use get_return_totals. Use for "which categories get returned most"."""
    return await call(config, "/returns/partner/{org_id}/category-coverage", fields=CATEGORY_COVERAGE_FIELDS,
                      enrich=add_category_coverage_figures)


@partner_tool(module="PRT008")
async def get_return_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    dealer: Text("Part of the dealer's name or code") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    product: Text("A product name, to also get its units and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the partner's purchase returns in a period (the day each was raised; date_to is included), not one
    page. Only returns that went through are counted (submitted, approved, completed); drafts, rejected and cancelled
    ones are reported apart in not_counted and by_status. Gives: returns (count, units, value, average value, how many
    have evidence), waiting_for_decision (count, value, oldest days), decisions (approved, rejected, approval rate,
    average days to decide, approved but not completed), by status, reason and mode, by month, by damage severity, by
    dealer (top 10 by value, plus the dealer with most returns, most value, most waiting and most rejected), by product
    (top 15 by units, plus the product asked for), by category and by order (the orders with most returns, with their
    order numbers, and with no dates the share of all orders that had a return). Give compare_from and compare_to for an
    earlier period and the change. Use for "how many returns", "how much value was returned", "which dealer returns most",
    "which product is returned most", "which order has the most returns", "what is the approval rate" and "how long do I
    take to decide". If the note says scan.complete is false, only the newest returns were read and the figures are
    partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    base = dict(status=status, return_reason=return_reason)

    async def read(start, end):
        scan, failure = await scan_orders(config, "/returns/list-returns", {**base, "date_from": start, "date_to": _through(end)},
                                          fields=RETURN_SCAN_FIELDS)
        if scan is not None and dealer:
            scan.rows = [r for r in scan.rows if _has(r, dealer, "dealer_name", "dealer_code")]
        return scan, failure

    scan, failure = await read(date_from, date_to)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, dealer=dealer, return_reason=return_reason,
                                                            status=status).items() if v},
                            **summarise_returns(scan.rows, product=product)}
    note = scan.note()
    await _name_the_orders(config, data["by_order"], whole_book=not (date_from or date_to or dealer or return_reason or status))
    if compare_from:
        earlier, failure = await read(compare_from, compare_to)
        if failure:
            return failure
        before = summarise_returns(earlier.rows, product=product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before),
                           "earlier": {"returns": before["returns"], "waiting_for_decision": before["waiting_for_decision"]}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


async def _name_the_orders(config: RunnableConfig, by_order: dict[str, Any], whole_book: bool) -> None:
    """Put the order number on the orders with most returns (the return row has only the order's id), and, when every return
    was read, the share of all the partner's orders that had one. A failed lookup leaves the field empty."""
    top = by_order.get("top") or []
    results = await asyncio.gather(*(call(config, "/orders/get-order/{order_id}", dict(order_id=o["order_id"]),
                                          fields=["order_number", "order_status"], record=True) for o in top[:5]))
    for order, result in zip(top[:5], results):
        body = json.loads(result[0])
        data = body.get("data") if body.get("ok") else None
        order["order_number"] = data.get("order_number") if isinstance(data, dict) else None
        order["order_status"] = data.get("order_status") if isinstance(data, dict) else None
    if whole_book:
        result = await call(config, "/orders/list-orders", dict(limit=1), fields=["order_id"])
        body = json.loads(result[0])
        total = (body.get("note") or {}).get("rows_total") if body.get("ok") else None
        if total:
            by_order["orders_total"] = int(total)
            by_order["return_rate_pct"] = om._pct(by_order["orders_with_returns"], int(total))
            by_order["return_rate_basis"] = "orders with at least one counted return, over all the partner's orders"

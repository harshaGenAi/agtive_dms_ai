"""Sub-Dealer orders and deliveries (SDL003): order_service/router.py. Scoped by org in the backend.

A sub-dealer sees two kinds of order: the ones it BOUGHT from its dealer or partner (requester_type SUB_DEALER) and the ones
it SOLD to its retailers (parent_type SUB_DEALER); the backend ORs both (order_service/repository.py:1091) and has no `view`
filter. Every row carries `direction` (bought or sold). The partner helpers (order_metrics, order_totals, order_scan) do the
arithmetic; sub_dealer_orders_metrics adds direction. Roles: no role check on these GET routes, so both Sub-Dealer roles
are listed.

The `dealer_id` drill-down filter is not exposed (meant for approvers; the analytics versions do not confirm the dealer
belongs to the caller's network). Geography filters are not exposed.

Not exposed: /orders/retailer-parent-orders (lists orders across organisations); /orders/{partner,dealer}/{id}/analytics
(login-only with a caller-supplied id); /orders/my-products entity_id override (the inventory tool takes the caller's own
stock only); /orders/audit-logs; /orders/cancellation-reasons (only feeds the cancel form); /export and /analytics/export
(downloads); the manual-order customer pickers and all PUT/POST routes (approve, dispatch, deliver, cancel, create).
Order analytics is under Reports (SDL005).
Privacy: dealer_info (mobile, email, GST, address, delivery PIN), delivered_address, farmer_mobile and the FPO contact never
reach the model.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, sub_dealer_tool)
from tools.partner.orders.metrics import add_summary_figures
from tools.partner.orders.scan import SCAN_FIELDS
from tools.partner.orders.totals import compare, complete_summary
from tools.partner.orders.tools import _delivered_between
from tools.shared.scan import scan_dicts
from tools.sub_dealer.orders.metrics import (BOUGHT, SOLD, SUB_DEALER_ORDER_DETAIL_FIELDS, SUB_DEALER_ORDER_HISTORY_FIELDS,
                                        SUB_DEALER_ORDER_LIST_FIELDS, SUB_DEALER_ORDER_TRACKING_FIELDS,
                                        add_sub_dealer_detail_figures, add_sub_dealer_history_figures,
                                        add_sub_dealer_order_figures, add_sub_dealer_tracking_figures, direction_of,
                                        split_by_direction)

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_PAGE = 25
MAX_TRACKED = 40
Direction = Choice("bought = orders the sub-dealer placed with its dealer or partner; sold = orders from its retailers. "
                   "Leave empty for both", BOUGHT, SOLD)


def _has_terms(row: dict[str, Any], terms: str | None) -> bool:
    return not terms or terms.strip().lower() in str(row.get("payment_terms") or "").lower()


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower()
                             for i in row.get("items") or [] if isinstance(i, dict))


def _wanted(row: dict[str, Any], direction: str | None) -> bool:
    return not direction or direction_of(row) == direction


def _decode(result):
    try:
        body = json.loads(result[0])
    except (ValueError, TypeError, IndexError):
        return {}
    return body if isinstance(body, dict) else {}


def _rows_total(body: dict[str, Any]) -> int:
    note = body.get("note") if isinstance(body.get("note"), dict) else {}
    try:
        return int(note.get("rows_total") or 0)
    except (TypeError, ValueError):
        return 0


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_summary(config: RunnableConfig):
    """Counts of ALL the sub-dealer's orders (bought from its dealer or partner and sold to its retailers) by status:
    total, sales order created, invoice, dispatch, in transit, delivered, order closed, collected and total value.
    Already worked out: pending_approval, in_fulfilment, completed, completion_rate_pct and each status's share. It
    also reads the statuses the backend summary leaves out, so approved, ready_for_pickup and cancelled are exact, with
    open_orders, cancel_rate_pct, cancelled_value and sales_value. It has no date filter and does not split bought from
    sold: for that use get_sub_dealer_order_totals. Use for "how many orders are in transit". For the orders use
    list_sub_dealer_orders."""
    first = await call(config, "/orders/order-summary", enrich=add_summary_figures)
    body = _decode(first)
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    approved, ready, (cancelled, _failed) = await asyncio.gather(
        call(config, "/orders/list-orders", dict(status="APPROVED", limit=1)),
        call(config, "/orders/list-orders", dict(status="Ready for Pickup", limit=1)),
        scan_dicts(config, "/orders/list-orders", dict(status="CANCELLED")),
    )
    counts = [_decode(x) for x in (approved, ready)]
    if cancelled is None or not all(c.get("ok") for c in counts):
        body.setdefault("note", {})["split"] = ("approved, ready for pickup and cancelled could not be read, "
                                                "so they are not split here")
        return _result(body)
    complete_summary(body["data"], _rows_total(counts[0]), _rows_total(counts[1]), cancelled.rows, cancelled.total)
    body.setdefault("note", {}).update(cancelled.note())
    return _result(body)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    direction: Direction = None,
    status: Text("Only orders in this status, or 'processing' for every open order, or 'completed'") = None,
    requester_type: Text("Only sold orders placed by these tiers: RETAILER, FARMER, FPO, INFLUENCER, CUSTOMER. Comma-separate several") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the sub-dealer's orders in a period (placed dates), not one page, kept apart for what it BOUGHT
    from its dealer or partner and what it SOLD to its retailers: orders, net amount, average order value, discount,
    tax, cancelled orders and rate, open and overdue counts, by status, month, payment terms, buyer (top 10) and
    product (top 15 by quantity). Cancelled orders are reported apart and left out of sales and product totals. Give
    compare_from and compare_to for an earlier period. Use for "how much did I buy this month", "how much did I sell",
    "which retailer orders most", "units of Urea sold". If note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status, requester_type=requester_type)
    if direction == BOUGHT:
        args["requester_type"] = "SUB_DEALER"
    scan, failure = await scan_dicts(config, "/orders/list-orders", args)
    if failure:
        return failure
    rows = [r for r in scan.rows if _wanted(r, direction)]
    split = split_by_direction(rows, product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(args, direction=direction).items() if v},
                            BOUGHT: split[BOUGHT], SOLD: split[SOLD]}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_dicts(config, "/orders/list-orders",
                                           {**args, "date_from": compare_from, "date_to": compare_to})
        if failure:
            return failure
        before = split_by_direction([r for r in earlier.rows if _wanted(r, direction)], product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **{d: {**compare(split[d], before[d]), "earlier_sales": before[d]["sales"]} for d in (BOUGHT, SOLD)}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def list_sub_dealer_stuck_orders(
    config: RunnableConfig,
    min_days: Num("Only orders in their current status at least this many days (default 0)", ge=0) = None,
    status: Text("Only this status, for example 'Ready for Pickup', 'In Transit' or 'Invoice'. Default: every open order") = None,
    direction: Direction = None,
    limit: Limit = None,
):
    """Open orders of the sub-dealer by how long they have been in their CURRENT status, longest first, with the exact
    days from each order's status history. Each has direction, current_label, days_in_current_status,
    current_status_since, expected_delivery_date, buyer and value. It reads the history of up to 40 open orders (those
    that changed longest ago); the note says how many. Use for "which orders have been stuck more than 5 days" or
    "which retailer orders are waiting for me"."""
    scan, failure = await scan_dicts(config, "/orders/list-orders", dict(status=status or "processing"))
    if failure:
        return failure
    pool = [r for r in scan.rows if _wanted(r, direction)]
    oldest = sorted(pool, key=lambda r: str(r.get("updated_at") or ""))[:MAX_TRACKED]
    histories = await asyncio.gather(*(call(config, "/orders/tracking/{order_id}", dict(order_id=r.get("order_id")),
                                            fields=SUB_DEALER_ORDER_TRACKING_FIELDS,
                                            enrich=add_sub_dealer_tracking_figures, record=True) for r in oldest))
    rows: list[dict[str, Any]] = []
    unread = 0
    for order, result in zip(oldest, histories):
        tracked = _decode(result)
        if not tracked.get("ok") or not isinstance(tracked.get("data"), dict):
            unread += 1
            continue
        t = tracked["data"]
        rows.append({**{k: order.get(k) for k in ("order_number", "order_id", "order_status", "expected_delivery_date",
                                                  "dealer_name", "net_amount")},
                     "direction": direction_of(order), "current_label": t.get("current_label"),
                     "days_in_current_status": t.get("days_in_current_status"),
                     "current_status_since": t.get("current_status_since")})
    floor = min_days or 0
    stuck = sorted((r for r in rows if (r["days_in_current_status"] or 0) >= floor),
                   key=lambda r: -(r["days_in_current_status"] or 0))
    note = {"open_orders": len(pool), "histories_checked": len(rows), "histories_unreadable": unread,
            "complete": scan.complete and len(oldest) == len(pool)}
    return package_result({"data": stuck[: (limit or 20)], "total": len(stuck)}, scan.source, note=note)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def list_sub_dealer_orders(
    config: RunnableConfig,
    search: Text("Order number or buyer name") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status: Sales Order Created, APPROVED, Invoice, Ready for Pickup, Dispatched, In Transit, "
                 "Delivered, Collected, Order Closed or CANCELLED. Or 'processing' for every open order, or "
                 "'completed' for finished ones") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    direction: Direction = None,
    requester_type: Text("Only sold orders placed by these tiers: RETAILER, FARMER, FPO, INFLUENCER, CUSTOMER. Comma-separate several") = None,
    payment_terms: Text("Only orders on these payment terms, for example Credit or Cash") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at or net_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the sub-dealer's orders, one page (at most 100 rows, with the total), newest first: orders it bought from
    its dealer or partner and orders it sold to its retailers, each with `direction`, buyer, status, dates, amounts,
    invoice number and lines with dispatched and delivered quantities. Already worked out: is_open, is_overdue,
    days_late, days_open, days_since_update, and page_totals in the note (orders, open, overdue, net_amount, per
    status and by_direction) for this page only. direction 'sold', payment_terms and product make the tool read every
    matching order and filter here, so the total is exact. It returns 25 orders unless you pass a limit (at most 100):
    when the total is more than the rows returned, ask for a bigger limit or the next skip, or say how many are not
    shown. For counts use get_sub_dealer_order_summary; for sums use get_sub_dealer_order_totals; for finished ones
    with delivery timing use list_sub_dealer_order_history."""
    args = dict(search=search, territory=territory, status=status, priority=priority,
                requester_type="SUB_DEALER" if direction == BOUGHT else requester_type, date_from=date_from,
                date_to=date_to, sort_by=sort_by, sort_dir=sort_dir)
    if direction == SOLD or payment_terms or product:
        scan, failure = await scan_dicts(config, "/orders/list-orders", args)
        if failure:
            return failure
        kept = [r for r in scan.rows if _wanted(r, direction) and _has_terms(r, payment_terms) and _has_product(r, product)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or 20)], "total": len(kept)}, scan.source,
                              SUB_DEALER_ORDER_LIST_FIELDS, add_sub_dealer_order_figures, note=scan.note())
    return await call(config, "/orders/list-orders", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=SUB_DEALER_ORDER_LIST_FIELDS, enrich=add_sub_dealer_order_figures)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def list_sub_dealer_order_history(
    config: RunnableConfig,
    search: Text("Order number or buyer name") = None,
    territory: Text("Territory name") = None,
    direction: Direction = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    delivered_from: Text("Only orders delivered on or after this day, YYYY-MM-DD") = None,
    delivered_to: Text("Only orders delivered on or before this day, YYYY-MM-DD") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the sub-dealer's completed orders (Delivered, Collected, Order Closed), one page, newest first, each with
    `direction`, amounts, lines and delivery timing worked out: delivered_on, delivered_on_time, delivery_delay_days,
    days_to_deliver, quantity totals, delivered_pct and has_shortage; the note has page_totals (on_time_pct,
    avg_days_to_deliver and more) for this page only. date_from/date_to filter the day the order was PLACED;
    delivered_from/delivered_to (or direction) make the tool read every completed order and filter here, so the total
    is exact. Use for "what was delivered last month" or "how many of my sales were late"."""
    if delivered_from or delivered_to or direction:
        scan, failure = await scan_dicts(config, "/orders/order-history", dict(
                search=search, territory=territory, date_from=date_from, date_to=date_to),
                fields=[*SCAN_FIELDS, "direction"])
        if failure:
            return failure
        kept = [r for r in scan.rows if _wanted(r, direction)
                and (not (delivered_from or delivered_to) or _delivered_between(r, delivered_from, delivered_to))]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or 20)], "total": len(kept)}, scan.source,
                              SUB_DEALER_ORDER_HISTORY_FIELDS, add_sub_dealer_history_figures, note=scan.note())
    return await call(config, "/orders/order-history", dict(
            search=search, territory=territory, date_from=date_from, date_to=date_to, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=SUB_DEALER_ORDER_HISTORY_FIELDS, enrich=add_sub_dealer_history_figures)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Full detail of one order: items with ordered, dispatched, delivered and short quantities, buyer, status,
    amounts, invoice, dispatch and delivery details. Already worked out: direction (bought or sold), buyer_name, is_open,
    is_overdue, days_late, days_open, quantity totals and percentages, has_shortage, delivered_on_time,
    delivery_delay_days, days_to_deliver and discount_pct. The buyer's phone, email, GST, address and delivery PIN are
    never shown. Use for "what is in order X" or "was order X delivered on time". Needs the order id from
    list_sub_dealer_orders. For step history and cancel reason use get_sub_dealer_order_tracking."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id),
                      fields=SUB_DEALER_ORDER_DETAIL_FIELDS, enrich=add_sub_dealer_detail_figures, record=True)


@sub_dealer_tool(module="SDL003", roles=BOTH)
async def get_sub_dealer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """Tracking of one order: status history (each status, when reached, note, days_in_status) and worked-out figures:
    direction, current_label, steps_completed, current_status_since, days_in_current_status, days_since_placed,
    days_to_finish, is_cancelled and cancel_reason. Use for "where is order X", "how long has it been in this status" and
    "why was it cancelled". Who did each step and the buyer's contacts are not shown. Needs the order id from
    list_sub_dealer_orders."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id),
                      fields=SUB_DEALER_ORDER_TRACKING_FIELDS, enrich=add_sub_dealer_tracking_figures, record=True)

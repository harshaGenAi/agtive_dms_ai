"""Order management (PRT011): order_service/router.py. Scoped by org in the backend.

Not exposed: /orders/retailer-parent-orders (lists orders across organisations, doc 21);
/orders/dealer/{dealer_id}/analytics and /orders/partner/{partner_id}/analytics (login-only, caller-supplied
id, no ownership check); /orders/my-products (stock picker for the customer-order form, takes an
entity_id with no ownership check); /orders/cancellation-reasons (static list feeding the cancel write);
write routes, exports, B2C/farmer/influencer routes (other portals).
"""
import asyncio
import json
from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from tools._base import (Choice, DateFrom, DateTo, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, partner_tool)
from tools.partner.orders.metrics import (CUSTOMER_PICKER_FIELDS, PARTNER_ORDER_ANALYTICS_FIELDS, PARTNER_ORDER_DETAIL_FIELDS,
                            PARTNER_ORDER_HISTORY_FIELDS, PARTNER_ORDER_LIST_FIELDS, PARTNER_ORDER_TRACKING_FIELDS,
                            _delivery_figures, add_analytics_figures, add_audit_figures, add_customer_figures,
                            add_customer_match_figures, add_history_figures, add_order_detail_figures,
                            add_order_figures, add_summary_figures, add_tracking_figures)
from tools.partner.orders.scan import scan_orders
from tools.partner.orders.totals import compare, complete_summary, summarise

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10, which cuts a plain "show me my
# invoice orders" to ten of fifteen.
DEFAULT_PAGE = 25

# list_stuck_orders reads the history of this many open orders at most, the ones that changed longest ago.
MAX_TRACKED = 40


def _has_terms(row: dict[str, Any], terms: str | None) -> bool:
    return not terms or terms.strip().lower() in str(row.get("payment_terms") or "").lower()


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower() for i in row.get("items") or [])


def _delivered_between(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = _delivery_figures(row)["delivered_on"]
    return bool(day) and (not start or day >= start) and (not end or day <= end)


@partner_tool(module="PRT011")
async def get_order_summary(config: RunnableConfig):
    """Returns counts of orders by status: total, sales order created, invoice, dispatch, in transit,
    delivered, order closed and collected, plus total value. Already worked out: pending_approval,
    in_fulfilment, completed, completion_rate_pct and each status's share of the total. It also reads the
    three statuses the backend summary leaves out, so approved, ready_for_pickup and cancelled are exact,
    with open_orders, cancel_rate_pct, cancelled_value, sales_value (total value without cancelled orders)
    and avg_sales_order_value. split_check is false when those counts do not add up to the backend's own,
    which would mean the data changed between the calls. This summary has no date or dealer filter: for a
    period use get_order_totals. Use for "how many orders are in transit". To see the orders use list_orders."""
    first = await call(config, "/orders/order-summary", enrich=add_summary_figures)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    approved, ready, (cancelled, _failed) = await asyncio.gather(
        call(config, "/orders/list-orders", dict(status="APPROVED", limit=1)),
        call(config, "/orders/list-orders", dict(status="Ready for Pickup", limit=1)),
        scan_orders(config, "/orders/list-orders", dict(status="CANCELLED")),
    )
    counts = [json.loads(x[0]) for x in (approved, ready)]
    if cancelled is None or not all(c.get("ok") for c in counts):
        body["note"]["split"] = "approved, ready for pickup and cancelled could not be read, so they are not split here"
        return _result(body)
    complete_summary(body["data"], counts[0]["note"]["rows_total"], counts[1]["note"]["rows_total"], cancelled.rows, cancelled.total)
    body["note"].update(cancelled.note())
    return _result(body)


@partner_tool(module="PRT011")
async def get_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    dealer_id: Text("Only this buyer's orders") = None,
    territory: Text("Territory name") = None,
    requester_type: Text("Who placed the order: DEALER, SUB_DEALER, RETAILER, FPO, FARMER, INFLUENCER or CUSTOMER. Comma-separate several") = None,
    status: Text("Only orders in this status, or 'processing' for every open order, or 'completed'") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the partner's orders in a period (placed dates), not one page: sales (orders, net amount,
    average order value, discount, coupon and points discount, tax, all without cancelled orders), cancelled orders
    and cancel rate, open and overdue counts, orders by status, by month, by payment terms, by dealer (top 10 by
    value, plus the dealer with the most orders, most open, most overdue and most cancelled) and by product (top 15
    by quantity, plus the product asked for). Cancelled orders are reported apart and left out of sales and product
    totals. Give compare_from and compare_to for an earlier period and the change in orders, value, average and
    discount. With no dates it covers every order; status 'processing' limits it to open orders (for example the products
    still to be delivered). Use for "how much did I sell this month", "average order value",
    "which dealer orders the most", "how much discount", "units of Urea" and "this month against last month". If the
    note says scan.complete is false, only the newest orders were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, dealer_id=dealer_id, territory=territory, requester_type=requester_type,
                status=status)
    scan, failure = await scan_orders(config, "/orders/list-orders", args)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summarise(scan.rows, product)}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/orders/list-orders", {**args, "date_from": compare_from, "date_to": compare_to})
        if failure:
            return failure
        before = summarise(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before),
                           "earlier_sales": before["sales"]}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@partner_tool(module="PRT011")
async def list_stuck_orders(
    config: RunnableConfig,
    min_days: Num("Only orders that have been in their current status at least this many days (default 0)", ge=0) = None,
    status: Text("Only this status, for example 'Ready for Pickup', 'In Transit' or 'Invoice'. Default: every open order") = None,
    limit: Limit = None,
):
    """Lists open orders by how long they have been in their CURRENT status, longest first, with the exact days
    (from each order's status history, not the days since the order last changed). Each has current_label,
    days_in_current_status, current_status_since, expected_delivery_date, buyer and value. It reads the history
    of up to 40 open orders, those that changed longest ago; the note says how many were checked. Use for "which
    orders have been stuck for more than 5 days" and "which orders have waited longest for pickup" (status
    'Ready for Pickup')."""
    scan, failure = await scan_orders(config, "/orders/list-orders", dict(status=status or "processing"))
    if failure:
        return failure
    oldest = sorted(scan.rows, key=lambda r: str(r.get("updated_at") or ""))[:MAX_TRACKED]
    histories = await asyncio.gather(*(call(config, "/orders/tracking/{order_id}", dict(order_id=r["order_id"]),
                                            fields=PARTNER_ORDER_TRACKING_FIELDS, enrich=add_tracking_figures, record=True)
                                       for r in oldest))
    rows: list[dict[str, Any]] = []
    unread = 0
    for order, result in zip(oldest, histories):
        tracked = json.loads(result[0])
        if not tracked.get("ok") or not isinstance(tracked.get("data"), dict):
            unread += 1
            continue
        t = tracked["data"]
        rows.append({**{k: order.get(k) for k in ("order_number", "order_id", "order_status", "expected_delivery_date",
                                                  "dealer_name", "net_amount")},
                     "current_label": t.get("current_label"), "days_in_current_status": t.get("days_in_current_status"),
                     "current_status_since": t.get("current_status_since")})
    floor = min_days or 0
    stuck = sorted((r for r in rows if (r["days_in_current_status"] or 0) >= floor),
                   key=lambda r: -(r["days_in_current_status"] or 0))
    note = {"open_orders": scan.total, "histories_checked": len(rows), "histories_unreadable": unread,
            "complete": scan.complete and len(oldest) == scan.total}
    return package_result({"data": stuck[: (limit or 20)], "total": len(stuck)}, scan.source, note=note)


@partner_tool(module="PRT011")
async def list_orders(
    config: RunnableConfig,
    search: Text("Order number or dealer name") = None,
    dealer_id: Text("Only orders for this dealer id") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status: Sales Order Created, APPROVED, Invoice, Ready for Pickup, Dispatched, "
                 "In Transit, Delivered, Collected, Order Closed or CANCELLED. Or 'processing' for every "
                 "order still open, or 'completed' for finished ones") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    requester_type: Text("Who placed the order: DEALER, SUB_DEALER, RETAILER, FPO, FARMER, INFLUENCER or "
                         "CUSTOMER. Separate several with commas") = None,
    payment_terms: Text("Only orders on these payment terms, for example Credit or Cash") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at or net_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists orders, one page (at most 100 rows shown, with the total), newest first. Each order has its
    number, buyer, status, dates, amounts, invoice number, indent id and lines with dispatched and
    delivered quantities. Figures are already worked out: is_open, is_overdue, days_late (past the
    expected delivery date), days_open and days_since_update on each order, and page_totals in the note
    (orders, open, overdue, net_amount and a count per status) for the orders on this page only. Use to
    find orders by status, buyer, territory, priority, who placed them or date, e.g. "overdue orders" or
    "orders for dealer X". payment_terms and product make the tool read every matching order and filter here, so
    the total is exact; the note says how many were read. It returns 25 orders unless you pass a limit (at most 100):
    when the total is more than the rows returned, ask for a bigger limit or the next skip before listing "all" of
    them, or say how many are not shown. For all-time counts use get_order_summary; for sums and
    groupings use get_order_totals; for delivered ones use list_order_history."""
    if payment_terms or product:
        scan, failure = await scan_orders(config, "/orders/list-orders", dict(
                search=search, dealer_id=dealer_id, territory=territory, status=status, priority=priority,
                requester_type=requester_type, date_from=date_from, date_to=date_to, sort_by=sort_by, sort_dir=sort_dir))
        if failure:
            return failure
        kept = [r for r in scan.rows if _has_terms(r, payment_terms) and _has_product(r, product)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or 20)], "total": len(kept)}, scan.source,
                              PARTNER_ORDER_LIST_FIELDS, add_order_figures, note=scan.note())
    return await call(config, "/orders/list-orders", dict(
            search=search, dealer_id=dealer_id, territory=territory, status=status, priority=priority,
            requester_type=requester_type, date_from=date_from, date_to=date_to, sort_by=sort_by,
            sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_ORDER_LIST_FIELDS, enrich=add_order_figures)


@partner_tool(module="PRT011")
async def get_order(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Returns the full detail of one order: items with ordered, dispatched, delivered and short
    quantities, buyer, status, amounts, invoice, dispatch and delivery details. Already worked out:
    is_open, is_overdue, days_late, days_open, days_since_update, quantity totals and percentages,
    has_shortage, delivered_on_time, delivery_delay_days, days_to_deliver and discount_pct. Use for
    "what is in order X" or "was order X delivered on time". Needs the order id from list_orders.
    For the step-by-step history and the cancel reason use get_order_tracking."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id),
                      fields=PARTNER_ORDER_DETAIL_FIELDS, enrich=add_order_detail_figures, record=True)


@partner_tool(module="PRT011")
async def get_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Returns the tracking of one order: its status history (each status, when it was reached, the note and
    days_in_status), the buyer, and worked-out figures: current_label, steps_completed, current_status_since,
    days_in_current_status, days_since_placed, days_to_finish, is_cancelled and cancel_reason. Use for "where is
    order X", "how long has it been in this status", "how long did it take" and "why was it cancelled" (cancel_reason).
    Who did each step is not here: the notes say "by a user" because the backend stores only an id. Needs the order
    id from list_orders."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id),
                      fields=PARTNER_ORDER_TRACKING_FIELDS, enrich=add_tracking_figures, record=True)


@partner_tool(module="PRT009")
async def get_order_analytics(
    config: RunnableConfig,
    dealer_id: Text("Only this dealer's orders") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only orders with a product in this category id") = None,
    territory: Text("Territory name, partial match") = None,
    zone_name: Text("Zone: North, South, East, West or Central") = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Returns order analytics for a period, with the dates it covers in `period`: summary (orders, pending,
    completed, cancelled, completion rate, purchase returns, each against the period before it), weekly order
    trend with a summary (busiest week, average a week), status mix, indent value against order value (per week
    and in total, with order_to_indent_pct), top ordered products and most returned products (each with rank,
    average price and share). With no dates it covers the last 30 days. order_conversion_rate is completed orders
    over all orders, not indents turned into orders. Use for "which products sell most", "how did this month
    compare with last" or "what is my cancel rate"; add dealer_id for one dealer. For all-time counts use
    get_order_summary."""
    return await call(config, "/orders/analytics", dict(
            dealer_id=dealer_id, date_from=date_from, date_to=date_to, category_id=category_id,
            territory=territory, zone_name=zone_name, top_products_limit=top_products_limit),
            fields=PARTNER_ORDER_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: add_analytics_figures(rows, date_from, date_to))


@partner_tool(module="PRT011")
async def list_order_history(
    config: RunnableConfig,
    search: Text("Order number or dealer name") = None,
    dealer_id: Text("Only completed orders for this dealer id") = None,
    territory: Text("Territory name") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    delivered_from: Text("Only orders delivered on or after this day, YYYY-MM-DD") = None,
    delivered_to: Text("Only orders delivered on or before this day, YYYY-MM-DD") = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists completed orders (Delivered, Collected, Order Closed), one page (at most 100 rows shown, with
    the total), newest first, with buyer, status, amounts, lines and delivery timing worked out: delivered_on,
    delivered_on_time, delivery_delay_days, days_to_deliver, quantity totals, delivered_pct and has_shortage.
    The note has page_totals (orders, net_amount, by_status, delivered_on_time, delivered_late, on_time_pct,
    avg_days_to_deliver, orders_with_shortage) for this page only. Careful: date_from and date_to filter the
    day the order was PLACED. For the day it was DELIVERED use delivered_from and delivered_to: the tool then
    reads every completed order, filters on delivered_on, and the total is exact. Use for "what was delivered
    last month" or "how many were late". For orders still open use list_orders."""
    if delivered_from or delivered_to:
        scan, failure = await scan_orders(config, "/orders/order-history", dict(
                search=search, dealer_id=dealer_id, territory=territory, date_from=date_from, date_to=date_to,
                sort_by=sort_by, sort_dir=sort_dir))
        if failure:
            return failure
        kept = [r for r in scan.rows if _delivered_between(r, delivered_from, delivered_to)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or 20)], "total": len(kept)}, scan.source,
                              PARTNER_ORDER_HISTORY_FIELDS, add_history_figures, note=scan.note())
    return await call(config, "/orders/order-history", dict(
            search=search, dealer_id=dealer_id, territory=territory, date_from=date_from, date_to=date_to,
            sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit),
            fields=PARTNER_ORDER_HISTORY_FIELDS, enrich=add_history_figures)


@partner_tool(module="PRT011")
async def list_order_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "APPROVE", "DISPATCH", "IN_TRANSIT", "READY_FOR_PICKUP",
                   "COLLECT", "DELIVER", "CLOSE", "CANCEL") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of order events across the partner's network, newest first: the action, who
    did it, their role and when. Each entry also has order_number (read from the description), created_on
    and days_ago, and the note has page_totals (entries, orders_touched, and counts by action, person and
    role) for this page only. It records approve, dispatch, in transit, ready for pickup, collect, deliver
    and close, and reorders. It does NOT record cancellations, order placement or invoice creation, so for
    "who cancelled order X" or one order's full history use get_order_tracking. It cannot be filtered by
    order, so to find one order's entries narrow by date and action. For the order itself use get_order."""
    return await call(config, "/orders/audit-logs", dict(
            action=action, date_from=date_from, date_to=date_to, skip=skip, limit=limit),
            enrich=add_audit_figures)


@partner_tool(module="PRT011")
async def find_customers_for_order(
    config: RunnableConfig,
    search: Annotated[str, Field(description="Customer name, code or mobile, at least 2 characters", min_length=2)],
    limit: Limit = None,
):
    """Searches the customers a partner can place a manual order for: the partner's own dealers, sub-dealers and
    retailers, and registered farmers, FPOs and influencers on the platform. Needs a search text, it does not list
    everyone. Each customer has name, type, code, masked mobile, city, state, order_via, can_order and
    in_dealer_network (a dealer, sub-dealer or retailer of the partner, not a farmer or FPO); the note has
    page_totals with counts by type. At most the limit are returned, with no further pages, so narrow the search
    if the customer is not there. Use for "find customer X" or "is Y a dealer of mine". To check whether a mobile
    or email already belongs to an account use find_customer_by_contact."""
    return await call(config, "/orders/manual-order-customers", dict(search=search, limit=limit),
                      fields=CUSTOMER_PICKER_FIELDS, enrich=add_customer_figures)


@partner_tool(module="PRT011")
async def find_customer_by_contact(
    config: RunnableConfig,
    mobile: Text("Mobile number, any format; matched on the last 10 digits") = None,
    email: Text("Email address") = None,
):
    """Checks whether a mobile number or email already belongs to an account, before a walk-in sale. Give a
    mobile, an email, or both. Returns that customer (name, type, code, masked mobile, city, state, can_order,
    in_dealer_network), or null when there is no account. If the account exists but the partner cannot order
    for it, can_order is false and the name is not shown: it only says the number is taken. To search by name
    or code use find_customers_for_order."""
    return await call(config, "/orders/manual-order-customers/lookup", dict(mobile=mobile, email=email),
                      fields=CUSTOMER_PICKER_FIELDS, enrich=add_customer_match_figures, record=True)

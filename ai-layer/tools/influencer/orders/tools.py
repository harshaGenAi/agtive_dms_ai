"""Influencer orders: order_service/router.py, the /orders/influencer/... GET routes.

Both call _require_influencer and read by the caller's own user_id (list_orders_placed_by,
get_order_for_influencer), so only orders the influencer placed are visible: those placed for a farmer (requester_type FARMER)
and the influencer's own purchases (requester_type INFLUENCER). Orders attributed to the influencer's referral links are in
campaigns.py (list_influencer_campaign_orders).

The worked-out figures are in influencer_orders_metrics.py (built on the farmer and partner helpers) and the totals in
influencer_orders_totals.py. The farmer is named by name and farmer code only: the backend also sends the farmer's mobile.
The backend defaults the status filter to "completed"; these tools default to ALL statuses, so "orders I placed" is complete.

Not exposed: cart, checkout, reorder and cancel routes (writes), and the generic /orders/* routes (for an influencer they scope
by user id, which does not match how influencer orders are stored).
The fields left out, and why, are in tasks/2026-12-04/influencer-orders-inforders/.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Limit, Required, Skip, Text, _fail, call, influencer_tool, package_result
from tools.partner.orders.totals import compare as compare_orders
from tools.retailer.support.metrics import safe_scan
from tools.influencer.orders import metrics as im
from tools.influencer.orders import totals as it

ROLES = ("Influencer",)
DEFAULT_PAGE = 25
_STATUS = "completed, processing (every open order), all (default), or an exact order status such as Ready for Pickup"
_PERIOD = "Start of an earlier period to compare with, YYYY-MM-DD"


async def scan_orders(config: RunnableConfig, args: dict[str, Any], fields: list[Any]):
    """Every page of the influencer's order history. A reply with no rows is an empty scan, not an error."""
    scan, failure = await safe_scan(config, "/orders/influencer/order-history", args, fields=fields)
    if scan is not None:
        scan.rows = [r for r in scan.rows if isinstance(r, dict)]
        for r in scan.rows:
            im._who(r)
    return scan, failure


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower()
                             for i in row.get("items") or [] if isinstance(i, dict))


@influencer_tool(roles=ROLES)
async def list_influencer_placed_orders(
    config: RunnableConfig,
    farmer_id: Text("Only this farmer's orders: farmer_id from list_influencer_farmers") = None,
    status: Text(_STATUS) = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    product: Text("Only orders with this product (part of the name); reads every order, so the total is exact") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the orders the influencer placed, newest first, 25 unless you pass a limit (at most 100), for a farmer or for themselves, with the total. Each has order number, status and status_label, placed_for (farmer or self), farmer name and farmer code, dates, the products (quantity, price, amount), net amount, discounts, invoice number and the retailer_id. Already worked out: is_open, is_overdue, is_ready_for_pickup, days_waiting_for_pickup, is_collected and days_open; the note has this page's totals. All statuses by default (the backend alone would show only completed). The farmer's phone number is never returned. Use for "orders I placed for my farmers", "which orders are ready for pickup" (status Ready for Pickup) or "orders from last month". For totals over a period use get_influencer_placed_order_totals; for commission-earning referral orders use list_influencer_campaign_orders."""
    args = dict(farmer_id=farmer_id, status=status or "all", date_from=date_from, date_to=date_to)
    if product:
        scan, failure = await scan_orders(config, args, im.INFLUENCER_ORDER_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if _has_product(r, product)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              im.INFLUENCER_ORDER_LIST_FIELDS, im.add_influencer_order_figures, note=scan.note())
    return await call(config, "/orders/influencer/order-history", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=im.INFLUENCER_ORDER_LIST_FIELDS, enrich=im.add_influencer_order_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_placed_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text(_STATUS) = None,
    farmer_id: Text("Only this farmer's orders: farmer_id from list_influencer_farmers") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text(_PERIOD) = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the orders the influencer placed in a period (the day each was placed), not one page: number of orders and value (sales.net_amount, cancelled orders left out and reported apart), average order value, discounts, coupon and reward-point savings, tax, by status, month, payment terms and product (top 15), by_farmer (the farmers with the most orders and value, names and farmer codes only, with orders ready for pickup), placed_for (orders for farmers against own purchases) and awaiting_pickup. Give compare_from and compare_to for an earlier period. Use for "how many orders have I placed this month", "how much did my farmers order", "which farmer orders most" or "how many kg of Urea". If note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(farmer_id=farmer_id, status=status or "all", date_from=date_from, date_to=date_to)
    scan, failure = await scan_orders(config, args, im.INFLUENCER_ORDER_SCAN_FIELDS)
    if failure:
        return failure
    summary = it.summarise_influencer_orders(scan.rows, product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status,
                                                            farmer_id=farmer_id).items() if v}, **summary}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, {**args, "date_from": compare_from, "date_to": compare_to},
                                             im.INFLUENCER_ORDER_SCAN_FIELDS)
        if failure:
            return failure
        before = it.summarise_influencer_orders(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **compare_orders(summary, before), "earlier_spend": before["sales"]["net_amount"]}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@influencer_tool(roles=ROLES)
async def get_influencer_placed_order_tracking(
    config: RunnableConfig, order_id: Required("Order id (the order_id field) from list_influencer_placed_orders, not the order number"),
):
    """The progress of one order the influencer placed: the status history (each status, when reached, days_in_status), the retailer_name, and worked out: current_label, steps_completed, current_status_since, days_in_current_status, days_since_placed, approved_on and days_to_approve, ready_for_pickup_on, days_waiting_for_pickup (ready and not yet collected), collected_on and days_to_collect, is_cancelled with cancel_reason, and is_terminal. Only works for orders the influencer placed. Use for "where is my order", "has it been approved" or "when was it ready for pickup". Needs the order id from list_influencer_placed_orders."""
    return await call(config, "/orders/influencer/tracking/{order_id}", dict(order_id=order_id),
                      fields=im.INFLUENCER_ORDER_TRACKING_FIELDS, enrich=im.add_influencer_tracking_figures, record=True)

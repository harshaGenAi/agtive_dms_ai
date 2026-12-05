"""Retailer orders (RET002): order_service/router.py. The backend scopes by the caller's org.

A retailer is a BUYER from its supplier and a SELLER to farmers, so two sets of orders exist (see
retailer_orders_metrics.py for the checks behind this):

  bought  the orders it PLACED with its supplier (requester_type RETAILER). /orders/list-orders, /orders/order-summary
          return only these. Tools: get_retailer_order_summary, list_retailer_orders, get_retailer_order_totals.
  sold    the orders farmers, influencers and walk-in customers placed AT the retailer (parent_type RETAILER, a pickup
          flow). Only /orders/retailer-parent-orders lists them; it is scoped to the caller (partner_id = own org), so it IS
          exposed here. Tools: list_retailer_customer_orders, get_retailer_customer_order_totals.
  get-order and tracking accept both (the buyer or the seller may read an order): get_retailer_order and
  get_retailer_order_tracking carry `direction`.

Not exposed: the dealer_id drill-down filter, order-history (list-orders with a status covers it), the audit-log route
(network-wide), the analytics route (its scope is the purchases; the totals tool gives the same answers), reorder, cancel,
approve, create-invoice, dispatch, in-transit, ready-for-pickup, collect, deliver, close and the other state changes
(writes), export (binary), the farmer/influencer routes, and /orders/my-products (own stock, in catalog.py).
Privacy: no phone (farmer_mobile, a walk-in's phone, dealer_info), no delivery PIN (dealer_otp), no address, no GST.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, retailer_tool)
from tools.partner.orders.totals import compare, complete_summary, summarise
from tools.partner.orders.scan import SCAN_FIELDS
from tools.retailer.orders.metrics import (BOUGHT, CUSTOMER_ORDER_LIST_FIELDS, CUSTOMER_SCAN_FIELDS, PURCHASE_SCAN_FIELDS,
                                      RETAILER_ORDER_DETAIL_FIELDS, RETAILER_ORDER_TRACKING_FIELDS,
                                      RETAILER_PURCHASE_LIST_FIELDS, SOLD, add_customer_order_figures,
                                      add_purchase_figures, add_retailer_detail_figures, add_retailer_summary_figures,
                                      add_retailer_tracking_figures, purchase_rows_named, sold_flags)
from tools.retailer.orders.totals import PATH, _unpack, scan_customer_orders, summarise_customer_orders
from tools.retailer.support.metrics import safe_scan
from tools.partner.orders import metrics as om

ROLES = ("Retailer Admin", "Retailer")
DEFAULT_PAGE = 25


def _has_text(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower()
                             for i in row.get("items") or [] if isinstance(i, dict))


def _within(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = om._day(row.get("created_at"))
    return (not start or bool(day and day.isoformat() >= start)) and (not end or bool(day and day.isoformat() <= end))


def _rename_supplier(out: dict[str, Any]) -> dict[str, Any]:
    """The partner grouping calls the counterparty 'dealer'; for a retailer's purchases it is the supplier."""
    group = out.pop("by_dealer", None)
    if isinstance(group, dict):
        text = json.loads(json.dumps(group).replace('"dealer"', '"supplier"').replace('"dealers"', '"suppliers"'))
        for entry in text.get("top_by_value", []):
            entry.pop("dealer_id", None)
        out["by_supplier"] = text
    return out


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_summary(config: RunnableConfig):
    """Counts of the orders the retailer PLACED with its supplier by status: total, sales order, invoice, dispatch, in
    transit, delivered, order closed, collected and total value, with pending_approval, in_fulfilment, completed,
    completion_rate_pct and each status's share. It also reads the statuses the backend summary leaves out, so approved,
    ready_for_pickup and cancelled are exact, with open_orders, cancel_rate_pct, cancelled_value and sales_value. Under
    `customer_orders` it gives the backend's counts of the orders farmers and other customers placed AT the retailer
    (total, sales order created = waiting for my approval, approved, ready for pickup, collected, cancelled). No date
    filter: for periods use get_retailer_order_totals and get_retailer_customer_order_totals. Use for "how many orders
    are in transit" or "how many customer orders are waiting for me". For the orders use list_retailer_orders or
    list_retailer_customer_orders."""
    first = await call(config, "/orders/order-summary", enrich=add_retailer_summary_figures)
    try:
        body = json.loads(first[0])
    except (ValueError, TypeError):
        return first
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    approved, ready, cancelled, mine = await asyncio.gather(
        call(config, "/orders/list-orders", dict(status="APPROVED", limit=1)),
        call(config, "/orders/list-orders", dict(status="Ready for Pickup", limit=1)),
        safe_scan(config, "/orders/list-orders", dict(status="CANCELLED"), fields=SCAN_FIELDS),
        call(config, PATH, dict(limit=1), fields=["order_id"]))
    note = body.setdefault("note", {})
    counts = [json.loads(x[0]) for x in (approved, ready)]
    scan = cancelled[0]
    if scan is None or not all(c.get("ok") for c in counts):
        note["split"] = "approved, ready for pickup and cancelled could not be read, so they are not split here"
    else:
        complete_summary(body["data"], (counts[0].get("note") or {}).get("rows_total") or 0,
                         (counts[1].get("note") or {}).get("rows_total") or 0, scan.rows, scan.total)
        note.update(scan.note())
    _, _, summary, _, failure = _unpack(mine)
    if failure is None and summary is not None:
        body["data"]["customer_orders"] = {
            "total": summary.get("total", 0), "waiting_for_my_approval": summary.get("sales_order_created", 0),
            "approved": summary.get("approved", 0), "ready_for_pickup": summary.get("ready_for_pickup", 0),
            "collected": summary.get("collected", 0), "cancelled": summary.get("cancelled", 0),
            "basis": "orders customers placed at the retailer (pickup flow); the backend counts only these six statuses"}
    else:
        note["customer_orders"] = "the customer-order counts could not be read"
    return _result(body)


@retailer_tool(module="RET002", roles=ROLES)
async def list_retailer_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    territory: Text("Territory name") = None,
    status: Text("Order status: Sales Order Created, APPROVED, Invoice, Dispatched, In Transit, Delivered, Collected, "
                 "Order Closed or CANCELLED. Or 'processing' for every open order, or 'completed'") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    supplier: Text("Part of the supplier's name") = None,
    payment_terms: Text("Only orders on these payment terms, for example Credit or Cash") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at or net_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the orders the retailer PLACED with its supplier (purchases), one page (at most 100 rows, with the total),
    newest first: order number, supplier (seller_name, seller_code, seller_type), status and status_label, dates,
    amounts, invoice number and lines with dispatched and delivered quantities. Already worked out: direction (always
    bought here), is_open, is_overdue, days_late, days_open, days_since_update, and page_totals in the note (orders,
    open, overdue, net_amount, by status and by supplier) for this page only. supplier, payment_terms and product make
    the tool read every matching order and filter here, so the total is exact. It returns 25 orders unless you pass a
    limit: when the total is more than the rows returned, ask for a bigger limit or the next skip, or say how many are
    not shown. Orders customers placed at the retailer are NOT here: use list_retailer_customer_orders. For counts use
    get_retailer_order_summary; for sums use get_retailer_order_totals."""
    args = dict(search=search, territory=territory, status=status, priority=priority, date_from=date_from,
                date_to=date_to, sort_by=sort_by, sort_dir=sort_dir)
    if supplier or payment_terms or product:
        scan, failure = await safe_scan(config, "/orders/list-orders", args, fields=PURCHASE_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if _has_text(r, supplier, "seller_name", "seller_code")
                and _has_text(r, payment_terms, "payment_terms") and _has_product(r, product)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              RETAILER_PURCHASE_LIST_FIELDS, add_purchase_figures, note=scan.note())
    return await call(config, "/orders/list-orders", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=RETAILER_PURCHASE_LIST_FIELDS, enrich=add_purchase_figures)


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders or list_retailer_customer_orders")):
    """Full detail of one order, either one the retailer placed with its supplier or one a customer placed at the
    retailer: items with ordered, dispatched, delivered and short quantities, status, amounts, invoice, dispatch and
    delivery details. For a customer order it names the buyer (buyer_name, buyer_type) and the pickup state. Already worked
    out: direction (bought or sold), status_label, is_open, is_overdue, days_late, days_open, quantity totals and
    percentages, has_shortage, delivered_on_time, delivery_delay_days, days_to_deliver, discount_pct, and for sold orders
    is_awaiting_my_approval, is_ready_for_pickup, days_waiting_for_pickup, is_collected. Phones, addresses, GST and the
    delivery PIN are never shown. Use for "what is in order X". Needs the order id from list_retailer_orders or
    list_retailer_customer_orders. For delivery progress use get_retailer_order_tracking; for its invoice use
    get_retailer_invoice_by_order."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id),
                      fields=RETAILER_ORDER_DETAIL_FIELDS, enrich=add_retailer_detail_figures, record=True)


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders or list_retailer_customer_orders")):
    """Tracking of one order, either the retailer's own purchase or a customer's order at the retailer: status history
    (each status, when reached, note, days_in_status) and worked-out figures: direction, status_label, current_label,
    steps_completed, current_status_since, days_in_current_status, days_since_placed, days_to_finish, is_cancelled and
    cancel_reason. For a customer order (a pickup flow) it adds approved_on, days_to_approve, ready_for_pickup_on,
    collected_on, days_to_collect and days_waiting_for_pickup. Use for "where is order X", "how long has it been in this
    status", "why was it cancelled" and "when did the farmer collect". Who did each step is not shown. Needs the order id
    from list_retailer_orders or list_retailer_customer_orders."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id),
                      fields=RETAILER_ORDER_TRACKING_FIELDS, enrich=add_retailer_tracking_figures, record=True)


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only orders in this status, or 'processing' for every open order, or 'completed'") = None,
    supplier: Text("Only this supplier (part of the name)") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the orders the retailer PLACED with its supplier in a period (placed dates), not one page:
    orders, net amount, average order value, discount, tax, cancelled orders and rate, open and overdue counts, by status,
    month, payment terms, supplier (top 10) and product (top 15 by quantity). Cancelled orders are reported apart and left
    out of the purchase and product totals. Give compare_from and compare_to for an earlier period. Use for "how much did
    I buy this month", "which supplier do I buy most from", "units of Urea bought". For what customers bought from the
    retailer use get_retailer_customer_order_totals. If note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await safe_scan(config, "/orders/list-orders", args, fields=PURCHASE_SCAN_FIELDS)
    if failure:
        return failure
    pick = [r for r in scan.rows if _has_text(r, supplier, "seller_name", "seller_code")]
    out = _rename_supplier(summarise(purchase_rows_named(pick), product))
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(args, supplier=supplier).items() if v}, "purchases": out}
    note = scan.note()
    if compare_from:
        earlier, failure = await safe_scan(config, "/orders/list-orders", {**args, "date_from": compare_from, "date_to": compare_to},
                                           fields=PURCHASE_SCAN_FIELDS)
        if failure:
            return failure
        before = summarise(purchase_rows_named([r for r in earlier.rows if _has_text(r, supplier, "seller_name", "seller_code")]), product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **compare(out, before), "earlier_purchases": before["sales"]}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@retailer_tool(module="RET002", roles=ROLES)
async def list_retailer_customer_orders(
    config: RunnableConfig,
    search: Text("Order number or a product name") = None,
    status: Text("Order status: Sales Order Created (waiting for my approval), APPROVED, Invoice, Ready for Pickup, "
                 "Collected, Order Closed or CANCELLED") = None,
    buyer: Text("Part of the customer's name") = None,
    buyer_type: Choice("Who placed it", "FARMER", "INFLUENCER", "CUSTOMER") = None,
    awaiting_my_approval: Flag("Only orders still waiting for the retailer to approve") = None,
    ready_for_pickup: Flag("Only orders ready for the customer to collect") = None,
    min_days_waiting: Num("Only ready-for-pickup orders waiting at least this many days", ge=0, le=3650) = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the orders farmers, influencers and walk-in customers placed AT the retailer (a pickup flow), one page,
    newest first (25 unless you pass a limit, at most 100, with the total): order number, buyer_name, buyer_type,
    status and status_label, dates, expected pickup date, amounts, invoice number and lines. Already worked out:
    direction (always sold here), is_awaiting_my_approval, is_ready_for_pickup, days_waiting_for_pickup, is_collected,
    is_open, is_overdue, days_open, and page_totals in the note (awaiting my approval, ready for pickup, collected, by
    buyer type) for this page only. Customer phone numbers and delivery PINs are never shown. buyer, buyer_type,
    awaiting_my_approval, ready_for_pickup, min_days_waiting, product and the dates make the tool read every matching
    order and filter here, so the total is exact. note.backend_summary has the backend's own counts by status. Use for
    "orders waiting for my approval", "which farmer orders are ready for pickup", "orders from farmer X". For the
    retailer's own purchases use list_retailer_orders; for sums use get_retailer_customer_order_totals."""
    if awaiting_my_approval:
        status = status or "Sales Order Created"
    if ready_for_pickup or min_days_waiting is not None:
        status = status or "Ready for Pickup"
    backend = dict(search=search, status=status)
    if buyer or buyer_type or product or date_from or date_to or min_days_waiting is not None:
        scan, summary, failure = await scan_customer_orders(config, backend)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            sold_flags(probe, today)
            if buyer and buyer.strip().lower() not in probe["buyer_name"].lower():
                continue
            if buyer_type and str(row.get("requester_type") or "").upper() != buyer_type:
                continue
            if not _within(row, date_from, date_to) or not _has_product(row, product):
                continue
            if min_days_waiting is not None and (probe["days_waiting_for_pickup"] or 0) < min_days_waiting:
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              CUSTOMER_ORDER_LIST_FIELDS, add_customer_order_figures,
                              note={**scan.note(), "backend_summary": summary})
    first = await call(config, PATH, dict(**backend, skip=skip, limit=limit or DEFAULT_PAGE), fields=CUSTOMER_SCAN_FIELDS)
    rows, total, summary, source, failure = _unpack(first)
    if failure:
        return failure
    return package_result({"data": rows, "total": total}, source, CUSTOMER_ORDER_LIST_FIELDS, add_customer_order_figures,
                          note={"backend_summary": summary})


@retailer_tool(module="RET002", roles=ROLES)
async def get_retailer_customer_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only orders in this status, for example Collected or Ready for Pickup") = None,
    buyer_type: Choice("Who placed it", "FARMER", "INFLUENCER", "CUSTOMER") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the orders customers placed AT the retailer in a period (placed dates), not one page: orders,
    net amount, average order value, discount, tax, cancelled orders and rate; the pickup position (awaiting_my_approval
    with value, approved, invoiced, ready_for_pickup with value and the oldest wait in days, collected and the collected
    rate); open and overdue counts, by status, month, buyer type, buyer (top 10) and product (top 15 by quantity).
    Cancelled orders are reported apart and left out of sales and product totals. Give compare_from and compare_to for an
    earlier period. Use for "how much did farmers buy from me this month", "how many orders are waiting for pickup",
    "who are my best customers", "units of Urea sold". For the retailer's own purchases use get_retailer_order_totals. If
    note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    scan, summary, failure = await scan_customer_orders(config, dict(status=status))
    if failure:
        return failure

    def pick(rows: list[dict[str, Any]], start: str | None, end: str | None) -> list[dict[str, Any]]:
        return [r for r in rows if _within(r, start, end)
                and (not buyer_type or str(r.get("requester_type") or "").upper() == buyer_type)]

    out = summarise_customer_orders(pick(scan.rows, date_from, date_to), product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status,
                                                            buyer_type=buyer_type).items() if v},
                            SOLD: out}
    note = scan.note()
    if compare_from:
        before = summarise_customer_orders(pick(scan.rows, compare_from, compare_to), product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **compare(out, before), "earlier_sales": before["sales"]}
    note["backend_summary"] = summary
    return package_result({"data": data}, scan.source, record=True, note=note)

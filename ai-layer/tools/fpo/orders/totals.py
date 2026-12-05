"""Totals over ALL of an FPO's orders, invoices and indents, and how much of each indent has arrived (FPO-O).

Pure functions over rows already read (see fpo_orders_scan.py, which reads every page of a list route). Nothing here calls the
backend. They reuse the partner arithmetic (partner/order_totals.py, invoice_totals.py, retailer_indents_metrics.summarise_retailer_indents)
and name the other party the SUPPLIER: an FPO is always the buyer, so the partner grouping `by_dealer` becomes `by_supplier`.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.invoices.totals import compare as compare_invoices
from tools.partner.invoices.totals import summarise_invoices
from tools.partner.orders.metrics import _day, _money, _pct
from tools.partner.orders.totals import _cancelled
from tools.partner.orders.totals import compare as compare_orders
from tools.partner.orders.totals import summarise
from tools.retailer.indents.metrics import summarise_retailer_indents
from tools.fpo.orders import metrics as fm

__all__ = ["compare_orders", "compare_invoices", "summarise_fpo_orders", "summarise_fpo_invoices", "summarise_fpo_indents",
           "fulfilment"]

_RENAME = {"dealer": "supplier", "dealers": "suppliers", "dealer_code": "supplier_code"}


def _supplierise(value: Any) -> Any:
    """A partner grouping with its 'dealer' words changed to 'supplier' and the internal dealer_id dropped."""
    if isinstance(value, dict):
        return {_RENAME.get(k, k): _supplierise(v) for k, v in value.items() if k != "dealer_id"}
    if isinstance(value, list):
        return [_supplierise(v) for v in value]
    return value


def _row_list(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _name(row: dict[str, Any]) -> str:
    return str(row.get("supplier_name") or "Unknown supplier")


# ---- orders -----------------------------------------------------------------------------------------

def _receipt(rows: list[dict[str, Any]], today: date) -> dict[str, Any]:
    """Where the FPO's goods are: waiting for the supplier, on the way, received (with shortages and lateness). Cancelled orders are left out."""
    live = [r for r in rows if not _cancelled(r)]
    waiting = [r for r in live if str(r.get("order_status")) == "Sales Order Created"]
    invoiced = [r for r in live if str(r.get("order_status")) in ("APPROVED", "Invoice")]
    way = [r for r in live if str(r.get("order_status")) in fm.ON_THE_WAY]
    got = [r for r in live if str(r.get("order_status")) in fm.RECEIVED_STATUSES]

    def block(group: list[dict[str, Any]]) -> dict[str, Any]:
        return {"orders": len(group), "net_amount": round(sum(_money(r.get("net_amount")) for r in group), 2)}

    waits = [(today - _day(r.get("updated_at"))).days for r in way if _day(r.get("updated_at"))]
    short_orders = short_units = on_time = late = 0
    days: list[int] = []
    for r in got:
        items = [i for i in (r.get("items") or []) if isinstance(i, dict)]
        shortage = sum(_money(i.get("shortage_qty")) for i in items)
        short_orders += bool(shortage > 0 or r.get("isShortDispatched"))
        short_units += shortage
        delivery = r.get("delivery_details") if isinstance(r.get("delivery_details"), dict) else {}
        arrived = _day(delivery.get("delivered_at") or delivery.get("delivered_datetime"))
        due, placed = _day(r.get("expected_delivery_date")), _day(r.get("created_at"))
        if arrived and due:
            on_time += arrived <= due
            late += arrived > due
        if arrived and placed:
            days.append((arrived - placed).days)
    return {
        "waiting_for_supplier": block(waiting), "invoiced_not_dispatched": block(invoiced),
        "on_the_way": {**block(way), "longest_on_the_way_days": max(waits, default=None)},
        "received": {**block(got), "with_shortage": short_orders, "units_short": round(short_units, 2),
                     "delivered_on_time": on_time, "delivered_late": late,
                     "avg_days_to_deliver": round(sum(days) / len(days), 1) if days else None},
    }


def summarise_fpo_orders(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The partner order totals for the FPO's purchases, by supplier, plus where the goods are (`receipt`)."""
    rows = _row_list(rows)
    mapped = [{**r, "dealer_name": _name(r), "dealer_id": r.get("supplier_code")} for r in rows]
    s = summarise(mapped, product)
    s["by_supplier"] = _supplierise(s.pop("by_dealer"))
    s["purchases"] = s.pop("sales")
    s.pop("by_payment_terms", None)        # an FPO order has no payment terms (never set)
    s["receipt"] = _receipt(rows, om._today())
    return s


def compare_purchases(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    return compare_orders({**current, "sales": current["purchases"]}, {**earlier, "sales": earlier["purchases"]})


# ---- invoices ---------------------------------------------------------------------------------------

def summarise_fpo_invoices(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The partner invoice totals for the invoices raised to the FPO, with by_dealer named by_supplier."""
    rows = _row_list(rows)
    fm.prepare_invoice_rows(rows)
    s = summarise_invoices(rows)
    s["by_supplier"] = _supplierise(s.pop("by_dealer"))
    s["i_owe"] = {"outstanding": s["unpaid"]["outstanding"], "past_due": s["past_due"]["amount"],
                  "invoices_unpaid": s["unpaid"]["count"]}
    return s


# ---- indents ----------------------------------------------------------------------------------------

def summarise_fpo_indents(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The retailer indent totals (by supplier, by product, open and aged) plus how many can still be cancelled."""
    rows = _row_list(rows)
    s = summarise_retailer_indents(rows, product)
    cancellable = [r for r in rows if str(r.get("status") or "") in fm.CANCELLABLE]
    s["cancellable"] = {"indents": len(cancellable), "value": round(sum(_money(r.get("grand_total")) for r in cancellable), 2)}
    return s


# ---- how much of each indent has arrived ------------------------------------------------------------

def fulfilment(indents: list[dict[str, Any]], orders: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Per indent that was approved (fully or partly): quantity asked, approved, ordered, delivered and still to arrive.

    An order is made from an indent at approval (order.source_indent_id), its quantity is the approved quantity (the requested one when
    nothing was approved), and the delivery sets delivered_qty and shortage_qty on each line. Cancelled orders do not count.
        approved_qty       sum of the indent's approved lines
        ordered_qty        sum over the live orders made from it
        delivered_qty      what arrived (Delivered, Order Closed); a line of a received order with no delivered quantity counts as arrived in full
        shortage_qty       what the FPO recorded as short on delivery
        to_arrive_qty      ordered less delivered less shortage, never below 0
        arrived_pct        delivered as a share of ordered
    """
    today = today or om._today()
    by_indent: dict[str, list[dict[str, Any]]] = {}
    for o in _row_list(orders):
        if o.get("source_indent_id") and not _cancelled(o):
            by_indent.setdefault(str(o["source_indent_id"]), []).append(o)
    out: list[dict[str, Any]] = []
    for ind in _row_list(indents):
        if str(ind.get("status")) not in ("Approved", "Partially Approved", "Completed"):
            continue
        items = [i for i in (ind.get("items") or []) if isinstance(i, dict)]
        linked = by_indent.get(str(ind.get("indent_id")), [])
        ordered = delivered = short = 0.0
        for o in linked:
            received = str(o.get("order_status")) in fm.RECEIVED_STATUSES
            for i in (i for i in (o.get("items") or []) if isinstance(i, dict)):
                ordered += _money(i.get("ordered_qty"))
                short += _money(i.get("shortage_qty"))
                # a line of a received order with no delivered quantity counts as received in full, the rule complete_if_fulfilled uses
                got = i.get("delivered_qty")
                delivered += _money(got) if got is not None else (_money(i.get("ordered_qty")) if received else 0.0)
        statuses = sorted({str(o.get("order_status")) for o in linked})
        left = max(ordered - delivered - short, 0.0)
        out.append({
            "indent_id": ind.get("indent_id"), "status": ind.get("status"), "supplier_name": ind.get("supplier_name") or ind.get("parent_name"),
            "created_at": ind.get("created_at"), "grand_total": ind.get("grand_total"),
            "requested_qty": round(sum(_money(i.get("requested_qty")) for i in items), 3),
            "approved_qty": round(sum(_money(i.get("approved_qty")) for i in items), 3),
            "orders": len(linked), "order_numbers": [o.get("order_number") for o in linked], "order_statuses": statuses,
            "ordered_qty": round(ordered, 3), "delivered_qty": round(delivered, 3), "shortage_qty": round(short, 3),
            "to_arrive_qty": round(left, 3), "arrived_pct": _pct(delivered, ordered),
            "all_received": bool(linked and all(str(o.get("order_status")) in fm.RECEIVED_STATUSES for o in linked) and short == 0),
            "no_live_order": not linked,
        })
    waiting = [r for r in out if not r["all_received"]]
    return {
        "indents_approved": len(out), "fully_received": sum(r["all_received"] for r in out),
        "still_to_receive": len(waiting), "with_shortage": sum(r["shortage_qty"] > 0 for r in out),
        "approved_without_live_order": sum(r["no_live_order"] for r in out),
        "units_to_arrive": round(sum(r["to_arrive_qty"] for r in waiting), 3),
        "units_short": round(sum(r["shortage_qty"] for r in out), 3), "indents": out,
    }

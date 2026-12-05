"""Totals and groupings over a set of orders: what the order routes cannot return on their own.

Pure functions over rows already read (see order_scan.py). Nothing here calls the backend.

Rules used throughout:
  sales      every order that is not CANCELLED (an open order is a sale in progress, a cancelled one is not)
  open       not delivered, collected, closed or cancelled
  overdue    open and past the expected delivery date
Money is the net amount (including tax), as on the order.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders.metrics import _add_status_flags, _day, _money, _pct, _today

_TOP_DEALERS = 10
_TOP_PRODUCTS = 15


def _cancelled(row: dict[str, Any]) -> bool:
    return str(row.get("order_status") or "").strip().upper() == "CANCELLED"


def _buyer(row: dict[str, Any]) -> str:
    return str(row.get("dealer_name") or row.get("farmer_name") or row.get("fpo_name") or "Unknown")


def _tally(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts and money for a group of orders: sales exclude cancelled ones, which are reported on their own."""
    sales = [r for r in rows if not _cancelled(r)]
    cancelled = [r for r in rows if _cancelled(r)]
    net = sum(_money(r.get("net_amount")) for r in sales)
    return {
        "orders": len(sales), "net_amount": round(net, 2),
        "avg_order_value": round(net / len(sales), 2) if sales else None,
        "amount_before_tax": round(sum(_money(r.get("total_amount")) for r in sales), 2),
        "discount": round(sum(_money(r.get("total_discount")) for r in sales), 2),
        "coupon_discount": round(sum(_money(r.get("coupon_discount")) for r in sales), 2),
        "points_discount": round(sum(_money(r.get("points_discount")) for r in sales), 2),
        "tax": round(sum(_money(r.get("tax_amount")) for r in sales), 2),
        "cancelled_orders": len(cancelled),
        "cancelled_net_amount": round(sum(_money(r.get("net_amount")) for r in cancelled), 2),
        "cancel_rate_pct": _pct(len(cancelled), len(rows)),
    }


def _dealers(rows: list[dict[str, Any]], today: date) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        probe = dict(row)
        _add_status_flags(probe, today)
        g = groups.setdefault(_buyer(row), {"dealer": _buyer(row), "dealer_id": row.get("dealer_id"), "orders": 0,
                                            "net_amount": 0.0, "open": 0, "overdue": 0, "cancelled": 0, "last_order_on": None})
        if _cancelled(row):
            g["cancelled"] += 1
            continue
        g["orders"] += 1
        g["net_amount"] = round(g["net_amount"] + _money(row.get("net_amount")), 2)
        g["open"] += probe["is_open"]
        g["overdue"] += probe["is_overdue"]
        placed = _day(row.get("created_at"))
        if placed and (g["last_order_on"] is None or placed.isoformat() > g["last_order_on"]):
            g["last_order_on"] = placed.isoformat()
    ranked = sorted(groups.values(), key=lambda g: (-g["net_amount"], g["dealer"]))

    def most(key: str) -> dict[str, Any] | None:
        best = max(groups.values(), key=lambda g: (g[key], g["net_amount"]), default=None)
        return {"dealer": best["dealer"], key: best[key]} if best and best[key] else None

    return {"dealers": len(groups), "top_by_value": ranked[:_TOP_DEALERS],
            "most_orders": most("orders"), "most_open": most("open"), "most_overdue": most("overdue"),
            "most_cancelled": most("cancelled")}


def _products(rows: list[dict[str, Any]], match: str | None) -> dict[str, Any]:
    """Quantity and amount per product over the sales (cancelled orders left out). `match` also returns the totals
    for products whose name contains the text, wherever they rank."""
    acc: dict[str, dict[str, Any]] = {}
    for row in rows:
        if _cancelled(row):
            continue
        for line in row.get("items") or []:
            name = str(line.get("product_name") or "Unknown")
            p = acc.setdefault(name, {"product": name, "quantity": 0.0, "amount": 0.0, "orders": 0})
            p["quantity"] = round(p["quantity"] + _money(line.get("ordered_qty")), 2)
            p["amount"] = round(p["amount"] + _money(line.get("amount")), 2)
            p["orders"] += 1
    ranked = sorted(acc.values(), key=lambda p: (-p["quantity"], p["product"]))
    out: dict[str, Any] = {"products": len(acc), "top_by_quantity": ranked[:_TOP_PRODUCTS]}
    if match:
        needle = match.strip().lower()
        out["matching"] = [p for p in ranked if needle in p["product"].lower()]
    return out


def summarise(rows: list[dict[str, Any]], product: str | None = None, today: date | None = None) -> dict[str, Any]:
    """Everything the totals tool reports for one set of orders."""
    today = today or _today()
    months: dict[str, dict[str, Any]] = {}
    for row in rows:
        placed = _day(row.get("created_at"))
        key = placed.strftime("%Y-%m") if placed else "unknown"
        m = months.setdefault(key, {"month": key, "orders": 0, "net_amount": 0.0, "cancelled": 0})
        if _cancelled(row):
            m["cancelled"] += 1
        else:
            m["orders"] += 1
            m["net_amount"] = round(m["net_amount"] + _money(row.get("net_amount")), 2)
    by_status: dict[str, int] = {}
    by_terms: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_status[str(row.get("order_status") or "Unknown")] = by_status.get(str(row.get("order_status") or "Unknown"), 0) + 1
        if not _cancelled(row):
            t = by_terms.setdefault(str(row.get("payment_terms") or "Not set"), {"orders": 0, "net_amount": 0.0})
            t["orders"] += 1
            t["net_amount"] = round(t["net_amount"] + _money(row.get("net_amount")), 2)

    flags = []
    for row in rows:
        probe = dict(row)
        _add_status_flags(probe, today)
        flags.append(probe)
    return {
        "sales": _tally(rows),
        "open_orders": sum(f["is_open"] for f in flags), "overdue_orders": sum(f["is_overdue"] for f in flags),
        "by_status": by_status, "by_month": [months[k] for k in sorted(months)],
        "by_payment_terms": by_terms, "by_dealer": _dealers(rows, today), "by_product": _products(rows, product),
    }


def compare(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How the sales of one period moved against another. A change is empty when the earlier value is zero, rather
    than 0 (which would read as no change)."""
    def move(key: str) -> dict[str, Any]:
        now, before = current["sales"][key], earlier["sales"][key]
        change = None if not before or now is None else round((now - before) * 100 / before, 1)
        return {"now": now, "before": before, "change_pct": change}

    return {"orders": move("orders"), "net_amount": move("net_amount"), "avg_order_value": move("avg_order_value"),
            "discount": move("discount"), "cancelled_orders": move("cancelled_orders")}


def complete_summary(summary: dict[str, Any], approved: int, ready: int, cancelled_rows: list[dict[str, Any]],
                     cancelled_total: int) -> None:
    """Fill in what the backend summary leaves out, in place, from three extra reads.

    approved, ready_for_pickup, cancelled   exact counts of the three statuses the summary has no bucket for
    split_check             false when those three do not add up to the leftover the summary implies, which would
                            mean the data moved between the calls (or the two routes read different databases)
    open_orders             not delivered, collected, closed or cancelled
    cancel_rate_pct         cancelled as a share of all orders
    cancelled_value         net amount of the cancelled orders (read from the orders themselves)
    sales_value             total_value without the cancelled orders
    avg_sales_order_value   sales_value over the orders that are not cancelled
    """
    def count(key: str) -> int:
        try:
            return int(summary.get(key) or 0)
        except (TypeError, ValueError):
            return 0

    total = count("total")
    finished = count("delivered") + count("order_closed") + count("collected")
    cancelled_value = round(sum(_money(r.get("net_amount")) for r in cancelled_rows), 2)
    sales_orders = total - cancelled_total
    sales_value = round(_money(summary.get("total_value")) - cancelled_value, 2)
    summary.update(
        approved=approved, ready_for_pickup=ready, cancelled=cancelled_total,
        split_check=approved + ready + cancelled_total == count("approved_ready_or_cancelled"),
        open_orders=max(total - finished - cancelled_total, 0),
        cancel_rate_pct=_pct(cancelled_total, total), cancelled_value=cancelled_value, sales_value=sales_value,
        avg_sales_order_value=round(sales_value / sales_orders, 2) if sales_orders > 0 else None,
    )

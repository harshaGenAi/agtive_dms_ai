"""The true answers, worked out from the backend's own order rows with plain code.

Every function takes raw rows as `GET /orders/list-orders` returns them (all fields, nothing trimmed) so the same
code runs on live data and on the offline fixture in tests/partner_orders_fixture.py.

Rules, the same ones the tools state:
  sale       any order that is not CANCELLED
  open       not Delivered, Collected, Order Closed or CANCELLED
  overdue    open and past its expected delivery date
  today      the India calendar day
Money is net_amount (including tax).
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
FINISHED = {"Delivered", "Collected", "Order Closed", "CANCELLED"}
COMPLETED = {"Delivered", "Collected", "Order Closed"}


def today_ist() -> date:
    return datetime.now(IST).date()


def _day(value: Any, tz=IST) -> date | None:
    if not value:
        return None
    text = str(value).strip()
    if len(text) <= 10:
        return date.fromisoformat(text)
    stamp = datetime.fromisoformat(text)
    return (stamp.astimezone(tz) if stamp.tzinfo else stamp).date()


def placed(o: dict) -> date | None:
    """The day the order was placed. The backend filters on the UTC day, so this does too."""
    return _day(o.get("created_at"), timezone.utc)


def expected(o: dict) -> date | None:
    return _day(o.get("expected_delivery_date"))


def delivered_on(o: dict) -> date | None:
    if o.get("order_status") not in COMPLETED:
        return None
    d = o.get("delivery_details") or {}
    return _day(d.get("delivered_at") or d.get("delivered_datetime"))


def person(audit_row: dict) -> str | None:
    """Who did it, from an audit row. The backend returns a name or an object with a name."""
    who = audit_row.get("performed_by")
    who = who.get("name") if isinstance(who, dict) else who
    who = str(who).strip() if who else ""
    return who if who and who != "-" else None


def money(o: dict, key: str = "net_amount") -> float:
    return float(o.get(key) or 0)


def is_cancelled(o: dict) -> bool:
    return str(o.get("order_status") or "").upper() == "CANCELLED"


def is_open(o: dict) -> bool:
    return o.get("order_status") not in FINISHED


def is_overdue(o: dict, today: date) -> bool:
    return is_open(o) and expected(o) is not None and expected(o) < today


def sales(orders: list[dict], start: date | None = None, end: date | None = None) -> list[dict]:
    return [o for o in orders if not is_cancelled(o) and (not start or placed(o) >= start) and (not end or placed(o) <= end)]


def numbers_of(orders: list[dict]) -> list[str]:
    return sorted(o["order_number"] for o in orders)


def status_counts(orders: list[dict]) -> Counter:
    return Counter(o.get("order_status") for o in orders)


def total_value(orders: list[dict]) -> float:
    return round(sum(money(o) for o in orders), 2)


def avg_value(orders: list[dict]) -> float | None:
    return round(total_value(orders) / len(orders), 2) if orders else None


def by_dealer(orders: list[dict]) -> dict[str, dict[str, Any]]:
    today = today_ist()
    out: dict[str, dict[str, Any]] = {}
    for o in orders:
        name = o.get("dealer_name") or o.get("farmer_name") or o.get("fpo_name") or "Unknown"
        g = out.setdefault(name, {"orders": 0, "value": 0.0, "open": 0, "overdue": 0, "cancelled": 0})
        if is_cancelled(o):
            g["cancelled"] += 1
            continue
        g["orders"] += 1
        g["value"] = round(g["value"] + money(o), 2)
        g["open"] += is_open(o)
        g["overdue"] += is_overdue(o, today)
    return out


def top_dealer(orders: list[dict], key: str) -> tuple[list[str], int]:
    """The dealer(s) with the highest `key`, ties included, and that value."""
    groups = by_dealer(orders)
    best = max((g[key] for g in groups.values()), default=0)
    return sorted(n for n, g in groups.items() if g[key] == best and best), best


def product_totals(orders: list[dict]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for o in sales(orders):
        for i in o.get("items") or []:
            p = out.setdefault(i.get("product_name") or "Unknown", {"quantity": 0.0, "amount": 0.0})
            p["quantity"] = round(p["quantity"] + float(i.get("ordered_qty") or 0), 2)
            p["amount"] = round(p["amount"] + float(i.get("amount") or 0), 2)
    return out


def days_in_status(tracking: dict, now: datetime | None = None) -> float | None:
    """Days since the latest entry of the order's status history (from get_order_tracking's raw payload)."""
    history = [h for h in (tracking.get("status_history") or []) if h.get("timestamp")]
    if not history:
        return None
    last = max(datetime.fromisoformat(str(h["timestamp"])) for h in history)
    last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
    return round(((now or datetime.now(timezone.utc)) - last).total_seconds() / 86400, 1)


def on_time_rate(orders: list[dict]) -> tuple[float | None, int]:
    judged = [o for o in orders if delivered_on(o) and expected(o)]
    if not judged:
        return None, 0
    return round(sum(delivered_on(o) <= expected(o) for o in judged) * 100 / len(judged), 1), len(judged)


def avg_days_to_deliver(orders: list[dict]) -> float | None:
    spans = [(delivered_on(o) - _day(o.get("created_at"))).days for o in orders if delivered_on(o) and o.get("created_at")]
    return round(sum(spans) / len(spans), 1) if spans else None

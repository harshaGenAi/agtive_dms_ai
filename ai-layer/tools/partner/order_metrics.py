"""What the partner order list returns, and the figures worked out for it.

The backend sends about 60 fields per order (~1,800 tokens a row), so the list keeps the fields below
and adds a few ready-made ones. The model then reads "is_overdue" and "days_late" instead of comparing
dates itself, and reads the page totals instead of adding up rows. The full order stays on `get_order`.

Only the partner list uses this. The shared ORDER_LIST_FIELDS in tools/_base.py is untouched, because
five other portals use it.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

# Orders in these statuses need no more delivery work. CANCELLED is stored upper-case by the backend.
_FINISHED = frozenset({"delivered", "collected", "order closed", "cancelled"})

# "Today" for "overdue" is the partner's calendar day (India), not UTC.
_IST = timezone(timedelta(hours=5, minutes=30))

# Worked out here, so they must be in the kept fields as well.
DERIVED_FIELDS = ("is_open", "is_overdue", "days_late", "days_open", "days_since_update")

PARTNER_ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "updated_at", "closed_at",
    "expected_delivery_date", "priority", "order_type", "requester_type", "parent_type",
    "source_indent_id", "dealer_id", "dealer_name", "dealer_code", "farmer_name", "fpo_name", "partner_id",
    "territory", "payment_terms",
    "total_amount", "discount_amount", "coupon_discount", "points_discount", "total_discount", "tax_amount",
    "net_amount", "total_products", "total_quantity", "isShortDispatched",
    "invoice_id", "invoice_number",
    ("items", ["product_name", "category", "ordered_qty", "dispatched_qty", "delivered_qty", "shortage_qty",
               "unit_price", "discount_percent", "amount"]),
    *DERIVED_FIELDS,
]


def _today() -> date:
    return datetime.now(_IST).date()


def _day(value: Any) -> date | None:
    """The calendar day of a backend date or timestamp string ('2026-11-30' or '2026-11-30 10:20:00+00:00')."""
    if not value:
        return None
    text = str(value).strip()
    try:
        if len(text) <= 10:
            return date.fromisoformat(text)
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    return (stamp.astimezone(_IST) if stamp.tzinfo else stamp).date()


def _money(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _add_status_flags(row: dict[str, Any], today: date) -> None:
    """The five DERIVED_FIELDS of one order, set in place. Shared by the list and the single-order tools."""
    is_open = str(row.get("order_status") or "").strip().lower() not in _FINISHED
    due, placed, updated = (_day(row.get(k)) for k in ("expected_delivery_date", "created_at", "updated_at"))
    overdue = bool(is_open and due and due < today)

    row["is_open"] = is_open
    row["is_overdue"] = overdue
    row["days_late"] = (today - due).days if overdue else None
    row["days_open"] = (today - placed).days if is_open and placed else None
    row["days_since_update"] = (today - updated).days if updated else None


def add_order_figures(rows: list[Any]) -> dict[str, Any]:
    """Add the derived fields to each order in place; return the totals of this page for the tool note.

    is_open            not delivered, collected, closed or cancelled
    is_overdue         open and past its expected delivery date
    days_late          days past the expected delivery date (overdue orders only)
    days_open          days since the order was placed (open orders only)
    days_since_update  days since the order last changed; the list has no status history, so this is
                       the closest figure to "how long has it been in this status"
    """
    today = _today()
    by_status: dict[str, int] = {}
    net_total, open_count, overdue_count = 0.0, 0, 0
    orders = [r for r in rows if isinstance(r, dict)]

    for row in orders:
        _add_status_flags(row, today)
        status = str(row.get("order_status") or "") or "Unknown"
        by_status[status] = by_status.get(status, 0) + 1
        net_total += _money(row.get("net_amount"))
        open_count += row["is_open"]
        overdue_count += row["is_overdue"]

    return {"page_totals": {
        "scope": "only the orders on this page, not every match; use rows_total for the full count",
        "orders": len(orders), "open": open_count, "overdue": overdue_count,
        "net_amount": round(net_total, 2), "by_status": by_status,
    }}


# --- order summary ---------------------------------------------------------------------------

# The summary's counts, and the status each one counts. The summary has no count for APPROVED, Ready for
# Pickup or CANCELLED orders, so they are left out of the buckets but still inside `total`.
SUMMARY_STATUS_NAMES = {
    "sales_order": "Sales Order Created", "invoice": "Invoice", "dispatch": "Dispatched",
    "in_transit": "In Transit", "delivered": "Delivered", "order_closed": "Order Closed",
    "collected": "Collected",
}


def _count(record: dict[str, Any], key: str) -> int:
    try:
        return int(record.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    """Add worked-out figures to the order summary, so the model never adds the counts up itself.

    pending_approval              orders still at Sales Order Created (the seller has not approved them)
    in_fulfilment                 invoiced, dispatched or in transit
    completed                     delivered, closed or collected
    approved_ready_or_cancelled   what is left of `total` after the counts above: orders that are Approved,
                                  Ready for Pickup or CANCELLED, which the summary does not split
    completion_rate_pct           completed as a share of total
    avg_order_value               total_value / total
    status_share_pct              each status count as a share of total
    """
    status_note = {"status_names": SUMMARY_STATUS_NAMES,
                   "total_value_basis": "net amount incl. GST over every order counted in total, cancelled included"}
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    total = _count(record, "total")
    counts = {key: _count(record, key) for key in SUMMARY_STATUS_NAMES}

    def share(part: int) -> float | None:
        return round(part * 100 / total, 1) if total else None

    completed = counts["delivered"] + counts["order_closed"] + counts["collected"]
    record["pending_approval"] = counts["sales_order"]
    record["in_fulfilment"] = counts["invoice"] + counts["dispatch"] + counts["in_transit"]
    record["completed"] = completed
    record["approved_ready_or_cancelled"] = max(total - sum(counts.values()), 0)
    record["completion_rate_pct"] = share(completed)
    record["avg_order_value"] = round(_money(record.get("total_value")) / total, 2) if total else None
    record["status_share_pct"] = {key: share(n) for key, n in counts.items()}
    return status_note


# --- one order ---------------------------------------------------------------------------------

# Worked out for one order, on top of DERIVED_FIELDS.
DETAIL_DERIVED_FIELDS = (
    "qty_ordered", "qty_dispatched", "qty_delivered", "qty_shortage", "dispatched_pct", "delivered_pct",
    "has_shortage", "delivered_on_time", "delivery_delay_days", "days_to_deliver", "discount_pct",
)

# One order for get_order. The backend sends 54 fields (52 on the order plus dealer_info and
# dispatch_warehouse_info); the nested blocks are cut to what a question needs. dealer_otp (the
# delivery PIN) and every phone, address-of-record and consent entry that is not listed stay out.
PARTNER_ORDER_DETAIL_FIELDS: list[Any] = [
    "order_id", "order_number", "source_indent_id", "order_status", "partner_id", "requester_type",
    "parent_type", "order_type", "dealer_id", "dealer_code", "dealer_name", "dealer_territory",
    "dealer_credit_period", "farmer_id", "farmer_code", "farmer_name", "fpo_id", "fpo_code", "fpo_name",
    "fpo_contact_person", "territory", "priority", "expected_delivery_date", "payment_terms",
    "total_amount", "subtotal_amount", "discount_amount", "product_discount", "coupon_discount",
    "coupon_code", "coupon_source", "points_discount", "total_discount", "tax_amount", "net_amount",
    "total_products", "total_quantity", "isShortDispatched", "invoice_id", "invoice_number",
    "closed_at", "closed_by", "created_at", "updated_at",
    ("invoice_details", ["invoice_date", "due_date", "invoice_type", "invoice_created_at"]),
    ("dispatch_details", ["dispatch_datetime", "dispatched_from", "lr_number", "transport_partner",
                          "vehicle_number", "dispatched_at"]),
    ("delivery_details", ["delivered_datetime", "delivered_at", "delivery_status", "delivery_performance",
                          "delivered_address", "received_by", "auto_cancelled_at", "auto_cancel_reason"]),
    ("dealer_info", ["dealer_code", "name", "dealer_type", "contact_person", "mobile", "email", "gst_number",
                     "credit_period", "company_address", "territory"]),
    ("dispatch_warehouse_info", ["warehouse_id", "name"]),
    ("items", ["product_name", "sku_code", "category", "uom", "sales_qty", "sales_uom_name", "ordered_qty",
               "dispatched_qty", "delivered_qty", "shortage_qty", "unit_price", "discount_percent",
               "discount_total", "amount", "gst_rate", "gst_amount", "condition"]),
    *DERIVED_FIELDS, *DETAIL_DERIVED_FIELDS,
]


def _qty(value: Any) -> float:
    return _money(value)


def _pct(part: float, whole: float) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def add_order_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Add worked-out figures to one order in place, so the model never adds up lines or compares dates.

    the five from the list      is_open, is_overdue, days_late, days_open, days_since_update
    qty_ordered / _dispatched / _delivered / _shortage   sums over the lines (a missing quantity counts as 0)
    dispatched_pct, delivered_pct    those quantities as a share of qty_ordered
    has_shortage                     any line short, or the order was dispatched short
    delivered_on_time                delivered on or before the expected delivery date (delivered orders only)
    delivery_delay_days              days after the expected date it was delivered (0 when on time)
    days_to_deliver                  days from placing the order to delivery
    discount_pct                     total_discount as a share of total_amount
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    _add_status_flags(record, _today())

    items = [i for i in (record.get("items") or []) if isinstance(i, dict)]
    ordered = sum(_qty(i.get("ordered_qty")) for i in items)
    dispatched = sum(_qty(i.get("dispatched_qty")) for i in items)
    delivered = sum(_qty(i.get("delivered_qty")) for i in items)
    shortage = sum(_qty(i.get("shortage_qty")) for i in items)
    record.update(
        qty_ordered=round(ordered, 2), qty_dispatched=round(dispatched, 2),
        qty_delivered=round(delivered, 2), qty_shortage=round(shortage, 2),
        dispatched_pct=_pct(dispatched, ordered), delivered_pct=_pct(delivered, ordered),
        has_shortage=bool(shortage > 0 or record.get("isShortDispatched")),
        discount_pct=_pct(_money(record.get("total_discount")), _money(record.get("total_amount"))),
    )

    figures = _delivery_figures(record)
    figures.pop("delivered_on")          # the single-order view reports timing, not the day itself
    record.update(figures)
    return {}


def _delivery_figures(record: dict[str, Any]) -> dict[str, Any]:
    """When an order arrived and how that compares with the promise. Only an order that reached Delivered,
    Collected or Order Closed has a delivery date worth comparing; the date comes from the delivery details."""
    delivery = record.get("delivery_details") or {}
    arrived = _day(delivery.get("delivered_at") or delivery.get("delivered_datetime"))
    due, placed = _day(record.get("expected_delivery_date")), _day(record.get("created_at"))
    reached = str(record.get("order_status") or "").strip().lower() in ("delivered", "order closed", "collected")
    return {
        "delivered_on": arrived.isoformat() if reached and arrived else None,
        "delivered_on_time": (arrived <= due) if reached and arrived and due else None,
        "delivery_delay_days": max((arrived - due).days, 0) if reached and arrived and due else None,
        "days_to_deliver": (arrived - placed).days if reached and arrived and placed else None,
    }


# --- order audit log ---------------------------------------------------------------------------

_ORDER_IN_TEXT = re.compile(r"\border\s+(\S+)", re.IGNORECASE)
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_TOP_PEOPLE = 10


def _order_number_in(description: Any, entity_id: Any) -> str | None:
    """The order number the backend writes into its audit text ('Approved order SO-2026-00012'). The row's own
    entity_id is the order's internal id, which means nothing to a partner. Returns None when the text holds
    only that id (the reorder entry does) or no order at all."""
    match = _ORDER_IN_TEXT.search(str(description or ""))
    if not match:
        return None
    token = match.group(1).rstrip(".,;:")
    return None if _UUID.match(token) or token == str(entity_id or "") else token


def _person(value: Any) -> str | None:
    """Who did it, as a name. The backend returns a plain name in some versions and an object
    ({name, email, avatar_url}) in others; only the name is kept, so the email and the picture link never
    reach the counts or the model."""
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value else ""
    return text if text and text != "-" else None


def _top(counts: dict[str, int], limit: int = _TOP_PEOPLE) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit])


def add_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """Add the order number and the date to each audit entry, and count this page for the tool note.

    order_number   read out of the entry's description (empty when it is not there)
    created_on     the day it happened, India date
    days_ago       days between that day and today (0 is today)
    """
    today = _today()
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_role: dict[str, int] = {}
    orders: set[str] = set()
    days: list[date] = []
    entries = [r for r in rows if isinstance(r, dict)]

    for row in entries:
        happened = _day(row.get("created_at"))
        row["performed_by"] = _person(row.get("performed_by")) or "-"
        row["order_number"] = _order_number_in(row.get("description"), row.get("entity_id"))
        row["created_on"] = happened.isoformat() if happened else None
        row["days_ago"] = (today - happened).days if happened else None
        if happened:
            days.append(happened)
        if row.get("entity_id"):
            orders.add(str(row["entity_id"]))
        for counts, key in ((by_action, row.get("action_label") or row.get("action")),
                            (by_person, None if row["performed_by"] == "-" else row["performed_by"]),
                            (by_role, row.get("performed_by_role"))):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1

    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "orders_touched": len(orders),
        "by_action": _top(by_action), "by_person": _top(by_person), "by_role": _top(by_role),
        "newest_on": max(days).isoformat() if days else None, "oldest_on": min(days).isoformat() if days else None,
    }}


# --- order tracking ----------------------------------------------------------------------------

# What the backend calls each status in the history (OrderRepository STATUS_LABELS).
STATUS_LABELS = {
    "Sales Order Created": "Request Submitted", "APPROVED": "Approved", "CANCELLED": "Cancelled",
    "Invoice": "Approved by Retailer", "Dispatched": "Packed", "In Transit": "Out for Delivery",
    "Ready for Pickup": "Ready for Pickup", "Collected": "Collected", "Delivered": "Delivered",
    "Order Closed": "Completed",
}

TRACKING_DERIVED_FIELDS = (
    "current_label", "steps_completed", "status_changes", "current_status_since", "days_in_current_status",
    "days_since_placed", "days_to_finish", "is_cancelled", "cancel_reason",
)

# The backend's `steps` list and `current_step` are left out on purpose. They use a fixed timeline that has no
# APPROVED or Ready for Pickup step, so for those orders current_step is empty and most steps show as done.
# The history below is what actually happened.
PARTNER_ORDER_TRACKING_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "is_terminal", "created_at", "updated_at", "closed_at",
    ("status_history", ["timestamp", "status", "label", "note", "days_in_status"]),
    ("dealer_info", ["dealer_code", "name", "dealer_type", "contact_person", "mobile", "territory"]),
    *TRACKING_DERIVED_FIELDS,
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).strip())
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _days_between(start: datetime, end: datetime) -> float:
    return round(max((end - start).total_seconds(), 0) / 86400, 1)


def _clean_note(note: Any) -> str | None:
    """The history note with user ids taken out. The backend writes 'Approved by <user id>', and an id means
    nothing to the partner."""
    if not note:
        return None
    return re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "a user", str(note), flags=re.I)


def add_tracking_figures(records: list[Any]) -> dict[str, Any]:
    """Add the time spent in each status and a few totals to one order's tracking, in place.

    on each status_history entry:  days_in_status  days until the next change (until now for the latest, and
                                   empty when the order has finished)
    current_label          the current status as the buyer sees it ("Out for Delivery")
    steps_completed        the labels of the statuses it has been through, in order
    status_changes         how many status entries there are
    current_status_since   when it reached its current status
    days_in_current_status days since then (open orders only)
    days_since_placed      days since the order was placed
    days_to_finish         days from placing it to its last status (finished orders only)
    is_cancelled           the order is CANCELLED
    cancel_reason          the reason, from the cancel entry or the automatic cancel
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    now = _now()
    status = str(record.get("order_status") or "")
    finished = status.strip().lower() in _FINISHED
    placed = _stamp(record.get("created_at"))

    history = [h for h in (record.get("status_history") or []) if isinstance(h, dict)]
    history.sort(key=lambda h: _stamp(h.get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc))
    stamps = [_stamp(h.get("timestamp")) for h in history]
    for i, entry in enumerate(history):
        start = stamps[i]
        end = stamps[i + 1] if i + 1 < len(history) else (None if finished else now)
        entry["days_in_status"] = _days_between(start, end) if start and end else None
        entry["note"] = _clean_note(entry.get("note"))
    record["status_history"] = history

    latest = next((s for s in reversed(stamps) if s), None)
    since = latest or placed
    cancel = next((h for h in reversed(history) if h.get("status") == "CANCELLED"), None)
    reason = None
    if cancel and cancel.get("note"):
        note = str(cancel["note"])
        reason = note.split(" — ", 1)[1].strip() if " — " in note else (note if note.startswith("Auto-") else None)

    seen: list[str] = []
    for entry in history:
        label = entry.get("label") or STATUS_LABELS.get(str(entry.get("status")), entry.get("status"))
        if label and label not in seen:
            seen.append(str(label))
    record.update(
        current_label=STATUS_LABELS.get(status, status or None), steps_completed=seen,
        status_changes=len(history), current_status_since=since.isoformat() if since else None,
        days_in_current_status=_days_between(since, now) if since and not finished else None,
        days_since_placed=_days_between(placed, now) if placed else None,
        days_to_finish=_days_between(placed, _stamp(record.get("closed_at")) or latest)
        if finished and placed and (_stamp(record.get("closed_at")) or latest) else None,
        is_cancelled=status.strip().upper() == "CANCELLED", cancel_reason=reason,
    )
    return {}


# --- order history -----------------------------------------------------------------------------

HISTORY_DERIVED_FIELDS = (
    "delivered_on", "delivered_on_time", "delivery_delay_days", "days_to_deliver",
    "qty_ordered", "qty_delivered", "qty_shortage", "delivered_pct", "has_shortage",
)

# The list row without the open-order flags (every order here is finished), plus what the delivery details say.
PARTNER_ORDER_HISTORY_FIELDS: list[Any] = [
    *[f for f in PARTNER_ORDER_LIST_FIELDS if f not in DERIVED_FIELDS],
    ("delivery_details", ["delivery_status", "delivery_performance"]),
    *HISTORY_DERIVED_FIELDS,
]


def add_history_figures(rows: list[Any]) -> dict[str, Any]:
    """Add delivery timing and quantities to each completed order in place, and total this page for the note.

    delivered_on          the day it was delivered (India date), from the delivery details
    delivered_on_time     delivered on or before the expected delivery date
    delivery_delay_days   days after the expected date (0 when on time)
    days_to_deliver       days from placing the order to delivery
    qty_ordered / qty_delivered / qty_shortage   sums over the lines
    delivered_pct         qty_delivered as a share of qty_ordered
    has_shortage          any line short, or dispatched short
    """
    orders = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    net_total, on_time, late, short = 0.0, 0, 0, 0
    to_deliver: list[int] = []

    for row in orders:
        items = [i for i in (row.get("items") or []) if isinstance(i, dict)]
        ordered = sum(_qty(i.get("ordered_qty")) for i in items)
        delivered = sum(_qty(i.get("delivered_qty")) for i in items)
        shortage = sum(_qty(i.get("shortage_qty")) for i in items)
        row.update(
            qty_ordered=round(ordered, 2), qty_delivered=round(delivered, 2), qty_shortage=round(shortage, 2),
            delivered_pct=_pct(delivered, ordered), has_shortage=bool(shortage > 0 or row.get("isShortDispatched")),
            **_delivery_figures(row),
        )
        status = str(row.get("order_status") or "") or "Unknown"
        by_status[status] = by_status.get(status, 0) + 1
        net_total += _money(row.get("net_amount"))
        short += row["has_shortage"]
        on_time += row["delivered_on_time"] is True
        late += row["delivered_on_time"] is False
        if row["days_to_deliver"] is not None:
            to_deliver.append(row["days_to_deliver"])

    judged = on_time + late
    return {"page_totals": {
        "scope": "only the orders on this page, not every match; use rows_total for the full count",
        "date_basis": "date_from and date_to filter the day the order was placed, not the day it was delivered",
        "orders": len(orders), "net_amount": round(net_total, 2), "by_status": by_status,
        "delivered_on_time": on_time, "delivered_late": late, "on_time_pct": _pct(on_time, judged),
        "avg_days_to_deliver": round(sum(to_deliver) / len(to_deliver), 1) if to_deliver else None,
        "orders_with_shortage": short,
    }}


# --- order analytics ---------------------------------------------------------------------------

# The backend reports on the last 30 days, ending today, when no dates are given.
_ANALYTICS_DEFAULT_DAYS = 30

_PRODUCT_FIELDS = ["rank", "product_name", "quantity", "amount", "avg_price", "qty_share_pct", "amount_share_pct"]

# Kept from the backend: every section, with the weekly label "W1".. and the internal sku_id left out.
PARTNER_ORDER_ANALYTICS_FIELDS: list[Any] = [
    "period",
    ("summary", ["total_orders", "total_orders_change_pct", "pending_orders", "pending_orders_change_pct",
                 "completed_orders", "completed_orders_change_pct", "cancelled_orders",
                 "cancelled_orders_change_pct", "order_conversion_rate", "order_conversion_rate_change",
                 "purchase_returns_count", "purchase_returns_count_change_pct", "purchase_returns_value",
                 "purchase_returns_value_change_pct", "avg_orders_per_day"]),
    ("order_status", ["completed", "pending", "cancelled"]),
    ("order_trend", ["week_start", "order_count"]),
    "order_trend_summary",
    ("indent_vs_order_conversion", ["week_start", "indent_value", "order_value", "order_to_indent_pct"]),
    "indent_vs_order_totals",
    ("top_ordered_products", _PRODUCT_FIELDS),
    "top_ordered_products_totals",
    ("purchase_returns", _PRODUCT_FIELDS),
    "purchase_returns_totals",
]

ANALYTICS_DEFINITIONS = {
    "order_conversion_rate": "completed orders as a share of all orders in the period. It is NOT indents turned into orders",
    "pending_orders": "every order not yet completed or cancelled",
    "completed_orders": "Delivered, Collected or Order Closed",
    "change_pct": "against the period of the same length just before; 0.0 can mean no change or no orders before",
    "weeks": "Monday to Sunday; the first and last week may be partial",
    "indent_vs_order": "indent value raised against order value placed in the same weeks: two separate totals, "
                       "not a trace of which indent became which order",
    "top_products": "ranked by quantity; shares are of the listed products only. Cancelled orders are included",
}


def _period(date_from: Any, date_to: Any) -> dict[str, Any]:
    """The window the backend reported on, worked out the way it does: the end defaults to today, the start to
    29 days before the end, and the comparison period is the same length just before the start."""
    end = _day(date_to) or _today()
    start = _day(date_from) or end - timedelta(days=_ANALYTICS_DEFAULT_DAYS - 1)
    days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    return {
        "date_from": start.isoformat(), "date_to": end.isoformat(), "days": days,
        "basis": "as asked" if (date_from or date_to) else f"last {_ANALYTICS_DEFAULT_DAYS} days, no dates were given",
        "compared_with": {"date_from": (prev_end - timedelta(days=days - 1)).isoformat(),
                          "date_to": prev_end.isoformat()},
    }


def _rank_products(products: Any) -> dict[str, Any]:
    """Add rank, average price and shares to a top-products list in place; return its totals."""
    rows = [p for p in (products or []) if isinstance(p, dict)]
    qty_total = sum(_money(p.get("quantity")) for p in rows)
    amount_total = sum(_money(p.get("amount")) for p in rows)
    for i, p in enumerate(rows, start=1):
        qty, amount = _money(p.get("quantity")), _money(p.get("amount"))
        p.update(rank=i, avg_price=round(amount / qty, 2) if qty else None,
                 qty_share_pct=_pct(qty, qty_total), amount_share_pct=_pct(amount, amount_total))
    return {"products": len(rows), "quantity": round(qty_total, 2), "amount": round(amount_total, 2)}


def add_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    """Add the reporting period, totals and shares to the order analytics, in place.

    period                       the dates the figures cover, and the earlier period they are compared with
    summary.avg_orders_per_day   total orders over the days in the period
    order_trend_summary          weeks, total, average a week, busiest and quietest week, weeks with no orders
    indent_vs_order_conversion   each week gets order_to_indent_pct (order value as a share of indent value)
    indent_vs_order_totals       indent and order value over the whole period, and the share
    top_ordered_products         rank, avg_price and the product's share of the listed products
    purchase_returns             the same for the most returned products
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    period = _period(date_from, date_to)
    record["period"] = period

    summary = record.get("summary")
    if isinstance(summary, dict):
        summary["avg_orders_per_day"] = round(_money(summary.get("total_orders")) / period["days"], 1)

    weeks = [w for w in (record.get("order_trend") or []) if isinstance(w, dict)]
    counts = [int(_money(w.get("order_count"))) for w in weeks]
    if weeks:
        busiest = max(range(len(weeks)), key=counts.__getitem__)
        quietest = min(range(len(weeks)), key=counts.__getitem__)
        record["order_trend_summary"] = {
            "weeks": len(weeks), "total_orders": sum(counts), "avg_per_week": round(sum(counts) / len(weeks), 1),
            "busiest_week": {"week_start": weeks[busiest].get("week_start"), "order_count": counts[busiest]},
            "quietest_week": {"week_start": weeks[quietest].get("week_start"), "order_count": counts[quietest]},
            "weeks_with_no_orders": counts.count(0),
        }

    flow = [w for w in (record.get("indent_vs_order_conversion") or []) if isinstance(w, dict)]
    for week in flow:
        week["order_to_indent_pct"] = _pct(_money(week.get("order_value")), _money(week.get("indent_value")))
    if flow:
        indent_total = sum(_money(w.get("indent_value")) for w in flow)
        order_total = sum(_money(w.get("order_value")) for w in flow)
        record["indent_vs_order_totals"] = {
            "indent_value": round(indent_total, 2), "order_value": round(order_total, 2),
            "order_to_indent_pct": _pct(order_total, indent_total),
        }

    record["top_ordered_products_totals"] = _rank_products(record.get("top_ordered_products"))
    record["purchase_returns_totals"] = _rank_products(record.get("purchase_returns"))
    return {"definitions": ANALYTICS_DEFINITIONS}


# --- customers for a manual order --------------------------------------------------------------

# A manual order can be placed for the partner's own dealers, sub-dealers and retailers, or for a registered farmer,
# FPO or influencer anywhere on the platform. The first three are the partner's dealer network.
_NETWORK_CUSTOMER_TYPES = frozenset({"DEALER", "SUB_DEALER", "RETAILER"})

# street_address, pincode and email are left out: a lookup needs enough to tell two customers apart, not a full
# address book. mobile stays and the trimmer masks it to the last four digits.
CUSTOMER_PICKER_FIELDS: list[Any] = [
    "id", "name", "customer_type", "code", "mobile", ("address", ["city", "state"]),
    "order_via", "can_order", "in_dealer_network",
]


def _add_customer_flags(row: dict[str, Any]) -> None:
    """can_order and in_dealer_network on one customer row, in place.

    A customer whose account exists but who is outside the partner's reach comes back from the backend with no
    id (and order_via empty). Its name is dropped here: the partner learns that the number is taken, not whose it is.
    """
    row["can_order"] = bool(row.get("id") and row.get("order_via"))
    row["in_dealer_network"] = str(row.get("customer_type") or "").upper() in _NETWORK_CUSTOMER_TYPES
    if not row.get("id"):
        row.pop("name", None)


def add_customer_figures(rows: list[Any]) -> dict[str, Any]:
    """Flag each customer in a search result and count the page for the tool note.

    can_order           the partner can place an order for this customer
    in_dealer_network   a dealer, sub-dealer or retailer of the partner (not a farmer, FPO or influencer)
    """
    customers = [r for r in rows if isinstance(r, dict)]
    by_type: dict[str, int] = {}
    for row in customers:
        _add_customer_flags(row)
        kind = str(row.get("customer_type") or "Unknown")
        by_type[kind] = by_type.get(kind, 0) + 1
    return {"page_totals": {
        "scope": "only the customers on this page; the search shows at most the limit, with no further pages",
        "customers": len(customers), "orderable": sum(r["can_order"] for r in customers),
        "in_dealer_network": sum(r["in_dealer_network"] for r in customers), "by_type": by_type,
    }}


def add_customer_match_figures(records: list[Any]) -> dict[str, Any]:
    """The same two flags on the single account a mobile or email lookup found."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        _add_customer_flags(record)
    return {}

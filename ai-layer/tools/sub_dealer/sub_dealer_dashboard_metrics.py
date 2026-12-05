"""Worked-out figures for the sub-dealer dashboard and notifications (SDL001): dealer_service /dealers/{id}/dashboard-overview and
/performance, and the unified /notifications/ feed.

The dashboard SQL is shared by dealer, sub-dealer and retailer (dealer_service/service.py `get_dashboard_overview`). For a sub-dealer:

  "sales" (total_sales, total_orders, the trend, the performance chart)  what the sub-dealer BOUGHT from its dealer: order_master rows where
                       it is the buyer (dealer_id = the sub-dealer), cancelled orders included. What it SOLD to its retailers and farmers is
                       not on the dashboard at all; the sub-dealer order tools have it.
  receivables          unpaid invoices the sub-dealer issued to its retailers (invoice_master.partner_id = the sub-dealer): what they owe it.
  pending indents      indents its retailers raised to it that are still Pending (indent_master.parent_id = the sub-dealer).
  stock health         its own warehouses (inventory_balance through warehouse_assignment).

The arithmetic is the dealer helper's (tools/dealer/dealer_dashboard_metrics.py); this wraps it, names the figures for a sub-dealer, adds an
`attention` list and rewrites the definitions. The notification figures are the retailer helper's with the sub-dealer's tool names.
Every helper tolerates a missing or odd shape and leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from ..dealer.dealer_dashboard_metrics import (DEALER_DASHBOARD_FIELDS, DEALER_PERFORMANCE_FIELDS, add_dashboard_figures,
                                               add_performance_figures)
from ..retailer import retailer_dashboard_metrics as rm

SD_DASHBOARD_FIELDS: list[Any] = [*DEALER_DASHBOARD_FIELDS, "attention"]
SD_PERFORMANCE_FIELDS: list[Any] = list(DEALER_PERFORMANCE_FIELDS)
NOTIFICATION_FIELDS = rm.NOTIFICATION_FIELDS
NOTIFICATION_SCAN_FIELDS = rm.NOTIFICATION_SCAN_FIELDS
summarise_notifications = rm.summarise_notifications

DASHBOARD_DEFINITIONS = {
    "bought_value": "what the sub-dealer bought from its dealer in the window (the backend calls it total_sales); cancelled orders are included. "
                    "What it sold to its retailers is not on the dashboard: use the sub-dealer order tools",
    "bought_orders": "orders the sub-dealer placed with its dealer in the window (the backend calls it total_orders)",
    "previous_value": "worked out from the change percent: the same window just before this one",
    "outstanding": "unpaid invoices the sub-dealer issued to its retailers (what they owe it), not what it owes its dealer",
    "receivables": "late = more than 30 days past the due date (31-60, 61-90 and 90+); the 0-30 bucket also holds invoices due today. "
                   "child_id, state and territory_id narrow only the receivables and the pending indents",
    "stock": "SKUs are counted once in each bucket they appear in, so a product in two warehouses can be in two buckets. "
             "low_stock_items on the kpis excludes out-of-stock SKUs",
    "pending_indents": "indents raised to the sub-dealer by its retailers that wait for its decision; total_qty is the quantity, not the number of products",
    "outstanding_change_pct": "compares today's whole balance with the balance of invoices dated in the previous window, so it is not like for like",
    "attention": "a short list of what needs the sub-dealer's eye, worked out from the figures here",
}

PERFORMANCE_DEFINITIONS = {
    "lifetime": "the backend's total_sales, total_indents and deliveries_today. total_sales is everything the sub-dealer ever bought from its dealer "
                "(all time, cancelled orders included), NOT the period; total_indents is every indent the sub-dealer raised, all time",
    "chart": "the sub-dealer's purchases per week over the period (weeks with no order are missing, not zero)",
    "product_trends": "the ten products the sub-dealer bought most over this month and last month, in units",
    "this_month": "the current month so far, compared with the whole of last month, so a fall early in the month is expected",
    "satisfaction": "always empty on the backend, so it is not returned",
}


def _d(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _n(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def add_sd_dashboard_figures(records: list[Any], period: int = 30) -> dict[str, Any]:
    """The dealer dashboard figures, then an attention list and the sub-dealer's definitions."""
    rows = records if isinstance(records, list) else []
    add_dashboard_figures(rows, period)
    for r in rows:
        if not isinstance(r, dict):
            continue
        stock, receivables = _d(r.get("stock")), _d(r.get("receivables"))
        pending = _d(r.get("pending_indents_summary"))
        attention: list[str] = []
        if _n(stock.get("out_of_stock")):
            attention.append(f"{int(_n(stock.get('out_of_stock')))} SKUs out of stock")
        if _n(stock.get("low_stock")):
            attention.append(f"{int(_n(stock.get('low_stock')))} SKUs low on stock")
        if _n(receivables.get("more_than_60_days_late")):
            attention.append(f"{_n(receivables.get('more_than_60_days_late')):,.2f} owed by retailers is more than 60 days late")
        if _n(pending.get("total_pending")):
            wait = pending.get("oldest_shown_days")
            attention.append(f"{int(_n(pending.get('total_pending')))} retailer indents wait for your decision"
                             + (f" (the oldest shown has waited {wait} days)" if wait is not None else ""))
        change = _d(_d(r.get("kpis")).get("bought_value")).get("change_pct")
        if isinstance(change, (int, float)) and not isinstance(change, bool) and change <= -20:
            attention.append(f"purchases down {abs(change)}% on the window before")
        r["attention"] = attention
    return {"definitions": DASHBOARD_DEFINITIONS}


def add_sd_performance_figures(records: list[Any], period: int = 30) -> dict[str, Any]:
    """The dealer performance figures with the sub-dealer's definitions."""
    add_performance_figures(records if isinstance(records, list) else [], period)
    return {"definitions": PERFORMANCE_DEFINITIONS}


def add_notification_figures(rows: list[Any]) -> dict[str, Any]:
    """The retailer notification figures (dates, masked text, page counts) with this portal's tool name in the note."""
    note = rm.add_notification_figures(rows)
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["scope"] = ("only the notifications on this page; use rows_total for every match, or "
                           "get_sub_dealer_notification_totals for unread counts by source")
    return note

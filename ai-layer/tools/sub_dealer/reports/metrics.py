"""Worked-out figures for the sub-dealer report tools (SDL005): order, invoice, indent and inventory analytics.

All four backend routes scope by the caller's own org, but not in the same direction (read from the backend):
  orders     /orders/analytics          bought AND sold together: the orders the sub-dealer placed with its parent
             (dealer_id = itself, requester SUB_DEALER) plus the orders its retailers placed with it (parent_type SUB_DEALER,
             partner_id = itself); OrderRepository._order_scope_conditions
  invoices   /orders/invoices/analytics the invoices the sub-dealer RAISED to its retailers (parent_type SUB_DEALER, partner_id
             = itself; InvoiceRepository._analytics_scope_conditions). The invoices its parent raised to it (what it owes) are
             not in it, and payables is only the unpaid debit notes it received
  indents    /indents/analytics         the indents the sub-dealer RAISED to its parent (requester side only)
  inventory  /inventories/analytics     the sub-dealer's own warehouses AND every warehouse of the retailers beneath it
The order and invoice figures reuse the partner arithmetic, the indent ones the retailer module's, the inventory ones the
partner stock helpers; only the wording of the scope is redone here. Every helper tolerates a missing or odd shape.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.inventory import metrics as sk
from tools.partner.orders.metrics import _money
from tools.retailer.reports import metrics as rm

pick = rm.pick

ORDER_ANALYTICS_FIELDS: list[Any] = rm.ORDER_ANALYTICS_FIELDS
INVOICE_ANALYTICS_FIELDS: list[Any] = rm.INVOICE_ANALYTICS_FIELDS
INDENT_ANALYTICS_FIELDS: list[Any] = rm.INDENT_ANALYTICS_FIELDS
INVENTORY_ANALYTICS_FIELDS: list[Any] = sk.INVENTORY_ANALYTICS_FIELDS


def add_order_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = om.add_analytics_figures(records, date_from, date_to)
    note["scope"] = ("bought and sold orders together, as the backend counts them: the orders I placed with my parent AND the "
                     "orders my retailers placed with me. The two are not split here")
    note["definitions"] = {**note.get("definitions", {}),
                           "indent_vs_order": "indent value I raised against order value in the same weeks (both bought and sold "
                                              "orders are in the order value)"}
    return note


def add_invoice_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = rm.add_invoice_analytics_figures(records, date_from, date_to)
    note["definitions"] = {
        **note.get("definitions", {}),
        "scope": "invoices the sub-dealer RAISED to its retailers. The invoices my parent raised to me, which I owe, are not in "
                 "any figure here",
        "customer_outstanding": "my retailers owing the most (names only)",
        "receivables_vs_payables": "receivables = unpaid balance of the invoices I raised to my retailers; payables = unpaid debit "
                                   "notes I received (NOT the invoices I owe my parent)",
    }
    note["owed_to_supplier"] = "for what I owe my parent use get_sub_dealer_invoice_totals with view received"
    return note


def add_indent_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = rm.add_indent_analytics_figures(records, date_from, date_to)
    note["definitions"] = {**note.get("definitions", {}),
                           "scope": "the indents the sub-dealer RAISED to its parent, never indents its retailers raised to it"}
    return note


def add_inventory_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    note = sk.add_inventory_analytics_figures(records, date_from, date_to)
    note["definitions"] = {
        **note.get("definitions", {}),
        "scope": "the sub-dealer's own warehouses AND every warehouse of the retailers beneath it, not only its own stock; "
                 "use get_sub_dealer_stock_report for its own quantities"}
    return note


def _first(record: Any, key: str, field: str = "product_name") -> Any:
    rows = record.get(key) if isinstance(record, dict) else None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    return row.get(field) if row else None


def overview(sections: dict[str, Any]) -> dict[str, Any]:
    """One answer from the four analytics reads. `sections` holds each read's worked-out data, or is missing the key when the
    read failed."""
    sections = sections if isinstance(sections, dict) else {}
    o, i, n, v = (sections.get(k) if isinstance(sections.get(k), dict) else None for k in ("orders", "invoices", "indents", "inventory"))
    return {
        "period": pick(o or i or n, "period"),
        "orders": None if o is None else {
            **{k: pick(o, "summary", k) for k in ("total_orders", "total_orders_change_pct", "pending_orders", "completed_orders",
                                                  "cancelled_orders", "order_conversion_rate", "purchase_returns_count",
                                                  "purchase_returns_value")},
            "top_product": _first(o, "top_ordered_products")},
        "sales_to_retailers": None if i is None else {
            **{k: pick(i, "summary", k) for k in ("total_invoiced_value", "paid_amount", "outstanding_amount", "overdue_amount",
                                                  "credited_amount", "collection_rate")},
            "biggest_debtor": _first(i, "customer_outstanding", "dealer_name")},
        "receivables_vs_payables": None if i is None else pick(i, "receivables_vs_payables"),
        "indents": None if n is None else {
            **{k: pick(n, "summary", k) for k in ("total_indents", "total_indents_change_pct", "pending_indents", "approved_indents",
                                                  "rejected_indents", "indent_conversion_rate")},
            "pending_older_than_30_days": pick(n, "pending_indent_aging_summary", "older_than_30_days")},
        "stock": None if v is None else {
            **{k: pick(v, "summary", k) for k in ("total_inventory_value", "total_skus", "low_stock_items", "out_of_stock_items",
                                                  "stock_turnover_rate", "stock_turnover_days")},
            "slowest_product": _first(v, "slow_moving_products"), "fastest_product": _first(v, "fast_moving_products")},
    }

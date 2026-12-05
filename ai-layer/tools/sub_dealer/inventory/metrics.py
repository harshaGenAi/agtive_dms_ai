"""Worked-out figures for the sub-dealer inventory tools (SDL002).

The inventory routes (inventory_service/routers) behave the same for a sub-dealer as for a dealer or a partner: the same shapes, scoped to
the caller's own entity by the {org_id} the tools fill from the login. The field lists and the arithmetic are the partner helpers'
(tools/partner/stock_metrics.py); this file only adds

  - masking of the two free-text fields (adjustment remarks and the inventory audit remark can hold a phone number),
  - the figures for /orders/my-products (distinct products in stock, with the quantity of each active warehouse).

Nothing here calls the backend. Every helper tolerates a missing or odd shape and leaves the row alone.
"""
from __future__ import annotations

from typing import Any

from tools.partner.inventory.metrics import add_adjustment_figures, add_inventory_audit_figures
from tools.partner.support.metrics import clean_text
from tools.retailer.catalog.metrics import stock_totals

REMARK_LIMIT = 300


def _dicts(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def adjustment_figures(rows: list[Any]) -> dict[str, Any]:
    """The partner adjustment figures, then the remarks masked and cut."""
    note = add_adjustment_figures(rows)
    for r in _dicts(rows):
        if r.get("remarks"):
            r["remarks"], _ = clean_text(r["remarks"], REMARK_LIMIT)
    return note


def audit_figures(rows: list[Any]) -> dict[str, Any]:
    """The partner audit figures, then the remark masked and cut."""
    note = add_inventory_audit_figures(rows)
    for r in _dicts(rows):
        if r.get("remark"):
            r["remark"], _ = clean_text(r["remark"], REMARK_LIMIT)
    return note


# ---- /orders/my-products: the distinct products in stock ----------------------------------------------

STOCK_PRODUCT_FIELDS: list[Any] = ["sku_code", "product_name", "brand_name", "category", "catalogue_price", "mrp", "gst_percentage",
                                   "total_available_qty", ("warehouses", ["warehouse_name", "available_qty"]), "warehouse_count"]
STOCK_PRODUCT_DEFINITIONS = {
    "catalogue_price": "the product's own catalogue price (the backend calls it selling_price). It is NOT the sub-dealer's buying price from its "
                       "dealer: for that use list_sub_dealer_catalog_products",
    "mrp": "the product's catalogue MRP (the backend calls it standard_price)",
    "total_available_qty": "units available across the sub-dealer's active warehouses (quantity reserved for orders is already taken off)",
    "scope": "only products with stock above zero are listed, so an out-of-stock product is absent, not zero; stock in an inactive warehouse is not counted",
}


def add_stock_product_figures(rows: list[Any]) -> dict[str, Any]:
    """Per product: catalogue_price and mrp renamed from the backend's selling_price and standard_price, and warehouse_count. The note
    counts every product read (the backend sends them all in one reply, so these are exact before any filter)."""
    items = _dicts(rows)
    for r in items:
        if not isinstance(r.get("warehouses"), list):
            r["warehouses"] = []
        r["catalogue_price"] = r.get("selling_price")
        r["mrp"] = r.get("standard_price")
        r["warehouse_count"] = len([w for w in (r.get("warehouses") or []) if isinstance(w, dict)])
    return {"definitions": STOCK_PRODUCT_DEFINITIONS,
            "stock_totals": {"scope": "every product in stock, before any filter or paging", **stock_totals(items)}}

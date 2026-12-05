"""Worked-out figures for the retailer's catalog, selling prices and stock (RET003).

A retailer is a BUYER (the products its supplier mapped to it, at a buying price) and a SELLER (it sets a farmer selling price on each
product and holds stock in its own warehouses). The routes (dealer_service/router.py, order_service/router.py) are:

  my-catalog                       one card per category (the dealer helpers read it as is)
  my-catalog/{category}/products   the products of one category: buying price (`dsp`), MRP, ceiling price, farmer price
  my-catalog-products              the same, flat; this is the screen a retailer browses and prices on
  end-user-price                   retailer-only: each carried product, its buying price and the selling price the retailer set
  /orders/my-products              distinct products in stock in the retailer's active warehouses, with the quantity of each warehouse

The product flags (margin on MRP, farmer margin, farmer price above MRP or below buying price, what needs fixing) are the dealer helper's
(tools/dealer/dealer_catalog_metrics.py): its "farmer price" is exactly the retailer's selling price. This file adds the category-route
fields (ceiling price) and the stock figures, and `join_stock`, which puts the catalog and the stock side by side.

Nothing here calls the backend. Product ids (sku_id, mapping_id), the image link and the product code never reach the model.
"""
from __future__ import annotations

from typing import Any

from tools.dealer.catalog.metrics import (CATEGORY_FIELDS, FLAG_FIELDS, LOOKUP_FIELDS, PRICE_LIST_FIELDS, PRODUCT_KEPT,
                                              PRODUCT_PAGE_FIELDS, PRODUCT_SCAN_FIELDS, add_category_figures, add_price_list_figures,
                                              add_product_flags, add_product_page_figures, page_totals)
from tools.partner.orders.metrics import _money, _pct

__all__ = ["CATEGORY_FIELDS", "PRICE_LIST_FIELDS", "PRODUCT_PAGE_FIELDS", "PRODUCT_SCAN_FIELDS", "add_category_figures",
           "add_price_list_figures", "add_product_page_figures"]

RETAILER_DEFINITIONS = {
    "buying_price": "what the retailer pays its supplier for the product (the mapping's dealer price)",
    "end_user_selling_price": "the price the retailer set for farmers and other end users; empty until it is set",
    "margin_on_mrp_pct": "(MRP - buying price) / MRP: what the retailer keeps if it sells at the MRP",
    "farmer_margin_pct": "(selling price - buying price) / buying price: what the retailer earns on its own selling price",
    "ceiling_price": "the highest price the product may be sold at, when the catalogue sets one",
    "is_pending": "the supplier has not mapped the product to the retailer yet (no buying price)",
}

# ---- the products of one category ---------------------------------------------------------------------

CATEGORY_PRODUCT_FIELDS: list[Any] = [*PRODUCT_KEPT, "ceiling_price", *FLAG_FIELDS, "farmer_price_above_ceiling"]
CATEGORY_PAGE_FIELDS: list[Any] = [
    "category_id", "sub_category_count", "product_count", ("sub_categories", LOOKUP_FIELDS), ("child_categories", LOOKUP_FIELDS),
    ("products", CATEGORY_PRODUCT_FIELDS), "total",
]


def add_category_product_figures(records: list[Any]) -> dict[str, Any]:
    """The product flags on each product of one category page, plus farmer_price_above_ceiling, and the page's counts for the note."""
    record = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if record is None:
        return {}
    products = [p for p in (record.get("products") or []) if isinstance(p, dict)]
    for p in products:
        add_product_flags(p)
        ceiling, farmer = p.get("ceiling_price"), p.get("end_user_selling_price")
        p["farmer_price_above_ceiling"] = bool(isinstance(ceiling, (int, float)) and isinstance(farmer, (int, float)) and ceiling and farmer > ceiling + 1e-9)
        if p["farmer_price_above_ceiling"]:
            p["attention"].append("farmer price above the ceiling price")
    totals = page_totals(products)
    totals["scope"] = ("only the products on this page, not every match; use total for the whole category, or "
                       "get_retailer_catalog_totals (with category_id) for every product")
    return {"page_totals": totals, "definitions": RETAILER_DEFINITIONS}


# ---- stock ---------------------------------------------------------------------------------------------

STOCK_FIELDS: list[Any] = ["sku_code", "product_name", "brand_name", "category", "catalogue_price", "mrp", "gst_percentage",
                           "total_available_qty", ("warehouses", ["warehouse_name", "available_qty"]), "warehouse_count"]
DEFINITIONS_STOCK = {
    "catalogue_price": "the product's own catalogue price (the backend calls it selling_price). It is NOT the retailer's buying price or "
                       "its farmer selling price: for those use list_retailer_catalog_products",
    "total_available_qty": "units available across the retailer's active warehouses (quantity reserved for orders is already taken off)",
    "scope": "only products with stock above zero are listed, so an out-of-stock product is absent, not zero",
}


def add_stock_figures(rows: list[Any]) -> dict[str, Any]:
    """Per product: catalogue_price and mrp renamed from the backend's selling_price and standard_price, warehouse_count. The note counts the
    rows read (the backend sends every product in one reply, so these are exact before any filter)."""
    items = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    for r in items:
        r["catalogue_price"] = r.get("selling_price")
        r["mrp"] = r.get("standard_price")
        ws = [w for w in (r.get("warehouses") or []) if isinstance(w, dict)]
        r["warehouse_count"] = len(ws)
    return {"definitions": DEFINITIONS_STOCK, "stock_totals": {"scope": "every product in stock, before any filter or paging", **stock_totals(items)}}


def stock_totals(items: list[dict[str, Any]]) -> dict[str, Any]:
    by_cat: dict[str, float] = {}
    for r in items:
        k = str(r.get("category") or "Not set")
        by_cat[k] = round(by_cat.get(k, 0.0) + _money(r.get("total_available_qty")), 3)
    return {"products": len(items), "total_units": round(sum(_money(r.get("total_available_qty")) for r in items), 3),
            "in_more_than_one_warehouse": sum(1 for r in items if len([w for w in r.get("warehouses") or [] if isinstance(w, dict)]) > 1),
            "units_by_category": dict(sorted(by_cat.items(), key=lambda kv: (-kv[1], kv[0]))[:10])}


# ---- catalog and stock side by side ---------------------------------------------------------------------

LIST_LIMIT = 25


def join_stock(catalog: list[dict[str, Any]], stock: list[dict[str, Any]], low_below: float = 10.0) -> dict[str, Any]:
    """The catalog (every product, with buying price and farmer price) joined to the stock (by SKU code).

    catalog.in_stock / not_in_stock   catalog products with and without stock above zero
    stock_value                       units x price over the products in stock: at the buying price, and at the farmer selling price
                                      where one is set; potential_margin is farmer less buying where both are known
    in_stock_without_farmer_price     stocked products the retailer has not priced yet (they cannot be sold at its own price)
    in_stock_priced_below_buying      stocked products whose farmer price is below the buying price
    low_stock                         stocked products with fewer than `low_below` units
    stock_not_in_catalog              stocked products that are not in the mapped catalog (own or older stock)
    """
    by_code = {str(c.get("sku_code")): c for c in catalog if c.get("sku_code")}
    held: dict[str, float] = {str(s.get("sku_code")): _money(s.get("total_available_qty")) for s in stock if s.get("sku_code")}
    flagged_rows = []
    for c in catalog:
        probe = dict(c)
        add_product_flags(probe)
        flagged_rows.append(probe)
    in_stock = [c for c in flagged_rows if held.get(str(c.get("sku_code")), 0) > 0]
    out_of_stock = [c for c in flagged_rows if held.get(str(c.get("sku_code")), 0) <= 0]
    at_buying = at_farmer = margin = 0.0
    no_price, below = [], []
    for c in in_stock:
        qty = held[str(c.get("sku_code"))]
        buy, farmer = c.get("buying_price"), c.get("end_user_selling_price")
        if buy:
            at_buying += qty * buy
        if farmer is not None:
            at_farmer += qty * farmer
            if buy:
                margin += qty * (farmer - buy)
        if not c["farmer_price_set"]:
            no_price.append(c)
        if c["farmer_price_below_buying"]:
            below.append(c)
    low = [s for s in stock if 0 < _money(s.get("total_available_qty")) < low_below]
    not_in_catalog = [s for s in stock if str(s.get("sku_code")) not in by_code]
    name = lambda r: r.get("product_name")
    return {
        "catalog": {"products": len(catalog), "in_stock": len(in_stock), "not_in_stock": len(out_of_stock),
                    "in_stock_pct": _pct(len(in_stock), len(catalog))},
        "stock": {"products": len(stock), "total_units": round(sum(held.values()), 3)},
        "stock_value": {"at_buying_price": round(at_buying, 2), "at_farmer_price": round(at_farmer, 2),
                        "potential_margin": round(margin, 2),
                        "note": "units x price; at_farmer_price counts only products with a farmer price set"},
        "in_stock_without_farmer_price": {"count": len(no_price), "products": [name(c) for c in no_price[:LIST_LIMIT]]},
        "in_stock_priced_below_buying": {"count": len(below), "products": [name(c) for c in below[:LIST_LIMIT]]},
        "not_in_stock": {"count": len(out_of_stock), "products": [name(c) for c in out_of_stock[:LIST_LIMIT]],
                         "pending_mapping": sum(bool(c.get("is_pending")) for c in out_of_stock)},
        "low_stock": {"below_units": low_below, "count": len(low),
                      "products": [{"product_name": name(s), "units": s.get("total_available_qty")}
                                   for s in sorted(low, key=lambda s: _money(s.get("total_available_qty")))[:LIST_LIMIT]]},
        "stock_not_in_catalog": {"count": len(not_in_catalog), "products": [name(s) for s in not_in_catalog[:LIST_LIMIT]]},
        "units_by_category": stock_totals(stock)["units_by_category"],
    }

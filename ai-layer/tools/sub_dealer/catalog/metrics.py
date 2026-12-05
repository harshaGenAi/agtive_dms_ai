"""Worked-out figures for the sub-dealer's own catalog (SDL010), built on the dealer catalog helpers.

The sub-dealer's catalog is the products its PARENT (a dealer) mapped to it (dealer_service/service.py `_own_mapping_filter`,
`get_my_all_products`). Routes: my-catalog (one card per category) and my-catalog-products (a flat list with the sub-dealer's buying price
`dsp`, the MRP and the mapping state). What differs from the dealer and the retailer:

  - the selling price a sub-dealer charges its retailers is set by writing a mapping (not exposed), and the end-user (farmer) selling price
    is a retailer-only concept (end_user_price_service._validate_retailer), so `end_user_selling_price` and `end_user_discount_percentage`
    are always empty for a sub-dealer: they are dropped, and there are no "farmer price" figures;
  - what is worked out is the buying side only: buying price, margin on MRP (what the sub-dealer keeps if it sells at MRP), buying price
    above MRP, mapping state (pending = the parent has not mapped it yet) and image.

Nothing here calls the backend. Product ids (sku_id, mapping_id), the image link and the product code never reach the model. Every
helper tolerates a missing or odd shape and leaves the row alone.
"""
from __future__ import annotations

from typing import Any

from tools.dealer.catalog.metrics import CATEGORY_FIELDS, LOOKUP_FIELDS, add_category_figures
from tools.partner.orders.metrics import _money, _pct, _top

__all__ = ["CATEGORY_FIELDS", "add_category_figures"]

_TOP = 10
LIST_LIMIT = 25

FLAG_FIELDS = ("buying_price", "margin_on_mrp_pct", "buying_above_mrp", "has_image", "attention")
PRODUCT_KEPT = ["sku_code", "product_name", "brand_name", "category_id", "category_name", "sub_category_id", "sub_category_name", "mrp",
                "gst_percentage", "discount_pct", "is_mapped", "is_pending"]
PRODUCT_LIST_FIELDS: list[Any] = [*PRODUCT_KEPT, *FLAG_FIELDS]
# What a scan reads: the kept fields, plus the raw ones the flags are worked out from.
PRODUCT_SCAN_FIELDS: list[Any] = [*PRODUCT_KEPT, "dsp", "image_url"]
PRODUCT_PAGE_FIELDS: list[Any] = [("products", PRODUCT_LIST_FIELDS), ("categories", LOOKUP_FIELDS), ("sub_categories", LOOKUP_FIELDS), "total"]
ONLY = ("pending", "mapped", "attention", "no_image")

DEFINITIONS = {
    "buying_price": "what the sub-dealer pays its parent for the product (the mapping's dealer price); empty while the parent has not mapped it",
    "margin_on_mrp_pct": "(MRP - buying price) / MRP: what the sub-dealer keeps if it sells at the MRP",
    "is_pending": "the parent has not mapped the product to the sub-dealer yet (no buying price from the parent)",
    "selling_price": "the price the sub-dealer charges its retailers is set on the mapping screen and is not in this list",
}


def _num(value: Any) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


def add_sd_product_flags(row: dict[str, Any]) -> None:
    """The FLAG_FIELDS of one product, set in place.

    buying_price       the sub-dealer's price from its parent (dsp)
    margin_on_mrp_pct  (MRP - buying) / MRP, in percent
    buying_above_mrp   the buying price is above the MRP
    has_image          the product has an image
    attention          what needs fixing: not mapped yet, no buying price, no MRP, buying above MRP, no image
    """
    mrp, buy = _num(row.get("mrp")), _num(row.get("dsp"))
    pending = bool(row.get("is_pending"))
    buy_above = bool(buy and mrp and buy > mrp + 1e-9)
    issues = []
    if pending:
        issues.append("not mapped to me yet")
    if not buy:
        issues.append("no buying price")
    if not mrp:
        issues.append("no MRP")
    if buy_above:
        issues.append("buying price above MRP")
    if "image_url" in row and not row.get("image_url"):
        issues.append("no image")
    row.update(buying_price=buy, margin_on_mrp_pct=round((mrp - buy) * 100 / mrp, 1) if mrp and buy else None, buying_above_mrp=buy_above,
               has_image=bool(row.get("image_url")), attention=issues)


def flagged(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        if isinstance(r, dict):
            probe = dict(r)
            add_sd_product_flags(probe)
            out.append(probe)
    return out


def matches(row: dict[str, Any], only: str | None) -> bool:
    """The filter the backend does not have: `only` is one of pending, mapped, attention, no_image (flags already set)."""
    return (not only or (only == "pending" and bool(row.get("is_pending"))) or (only == "mapped" and bool(row.get("is_mapped")))
            or (only == "attention" and bool(row["attention"])) or (only == "no_image" and not row["has_image"]))


def _count(rows: list[dict[str, Any]], key: str, missing: str = "Not set") -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key) or missing)
        out[k] = out.get(k, 0) + 1
    return out


def page_totals(products: list[dict[str, Any]]) -> dict[str, Any]:
    margins = [r["margin_on_mrp_pct"] for r in products if r.get("margin_on_mrp_pct") is not None]
    return {
        "scope": "only the products on this page, not every match; use total (or get_sub_dealer_catalog_totals) for the whole catalog",
        "products": len(products), "pending_mapping": sum(bool(r.get("is_pending")) for r in products),
        "needing_attention": sum(bool(r["attention"]) for r in products), "by_category": _top(_count(products, "category_name")),
        "average_margin_on_mrp_pct": round(sum(margins) / len(margins), 1) if margins else None,
    }


def add_sd_product_page_figures(records: list[Any]) -> dict[str, Any]:
    """Flags on each product of one page of my-catalog-products, and the page's counts for the tool note."""
    record = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if record is None:
        return {}
    products = [p for p in (record.get("products") or []) if isinstance(p, dict)]
    for p in products:
        add_sd_product_flags(p)
    return {"page_totals": page_totals(products), "definitions": DEFINITIONS}


def _lowest(rows: list[dict[str, Any]], n: int = 5) -> list[dict[str, Any]]:
    with_margin = sorted((r for r in rows if r.get("margin_on_mrp_pct") is not None), key=lambda r: r["margin_on_mrp_pct"])
    return [{"product_name": r.get("product_name"), "buying_price": r["buying_price"], "mrp": r.get("mrp"),
             "margin_on_mrp_pct": r["margin_on_mrp_pct"]} for r in with_margin[:n]]


def summarise_sd_products(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything get_sub_dealer_catalog_totals reports for the products it read."""
    products = flagged(rows)
    n = len(products)
    margins = [r["margin_on_mrp_pct"] for r in products if r["margin_on_mrp_pct"] is not None]
    issues: dict[str, int] = {}
    for r in products:
        for i in r["attention"]:
            issues[i] = issues.get(i, 0) + 1
    return {
        "products": n, "mapped": sum(bool(r.get("is_mapped")) for r in products),
        "pending_mapping": sum(bool(r.get("is_pending")) for r in products),
        "with_buying_price": sum(r["buying_price"] is not None and r["buying_price"] > 0 for r in products),
        "margin_on_mrp": {"average_pct": round(sum(margins) / len(margins), 1) if margins else None,
                          "highest_pct": max(margins) if margins else None, "lowest_pct": min(margins) if margins else None,
                          "lowest_products": _lowest(products)},
        "buying_above_mrp": sum(r["buying_above_mrp"] for r in products),
        "by_category": _top(_count(products, "category_name"), _TOP * 2), "by_brand": _top(_count(products, "brand_name"), _TOP),
        "attention": {"products_needing_attention": sum(bool(r["attention"]) for r in products), "by_issue": issues},
    }


# ---- the catalog and the stock side by side ---------------------------------------------------------------

STOCK_DEFINITIONS = {
    "stock": "/orders/my-products lists only products with stock above zero in the sub-dealer's active warehouses, so 'not in stock' means zero or never stocked",
    "stock_value": "units x price over the products in stock: at the buying price (what it cost) and at the MRP (the most it could fetch)",
}


def join_stock(catalog: list[dict[str, Any]], stock: list[dict[str, Any]], low_below: float = 10.0) -> dict[str, Any]:
    """The catalog (every product, with its buying price) joined to the stock (by SKU code).

    catalog.in_stock / not_in_stock   catalog products with and without stock above zero
    stock_value                       units x price over the products in stock, at the buying price and at the MRP; potential_margin is
                                      the difference where both prices are known
    low_stock                         stocked products with fewer than `low_below` units
    stock_not_in_catalog              stocked products that are not in the mapped catalog (older or own stock)
    """
    rows = flagged(catalog)
    stock = [s for s in stock if isinstance(s, dict)]
    by_code = {str(c.get("sku_code")): c for c in rows if c.get("sku_code")}
    held = {str(s.get("sku_code")): _money(s.get("total_available_qty")) for s in stock if s.get("sku_code")}
    in_stock = [c for c in rows if held.get(str(c.get("sku_code")), 0) > 0]
    out_of_stock = [c for c in rows if held.get(str(c.get("sku_code")), 0) <= 0]
    at_buying = at_mrp = margin = 0.0
    no_buying = []
    for c in in_stock:
        qty = held[str(c.get("sku_code"))]
        buy, mrp = c.get("buying_price"), _num(c.get("mrp"))
        if buy:
            at_buying += qty * buy
        else:
            no_buying.append(c)
        if mrp:
            at_mrp += qty * mrp
            if buy:
                margin += qty * (mrp - buy)
    low = [s for s in stock if 0 < _money(s.get("total_available_qty")) < low_below]
    not_in_catalog = [s for s in stock if str(s.get("sku_code")) not in by_code]
    name = lambda r: r.get("product_name")
    return {
        "catalog": {"products": len(rows), "in_stock": len(in_stock), "not_in_stock": len(out_of_stock), "in_stock_pct": _pct(len(in_stock), len(rows))},
        "stock": {"products": len(stock), "total_units": round(sum(held.values()), 3)},
        "stock_value": {"at_buying_price": round(at_buying, 2), "at_mrp": round(at_mrp, 2), "potential_margin": round(margin, 2),
                        "stocked_without_buying_price": len(no_buying),
                        "note": "units x price; products with no buying price are left out of at_buying_price and potential_margin"},
        "not_in_stock": {"count": len(out_of_stock), "products": [name(c) for c in out_of_stock[:LIST_LIMIT]],
                         "pending_mapping": sum(bool(c.get("is_pending")) for c in out_of_stock)},
        "low_stock": {"below_units": low_below, "count": len(low),
                      "products": [{"product_name": name(s), "units": s.get("total_available_qty")}
                                   for s in sorted(low, key=lambda s: _money(s.get("total_available_qty")))[:LIST_LIMIT]]},
        "stock_not_in_catalog": {"count": len(not_in_catalog), "products": [name(s) for s in not_in_catalog[:LIST_LIMIT]]},
    }

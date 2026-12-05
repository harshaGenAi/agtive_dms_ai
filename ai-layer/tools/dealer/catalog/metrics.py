"""Worked-out figures for the dealer's own catalog (DLR005), built on the partner order helpers.

The dealer's catalog is the products its parent (the partner, or the dealer's other parent) mapped to it. Three
routes feed it (dealer_service/router.py, service.py):
  my-catalog           one card per category: the count of sub-categories and products
  my-catalog-products  a flat product list with the dealer's buying price (`dsp`, the price its parent charges), the MRP
                       and the end-user (farmer) selling price when one is set
  end-user-price       the retailer-only price list (a dealer gets 403 today, see DC1 in the module file)

Rules used here:
  buying price        what the dealer pays its parent: `dsp` (the mapping's dealer price, else the catalogue selling price)
  margin on MRP       (MRP - buying price) / MRP, in percent: what the dealer keeps if it sells at MRP
  farmer price set    an end-user selling price exists
  farmer margin       (farmer price - buying price) / buying price, in percent
Nothing here calls the backend. Product ids (sku_id, mapping_id), the image link and the product code never reach the model.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _money, _pct, _top

_TOP = 10

CATEGORY_FIELDS: list[Any] = [
    ("catalogs", ["category_id", "category_name", "sub_category_count", "product_count", "share_pct"]),
    "category_count", "product_count", "sub_category_count",
]

FLAG_FIELDS = ("buying_price", "margin_on_mrp_pct", "farmer_price_set", "farmer_margin_pct", "farmer_price_above_mrp",
               "farmer_price_below_buying", "buying_above_mrp", "has_image", "attention")

PRODUCT_KEPT = ["sku_code", "product_name", "brand_name", "category_id", "category_name", "sub_category_id",
                "sub_category_name", "mrp", "gst_percentage", "discount_pct", "is_mapped", "is_pending",
                "end_user_selling_price", "end_user_discount_percentage"]
PRODUCT_LIST_FIELDS: list[Any] = [*PRODUCT_KEPT, *FLAG_FIELDS]
# What a scan reads: the same, plus the raw fields the flags are worked out from.
PRODUCT_SCAN_FIELDS: list[Any] = [*PRODUCT_KEPT, "dsp", "image_url"]
LOOKUP_FIELDS: list[Any] = ["category_id", "name"]

PRODUCT_PAGE_FIELDS: list[Any] = [
    ("products", PRODUCT_LIST_FIELDS), ("categories", LOOKUP_FIELDS), ("sub_categories", LOOKUP_FIELDS), "total",
]

PRICE_FLAG_FIELDS = ("margin_amount", "margin_pct", "selling_above_mrp", "selling_below_buying", "days_since_priced")
PRICE_LIST_FIELDS: list[Any] = ["product_name", "buying_price", "mrp", "gst", "discount", "discount_percentage",
                                "selling_price", "updated_at", "is_price_set", *PRICE_FLAG_FIELDS]

DEFINITIONS = {
    "buying_price": "what the dealer pays its parent for the product (the mapping's dealer price)",
    "margin_on_mrp_pct": "(MRP - buying price) / MRP: what the dealer keeps if it sells at MRP",
    "farmer_margin_pct": "(farmer selling price - buying price) / buying price; empty until a farmer price is set",
    "is_pending": "the parent has not mapped the product to the dealer yet (no buying price from the parent)",
}


def _num(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def add_product_flags(row: dict[str, Any]) -> None:
    """The FLAG_FIELDS of one product, set in place.

    buying_price               the dealer's price from its parent (dsp)
    margin_on_mrp_pct          (MRP - buying) / MRP, in percent
    farmer_price_set           an end-user selling price is set
    farmer_margin_pct          (farmer price - buying) / buying, in percent
    farmer_price_above_mrp     the farmer price is above the MRP, which should not happen
    farmer_price_below_buying  the farmer price is below the buying price (a loss on every sale)
    buying_above_mrp           the buying price is above the MRP
    has_image                  the product has an image
    attention                  what needs fixing: not mapped yet, no buying price, no MRP, no farmer price, farmer price
                               above MRP or below buying, buying above MRP, no image
    """
    mrp, buy, farmer = _num(row.get("mrp")), _num(row.get("dsp")), _num(row.get("end_user_selling_price"))
    pending = bool(row.get("is_pending"))
    price_set = farmer is not None
    above = bool(price_set and mrp and farmer > mrp + 1e-9)
    below = bool(price_set and buy and farmer < buy - 1e-9)
    buy_above = bool(buy and mrp and buy > mrp + 1e-9)
    issues = []
    if pending:
        issues.append("not mapped to me yet")
    if not buy:
        issues.append("no buying price")
    if not mrp:
        issues.append("no MRP")
    if not price_set:
        issues.append("no farmer price")
    if above:
        issues.append("farmer price above MRP")
    if below:
        issues.append("farmer price below buying price")
    if buy_above:
        issues.append("buying price above MRP")
    if not row.get("image_url") and "image_url" in row:
        issues.append("no image")
    row.update(
        buying_price=buy,
        margin_on_mrp_pct=round((mrp - buy) * 100 / mrp, 1) if mrp and buy else None,
        farmer_price_set=price_set,
        farmer_margin_pct=round((farmer - buy) * 100 / buy, 1) if price_set and buy else None,
        farmer_price_above_mrp=above, farmer_price_below_buying=below, buying_above_mrp=buy_above,
        has_image=bool(row.get("image_url")), attention=issues,
    )


def _count(rows: list[dict[str, Any]], key: str, missing: str = "Not set") -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key) or missing)
        out[k] = out.get(k, 0) + 1
    return out


def page_totals(products: list[dict[str, Any]]) -> dict[str, Any]:
    margins = [r["margin_on_mrp_pct"] for r in products if r.get("margin_on_mrp_pct") is not None]
    return {
        "scope": "only the products on this page, not every match; use total (or get_my_catalog_totals) for the whole catalog",
        "products": len(products),
        "pending_mapping": sum(bool(r.get("is_pending")) for r in products),
        "with_farmer_price": sum(r["farmer_price_set"] for r in products),
        "without_farmer_price": sum(not r["farmer_price_set"] for r in products),
        "needing_attention": sum(bool(r["attention"]) for r in products),
        "by_category": _top(_count(products, "category_name")),
        "average_margin_on_mrp_pct": round(sum(margins) / len(margins), 1) if margins else None,
    }


def add_product_page_figures(records: list[Any]) -> dict[str, Any]:
    """Flags on each product of one page of my-catalog-products, and the page's counts for the tool note."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    products = [p for p in (record.get("products") or []) if isinstance(p, dict)]
    for p in products:
        add_product_flags(p)
    return {"page_totals": page_totals(products), "definitions": DEFINITIONS}


def add_category_figures(records: list[Any]) -> dict[str, Any]:
    """Each category's share of the catalog, the biggest first, and the totals.

    share_pct      the category's products as a share of all products in the cards
    product_count  (top level) products in all cards; a product with no category is in none of them, so this can be
                   lower than the total of list_my_catalog_products"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    cards = [c for c in (record.get("catalogs") or []) if isinstance(c, dict)]
    total = sum(int(_money(c.get("product_count"))) for c in cards)
    cards.sort(key=lambda c: -_money(c.get("product_count")))
    for c in cards:
        c["share_pct"] = _pct(_money(c.get("product_count")), total)
    record["catalogs"] = cards
    record["category_count"] = len(cards)
    record["product_count"] = total
    record["sub_category_count"] = sum(int(_money(c.get("sub_category_count"))) for c in cards)
    return {"definitions": {"product_count": "products in the category cards; a product with no category is in none of them"}}


def add_price_flags(row: dict[str, Any], today) -> None:
    """The PRICE_FLAG_FIELDS of one end-user price row, set in place.

    margin_amount        farmer price - buying price, per unit
    margin_pct           margin_amount / buying price, in percent
    selling_above_mrp    the farmer price is above the MRP
    selling_below_buying the farmer price is below the buying price
    days_since_priced    days since the farmer price was last set
    """
    from tools.partner.orders.metrics import _day
    buy, sell, mrp = _num(row.get("buying_price")), _num(row.get("selling_price")), _num(row.get("mrp"))
    set_ = bool(row.get("is_price_set")) and sell is not None
    set_on = _day(row.get("updated_at"))
    row.update(
        margin_amount=round(sell - buy, 2) if set_ and buy is not None else None,
        margin_pct=round((sell - buy) * 100 / buy, 1) if set_ and buy else None,
        selling_above_mrp=bool(set_ and mrp and sell > mrp + 1e-9),
        selling_below_buying=bool(set_ and buy and sell < buy - 1e-9),
        days_since_priced=(today - set_on).days if set_ and set_on else None,
    )


def add_price_list_figures(rows: list[Any]) -> dict[str, Any]:
    from tools.partner.orders.metrics import _today
    today = _today()
    prices = [r for r in rows if isinstance(r, dict)]
    for r in prices:
        add_price_flags(r, today)
    margins = [r["margin_pct"] for r in prices if r["margin_pct"] is not None]
    return {"page_totals": {
        "scope": "only the products on this page, not every match; use rows_total for the full count",
        "products": len(prices), "priced": sum(bool(r.get("is_price_set")) for r in prices),
        "not_priced": sum(not r.get("is_price_set") for r in prices),
        "above_mrp": sum(r["selling_above_mrp"] for r in prices), "below_buying": sum(r["selling_below_buying"] for r in prices),
        "average_margin_pct": round(sum(margins) / len(margins), 1) if margins else None,
    }}

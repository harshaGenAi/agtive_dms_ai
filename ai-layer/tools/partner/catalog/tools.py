"""Catalog management (PRT003): partner_service/product_router.py (scoped to the caller's partner), plus the category and brand
routes of product_service.

Every tool keeps only the fields a question needs and adds worked-out ones (see catalog_metrics.py). The fields left out, and why,
are listed in tasks/2026-12-01/partner-catalog-prt003/. Not exposed: /catalog/audit-logs (not partner-scoped), the QR routes, the
bulk-upload template and upload, the export (files), and every other /partner/products route, which is a write (create, update,
delete, publish, archive, activate and their opposites). The category writes, /categories/next-id and /categories/types (feed the
Add form) are left out too; /categories/roots is covered by list_categories with only_roots.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Flag, Limit, Required, Skip, SortDir, Text, _fail, _result, call, package_result, partner_tool
from tools.partner.orders import metrics as om
from tools.partner.catalog.metrics import (CATEGORY_LOOKUP_FIELDS, OFFER_SCAN_FIELDS, PARTNER_BRAND_FIELDS, PARTNER_CATEGORY_FIELDS, PARTNER_PRODUCT_DETAIL_FIELDS,
                              PARTNER_PRODUCT_LIST_FIELDS, PARTNER_SEASONAL_OFFER_FIELDS, PRODUCT_SCAN_FIELDS, TREE_FIELDS,
                              add_brand_list_figures, add_category_list_figures, add_offer_flags, add_offer_list_figures,
                              add_product_detail_figures, add_product_flags, add_product_list_figures, category_path,
                              complete_catalog_stats, flatten_tree)
from tools.partner.catalog.totals import summarise_catalog
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit. The backend's own default is 20 (10 for none of these), which cuts a plain
# "show me my products" short.
DEFAULT_PAGE = 25

_PRODUCTS = "/partner/products/"
_BRAND_SCAN: list[Any] = ["name", "brand_name", "is_published"]
_STOCK_LEVELS = ("out_of_stock", "low", "healthy")
_ISSUES = ("any_problem", "no_price", "no_image", "no_hsn", "no_gst", "out_of_stock", "low_stock", "not_published", "selling_above_mrp",
           "above_ceiling", "on_offer")
_ISSUE_TEXT = {"no_price": "no price", "no_image": "no image", "no_hsn": "no HSN code", "no_gst": "no GST", "out_of_stock": "out of stock",
               "low_stock": "low stock", "not_published": "not published", "selling_above_mrp": "selling price above MRP",
               "above_ceiling": "above ceiling price"}


def _has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


async def _category_lookup(config: RunnableConfig) -> dict[str, dict[str, Any]]:
    """Every category by id, so a product's three category ids can be given names. Empty when the categories cannot be read: the
    products then carry ids only, which is how the backend sends them."""
    scan, _failed = await scan_orders(config, "/categories/", {}, fields=CATEGORY_LOOKUP_FIELDS)
    return {str(c["category_id"]): c for c in scan.rows if c.get("category_id")} if scan else {}


def _names(lookup: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {k: str(v.get("name")) for k, v in lookup.items() if v.get("name")}


def _matches_issue(probe: dict[str, Any], issue: str) -> bool:
    if issue == "on_offer":
        return probe["is_on_offer"]
    return bool(probe["attention"]) if issue == "any_problem" else _ISSUE_TEXT[issue] in probe["attention"]


def _price_desc_last(rows: list[dict[str, Any]], column: str) -> list[dict[str, Any]]:
    """Highest price first with the products that have no price at the end. The database puts them first when it sorts downwards,
    so "the most expensive product" would be a product with no price."""
    priced = [r for r in rows if r.get(column) is not None]
    return sorted(priced, key=lambda r: float(r[column]), reverse=True) + [r for r in rows if r.get(column) is None]


# ---- the catalog counts ----------------------------------------------------------------------------
@partner_tool(module="PRT003")
async def get_catalog_stats(config: RunnableConfig):
    """Counts of the partner's own catalog products: total, active, inactive and with a seasonal price. The backend counts leave out
    archived products and the published split, so this also reads those: published and unpublished (of the products not archived),
    archived, and the shares active_pct, inactive_pct and seasonal_pct. Use for "how many products do I have", "how many are
    published" or "how many are archived". For stock, price and data problems use get_catalog_totals; for the products themselves
    use list_catalog_products."""
    first = await call(config, "/partner/products/stats", record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    counts = await asyncio.gather(*(call(config, _PRODUCTS, dict(limit=1, **extra))
                                    for extra in (dict(is_published=True), dict(is_published=False), dict(archived=True))))
    parsed = [json.loads(c[0]) for c in counts]
    if not all(p.get("ok") for p in parsed):
        body["note"]["split"] = "the published and archived counts could not be read, so they are not here"
        return _result(body)
    complete_catalog_stats(body["data"], *(int(p["note"]["rows_total"]) for p in parsed))
    return _result(body)


@partner_tool(module="PRT003")
async def get_catalog_totals(
    config: RunnableConfig,
    category_id: Text("Only this category id (any level)") = None,
    is_published: Flag("true = published products only, false = unpublished only") = None,
    is_active: Flag("true = active products only, false = inactive only") = None,
    archived: Flag("true = archived products (default false)") = None,
    added_from: Text("Only products added on or after this day, YYYY-MM-DD") = None,
    added_to: Text("Only products added on or before this day, YYYY-MM-DD") = None,
):
    """Totals over ALL the partner's catalog products, not one page: counts (active, inactive, published, unpublished, featured, on
    offer), pricing (products with and without a price, average MRP and selling price, average discount against the MRP, selling
    above the MRP or the ceiling price, cheapest and dearest), stock (units, out of stock, low stock under 10, healthy), data
    quality (no image, no HSN code, no GST), products by category (with names), by brand and by product type, what was added or
    changed in the last 30 days, and `attention`: for each problem (no price, selling price above MRP, no image, out of stock, low
    stock, not published, inactive) the count and up to five product names. Use for "how many products are out of stock", "which
    products have no price", "products by category", "average discount", "what did I add this month". If the note says scan.complete
    is false, only the newest products were read and the figures are partial."""
    args = dict(category_id=category_id, is_published=is_published, is_active=is_active, archived=archived)
    (scan, failure), lookup = await asyncio.gather(scan_orders(config, _PRODUCTS, args, fields=PRODUCT_SCAN_FIELDS), _category_lookup(config))
    if failure:
        return failure
    rows = [r for r in scan.rows
            if (not added_from or (om._day(r.get("created_at")) or om._day("0001-01-01")).isoformat() >= added_from)
            and (not added_to or (om._day(r.get("created_at")) or om._day("9999-12-31")).isoformat() <= added_to)]
    data = {"scope": {k: v for k, v in {**args, "added_from": added_from, "added_to": added_to}.items() if v is not None and v != ""},
            **summarise_catalog(rows, _names(lookup))}
    note = {**scan.note(), **({} if lookup else {"categories": "the category names could not be read, so categories show as Not set"})}
    return package_result({"data": data}, scan.source, record=True, note=note)


# ---- products --------------------------------------------------------------------------------------
@partner_tool(module="PRT003")
async def list_catalog_products(
    config: RunnableConfig,
    search: Text("Part of the product name or product code") = None,
    item_code: Text("Part of the item (SKU) code, for example SKU0042") = None,
    category_id: Text("Category id, from the category fields of an earlier result or list_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    child_category_id: Text("Child-category id") = None,
    is_published: Flag("true = published only, false = unpublished only") = None,
    is_active: Flag("true = active only, false = inactive only") = None,
    archived: Flag("true = archived products only (default false)") = None,
    brand: Text("Part of the brand name") = None,
    stock: Choice("Stock level", *_STOCK_LEVELS) = None,
    issue: Choice("Only products with this problem, any_problem for any of them, or on_offer", *_ISSUES) = None,
    sort_by: Choice("Sort by", "name", "standard_price", "selling_price") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the partner's own catalog products (newest first, 25 unless you pass a limit, at most 100, with the total), each
    with name, codes, brand, category (with names), HSN, prices (MRP, selling, ceiling), GST, offer, stock and its level, state and
    dates, and worked-out figures: mrp_discount_pct, has_image, has_price, is_on_offer, selling_above_mrp, attention (what needs
    fixing: no price, selling above the MRP or the ceiling price, no image, no HSN code, no GST, out of stock, low stock, not
    published, inactive) and days_since_added. The note has page_totals for this page only. brand, item_code, stock and issue make
    the tool read every matching product and filter here, so the total is exact (so does sorting highest price first, which also
    puts products with no price last). Use for "show products in category X", "which products are out of stock", "products with no
    price", "cheapest or most expensive products" (sort_by selling_price). For counts and totals use get_catalog_totals; the full
    detail of one is get_catalog_product."""
    args = dict(search=search, category_id=category_id, subcategory_id=subcategory_id, child_category_id=child_category_id,
                is_published=is_published, is_active=is_active, archived=archived, sort_by=sort_by, sort_dir=sort_dir)
    price_desc = sort_by in ("standard_price", "selling_price") and sort_dir == "desc"
    if brand or item_code or stock or issue or price_desc:
        (scan, failure), lookup = await asyncio.gather(scan_orders(config, _PRODUCTS, args, fields=PRODUCT_SCAN_FIELDS), _category_lookup(config))
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_product_flags(probe, today)
            if (_has(row, brand, "brand_name") and _has(row, item_code, "item_code") and (not stock or row.get("stock_status") == stock)
                    and (not issue or _matches_issue(probe, issue))):
                kept.append(row)
        if price_desc:
            kept = _price_desc_last(kept, sort_by)
        first = skip or 0
        names = _names(lookup)
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_PRODUCT_LIST_FIELDS, lambda rows: add_product_list_figures(rows, names), note=scan.note())
    names = _names(await _category_lookup(config))
    return await call(config, _PRODUCTS, dict(**args, skip=skip, limit=limit or DEFAULT_PAGE), fields=PARTNER_PRODUCT_LIST_FIELDS,
                      enrich=lambda rows: add_product_list_figures(rows, names))


@partner_tool(module="PRT003")
async def get_catalog_product(config: RunnableConfig, sku_id: Required("SKU id as shown in list_catalog_products")):
    """Full detail of one of the partner's catalog products: name, codes, brand, category (with names), prices (MRP, selling,
    ceiling), GST, HSN, offer, stock, state, the seasonal price windows, and the descriptions (what it is for, composition, dosage,
    how to use, storage, safety). Already worked out: mrp_discount_pct, has_image, has_price, is_on_offer, selling_above_mrp,
    attention, days_since_added, seasonal_windows, active_seasonal_price and next_offer_start. Use for "what is the price of this
    product", "what is the dosage" or "is it in stock". Needs the SKU id from list_catalog_products."""
    names = _names(await _category_lookup(config))
    return await call(config, "/partner/products/{sku_id}", dict(sku_id=sku_id), fields=PARTNER_PRODUCT_DETAIL_FIELDS,
                      enrich=lambda rows: add_product_detail_figures(rows, names), record=True)


@partner_tool(module="PRT003")
async def list_seasonal_offers(
    config: RunnableConfig,
    search: Text("Part of the product name or product code") = None,
    category_id: Text("Category id, from an earlier list_catalog_products result") = None,
    status: Choice("Offer status today", "active", "upcoming", "expired") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Seasonal offers and price windows on the partner's own products (newest start first, 25 unless you pass a limit, at most 100,
    with the total): product, category (with names), normal and seasonal price, dates, festival, states, and worked-out figures:
    status_today (by the India date), seasonal_discount_pct (below the selling price), seasonal_vs_mrp_pct, days_left and
    days_to_start. The note has page_totals (offers, by status, average discount) for this page only. status makes the tool read every
    offer and filter here, so the total is exact. Use for "which products have a seasonal price", "which offers are running" or
    "which offers end this week". For plain product data use list_catalog_products."""
    names = _names(await _category_lookup(config))
    if status:
        scan, failure = await scan_orders(config, _PRODUCTS + "seasonal-offers", dict(search=search, category_id=category_id),
                                          fields=OFFER_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_offer_flags(probe, today)
            if probe["status_today"] == status:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_SEASONAL_OFFER_FIELDS, lambda rows: add_offer_list_figures(rows, names), note=scan.note())
    return await call(config, _PRODUCTS + "seasonal-offers", dict(search=search, category_id=category_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_SEASONAL_OFFER_FIELDS, enrich=lambda rows: add_offer_list_figures(rows, names))


# ---- categories and brands -------------------------------------------------------------------------
@partner_tool(module="PRT003")
async def list_categories(
    config: RunnableConfig,
    search: Text("Category name") = None,
    only_roots: Flag("true = top-level categories only") = None,
    status: Text("active or inactive; omit for all") = None,
    created_from: Text("Created on or after this day, YYYY-MM-DD") = None,
    created_to: Text("Created on or before this day, YYYY-MM-DD") = None,
    sort_by: Choice("Sort by", "name", "category_id", "category_type", "status", "created_date") = None,
    sort_order: Choice("Sort direction", "asc", "desc") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The product categories (name order, 25 unless you pass a limit, at most 100, with the total), each with type, GST rate, status,
    number of sub-categories and product_count, and worked-out figures: level (category, sub-category or child category), path
    ("Fertilisers > Urea"), parent_name and days_since_created. Careful: product_count counts every product on the platform in that
    category, not only the partner's own; get_catalog_totals has the partner's own count per category. Use for "what categories do
    we have" or "which are the sub-categories of X". For the whole hierarchy use get_category_tree; for products inside a category
    use list_catalog_products."""
    lookup = await _category_lookup(config)
    return await call(config, "/categories/", dict(
            search=search, only_roots=only_roots, status=status, created_from=created_from, created_to=created_to, sort_by=sort_by,
            sort_order=sort_order, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_CATEGORY_FIELDS, enrich=lambda rows: add_category_list_figures(rows, lookup))


@partner_tool(module="PRT003")
async def get_category_tree(
    config: RunnableConfig,
    category_id: Text("Only this category and everything under it") = None,
    search: Text("Part of a category name; keeps the categories whose path contains it") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The whole category hierarchy as one list (up to 100 rows, with the total): every active category with its level, path
    ("Fertilisers > Urea"), type, GST rate, parent, children_count, descendants_count and is_leaf. The backend tree leaves out inactive
    categories and their sub-trees. Use for "show the category structure", "what is under category X" or "which categories have no
    sub-categories". For counts of the partner's own products per category use get_catalog_totals."""
    first = await call(config, "/categories/tree")
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), list):
        return first
    flat = flatten_tree(body["data"])
    lookup = {str(r["category_id"]): r for r in flat}
    if category_id:
        flat = [r for r in flat if any(str(c.get("category_id")) == category_id for c in category_path(r.get("category_id"), lookup))]
    if search:
        flat = [r for r in flat if _has(r, search, "path")]
    at = skip or 0
    return package_result({"data": flat[at:at + (limit or 100)], "total": len(flat)}, body["source"], TREE_FIELDS,
                          note={"roots": len([r for r in flat if r["level"] == "category"]), "categories_in_tree": len(lookup)})


@partner_tool(module="PRT003")
async def list_brands(
    config: RunnableConfig,
    search: Text("Brand name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The partner's own brands (25 unless you pass a limit, with the total) with type, country, whether they are active and when they
    were added, plus worked-out product_count and published_count: the partner's own catalog products with that brand, and has_products.
    The backend lists only active brands for a partner. Use for "which brands do we sell" or "which brand has the most products". For
    the products themselves use list_catalog_products (brand filter)."""
    scan, _failed = await scan_orders(config, _PRODUCTS, dict(archived=False), fields=_BRAND_SCAN)
    products = scan.rows if scan else None
    return await call(config, "/brands/", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE), fields=PARTNER_BRAND_FIELDS,
                      enrich=lambda rows: add_brand_list_figures(rows, products))

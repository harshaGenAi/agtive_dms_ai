"""Retailer catalog (RET003): dealer_service/router.py and order_service/router.py.

A retailer is a buyer (the products its supplier mapped to it, at a buying price) and a seller (the selling price it sets for farmers, and
the stock in its own warehouses). {org_id} comes from the login. The my-catalog routes only check that the caller is logged in and take the
entity id from the URL (dealer_service/router.py), so the id must never come from the model. end-user-price is retailer-only and checked
against the caller's own id (end_user_price_service._validate_retailer). /orders/my-products defaults to the caller's own entity; its
entity_id parameter is not exposed.

Every tool keeps only the fields a question needs and adds worked-out ones (retailer_catalog_metrics.py, built on the dealer catalog
helpers, whose "farmer price" is the retailer's own selling price). Product ids, the image link and the product code do not reach the
model. The fields left out, and why, are listed in tasks/2026-12-04/retailer-catalog-ret003/.

Not exposed: the non-partner catalog and brand-request routes (scoping not checked), the per-partner product list that takes a partner id
from the caller, entity-product-mapping (a parent's tool for its children) and the PUT that sets a selling price (write).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Num, Required, Skip, Text, _result, call, package_result, retailer_tool
from tools.dealer.catalog.totals import flagged, matches, summarise_products
from tools.retailer.catalog import metrics as cm
from tools.retailer.catalog.totals import CATALOG_PATH, read_catalog

ROLES = ("Retailer Admin", "Retailer")
DEFAULT_PAGE = 25
STOCK_PATH = "/orders/my-products"
OnlyProducts = Choice("Only products that are: not_priced (no selling price set yet), priced, pending (not mapped to the retailer yet) "
                      "or attention (anything that needs fixing)", "not_priced", "priced", "pending", "attention")


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_categories(config: RunnableConfig):
    """The product categories in the retailer's own catalog (those its supplier mapped to it), biggest first, each with the number of
    sub-categories and products and its share of the catalog (share_pct). The top level also has category_count, product_count and
    sub_category_count. A product with no category is in no card, so product_count can be lower than the total of
    list_retailer_catalog_products. Use for "what categories do I sell" or "which category has most products". To see the products inside a
    category use list_retailer_catalog_category_products; to search by name or SKU use list_retailer_catalog_products; for prices and gaps
    use get_retailer_catalog_totals."""
    return await call(config, "/dealers/{org_id}/my-catalog", fields=cm.CATEGORY_FIELDS, enrich=cm.add_category_figures, record=True)


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_category_products(
    config: RunnableConfig,
    category_id: Required("Category id from list_retailer_catalog_categories"),
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products of one category in the retailer's own catalog, one page (25 unless you pass a limit, at most 100, with the total and
    the product count of the category). Each has name, SKU code, brand, sub-category, MRP, GST, the buying price (what the supplier
    charges), the ceiling price, the retailer's own selling price when set, and worked-out figures: margin_on_mrp_pct, farmer_price_set,
    farmer_margin_pct (the retailer's margin on its selling price), farmer_price_above_mrp, farmer_price_below_buying,
    farmer_price_above_ceiling, buying_above_mrp, has_image and attention (what needs fixing). The data lists the sub-categories and child
    categories with their ids. Use for "show the products in the pesticides category". Needs the category id from
    list_retailer_catalog_categories. To search all categories use list_retailer_catalog_products."""
    return await call(config, "/dealers/{org_id}/my-catalog/{category_id}/products", dict(
            category_id=category_id, subcategory_id=subcategory_id, search=search, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=cm.CATEGORY_PAGE_FIELDS, enrich=cm.add_category_product_figures, record=True)


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_retailer_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    only: OnlyProducts = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products in the retailer's own catalog across all categories, one page (25 unless you pass a limit, at most 100, with the
    total), each with name, SKU code, brand, category, MRP, GST, the buying price (what its supplier charges), whether the supplier has
    mapped it yet, the retailer's own selling price when set, and worked-out figures: margin_on_mrp_pct (what the retailer keeps at MRP),
    farmer_price_set, farmer_margin_pct (margin on its selling price), farmer_price_above_mrp, farmer_price_below_buying,
    buying_above_mrp, has_image and attention (what needs fixing). The data also lists the categories and sub-categories with their ids.
    The note has page_totals for this page only. `only` makes the tool read every product and filter here, so the total is exact. Use to
    find a product, for example "is urea in my catalog", "which products have no selling price" or "my lowest margin products". For
    totals over the whole catalog use get_retailer_catalog_totals; for what is in stock use list_retailer_stock_products."""
    base = dict(category_id=category_id, subcategory_id=subcategory_id, search=search)
    if only:
        pages, failure = await read_catalog(config, base, cm.PRODUCT_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in flagged(pages.rows) if matches(r, only)]
        first = skip or 0
        payload = {"data": {**pages.extra, "products": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}}
        return package_result(payload, pages.source, cm.PRODUCT_PAGE_FIELDS, cm.add_product_page_figures, record=True,
                              note=pages.note("products"))
    return await call(config, CATALOG_PATH, dict(**base, skip=skip, limit=limit or DEFAULT_PAGE), fields=cm.PRODUCT_PAGE_FIELDS,
                      enrich=cm.add_product_page_figures, record=True)


@retailer_tool(module="RET003", roles=ROLES)
async def get_retailer_catalog_totals(
    config: RunnableConfig,
    category_id: Text("Only this category (id from list_retailer_catalog_categories)") = None,
    subcategory_id: Text("Only this sub-category id") = None,
    search: Text("Product name or SKU") = None,
):
    """Totals over the retailer's whole catalog, read from every product (not one page): how many products, how many are mapped or still
    pending, how many have the retailer's own selling price (set, not_set, set_pct) and how many are priced above the MRP or below the
    buying price, the average, highest and lowest margin on MRP with the five lowest-margin products, the average margin on the selling
    price, products by category and by brand, and the problems that need fixing counted by kind. Use for "how many of my products have no
    selling price", "what is my average margin" or "how healthy is my catalog". For the products themselves use
    list_retailer_catalog_products (with `only`); for stock together with prices use get_retailer_stock_summary. If the note says
    scan.complete is false, the figures are partial."""
    pages, failure = await read_catalog(config, dict(category_id=category_id, subcategory_id=subcategory_id, search=search),
                                        cm.PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": summarise_products(pages.rows)}, pages.source, record=True, note=pages.note("products"))


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_selling_prices(
    config: RunnableConfig,
    price_filter: Choice("all, priced (selling price set) or not_priced (still to be priced)", "all", "priced", "not_priced") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products the retailer carries with its buying price and the selling price it set for farmers and other end users, one page (25
    unless you pass a limit, at most 100, with the total): product, buying price, MRP, GST, discount, selling price, when it was set,
    and worked-out figures: margin_amount (selling less buying price), margin_pct, selling_above_mrp, selling_below_buying and
    days_since_priced. Filter by all, priced or not_priced. The note has page_totals for this page only. Use for "which products have I not
    priced yet" or "what is my selling price for X". For every product at once (counts, average margin) use get_retailer_catalog_totals;
    for catalog browsing use list_retailer_catalog_products."""
    return await call(config, "/dealers/{org_id}/end-user-price", dict(price_filter=price_filter, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=cm.PRICE_LIST_FIELDS, enrich=cm.add_price_list_figures)


async def _stock(config: RunnableConfig, search: str | None):
    """(parsed body, raw result) of /orders/my-products. The data is a list of products, or not a list when the reply is odd."""
    got = await call(config, STOCK_PATH, dict(search=search), fields=cm.STOCK_FIELDS, enrich=cm.add_stock_figures)
    try:
        body = json.loads(got[0])
    except ValueError:
        return None, got
    return (body if isinstance(body, dict) and body.get("ok") and isinstance(body.get("data"), list) else None), got


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_stock_products(
    config: RunnableConfig,
    search: Text("Product name") = None,
    category: Text("Part of a category name") = None,
    low_below: Num("Only products with fewer than this many units in stock", ge=1, le=100000) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The distinct products currently in stock in the retailer's own active warehouses, 25 unless you pass a limit (the backend sends
    them all at once, so the total is exact): name, SKU, brand, category, catalogue_price and MRP, GST, total available quantity and the
    quantity in each warehouse. Only products with stock above zero are listed, so an out-of-stock product is absent, not zero. catalogue_price
    is the product's own price, not the retailer's buying or selling price (those are in list_retailer_catalog_products). The note has
    stock_totals (products, total units, units by category) over every product before the filters. Use for "what do I have in stock", "how
    much stock of X" or "which products are running low" (low_below). For which catalog products are NOT in stock, and the value of the
    stock, use get_retailer_stock_summary."""
    body, raw = await _stock(config, search)
    if body is None:
        return raw
    rows = [r for r in body["data"] if isinstance(r, dict)]
    needle = (category or "").strip().lower()
    if needle:
        rows = [r for r in rows if needle in str(r.get("category") or "").lower()]
    if low_below:
        rows = [r for r in rows if isinstance(r.get("total_available_qty"), (int, float)) and r["total_available_qty"] < low_below]
    rows.sort(key=lambda r: (r.get("total_available_qty") is None, r.get("total_available_qty") or 0))
    first = skip or 0
    body["data"] = rows[first:first + (limit or DEFAULT_PAGE)]
    body["note"]["rows_total"] = len(rows)
    return _result(body)


@retailer_tool(module="RET003", roles=ROLES)
async def get_retailer_stock_summary(
    config: RunnableConfig,
    low_below: Num("A product with fewer units than this counts as low stock (default 10)", ge=1, le=100000) = None,
):
    """The retailer's catalog and its stock side by side, worked out here (the SKU code joins them): how many catalog products are in stock
    and how many are not (with names, up to 25), the value of the stock at the buying price and at the retailer's selling price with the
    potential margin, the stocked products with no selling price yet or priced below the buying price, the low-stock products (fewer than
    low_below units, default 10), stocked products that are not in the catalog, and units by category. Use for "which of my products are
    out of stock", "what is my stock worth", "what can I not sell because it has no price" or "what is running low". Stock lists only
    products above zero, so "not in stock" means zero or never stocked. If the note says scan.complete is false, the catalog was only
    partly read and the figures are partial."""
    pages, failure = await read_catalog(config, {}, cm.PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    body, raw = await _stock(config, None)
    if body is None:
        return raw
    stock = [r for r in body["data"] if isinstance(r, dict)]
    data: dict[str, Any] = cm.join_stock(pages.rows, stock, float(low_below or 10))
    return package_result({"data": data}, pages.source, record=True, note={**pages.note("products"), "definitions": cm.DEFINITIONS_STOCK})

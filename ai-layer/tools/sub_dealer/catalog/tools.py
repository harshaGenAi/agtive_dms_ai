"""Sub-Dealer catalog (SDL010): dealer_service/router.py and order_service /my-products.

The sub-dealer's own read-only catalog: only what its PARENT mapped to it, at the buying price the parent charges. {org_id} comes from the
login: the my-catalog routes check only that you are logged in and take any dealer id (dealer_service/router.py:1238-1330), so the id must
never come from the model. Roles: no role check in the backend, so both Sub-Dealer roles are listed.

Every tool keeps only the fields a question needs and adds worked-out ones (sub_dealer_catalog_metrics.py, built on the dealer catalog
helpers). The product ids, the image link and the product code do not reach the model. The fields left out, and why, are listed in
tasks/2026-12-04/sub_dealer-catalog-sdl010/.

Not exposed: product mapping routes and /{id}/entity-product-mapping (a write flow, and the list takes a caller-supplied child id); the
non-partner catalog routes (/my-non-partner-*, /non-partner-products, /brand-requests; a sub-dealer has no such menu and scoping was not
confirmed); /{id}/my-catalog/{category}/products (the flat list does the same with a category filter); /{id}/my-partner-products (takes a
partner id from the caller); /{id}/end-user-price (Retailer only, router.py:1308, and the farmer price is a retailer concept);
/{id}/product-stats (login-only, own non-partner catalog).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Num, Skip, Text, call, package_result, sub_dealer_tool
from tools.retailer.catalog.totals import CATALOG_PATH, read_catalog
from tools.sub_dealer.catalog import metrics as cm
from tools.sub_dealer.inventory.totals import read_stock_products

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_PAGE = 25
OnlyProducts = Choice("Only products that are: pending (the parent has not mapped them to me yet), mapped, attention (anything that "
                      "needs fixing) or no_image", *cm.ONLY)


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def list_sub_dealer_catalog_categories(config: RunnableConfig):
    """The product categories in the sub-dealer's own catalog (those its parent mapped to it), biggest first, each with the number of
    sub-categories and products and its share of the catalog (share_pct). The top level also has category_count, product_count and
    sub_category_count. A product with no category is in no card, so product_count can be lower than the total of
    list_sub_dealer_catalog_products. Use for "what categories do I sell" or "which category has most products". To see the products
    use list_sub_dealer_catalog_products; for prices and gaps use get_sub_dealer_catalog_totals."""
    return await call(config, "/dealers/{org_id}/my-catalog", fields=cm.CATEGORY_FIELDS, enrich=cm.add_category_figures, record=True)


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def list_sub_dealer_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_sub_dealer_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    only: OnlyProducts = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products in the sub-dealer's own catalog, one page (25 unless you pass a limit, at most 100, with the total), each with
    name, SKU code, brand, category, sub-category, MRP, GST percentage, discount, the buying price (buying_price, what its parent
    charges), whether the parent has mapped it yet (is_mapped, is_pending), and worked-out figures: margin_on_mrp_pct (what the
    sub-dealer keeps at MRP), buying_above_mrp, has_image and attention (what needs fixing). The price the sub-dealer charges its
    retailers is not in this list. The data also lists the categories and sub-categories with their ids, for filtering. The note has
    page_totals for this page only. `only` makes the tool read every product and filter here, so the total is exact. Use to find a
    product or list a category, e.g. "show my products in fertilizers", "which products are not mapped yet" or "my lowest margin
    products". For totals over the whole catalog use get_sub_dealer_catalog_totals; for stock quantities use get_sub_dealer_stock_report."""
    base = dict(category_id=category_id, subcategory_id=subcategory_id, search=search)
    if only:
        pages, failure = await read_catalog(config, base, cm.PRODUCT_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in cm.flagged(pages.rows) if cm.matches(r, only)]
        first = skip or 0
        payload = {"data": {**pages.extra, "products": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}}
        return package_result(payload, pages.source, cm.PRODUCT_PAGE_FIELDS, cm.add_sd_product_page_figures, record=True,
                              note=pages.note("products"))
    return await call(config, CATALOG_PATH, dict(**base, skip=skip, limit=limit or DEFAULT_PAGE), fields=cm.PRODUCT_PAGE_FIELDS,
                      enrich=cm.add_sd_product_page_figures, record=True)


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def get_sub_dealer_catalog_totals(
    config: RunnableConfig,
    category_id: Text("Only this category (id from list_sub_dealer_catalog_categories)") = None,
    subcategory_id: Text("Only this sub-category id") = None,
    search: Text("Product name or SKU") = None,
):
    """Totals over the sub-dealer's whole catalog, read from every product (not one page): how many products, how many are mapped or
    still pending, how many have a buying price, how many have a buying price above the MRP, the average, highest and lowest margin on
    MRP with the five lowest-margin products, products by category and by brand, and the problems that need fixing counted by kind.
    Use for "how many products do I have", "how many are not mapped yet", "what is my average margin" or "how healthy is my catalog".
    For the products themselves use list_sub_dealer_catalog_products (with `only`). If the note says scan.complete is false, the
    figures are partial."""
    pages, failure = await read_catalog(config, dict(category_id=category_id, subcategory_id=subcategory_id, search=search),
                                        cm.PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": cm.summarise_sd_products(pages.rows)}, pages.source, record=True, note=pages.note("products"))


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def get_sub_dealer_catalog_stock_summary(
    config: RunnableConfig,
    low_below: Num("A product with fewer units than this counts as low stock (default 10)", ge=1, le=100000) = None,
):
    """The sub-dealer's catalog and its own stock side by side, worked out here (the SKU code joins them): how many catalog products
    are in stock and how many are not (with names, up to 25, and how many of those are simply not mapped yet), the value of the stock
    at the buying price and at the MRP with the potential margin, the low-stock products (fewer than low_below units, default 10),
    and stocked products that are not in the catalog. Use for "which of my products are out of stock", "what is my stock worth" or
    "what is running low". Stock lists only products above zero, so "not in stock" means zero or never stocked. If the note says
    scan.complete is false, the catalog was only partly read and the figures are partial."""
    pages, failure = await read_catalog(config, {}, cm.PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    got, failure = await read_stock_products(config)
    if failure:
        return failure
    stock, _source, _note = got
    data: dict[str, Any] = cm.join_stock(pages.rows, stock, float(low_below or 10))
    return package_result({"data": data}, pages.source, record=True, note={**pages.note("products"), "definitions": cm.STOCK_DEFINITIONS})

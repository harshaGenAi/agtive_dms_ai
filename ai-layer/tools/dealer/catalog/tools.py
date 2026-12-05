"""Dealer catalog (DLR005): dealer_service/router.py. Product mapping and end-user prices are
forced to the caller's own org in the backend (doc 12), and {org_id} comes from the login anyway.

Every tool keeps only the fields a question needs and adds worked-out ones (dealer_catalog_metrics.py,
dealer_catalog_totals.py). The product ids, the image link and the product code do not reach the model. The fields left
out, and why, are listed in tasks/2026-12-01/dealer-catalog-dlr005/.

Not exposed: the non-partner catalog and brand-request routes (scoping not checked), the per-partner product list that
takes a partner id from the caller, the products-in-one-category route (the flat list does the same with a filter) and
the writes (set price, bulk update).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Skip, Text, call, dealer_tool, package_result
from tools.dealer.catalog.metrics import (CATEGORY_FIELDS, PRICE_LIST_FIELDS, PRODUCT_PAGE_FIELDS, PRODUCT_SCAN_FIELDS,
                                      add_category_figures, add_price_list_figures, add_product_page_figures)
from tools.dealer.catalog.totals import flagged, matches, summarise_products
from tools.dealer.network.totals import read_pages

DEFAULT_PAGE = 25
OnlyProducts = Choice("Only products that are: not_priced (no farmer price yet), priced, pending (not mapped to the "
                      "dealer yet) or attention (anything that needs fixing)", "not_priced", "priced", "pending", "attention")


@dealer_tool(module="DLR005")
async def list_my_catalog_categories(config: RunnableConfig):
    """The product categories in the dealer's own catalog, biggest first, each with the number of sub-categories and
    products and its share of the catalog (share_pct). The top level also has category_count, product_count and
    sub_category_count. A product with no category is in no card, so product_count can be lower than the total of
    list_my_catalog_products. Use for "what categories do I sell" or "which category has most products". To see the
    products use list_my_catalog_products; for prices and gaps use get_my_catalog_totals."""
    return await call(config, "/dealers/{org_id}/my-catalog", fields=CATEGORY_FIELDS, enrich=add_category_figures,
                      record=True)


@dealer_tool(module="DLR005")
async def list_my_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_my_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    only: OnlyProducts = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products in the dealer's own catalog, one page (25 unless you pass a limit, at most 100, with the total), each
    with name, SKU code, brand, category, MRP, GST percentage, the dealer's buying price (buying_price, what its parent
    charges), whether the parent has mapped it yet, the farmer selling price when one is set, and worked-out figures:
    margin_on_mrp_pct (what the dealer keeps at MRP), farmer_price_set, farmer_margin_pct, farmer_price_above_mrp,
    farmer_price_below_buying, buying_above_mrp, has_image and attention (what needs fixing). The data also lists the
    categories and sub-categories with their ids, for filtering. The note has page_totals for this page only. `only`
    makes the tool read every product and filter here, so the total is exact. Use to find a product or list a category,
    for example "show my pesticide products", "which products have no farmer price" or "my lowest margin products". For
    totals over the whole catalog use get_my_catalog_totals."""
    base = dict(category_id=category_id, subcategory_id=subcategory_id, search=search)
    if only:
        pages, failure = await read_pages(config, "/dealers/{org_id}/my-catalog-products", base, "products",
                                          fields=PRODUCT_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in flagged(pages.rows) if matches(r, only)]
        first = skip or 0
        payload = {"data": {**pages.extra, "products": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}}
        return package_result(payload, pages.source, PRODUCT_PAGE_FIELDS, add_product_page_figures, record=True,
                              note=pages.note("products"))
    return await call(config, "/dealers/{org_id}/my-catalog-products",
                      dict(**base, skip=skip, limit=limit or DEFAULT_PAGE), fields=PRODUCT_PAGE_FIELDS,
                      enrich=add_product_page_figures, record=True)


@dealer_tool(module="DLR005")
async def get_my_catalog_totals(
    config: RunnableConfig,
    category_id: Text("Only this category (id from list_my_catalog_categories)") = None,
    subcategory_id: Text("Only this sub-category id") = None,
    search: Text("Product name or SKU") = None,
):
    """Totals over the dealer's whole catalog, read from every product (not one page): how many products, how many are
    mapped or still pending, how many have a farmer price (set, not_set, set_pct) and how many are priced above the MRP
    or below the buying price, the average, highest and lowest margin on MRP with the five lowest-margin products,
    products by category and by brand, and the problems that need fixing counted by kind. Use for "how many of my
    products have no farmer price", "what is my average margin" or "how healthy is my catalog". For the products
    themselves use list_my_catalog_products (with `only`)."""
    pages, failure = await read_pages(config, "/dealers/{org_id}/my-catalog-products",
                                      dict(category_id=category_id, subcategory_id=subcategory_id, search=search),
                                      "products", fields=PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": summarise_products(pages.rows)}, pages.source, record=True, note=pages.note("products"))


@dealer_tool(module="DLR005")
async def list_my_end_user_prices(
    config: RunnableConfig,
    price_filter: Choice("all, priced (price set) or not_priced (still to be priced)", "all", "priced", "not_priced") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The selling prices set for farmers and other end users, one page (25 unless you pass a limit, at most 100, with the
    total): product, buying price, MRP, GST, discount, selling price, when it was set, and worked-out figures:
    margin_amount, margin_pct, selling_above_mrp, selling_below_buying and days_since_priced. Filter to priced or
    not_priced products. NOTE: the backend allows this route for Retailers only, so for a dealer it may answer "no
    access"; the same farmer price is on each product of list_my_catalog_products (end_user_selling_price), and
    get_my_catalog_totals counts the products without one."""
    return await call(config, "/dealers/{org_id}/end-user-price",
                      dict(price_filter=price_filter, skip=skip, limit=limit or DEFAULT_PAGE), fields=PRICE_LIST_FIELDS,
                      enrich=add_price_list_figures)

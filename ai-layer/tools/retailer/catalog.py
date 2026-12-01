"""Retailer catalog (RET003): dealer_service/router.py and order_service/router.py.

{org_id} comes from the login. The my-catalog routes only check that the caller is logged in and
take the entity id from the URL (dealer_service/router.py:1048-1136), so the id must never come
from the model. end-user-price is retailer-only and checked against the caller's own id
(end_user_price_service._validate_retailer). /orders/my-products defaults to the caller's own
entity; its entity_id parameter is not exposed.

Not exposed: the non-partner catalog and brand-request routes (scoping not checked), the
per-partner product list that takes a partner id from the caller, entity-product-mapping (a
parent's tool for its children) and the PUT that sets a selling price (write).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Required, Skip, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_categories(config: RunnableConfig):
    """Returns the product categories in the retailer's own catalog (those its supplier mapped to it) with the product count of each. Use for "what categories do I sell" or "show my catalog". To see the products inside a category use list_retailer_catalog_category_products; to search by name or SKU use list_retailer_catalog_products."""
    return await call(config, "/dealers/{org_id}/my-catalog")


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_category_products(
    config: RunnableConfig,
    category_id: Required("Category id from list_retailer_catalog_categories"),
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the products of one category in the retailer's own catalog, with sub-category and product counts and the total. Use for "show the products in the pesticides category". Needs the category id from list_retailer_catalog_categories. To search all categories by name or SKU use list_retailer_catalog_products."""
    return await call(config, "/dealers/{org_id}/my-catalog/{category_id}/products", dict(
            category_id=category_id, subcategory_id=subcategory_id, search=search, skip=skip, limit=limit))


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_retailer_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the products in the retailer's own catalog across all categories, with price and status, one page with the total. Use to find a product by name or SKU, for example "is urea in my catalog". For one category use list_retailer_catalog_category_products; for what is in stock use list_retailer_stock_products."""
    return await call(config, "/dealers/{org_id}/my-catalog-products", dict(
            category_id=category_id, subcategory_id=subcategory_id, search=search, skip=skip, limit=limit))


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_selling_prices(
    config: RunnableConfig,
    price_filter: Choice("all, priced (selling price set) or not_priced (still to be priced)",
                         "all", "priced", "not_priced") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the products the retailer carries with its buying price and the selling price it set for farmers and other end users. Use for "which products have I not priced yet" or "what is my selling price for X". Filter by all, priced or not_priced. For catalog browsing use list_retailer_catalog_products."""
    return await call(config, "/dealers/{org_id}/end-user-price", dict(price_filter=price_filter, skip=skip, limit=limit))


@retailer_tool(module="RET003", roles=ROLES)
async def list_retailer_stock_products(
    config: RunnableConfig,
    search: Text("Product name") = None,
):
    """Returns the distinct products currently in stock in the retailer's own warehouses: name, SKU, brand, category, selling price and total available quantity, with availability per warehouse. Use for "what do I have in stock" or "how much stock of X". For the catalog without stock use list_retailer_catalog_products."""
    return await call(config, "/orders/my-products", dict(search=search))

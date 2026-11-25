"""Dealer catalog (DLR005): dealer_service/router.py. Product mapping and end-user prices are
forced to the caller's own org in the backend (doc 12), and {org_id} comes from the login anyway.

Not exposed: the non-partner catalog and brand-request routes (scoping not checked), and the
per-partner product list that takes a partner id from the caller.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR005")
async def list_my_catalog_categories(config: RunnableConfig):
    """The product categories in the dealer's own catalog, with product counts."""
    return await call(config, "/dealers/{org_id}/my-catalog")


@dealer_tool(module="DLR005")
async def list_my_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_my_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products in the dealer's own catalog with price and status. Use to find a product or
    list a category."""
    return await call(config, "/dealers/{org_id}/my-catalog-products", locals())


@dealer_tool(module="DLR005")
async def list_my_end_user_prices(
    config: RunnableConfig,
    price_filter: Choice("all, priced (price set) or not_priced (still to be priced)", "all", "priced", "not_priced") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The prices the dealer has set for farmers and other end users. Use for "which products have
    I not priced yet"."""
    return await call(config, "/dealers/{org_id}/end-user-price", locals())

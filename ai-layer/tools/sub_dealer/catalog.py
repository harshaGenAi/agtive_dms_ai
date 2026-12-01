"""Sub-Dealer catalog (SDL010): dealer_service/router.py. The sub-dealer's own read-only catalog: only
what its parent mapped to it. {org_id} comes from the login; the routes check only that you are
logged in (dealer_service/router.py:1048-1112) and take any dealer id.

Roles: no role check, so both Sub-Dealer roles are listed.

Not exposed: product mapping routes and /{id}/entity-product-mapping (a sub-dealer maps products to
its retailers, which is a write flow; the list takes a caller-supplied child id); /{id}/mapping*,
the non-partner catalog routes (/my-non-partner-*, /non-partner-products, /brand-requests; a
sub-dealer has no non-partner catalog menu and scoping was not confirmed); /{id}/my-partner-products
(takes a partner id from the caller); /{id}/end-user-price (Retailer only, router.py:1308);
/{id}/product-stats (login-only, own non-partner catalog).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def list_sub_dealer_catalog_categories(config: RunnableConfig):
    """The product categories in the sub-dealer's own catalog, each with its product count. Use for
    "what categories do I sell" or "how many products are in each category". To see the products
    themselves use list_sub_dealer_catalog_products."""
    return await call(config, "/dealers/{org_id}/my-catalog")


@sub_dealer_tool(module="SDL010", roles=BOTH)
async def list_sub_dealer_catalog_products(
    config: RunnableConfig,
    category_id: Text("Category id from list_sub_dealer_catalog_categories") = None,
    subcategory_id: Text("Sub-category id") = None,
    search: Text("Product name or SKU") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products in the sub-dealer's own catalog with name, price and status, plus the total. Use to
    find a product or list a category, e.g. "show my products in fertilizers". Filter by category,
    sub-category or name/SKU. For stock quantities use get_sub_dealer_stock_report."""
    return await call(config, "/dealers/{org_id}/my-catalog-products", dict(
            category_id=category_id, subcategory_id=subcategory_id, search=search, skip=skip, limit=limit))

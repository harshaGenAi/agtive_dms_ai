"""Catalog management (PRT003): partner_service/product_router.py, scoped to the caller's partner.

Not exposed: /catalog/audit-logs (not partner-scoped, doc 7), QR routes, bulk-upload, its template
and export (file downloads); all other /partner/products routes are writes (create, update, delete,
publish, archive, activate and their opposites). Every GET route of the module is already covered
here (stats, list, detail, seasonal offers). There is no category lookup route in this module, so
category ids come from the category fields of list_catalog_products / get_catalog_product.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Flag, Limit, Required, Skip, Text, call, partner_tool


@partner_tool(module="PRT003")
async def get_catalog_stats(config: RunnableConfig):
    """Counts of the partner's own catalog products (total, published, active, archived and
    so on). Use for "how many products do I have"."""
    return await call(config, "/partner/products/stats")


@partner_tool(module="PRT003")
async def list_catalog_products(
    config: RunnableConfig,
    search: Text("Product name or SKU") = None,
    category_id: Text("Category id, taken from the category fields of an earlier list_catalog_products result") = None,
    subcategory_id: Text("Sub-category id, taken from an earlier list_catalog_products result") = None,
    child_category_id: Text("Child-category id, taken from an earlier list_catalog_products result") = None,
    is_published: Flag("true = published only, false = unpublished only") = None,
    is_active: Flag("true = active only, false = inactive only") = None,
    archived: Flag("true = archived products only (default false)") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's own catalog products (SKUs) with filters. Use to find products by
    name, category, or published or active state, or to list archived products."""
    return await call(config, "/partner/products/", locals())


@partner_tool(module="PRT003")
async def get_catalog_product(config: RunnableConfig, sku_id: Required("SKU id as shown in list_catalog_products")):
    """Full detail of one of the partner's catalog products: pricing, GST, pack size,
    category and status. Needs the SKU id from list_catalog_products."""
    return await call(config, "/partner/products/{sku_id}", locals())


@partner_tool(module="PRT003")
async def list_seasonal_offers(
    config: RunnableConfig,
    search: Text("Product name or SKU") = None,
    category_id: Text("Category id, taken from an earlier list_catalog_products result") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Seasonal offers and price windows on the partner's own products, with their active,
    upcoming or expired status."""
    return await call(config, "/partner/products/seasonal-offers", locals())


@partner_tool(module="PRT003")
async def list_categories(
    config: RunnableConfig,
    search: Text("Category name") = None,
    only_roots: Flag("true = top-level categories only") = None,
    status: Text("active or inactive; omit for all") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The product categories, each with its type, GST rate, status, number of sub-categories and
    number of products. Use for "what categories do we have" or "how many products are in X"."""
    return await call(config, "/categories", locals())


@partner_tool(module="PRT003")
async def list_brands(
    config: RunnableConfig,
    search: Text("Brand name") = None,
    include_inactive: Flag("true = also list inactive brands") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The partner's own brands with type, country and whether they are active. Use for "which
    brands do we sell"."""
    return await call(config, "/brands", locals())

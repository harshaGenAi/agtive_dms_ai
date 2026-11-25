"""Admin product catalogue (Product Catalog Setup screens): product_service /products/admin-catalog/*,
plus the catalogue audit trail /catalog/audit-logs (platform staff see every row).

Not exposed: the create/update/delete and approve routes, the edit-form fetches
(/products/for-partner/{id}/{sku}, /products/non-partner/{sku}), and the shared /products and
/products/{sku_id} reads (any sku id works for any caller).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Required, Skip, Text, call, super_admin_tool


@super_admin_tool()
async def admin_get_catalog_stats(
    config: RunnableConfig, parent_id: Text("Owning partner or dealer id; leave empty for all") = None,
):
    """The Product Catalog Setup stat cards across all partner and dealer products."""
    return await call(config, "/products/admin-catalog/stats", locals())


@super_admin_tool()
async def admin_list_seasonal_offers(
    config: RunnableConfig, parent_id: Text("Owning partner or dealer id; leave empty for all") = None,
    search: Text("Product name") = None, skip: Skip = None, limit: Limit = None,
):
    """The Seasonal Availability tab: seasonal offers across all owners."""
    return await call(config, "/products/admin-catalog/seasonal-offers", locals())


@super_admin_tool()
async def admin_get_partner_catalog_summary(config: RunnableConfig, partner_id: Required("Partner id")):
    """One partner's catalogue stat cards and tab counts."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/summary", locals())


@super_admin_tool()
async def admin_list_partner_catalog_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or SKU") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("False = All tab, true = Archive tab") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Choice("Sort field", "name", "standard_price", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One partner's products, as on the admin catalogue All and Archive tabs."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/products", locals())


@super_admin_tool()
async def admin_list_partner_seasonal_offers(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name") = None, skip: Skip = None, limit: Limit = None,
):
    """One partner's Seasonal Availability tab."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/seasonal-offers", locals())


@super_admin_tool()
async def admin_list_catalog_audit_logs(
    config: RunnableConfig,
    entity_type: Choice("Kind of catalogue record", "CATEGORY", "BRAND", "UOM", "PRODUCT_STATUS", "PACK_SIZE", "PRODUCT") = None,
    entity_id: Text("One catalogue record's id, for its history") = None, skip: Skip = None, limit: Limit = None,
):
    """The audit trail of catalogue changes (categories, brands, UOMs, statuses, pack sizes, products)."""
    return await call(config, "/catalog/audit-logs", locals())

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
    """Product Catalog Setup stat cards across all partner and dealer products: total, active, inactive and seasonal counts. Use for "how many products are active". Leave parent_id empty for the whole platform. For one partner use admin_get_partner_catalog_summary."""
    return await call(config, "/products/admin-catalog/stats", dict(parent_id=parent_id))


@super_admin_tool()
async def admin_list_seasonal_offers(
    config: RunnableConfig, parent_id: Text("Owning partner or dealer id; leave empty for all") = None,
    search: Text("Product name") = None, skip: Skip = None, limit: Limit = None,
):
    """One page of seasonal offers across all partners and dealers (Seasonal Availability tab): product name, code, category, owner, standard price and offer details. Use for "which products have seasonal offers". For one partner use admin_list_partner_seasonal_offers."""
    return await call(config, "/products/admin-catalog/seasonal-offers", dict(
            parent_id=parent_id, search=search, skip=skip, limit=limit))


@super_admin_tool()
async def admin_get_partner_catalog_summary(config: RunnableConfig, partner_id: Required("Partner id")):
    """One partner's catalogue stat cards and tab counts: total, active, inactive, archived and seasonal. Needs the partner id from admin_list_partner_directory. Use for "how many products does this partner have". For the products themselves use admin_list_partner_catalog_products."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/summary", dict(partner_id=partner_id))


@super_admin_tool()
async def admin_list_partner_catalog_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or SKU") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("False = All tab, true = Archive tab") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Choice("Sort field", "name", "standard_price", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page of one partner's catalogue products as on the All and Archive tabs: SKU, item code, name, category, brand and price. Needs the partner id from admin_list_partner_directory. Filter by search, category, brand, status or archived. For counts use admin_get_partner_catalog_summary."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/products", dict(
            partner_id=partner_id, search=search, category_id=category_id, brand_id=brand_id, status_id=status_id,
            archived=archived, skip=skip, limit=limit, sort_by=sort_by, sort_dir=sort_dir))


@super_admin_tool()
async def admin_list_partner_seasonal_offers(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name") = None, skip: Skip = None, limit: Limit = None,
):
    """One page of one partner's seasonal offers (Seasonal Availability tab): product name, code, category, standard price and offer details. Needs the partner id from admin_list_partner_directory. Use for "seasonal offers of this partner". For all partners use admin_list_seasonal_offers."""
    return await call(config, "/products/admin-catalog/partners/{partner_id}/seasonal-offers", dict(
            partner_id=partner_id, search=search, skip=skip, limit=limit))


@super_admin_tool()
async def admin_list_catalog_audit_logs(
    config: RunnableConfig,
    entity_type: Choice("Kind of catalogue record", "CATEGORY", "BRAND", "UOM", "PRODUCT_STATUS", "PACK_SIZE", "PRODUCT") = None,
    entity_id: Text("One catalogue record's id, for its history") = None, skip: Skip = None, limit: Limit = None,
):
    """One page of the audit trail of catalogue changes across the platform: which record (category, brand, UOM, status, pack size, product) was created, updated or deleted, by whom and when. Use for "who changed this brand". Filter by entity type or record id."""
    return await call(config, "/catalog/audit-logs", dict(
            entity_type=entity_type, entity_id=entity_id, skip=skip, limit=limit))

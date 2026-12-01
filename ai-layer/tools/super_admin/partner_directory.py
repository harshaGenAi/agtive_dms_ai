"""Partner directory: admin_service partner-directory routes (Super Admin only).

Each partner has its own isolated database; the directory records where it lives and its state.
Not exposed: create, update, delete, provision-schema, sync-schema, check-connection and retry
(writes or provisioning actions).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Required, Skip, Text, call, super_admin_tool


@super_admin_tool()
async def admin_list_partner_directory(
    config: RunnableConfig,
    status: Choice("Database connection status", "active", "inactive", "failed") = None,
    partner_synced: Choice("Onboarding state", "NEW", "APPROVAL_PENDING", "ACTIVE") = None,
    search: Text("Partner name or code") = None, skip: Skip = None, limit: Limit = None,
):
    """One page of the partner directory: each partner's name, database entry (host, name), connection status and onboarding state (NEW, APPROVAL_PENDING, ACTIVE). Use for "which partners are inactive" or to find a partner id. Filter by status, onboarding state or search."""
    return await call(config, "/partner-directory", dict(
            status=status, partner_synced=partner_synced, search=search, skip=skip, limit=limit))


@super_admin_tool()
async def admin_list_available_partner_databases(config: RunnableConfig):
    """Partner database entries that are free to use for onboarding a new partner, with host, database name and status. Use for "which databases are available for a new partner". For existing partners use admin_list_partner_directory."""
    return await call(config, "/partner-directory/available")


@super_admin_tool()
async def admin_list_active_partners_with_db_status(config: RunnableConfig):
    """Active partners, each with a live check of whether its database is reachable, plus the reason if not. Use for "which partner databases are down". For the full directory regardless of status use admin_list_partner_directory."""
    return await call(config, "/partner-directory/partners")


@super_admin_tool()
async def admin_get_partner_directory_entry(
    config: RunnableConfig, entry_id: Required("Directory entry id (a number) from admin_list_partner_directory"),
):
    """One partner directory entry: partner name, database host, port and name, connection status and onboarding state. Needs the entry id (a number) from admin_list_partner_directory. Use for "show the directory entry for this partner"."""
    return await call(config, "/partner-directory/{entry_id}", dict(entry_id=entry_id))


@super_admin_tool()
async def admin_list_partner_isolated_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or SKU") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("Archived products only") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Text("Sort field, default created_at") = None, sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page of products read straight from one partner's own database: SKU, standard, ceiling and selling price, GST, offer dates and more. Needs the partner id from admin_list_partner_directory. For the admin catalogue view use admin_list_partner_catalog_products."""
    return await call(config, "/partner-directory/{partner_id}/products", dict(
            partner_id=partner_id, search=search, category_id=category_id, brand_id=brand_id, status_id=status_id,
            archived=archived, skip=skip, limit=limit, sort_by=sort_by, sort_dir=sort_dir))

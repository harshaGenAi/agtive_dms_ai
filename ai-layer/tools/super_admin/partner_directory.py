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
    """The partner directory: each partner's database entry, connection status and onboarding state."""
    return await call(config, "/partner-directory", locals())


@super_admin_tool()
async def admin_list_available_partner_databases(config: RunnableConfig):
    """Databases that are free to use for onboarding a new partner."""
    return await call(config, "/partner-directory/available")


@super_admin_tool()
async def admin_list_active_partners_with_db_status(config: RunnableConfig):
    """Active partners, each with a live check of whether its database is reachable."""
    return await call(config, "/partner-directory/partners")


@super_admin_tool()
async def admin_get_partner_directory_entry(
    config: RunnableConfig, entry_id: Required("Directory entry id (a number) from admin_list_partner_directory"),
):
    """One partner directory entry, by entry id."""
    return await call(config, "/partner-directory/{entry_id}", locals())


@super_admin_tool()
async def admin_list_partner_isolated_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or SKU") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("Archived products only") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Text("Sort field, default created_at") = None, sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """Products read straight from one partner's own database."""
    return await call(config, "/partner-directory/{partner_id}/products", locals())

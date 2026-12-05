"""Partner directory: admin_service partner-directory routes (Super Admin only).

Each partner has its own isolated database; the directory records where it lives and its state. Entries are infrastructure, not people:
the database login name, port, secret provider and the ids of the staff who changed an entry are never returned
(super_admin_partner_directory_metrics.py). Not exposed: create, update, delete, provision-schema, sync-schema, check-connection and
retry (writes or provisioning actions). GET /partner-directory/{partner_id}/products takes a caller-supplied partner id with no
ownership check; it is safe here only because the route is Super Admin only (the role gate of every tool in this file).
Every field left out is listed in tasks/2026-12-04/super_admin-partner_directory-admpartner_directory/.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Required, Skip, Text, call, package_result, super_admin_tool
from ..sub_dealer.sub_dealer_scan import scan_dicts
from .super_admin_partner_directory_metrics import (AVAILABLE_FIELDS, ENTRY_FIELDS, PRODUCT_FIELDS, PRODUCT_SCAN_FIELDS, REACH_FIELDS,
                                                    add_available_figures, add_entry_figures, add_entry_list_figures,
                                                    add_product_page_figures, add_reach_figures, summarise_directory,
                                                    summarise_products)

DEFAULT_PAGE = 25
# The trailing slash matters: the list route is registered as "/", and without it the backend answers 307.
_LIST = "/partner-directory/"


@super_admin_tool()
async def admin_list_partner_directory(
    config: RunnableConfig,
    status: Choice("Database connection status", "active", "inactive", "failed") = None,
    partner_synced: Choice("Onboarding state", "NEW", "APPROVAL_PENDING", "ACTIVE") = None,
    search: Text("Entry name or database name") = None, skip: Skip = None, limit: Limit = None,
):
    """One page (25 by default) of the partner directory, newest first: the entry's label, linked partner id, database host and name, connection status, onboarding state (NEW, APPROVAL_PENDING, ACTIVE), schema count, a plain-words stage, and flags is_assigned, is_usable and is_free with entry age. No database login or port. The note has this page's counts. Use for "which partners are inactive" or to find a partner id. Filter by status, onboarding state or search (matches the entry label or database name, not a partner code). For counts over the whole directory use admin_get_partner_directory_totals."""
    return await call(config, _LIST, dict(status=status, partner_synced=partner_synced, search=search, skip=skip,
                                          limit=limit or DEFAULT_PAGE), fields=ENTRY_FIELDS, enrich=add_entry_list_figures)


@super_admin_tool()
async def admin_get_partner_directory_totals(
    config: RunnableConfig, status: Choice("Database connection status", "active", "inactive", "failed") = None,
    partner_synced: Choice("Onboarding state", "NEW", "APPROVAL_PENDING", "ACTIVE") = None,
    search: Text("Entry name or database name") = None,
):
    """Counts over EVERY directory entry (up to 2,000 read, the note says when cut), not one page: entries by connection status and by onboarding state with the cross table, usable, live, waiting for approval, free databases, linked to a partner, failed and inactive entries with their names, total schemas, entries created in the last 30 days and the newest five. Use for "how many partner databases are free", "how many partners are live" or "which databases failed". Filter like admin_list_partner_directory."""
    scan, failure = await scan_dicts(config, _LIST, dict(status=status, partner_synced=partner_synced, search=search), fields=ENTRY_FIELDS)
    if failure:
        return failure
    return package_result({"data": summarise_directory(scan.rows)}, scan.source, record=True, note=_scan_note(scan, "entries"))


@super_admin_tool()
async def admin_list_available_partner_databases(config: RunnableConfig):
    """Partner database entries that are active and NEW, so free to use for onboarding a new partner: label, host, database name, status, schema count and age, with how many there are and how many are already linked to a partner. Not paged. Use for "which databases are available for a new partner". For existing partners use admin_list_partner_directory."""
    return await call(config, "/partner-directory/available", fields=AVAILABLE_FIELDS, enrich=add_available_figures)


@super_admin_tool()
async def admin_list_active_partners_with_db_status(config: RunnableConfig):
    """Active, provisioned partner databases, each probed just now for reachability: reachable or not, the reason in plain words, response time in milliseconds, with totals (reachable, unreachable and the names, by reason, average and slowest response). Not paged, and each call probes every partner database, so it can be slow. Use for "which partner databases are down". For the full directory regardless of status use admin_list_partner_directory."""
    return await call(config, "/partner-directory/partners", fields=REACH_FIELDS, enrich=add_reach_figures)


@super_admin_tool()
async def admin_get_partner_directory_entry(
    config: RunnableConfig, entry_id: Required("Directory entry id (a number) from admin_list_partner_directory"),
):
    """One partner directory entry: label, linked partner id, database host and name, connection status, onboarding state, schema count, plain-words stage and flags (is_assigned, is_usable, is_free, age). No database login or port. Needs the entry id (a number, partner_directory_id) from admin_list_partner_directory. Use for "show the directory entry for this partner"."""
    return await call(config, "/partner-directory/{entry_id}", dict(entry_id=entry_id), fields=ENTRY_FIELDS, record=True,
                      enrich=add_entry_figures)


@super_admin_tool()
async def admin_list_partner_isolated_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or product code") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("True = archived products only; default is products that are not archived") = None, skip: Skip = None,
    limit: Limit = None, sort_by: Choice("Sort field, default created_at", "name", "standard_price", "selling_price", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page (25 by default) of products read straight from one partner's own database: item code, name, brand, category ids, MRP, ceiling and selling price, GST, offer percent and dates, state flags, discount from MRP, and an attention list (no price, no image, no HSN code, inactive and so on). Not archived by default. No stock figures exist on this route. Needs the partner id from admin_list_partner_directory; the partner's database must be active and provisioned. The note has this page's counts. For the admin catalogue view use admin_list_partner_catalog_products; for counts over all products use admin_get_partner_isolated_product_totals."""
    return await call(config, "/partner-directory/{partner_id}/products", dict(
            partner_id=partner_id, search=search, category_id=category_id, brand_id=brand_id, status_id=status_id,
            archived=archived, skip=skip, limit=limit or DEFAULT_PAGE, sort_by=sort_by, sort_dir=sort_dir),
            fields=PRODUCT_FIELDS, enrich=add_product_page_figures)


@super_admin_tool()
async def admin_get_partner_isolated_product_totals(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or product code") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("True = archived products only; default is products that are not archived") = None,
):
    """Totals over EVERY product in one partner's own database (up to 2,000 read, the note says when cut), not one page: active, inactive, published, unpublished, featured and on offer counts; priced products with average MRP, selling price and discount, cheapest and dearest, products selling above MRP or the ceiling price; missing image, HSN code or GST; by brand and product type; recently added or changed; and how many products have each problem with example names. Not archived by default. Use for "how many products does this partner have", "which products have no price". Needs the partner id from admin_list_partner_directory."""
    scan, failure = await scan_dicts(config, "/partner-directory/{partner_id}/products", dict(
            partner_id=partner_id, search=search, category_id=category_id, brand_id=brand_id, status_id=status_id, archived=archived),
            fields=PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": summarise_products(scan.rows)}, scan.source, record=True, note=_scan_note(scan, "products"))


def _scan_note(scan, noun: str) -> dict:
    inner = scan.note()["scan"]
    out = {f"{noun}_read": inner["orders_read"], f"{noun}_matching": inner["orders_matching"], "complete": inner["complete"]}
    if "warning" in inner:
        out["warning"] = inner["warning"].replace("orders", noun)
    return {"scan": out}

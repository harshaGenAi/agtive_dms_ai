"""Admin product catalogue (Product Catalog Setup screens): product_service /products/admin-catalog/*, plus the catalogue audit trail
/catalog/audit-logs (platform staff see every row), plus the shared category list for names.

The routes are Super Admin / Platform Admin / Admin only (product_service/router.py SUPER_ADMIN_ROLES); the tools are gated to Super Admin.
Partner-scoped routes take a partner id from the model: that is fine here because the whole portal is Super Admin only and every partner is
in scope. The all-partners stats and offers read only the shared database, so partners with their own database are under-counted (AD-C1);
the per-partner tools and totals read the right place.

Every tool keeps only the fields a question needs and adds worked-out ones (super_admin_catalog_metrics.py, super_admin_catalog_totals.py,
built on the partner catalog helpers). The 87-field product row, the image and document links, SAP codes, the farmer address and the raw
audit `changes` blob do not reach the model. The fields left out, and why, are listed in tasks/2026-12-04/super_admin-catalog-admcatalog/.

Not exposed: the create/update/delete and approve routes, the edit-form fetches (/products/for-partner/{id}/{sku}, /products/non-partner/{sku}),
and the shared /products and /products/{sku_id} reads (any sku id works for any caller).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Flag, Limit, Required, Skip, Text, call, package_result, super_admin_tool
from tools.partner.orders import metrics as om
from tools.partner.catalog.metrics import add_offer_flags
from tools.shared.scan import scan_dicts
from tools.super_admin.catalog import metrics as cm
from tools.super_admin.catalog import totals as ct

DEFAULT_PAGE = 25
OFFERS = "/products/admin-catalog/seasonal-offers"
PARTNER = "/products/admin-catalog/partners/{partner_id}"
OfferStatus = Choice("Offer status today (by the India date)", "active", "upcoming", "expired")


async def _names(config: RunnableConfig) -> dict[str, str]:
    """Category names by id, so a product's category ids can be named. Empty when they cannot be read (the rows then carry ids only)."""
    scan, _failed = await scan_dicts(config, "/categories/", {}, fields=cm.CATEGORY_LOOKUP_FIELDS)
    return cm._names({str(c["category_id"]): c for c in scan.rows if c.get("category_id")}) if scan else {}


def _no_names_note(names: dict[str, str]) -> dict[str, Any]:
    return {} if names else {"categories": "the category names could not be read, so categories show as ids only"}


async def _offers(config: RunnableConfig, path: str, args: dict[str, Any], status: str | None, skip: int | None, limit: int | None):
    names = await _names(config)
    if status:
        scan, failure = await scan_dicts(config, path, args, fields=cm.OFFER_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_offer_flags(probe, today)
            if probe["status_today"] == status:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source, cm.OFFER_FIELDS,
                              lambda rows: cm.add_offer_page_figures(rows, names), note={**scan.note(), **_no_names_note(names)})
    return await call(config, path, dict(**args, skip=skip, limit=limit or DEFAULT_PAGE), fields=cm.OFFER_FIELDS,
                      enrich=lambda rows: cm.add_offer_page_figures(rows, names))


@super_admin_tool()
async def admin_get_catalog_stats(
    config: RunnableConfig, parent_id: Text("Owning partner or dealer id; leave empty for all") = None,
):
    """Product Catalog Setup stat cards across all partner and dealer products in the shared database: total, active, inactive and seasonal
    counts, with the shares active_pct, inactive_pct and seasonal_pct. Archived products are not counted, and partners with their own database
    are left out, so for one partner's true numbers use admin_get_partner_catalog_summary. Use for "how many products are active". Leave
    parent_id empty for everything. For counts by category, brand, price and data problems use admin_get_partner_catalog_totals."""
    return await call(config, "/products/admin-catalog/stats", dict(parent_id=parent_id), fields=cm.STATS_FIELDS,
                      enrich=cm.add_stats_figures, record=True)


@super_admin_tool()
async def admin_list_seasonal_offers(
    config: RunnableConfig, parent_id: Text("Owning partner or dealer id; leave empty for all") = None,
    search: Text("Product name") = None, status: OfferStatus = None, skip: Skip = None, limit: Limit = None,
):
    """Seasonal offers (price windows) across all partners and dealers in the shared database, newest start first, one page (25 unless you pass
    a limit, at most 100, with the total): product name and code, category (with name), owner id (parent_id), normal and seasonal price,
    dates, festival, states, and worked-out figures: status_today (by the India date), seasonal_discount_pct (below the selling price),
    seasonal_vs_mrp_pct, days_left and days_to_start. The note has page_totals for this page only. status makes the tool read every offer and
    filter here, so the total is exact. Use for "which products have seasonal offers" or "which offers are running". For every offer counted
    use admin_get_seasonal_offer_totals; for one partner use admin_list_partner_seasonal_offers."""
    return await _offers(config, OFFERS, dict(parent_id=parent_id, search=search), status, skip, limit)


@super_admin_tool()
async def admin_get_partner_catalog_summary(config: RunnableConfig, partner_id: Required("Partner id")):
    """One partner's catalogue stat cards and tab counts: total (live, not archived), active, inactive, archived and seasonal, with the shares
    active_pct, inactive_pct, seasonal_pct and archived_pct_of_all, and catalog_location (the partner's own database or the shared one). Needs
    the partner id from admin_list_partner_directory. Use for "how many products does this partner have". For counts by category, brand,
    price and data problems use admin_get_partner_catalog_totals; for the products themselves use admin_list_partner_catalog_products."""
    return await call(config, PARTNER + "/summary", dict(partner_id=partner_id), fields=cm.SUMMARY_FIELDS,
                      enrich=cm.add_summary_figures, record=True)


@super_admin_tool()
async def admin_list_partner_catalog_products(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name or SKU") = None, category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None, status_id: Text("Product status id") = None,
    archived: Flag("False = All tab, true = Archive tab") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Choice("Sort field", "name", "standard_price", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page of one partner's catalogue products as on the All and Archive tabs (25 unless you pass a limit, at most 100, with the total):
    item code, name, brand, approval status, the category ids with names (category, subcategory, child_category), product type, HSN code, MRP
    (standard_price), selling price, ceiling price, GST percentage, offer percentage and dates, featured, published, active, archived, dates,
    and worked-out figures: mrp_discount_pct, has_price, has_image, is_on_offer, selling_above_mrp, days_since_added and attention (what needs
    fixing). There is no stock in this route. The note has page_totals for this page only. Needs the partner id from
    admin_list_partner_directory. For counts over every product use admin_get_partner_catalog_totals; for the tab counts use
    admin_get_partner_catalog_summary."""
    names = await _names(config)
    return await call(config, PARTNER + "/products", dict(
            partner_id=partner_id, search=search, category_id=category_id, brand_id=brand_id, status_id=status_id,
            archived=archived, skip=skip, limit=limit or DEFAULT_PAGE, sort_by=sort_by, sort_dir=sort_dir),
            fields=cm.PRODUCT_LIST_FIELDS, enrich=lambda rows: cm.add_product_page_figures(rows, names))


@super_admin_tool()
async def admin_get_partner_catalog_totals(
    config: RunnableConfig, partner_id: Required("Partner id"),
    category_id: Text("Only this category id (any level)") = None, brand_id: Text("Only this brand id") = None,
    status_id: Text("Only this product status id") = None, archived: Flag("true = the Archive tab (default false)") = None,
):
    """Totals over ALL of one partner's catalogue products, not one page: counts (active, inactive, published, unpublished, featured, on offer,
    needing attention), pricing (products with and without a price, average MRP and selling price, average discount against the MRP, selling
    above the MRP or the ceiling price, cheapest and dearest), data quality (no image, no HSN code, no GST), products by category (with
    names), by brand and by product type, what was added or changed in the last 30 days, and `attention`: for each problem the count and up
    to five product names. There is no stock in this route. Needs the partner id from admin_list_partner_directory. Use for "which products
    of this partner have no price", "products by category", "average discount", "what did this partner add this month". If the note says
    scan.complete is false, only the newest products were read and the figures are partial."""
    args = dict(partner_id=partner_id, category_id=category_id, brand_id=brand_id, status_id=status_id, archived=archived)
    scan, failure = await scan_dicts(config, PARTNER + "/products", args, fields=cm.PRODUCT_SCAN_FIELDS)
    if failure:
        return failure
    names = await _names(config)
    data = {"scope": {k: v for k, v in args.items() if v is not None and v != ""}, **ct.summarise_partner_catalog(scan.rows, names)}
    return package_result({"data": data}, scan.source, record=True, note={**scan.note(), **_no_names_note(names)})


@super_admin_tool()
async def admin_list_partner_seasonal_offers(
    config: RunnableConfig, partner_id: Required("Partner id"),
    search: Text("Product name") = None, status: OfferStatus = None, skip: Skip = None, limit: Limit = None,
):
    """One partner's seasonal offers (Seasonal Availability tab), newest start first, one page (25 unless you pass a limit, at most 100, with
    the total): product name and code, category, normal and seasonal price, dates, festival, states, and worked-out figures: status_today,
    seasonal_discount_pct, seasonal_vs_mrp_pct, days_left, days_to_start. status makes the tool read every offer and filter here. Needs the
    partner id from admin_list_partner_directory. Use for "seasonal offers of this partner" or "which of its offers end this week". For all
    partners use admin_list_seasonal_offers; for counts use admin_get_seasonal_offer_totals."""
    return await _offers(config, PARTNER + "/seasonal-offers", dict(partner_id=partner_id, search=search), status, skip, limit)


@super_admin_tool()
async def admin_get_seasonal_offer_totals(
    config: RunnableConfig, partner_id: Text("Only this partner's offers (id from admin_list_partner_directory); empty = all partners") = None,
    parent_id: Text("Owning partner or dealer id, for the all-partners read") = None, search: Text("Product name") = None,
):
    """Totals over EVERY seasonal offer, not one page: how many are active, upcoming and expired today (India date), products and owners with
    offers, the average and biggest seasonal discount, offers by owner, festival, category and state, and the offers ending within 7 days.
    Leave partner_id empty for all partners (shared database only), or give one partner for its offers. Use for "how many seasonal offers
    are running" or "which festival has the most offers". If the note says scan.complete is false, only the newest offers were read."""
    names = await _names(config)
    if partner_id:
        path, args = PARTNER + "/seasonal-offers", dict(partner_id=partner_id, search=search)
    else:
        path, args = OFFERS, dict(parent_id=parent_id, search=search)
    scan, failure = await scan_dicts(config, path, args, fields=cm.OFFER_SCAN_FIELDS)
    if failure:
        return failure
    scope = {k: v for k, v in dict(partner_id=partner_id, parent_id=parent_id, search=search).items() if v}
    return package_result({"data": {"scope": scope or "all partners and dealers, shared database", **ct.summarise_offers(scan.rows, names)}},
                          scan.source, record=True, note={**scan.note(), **_no_names_note(names)})


AUDIT_TYPE = Choice("Kind of catalogue record", "CATEGORY", "BRAND", "UOM", "PRODUCT_STATUS", "PACK_SIZE", "PRODUCT")


@super_admin_tool()
async def admin_list_catalog_audit_logs(
    config: RunnableConfig, entity_type: AUDIT_TYPE = None,
    entity_id: Text("One catalogue record's id, for its history") = None, skip: Skip = None, limit: Limit = None,
):
    """The audit trail of catalogue changes across the platform, newest first, one page (25 unless you pass a limit, at most 100, with the
    total): the kind of record (category, brand, UOM, status, pack size, product), its id, the action (created, updated, deleted), who did it
    (a name), when, the product code and name for a product, and worked-out figures: created_on, days_ago, changed_fields (names) and
    change_details (from and to for up to six fields; links, contacts and secrets are named, values hidden). The note has page_totals for this
    page only. Use for "who changed this brand" or "what changed on this product". Filter by entity type or record id. For counts over every
    entry use admin_get_catalog_audit_totals."""
    return await call(config, "/catalog/audit-logs", dict(entity_type=entity_type, entity_id=entity_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=cm.AUDIT_FIELDS, enrich=cm.add_audit_page_figures)


@super_admin_tool()
async def admin_get_catalog_audit_totals(
    config: RunnableConfig, entity_type: AUDIT_TYPE = None, entity_id: Text("One catalogue record's id") = None,
):
    """Totals over EVERY catalogue audit entry, not one page: how many changes in the last 7 and 30 days, by kind of record, by action, by
    person (names only), the products changed most often, the busiest day, and the newest and oldest entry. Use for "how many catalogue
    changes this month" or "who changes the catalogue most". If the note says scan.complete is false, only the newest entries were read."""
    scan, failure = await scan_dicts(config, "/catalog/audit-logs", dict(entity_type=entity_type, entity_id=entity_id),
                                     fields=cm.AUDIT_SCAN_FIELDS)
    if failure:
        return failure
    scope = {k: v for k, v in dict(entity_type=entity_type, entity_id=entity_id).items() if v}
    return package_result({"data": {"scope": scope or "every catalogue record", **ct.summarise_audit(scan.rows)}}, scan.source, record=True,
                          note=scan.note())

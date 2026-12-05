"""What the Super Admin catalogue tools return, and the figures worked out for them (Product Catalog Setup).

Routes (product_service/router.py:874-1010, audit_log_router.py): platform-wide stats and seasonal offers, one partner's summary,
products and seasonal offers, and the catalogue audit trail. The backend sends 87 fields for every product (ten repeated under another
spelling, a dozen storage links, a dozen paragraphs of text, a farmer address, SAP codes), category ids with no names, no stock, and no
totals beyond the stat cards. Each tool keeps what a question needs and adds ready-made figures. Every field left out is listed in
tasks/2026-12-04/super_admin-catalog-admcatalog/.

Builds on the partner catalog helpers (same product rules); nothing here calls the backend. Helpers tolerate a missing or odd shape.
Rules: see partner/catalog_metrics.py. What is different here: no stock figures (the admin product row has none), and the all-partners
routes read only the shared database, so partners with their own database are under-counted (AD-C1).
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.audit.metrics import _changed, clean_text
from tools.partner.catalog.metrics import CATEGORY_LOOKUP_FIELDS, add_offer_flags, add_product_flags
from tools.partner.orders.metrics import _day, _pct, _person, _top

__all__ = ["CATEGORY_LOOKUP_FIELDS"]

# ---- stat cards -------------------------------------------------------------------------------------

STATS_FIELDS: list[Any] = ["total", "active", "inactive", "seasonal_count", "archived", "active_pct", "inactive_pct", "seasonal_pct",
                           "catalog_location", "scope"]
STATS_SCOPE = ("all partner and dealer products in the shared database, archived and deleted ones left out; partners with their own "
               "database are not counted here, use admin_get_partner_catalog_summary for one partner")
SUMMARY_SCOPE = "this partner's products, archived ones counted separately (total is the live, not archived products)"


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def add_stats_figures(records: list[Any]) -> dict[str, Any]:
    """active_pct, inactive_pct and seasonal_pct (shares of total), and the scope in words."""
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    total = _int(row.get("total"))
    row.update(active_pct=_pct(_int(row.get("active")), total), inactive_pct=_pct(_int(row.get("inactive")), total),
               seasonal_pct=_pct(_int(row.get("seasonal_count")), total), scope=STATS_SCOPE)
    return {}


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    """The stat cards of one partner, with the shares, and where the catalogue lives (its own database or the shared one)."""
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    add_stats_figures([row])
    live = _int(row.get("total"))
    row.update(archived_pct_of_all=_pct(_int(row.get("archived")), live + _int(row.get("archived"))), scope=SUMMARY_SCOPE,
               catalog_location={"isolated": "the partner's own database", "shared": "the shared database"}.get(str(row.get("source")), None))
    return {}


SUMMARY_FIELDS: list[Any] = ["total", "active", "inactive", "archived", "seasonal_count", "active_pct", "inactive_pct", "seasonal_pct",
                             "archived_pct_of_all", "catalog_location", "scope"]

# ---- products ---------------------------------------------------------------------------------------

PRODUCT_FLAG_FIELDS = ("category", "subcategory", "child_category", "mrp_discount_pct", "has_image", "has_price", "is_on_offer",
                       "selling_above_mrp", "attention", "days_since_added")
PRODUCT_KEPT = [
    "item_code", "name", "approval_status", "brand_name", "category_id", "subcategory_id", "child_category_id", "product_type", "item_form",
    "manufacturer_name", "hsn_code", "standard_price", "selling_price", "ceiling_price", "gst_percentage", "percentage_offer", "offer_from",
    "offer_to", "feature_products", "is_published", "is_active", "is_archived", "created_at", "updated_at",
]
PRODUCT_LIST_FIELDS: list[Any] = [*PRODUCT_KEPT, *PRODUCT_FLAG_FIELDS]
# What a scan reads: the kept fields, plus the image link (only to know whether there is one).
PRODUCT_SCAN_FIELDS: list[Any] = [*PRODUCT_KEPT, "image_url"]


def _names(lookup: dict[str, dict[str, Any]] | None) -> dict[str, str]:
    return {k: str(v.get("name")) for k, v in (lookup or {}).items() if isinstance(v, dict) and v.get("name")}


def add_product_page_figures(rows: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    """Flags on each product of one page, and that page's counts for the tool note."""
    today = om._today()
    products = [r for r in rows if isinstance(r, dict)]
    for p in products:
        add_product_flags(p, today, names)
    return {"page_totals": {
        "scope": "only the products on this page, not every match; use rows_total, or admin_get_partner_catalog_totals for the whole catalogue",
        "products": len(products), "active": sum(bool(p.get("is_active")) for p in products),
        "published": sum(bool(p.get("is_published")) for p in products), "no_price": sum(not p["has_price"] for p in products),
        "no_image": sum(not p["has_image"] for p in products), "on_offer": sum(p["is_on_offer"] for p in products),
        "needing_attention": sum(bool(p["attention"]) for p in products),
    }}


# ---- seasonal offers --------------------------------------------------------------------------------

OFFER_KEPT = ["name", "product_code", "category_id", "parent_id", "standard_price", "selling_price", "ceiling_price", "seasonal_price",
              "start_date", "end_date", "festival", "states", "status"]
OFFER_FIELDS: list[Any] = [*OFFER_KEPT, "category", "status_today", "seasonal_discount_pct", "seasonal_vs_mrp_pct", "days_left",
                           "days_to_start"]
OFFER_SCAN_FIELDS: list[Any] = list(OFFER_KEPT)


def add_offer_page_figures(rows: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    today = om._today()
    offers = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    discounts = []
    for o in offers:
        add_offer_flags(o, today, names)
        by_status[o["status_today"]] = by_status.get(o["status_today"], 0) + 1
        if o["seasonal_discount_pct"] is not None:
            discounts.append(o["seasonal_discount_pct"])
    return {"page_totals": {
        "scope": "only the offers on this page, not every match; use rows_total, or admin_get_seasonal_offer_totals for every offer",
        "offers": len(offers), "by_status": by_status,
        "avg_seasonal_discount_pct": round(sum(discounts) / len(discounts), 1) if discounts else None,
    }}


# ---- the audit trail --------------------------------------------------------------------------------

AUDIT_FIELDS: list[Any] = ["entity_type", "entity_id", "action_type", "created_at", "performed_by_name", "product_code", "product_name",
                           "created_on", "days_ago", "changed_fields", "change_details"]
AUDIT_SCAN_FIELDS: list[Any] = ["entity_type", "action_type", "created_at", "performed_by_name", "product_name", "changes"]


def person(value: Any) -> str | None:
    """A name only, with any contact written into it masked."""
    name = _person(value)
    return clean_text(name) if name else None


_LINK_KEY = re.compile(r"(url|link|image|document|photo|logo|file|path|video|infographic)", re.I)
_LINK_VALUE = re.compile(r"(https?://|www\.|\.(png|jpe?g|pdf|webp|mp4)\b)", re.I)


def _hide_link(change: dict[str, Any]) -> dict[str, Any]:
    """A changed link or file is named but its value is hidden (storage links can carry access keys)."""
    if change.get("hidden"):
        return change
    if _LINK_KEY.search(str(change.get("field"))) or any(_LINK_VALUE.search(str(change.get(k) or "")) for k in ("from", "to")):
        return {"field": change.get("field"), "from": None, "to": None, "hidden": True}
    return change


def add_audit_row_figures(row: dict[str, Any], today) -> None:
    """created_on / days_ago (India date), changed_fields (names of the fields that changed, up to 12), change_details (from-to of up to six
    changed fields; links, contacts and secrets are named but their values hidden). The raw `changes` blob never reaches the model."""
    changes = row.get("changes") if isinstance(row.get("changes"), dict) else {}
    before, after = changes.get("before"), changes.get("after")
    if not isinstance(after, dict) and not isinstance(before, dict):
        after, before = changes, None
    names, shown = _changed(before, after)
    shown = [_hide_link(c) for c in shown]
    happened = _day(row.get("created_at"))
    row.update(performed_by_name=person(row.get("performed_by_name")) or "-", changed_fields=names, change_details=shown,
               created_on=happened.isoformat() if happened else None, days_ago=(today - happened).days if happened else None)
    for key in ("product_name", "product_code"):
        if row.get(key):
            row[key] = clean_text(row[key])


def add_audit_page_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_type: dict[str, int] = {}
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    days = []
    for row in entries:
        add_audit_row_figures(row, today)
        for counts, key in ((by_type, row.get("entity_type")), (by_action, row.get("action_type")),
                            (by_person, None if row["performed_by_name"] == "-" else row["performed_by_name"])):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
        if row["created_on"]:
            days.append(row["created_on"])
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total, or admin_get_catalog_audit_totals for every entry",
        "entries": len(entries), "by_record_type": _top(by_type), "by_action": _top(by_action), "by_person": _top(by_person),
        "newest_on": max(days) if days else None, "oldest_on": min(days) if days else None,
    }}

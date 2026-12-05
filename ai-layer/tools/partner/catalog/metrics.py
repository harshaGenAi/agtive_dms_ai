"""What the partner catalog tools return, and the figures worked out for them (PRT003).

The backend sends 87 fields for every product (with ten of them repeated under another spelling, a dozen storage links and a
dozen paragraphs of text), and category ids with no names. Each tool keeps the fields a question needs and adds a few ready-made
ones. The model then reads "mrp_discount_pct" and "attention" instead of computing them. Every field left out is listed in
tasks/2026-12-01/partner-catalog-prt003/, so it can be added back when it is really needed.

Rules used here:
  has_price     a selling price above zero
  discount      (MRP - selling price) / MRP, MRP being `standard_price`
  low stock     fewer than 10 units on the product, the backend's own rule for `stock_status`
  on offer      an offer percentage above zero and today inside the offer dates (open ended when a date is missing)
  today         the India calendar day
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct

LOW_STOCK = 10

# ---- products --------------------------------------------------------------------------------------

_SEASON_KEPT = ["seasonal_price", "start_date", "end_date", "festival", "states"]

PRODUCT_FLAG_FIELDS = ("category", "subcategory", "child_category", "mrp_discount_pct", "has_image", "has_price", "is_on_offer",
                       "selling_above_mrp", "attention", "days_since_added")

# The list row: identity, brand, category ids, prices, offer, stock, state and dates.
PRODUCT_LIST_KEPT = [
    "sku_id", "item_code", "product_code", "name", "approval_status", "brand_name", "category_id", "subcategory_id",
    "child_category_id", "product_type", "item_form", "manufacturer_name", "hsn_code", "standard_price", "selling_price",
    "ceiling_price", "gst_percentage", "percentage_offer", "offer_from", "offer_to", "feature_products", "stock_quantity",
    "stock_status", "is_published", "is_active", "is_archived", "created_at", "updated_at",
]

# The single product adds the descriptions a farmer asks about (what it is for, how much to use), the pack and the crops.
PRODUCT_DETAIL_KEPT = [
    *PRODUCT_LIST_KEPT, "series_name", "marketing_company", "target_crops", "short_description", "long_description",
    "problem_statement", "key_features", "composition", "storage_guidelines", "region_suitability", "limitations",
    "safety_measures", "compatibility", "application_method", "application_stage", "dosage", "usage_instructions",
    "pests_diseases", "regulatory_approvals", "disclaimer", "smart_forming",
]

PARTNER_PRODUCT_LIST_FIELDS: list[Any] = [*PRODUCT_LIST_KEPT, *PRODUCT_FLAG_FIELDS]
PARTNER_PRODUCT_DETAIL_FIELDS: list[Any] = [
    *PRODUCT_DETAIL_KEPT, ("seasonal_availability", _SEASON_KEPT), *PRODUCT_FLAG_FIELDS,
    "seasonal_windows", "active_seasonal_price", "next_offer_start",
]
# What a scan needs to count and filter: the list fields and the image link (only to know whether there is one).
PRODUCT_SCAN_FIELDS: list[Any] = [*PRODUCT_LIST_KEPT, "image_url"]


def _num(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _names(names: dict[str, str] | None, key: Any) -> str | None:
    return (names or {}).get(str(key)) if key else None


def add_product_flags(row: dict[str, Any], today, names: dict[str, str] | None = None) -> None:
    """The PRODUCT_FLAG_FIELDS of one product, set in place.

    category / subcategory / child_category   the names behind the three ids (the backend sends only ids)
    mrp_discount_pct    how far the selling price is below the MRP, in percent (empty without a price)
    has_image           the product has a main image
    has_price           the selling price is above zero
    is_on_offer         an offer percentage is set and today is inside its dates
    selling_above_mrp   the selling price is above the MRP, which should not happen
    attention           what needs fixing: no price, selling price above MRP, above the ceiling price, no image, no HSN code, no GST,
                        out of stock, low stock, inactive or not published
    days_since_added    days since the product was created
    """
    std, sell, ceil = _num(row.get("standard_price")), _num(row.get("selling_price")), _num(row.get("ceiling_price"))
    has_price = bool(sell and sell > 0)
    above = bool(std and sell and sell > std + 1e-9)
    offer = _num(row.get("percentage_offer")) or 0
    start, end = _day(row.get("offer_from")), _day(row.get("offer_to"))
    on_offer = bool(offer > 0 and (not start or start <= today) and (not end or today <= end))
    qty = row.get("stock_quantity")
    issues = []
    if not has_price:
        issues.append("no price")
    if above:
        issues.append("selling price above MRP")
    if ceil and sell and sell > ceil + 1e-9:
        issues.append("above ceiling price")
    if not row.get("image_url"):
        issues.append("no image")
    if not row.get("hsn_code"):
        issues.append("no HSN code")
    if _num(row.get("gst_percentage")) is None:
        issues.append("no GST")
    if qty is not None and _num(qty) is not None:
        if _num(qty) <= 0:
            issues.append("out of stock")
        elif _num(qty) < LOW_STOCK:
            issues.append("low stock")
    if row.get("is_active") is False:
        issues.append("inactive")
    elif row.get("is_published") is False:
        issues.append("not published")
    added = _day(row.get("created_at"))
    row.update(
        category=_names(names, row.get("category_id")), subcategory=_names(names, row.get("subcategory_id")),
        child_category=_names(names, row.get("child_category_id")),
        mrp_discount_pct=round((std - sell) * 100 / std, 1) if has_price and std and std > 0 else None,
        has_image=bool(row.get("image_url")), has_price=has_price, is_on_offer=on_offer, selling_above_mrp=above,
        attention=issues, days_since_added=(today - added).days if added else None,
    )


def add_product_list_figures(rows: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    """Flags on each product, and this page's counts for the tool note."""
    today = om._today()
    products = [r for r in rows if isinstance(r, dict)]
    for p in products:
        add_product_flags(p, today, names)
    return {"page_totals": {
        "scope": "only the products on this page, not every match; use rows_total for the full count",
        "products": len(products), "published": sum(bool(p.get("is_published")) for p in products),
        "active": sum(bool(p.get("is_active")) for p in products),
        "out_of_stock": sum("out of stock" in p["attention"] for p in products),
        "low_stock": sum("low stock" in p["attention"] for p in products),
        "no_price": sum(not p["has_price"] for p in products), "no_image": sum(not p["has_image"] for p in products),
        "on_offer": sum(p["is_on_offer"] for p in products),
        "needing_attention": sum(bool(p["attention"]) for p in products),
    }}


# ---- one product -----------------------------------------------------------------------------------

def _window_status(window: dict[str, Any], today) -> str:
    start, end = _day(window.get("start_date")), _day(window.get("end_date"))
    if start and today < start:
        return "upcoming"
    if end and today > end:
        return "expired"
    return "active"


def add_product_detail_figures(records: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    """Flags, and the seasonal windows' summary, on one product.

    seasonal_windows       how many seasonal price windows the product has
    active_seasonal_price  the price of the window that is on today (empty when none is)
    next_offer_start       the start of the next window that has not begun
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    today = om._today()
    add_product_flags(record, today, names)
    windows = [w for w in (record.get("seasonal_availability") or []) if isinstance(w, dict)]
    live = [w for w in windows if _window_status(w, today) == "active"]
    upcoming = sorted(w["start_date"] for w in windows if _window_status(w, today) == "upcoming" and w.get("start_date"))
    record.update(seasonal_windows=len(windows), active_seasonal_price=live[0].get("seasonal_price") if live else None,
                  next_offer_start=upcoming[0] if upcoming else None)
    return {}


# ---- the catalog counts ------------------------------------------------------------------------------

def complete_catalog_stats(stats: dict[str, Any], published: int, unpublished: int, archived: int) -> None:
    """The backend's four counts leave out the published split and the archived products.

    published, unpublished   of the products not archived
    archived                 products moved to the archive (the backend's `total` leaves them out)
    active_pct, inactive_pct, seasonal_pct   shares of `total`
    """
    total = int(_num(stats.get("total")) or 0)
    stats.update(
        published=published, unpublished=unpublished, archived=archived,
        active_pct=_pct(_num(stats.get("active")) or 0, total), inactive_pct=_pct(_num(stats.get("inactive")) or 0, total),
        seasonal_pct=_pct(_num(stats.get("seasonal_count")) or 0, total),
    )


# ---- seasonal offers -------------------------------------------------------------------------------

OFFER_FLAG_FIELDS = ("category", "subcategory", "child_category", "status_today", "seasonal_discount_pct", "seasonal_vs_mrp_pct",
                     "days_left", "days_to_start")

PARTNER_SEASONAL_OFFER_FIELDS: list[Any] = [
    "sku_id", "name", "item_code", "product_code", "category_id", "subcategory_id", "child_category_id", "standard_price",
    "selling_price", "ceiling_price", "seasonal_price", "start_date", "end_date", "festival", "states", "status",
    *OFFER_FLAG_FIELDS,
]

# What a scan of the offers reads: the backend's own fields, without the ones worked out here.
OFFER_SCAN_FIELDS: list[Any] = [f for f in PARTNER_SEASONAL_OFFER_FIELDS if f not in OFFER_FLAG_FIELDS]


def add_offer_flags(row: dict[str, Any], today, names: dict[str, str] | None = None) -> None:
    """status_today          upcoming, active or expired by the India date (the backend's `status` uses the server date)
    seasonal_discount_pct    how far the seasonal price is below the normal selling price
    seasonal_vs_mrp_pct      how far it is below the MRP
    days_left                days until the offer ends (active offers with an end date)
    days_to_start            days until it starts (upcoming offers)
    """
    std, sell, seasonal = _num(row.get("standard_price")), _num(row.get("selling_price")), _num(row.get("seasonal_price"))
    start, end = _day(row.get("start_date")), _day(row.get("end_date"))
    status = _window_status(row, today)
    row.update(
        category=_names(names, row.get("category_id")), subcategory=_names(names, row.get("subcategory_id")),
        child_category=_names(names, row.get("child_category_id")), status_today=status,
        seasonal_discount_pct=round((sell - seasonal) * 100 / sell, 1) if sell and seasonal is not None and sell > 0 else None,
        seasonal_vs_mrp_pct=round((std - seasonal) * 100 / std, 1) if std and seasonal is not None and std > 0 else None,
        days_left=(end - today).days if status == "active" and end else None,
        days_to_start=(start - today).days if status == "upcoming" and start else None,
    )


def add_offer_list_figures(rows: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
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
        "scope": "only the offers on this page, not every match; use rows_total for the full count",
        "offers": len(offers), "by_status": by_status,
        "avg_seasonal_discount_pct": round(sum(discounts) / len(discounts), 1) if discounts else None,
    }}


# ---- categories ------------------------------------------------------------------------------------

CATEGORY_FLAG_FIELDS = ("level", "path", "parent_name", "days_since_created")

PARTNER_CATEGORY_FIELDS: list[Any] = [
    "category_id", "name", "parent_category_id", "category_type", "gst_percentage", "status", "created_date",
    "sub_category_count", "product_count", *CATEGORY_FLAG_FIELDS,
]
CATEGORY_LOOKUP_FIELDS = ["category_id", "name", "parent_category_id", "category_type", "status"]

_LEVELS = {1: "category", 2: "sub-category", 3: "child category"}


def category_path(category_id: Any, lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The chain from the top category down to this one, from the id lookup (stops at a missing parent or a loop)."""
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    node = lookup.get(str(category_id)) if category_id else None
    while node and str(node.get("category_id")) not in seen:
        seen.add(str(node.get("category_id")))
        chain.append(node)
        parent = node.get("parent_category_id")
        node = lookup.get(str(parent)) if parent else None
    return list(reversed(chain))


def add_category_flags(row: dict[str, Any], today, lookup: dict[str, dict[str, Any]]) -> None:
    """level (category, sub-category or child category), path ("Fertilisers > Urea"), parent_name, days_since_created."""
    chain = category_path(row.get("category_id"), lookup) or [row]
    created = _day(row.get("created_date"))
    row.update(
        level=_LEVELS.get(min(len(chain), 3)), path=" > ".join(str(c.get("name")) for c in chain),
        parent_name=chain[-2].get("name") if len(chain) > 1 else None,
        days_since_created=(today - created).days if created else None,
    )


def add_category_list_figures(rows: list[Any], lookup: dict[str, dict[str, Any]]) -> dict[str, Any]:
    today = om._today()
    cats = [r for r in rows if isinstance(r, dict)]
    by_level: dict[str, int] = {}
    for c in cats:
        add_category_flags(c, today, lookup)
        by_level[c["level"]] = by_level.get(c["level"], 0) + 1
    return {"page_totals": {
        "scope": "only the categories on this page, not every match; use rows_total for the full count",
        "categories": len(cats), "by_level": by_level,
        "active": sum(str(c.get("status")).lower() == "active" for c in cats),
    }, "product_count": "product_count counts every product on the platform in that category, not only the partner's own; "
                         "get_catalog_totals has the partner's own count per category"}


TREE_FIELDS: list[Any] = ["category_id", "name", "category_type", "gst_percentage", "status", "parent_category_id", "level", "path",
                          "children_count", "descendants_count", "is_leaf"]


def flatten_tree(roots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The nested category tree as one list, each category with its level, path and how many categories sit under it."""
    out: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], trail: list[str], depth: int) -> int:
        kids = [k for k in (node.get("children") or []) if isinstance(k, dict)]
        row = {k: v for k, v in node.items() if k != "children"}
        row.update(level=_LEVELS.get(min(depth, 3)), path=" > ".join([*trail, str(node.get("name"))]),
                   children_count=len(kids), is_leaf=not kids)
        out.append(row)
        below = sum(1 + walk(k, [*trail, str(node.get("name"))], depth + 1) for k in kids)
        row["descendants_count"] = below
        return below

    for root in roots:
        if isinstance(root, dict):
            walk(root, [], 1)
    return out


# ---- brands ----------------------------------------------------------------------------------------

BRAND_FLAG_FIELDS = ("product_count", "published_count", "has_products")

PARTNER_BRAND_FIELDS: list[Any] = ["brand_id", "name", "brand_type", "country", "is_active", "created_at", *BRAND_FLAG_FIELDS]


def add_brand_list_figures(rows: list[Any], products: list[dict[str, Any]] | None) -> dict[str, Any]:
    """product_count, published_count and has_products on each brand: the partner's own products with that brand name.

    The backend brand row has no product count, so the tool reads the catalog and counts. When the catalog could not be read the
    three fields are empty rather than 0.
    """
    brands = [r for r in rows if isinstance(r, dict)]
    counts: dict[str, list[int]] = {}
    for p in products or []:
        key = str(p.get("brand_name") or "").strip().lower()
        c = counts.setdefault(key, [0, 0])
        c[0] += 1
        c[1] += bool(p.get("is_published"))
    for b in brands:
        if products is None:
            b.update(product_count=None, published_count=None, has_products=None)
            continue
        c = counts.get(str(b.get("name") or "").strip().lower(), [0, 0])
        b.update(product_count=c[0], published_count=c[1], has_products=c[0] > 0)
    return {"page_totals": {
        "scope": "only the brands on this page, not every match; use rows_total for the full count",
        "brands": len(brands), "active": sum(bool(b.get("is_active")) for b in brands),
        "without_products": None if products is None else sum(not b["has_products"] for b in brands),
    }}

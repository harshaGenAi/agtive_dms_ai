"""Totals and groupings over the partner's whole catalog: what the product routes cannot return on their own.

Pure functions over rows already read (see order_scan.py, which reads every page of a list route). Nothing here calls the backend.
Rules are the ones in catalog_metrics.py. The backend's product list has no counts by category, brand or stock level, and a
product row carries category ids but no category names, so the names come in as a lookup.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.catalog.metrics import LOW_STOCK, add_product_flags
from tools.partner.orders.metrics import _day

_TOP = 15
_EXAMPLES = 5
_ISSUES = ("no price", "selling price above MRP", "above ceiling price", "no image", "no HSN code", "no GST", "out of stock", "low stock",
           "not published", "inactive")

# The scan reads the list fields and the image link; this is what the totals use.
RECENT_DAYS = 30


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _group(rows: list[dict[str, Any]], key) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for p in rows:
        label = key(p) or "Not set"
        g = groups.setdefault(label, {"name": label, "products": 0, "published": 0, "out_of_stock": 0, "_disc": []})
        g["products"] += 1
        g["published"] += bool(p.get("is_published"))
        g["out_of_stock"] += "out of stock" in p["attention"]
        if p["mrp_discount_pct"] is not None:
            g["_disc"].append(p["mrp_discount_pct"])
    out = []
    for g in groups.values():
        disc = g.pop("_disc")
        g["avg_discount_pct"] = round(sum(disc) / len(disc), 1) if disc else None
        out.append(g)
    return sorted(out, key=lambda g: (-g["products"], g["name"]))


def summarise_catalog(rows: list[dict[str, Any]], names: dict[str, str] | None = None, today: date | None = None) -> dict[str, Any]:
    """Everything the catalog totals tool reports for one set of products."""
    today = today or om._today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_product_flags(probe, today, names)
        flagged.append(probe)

    priced = [p for p in flagged if p["has_price"]]
    discounts = [p["mrp_discount_pct"] for p in priced if p["mrp_discount_pct"] is not None]
    stock = [p for p in flagged if p.get("stock_quantity") is not None]
    ceiling = [p for p in priced if _money_or_none(p.get("ceiling_price")) and _money_or_none(p["selling_price"]) > _money_or_none(p["ceiling_price"])]
    recent = [p for p in flagged if p["days_since_added"] is not None and p["days_since_added"] <= RECENT_DAYS]
    updated = [p for p in flagged if (_day(p.get("updated_at")) or date.min) >= date.fromordinal(today.toordinal() - RECENT_DAYS)]
    cheapest = min(priced, key=lambda p: _money_or_none(p["selling_price"]), default=None)
    dearest = max(priced, key=lambda p: _money_or_none(p["selling_price"]), default=None)

    attention: dict[str, dict[str, Any]] = {}
    for issue in _ISSUES:
        hit = [p for p in flagged if issue in p["attention"]]
        if hit:
            attention[issue] = {"count": len(hit), "examples": [str(p.get("name")) for p in hit[:_EXAMPLES]]}

    return {
        "products": {
            "count": len(flagged), "active": sum(bool(p.get("is_active")) for p in flagged),
            "inactive": sum(p.get("is_active") is False for p in flagged),
            "published": sum(bool(p.get("is_published")) for p in flagged),
            "unpublished": sum(p.get("is_published") is False for p in flagged),
            "featured": sum(bool(p.get("feature_products")) for p in flagged), "on_offer": sum(p["is_on_offer"] for p in flagged),
            "needing_attention": sum(bool(p["attention"]) for p in flagged),
        },
        "pricing": {
            "with_price": len(priced), "no_price": len(flagged) - len(priced),
            "avg_mrp": _avg([_money_or_none(p.get("standard_price")) for p in priced if _money_or_none(p.get("standard_price"))]),
            "avg_selling_price": _avg([_money_or_none(p["selling_price"]) for p in priced]),
            "avg_discount_pct": round(sum(discounts) / len(discounts), 1) if discounts else None,
            "selling_above_mrp": sum(p["selling_above_mrp"] for p in flagged), "selling_above_ceiling": len(ceiling),
            "cheapest": {"name": cheapest.get("name"), "selling_price": _money_or_none(cheapest["selling_price"])} if cheapest else None,
            "dearest": {"name": dearest.get("name"), "selling_price": _money_or_none(dearest["selling_price"])} if dearest else None,
        },
        "stock": {
            "units_on_hand": round(sum(max(_money_or_none(p["stock_quantity"]) or 0, 0) for p in stock), 2),
            "out_of_stock": sum("out of stock" in p["attention"] for p in flagged),
            "low_stock": sum("low stock" in p["attention"] for p in flagged),
            "healthy": sum((_money_or_none(p["stock_quantity"]) or 0) >= LOW_STOCK for p in stock), "no_stock_figure": len(flagged) - len(stock),
        },
        "data_quality": {
            "no_image": sum(not p["has_image"] for p in flagged), "no_hsn_code": sum(not p.get("hsn_code") for p in flagged),
            "no_gst": sum(_money_or_none(p.get("gst_percentage")) is None for p in flagged),
        },
        "by_category": _group(flagged, lambda p: p.get("category"))[:_TOP],
        "by_brand": _group(flagged, lambda p: p.get("brand_name"))[:_TOP],
        "by_product_type": _group(flagged, lambda p: p.get("product_type"))[:10],
        "recent": {
            "days": RECENT_DAYS, "added": len(recent), "updated": len(updated),
            "newest": [{"name": p.get("name"), "added_on": (_day(p.get("created_at")) or today).isoformat()}
                       for p in sorted(flagged, key=lambda p: p["days_since_added"] if p["days_since_added"] is not None else 10**9)[:_EXAMPLES]],
        },
        "attention": attention,
    }


def _money_or_none(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None

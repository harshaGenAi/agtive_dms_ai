"""What the farmer catalog tools return, and the figures worked out for them (products, retailers, categories, crops, reviews).

The farmer app prices a product by the retailer who sells it: a product has no single price, each retailer carries its own
MRP, selling price and discount. So the tools work out, from every retailer the backend lists, the cheapest one, the nearest
one, the price range and what the farmer saves against MRP. A rating question is answered the same way: the backend gives an
average and a page of reviews, and the star-by-star breakdown is counted here over every review that was read.

Left out on purpose: every id the farmer cannot use (retailer, mapping, partner, user, order, UOM ids), image and document
links, retailer phone and email, retailer GPS points, the partner's legal details, tax codes, weights, internal flags. The full
lists, per tool, are in tasks/2026-12-04/farmer-catalog-frmcatalog/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.support.metrics import clean_text

DEFAULT_SEARCH = 20       # the backend's cap for /products/suggestions
DEFAULT_RETAILERS = 25
TEXT_LIMIT = 1500


# --- small readers ------------------------------------------------------------------------------------------------
def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _num(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") and not isinstance(value, bool) else None
    except (TypeError, ValueError):
        return None


def _money(value: Any) -> float | None:
    number = _num(value)
    return round(number, 2) if number is not None else None


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _long(value: Any, limit: int = TEXT_LIMIT) -> str | None:
    """Free text with contact numbers masked and cut to `limit` characters."""
    return clean_text(value, limit)[0]


def _saving(mrp: float | None, price: float | None) -> tuple[float | None, float | None]:
    """(rupees saved, percent saved) against MRP; None when either price is missing or the price is not below MRP."""
    if mrp is None or price is None or mrp <= 0 or price >= mrp:
        return None, None
    return round(mrp - price, 2), round((mrp - price) * 100 / mrp, 1)


# --- search ------------------------------------------------------------------------------------------------------
SEARCH_FIELDS: list[Any] = ["sku_id", "name", "brand", "product_type", "form", "target_crops", "description", "pack_size",
                            "price_per", "mrp", "price", "discount_pct", "you_save", "offer_active", "featured", "retailer_name",
                            "retailer_distance_km", "category_id", "brand_id", "crop_id"]


def _card(c: dict[str, Any]) -> dict[str, Any]:
    price = _money(c.get("finalPrice") if c.get("finalPrice") is not None else c.get("sellingPrice"))
    mrp = _money(c.get("standardPrice"))
    saved, pct = _saving(mrp, price)
    return {
        "sku_id": _text(c.get("skuId")), "name": _text(c.get("name")), "brand": _text(c.get("brandName")),
        "product_type": _text(c.get("productType")), "form": _text(c.get("itemForm")), "target_crops": _text(c.get("targetCrops")),
        "description": _long(c.get("shortDescription"), 300), "pack_size": _text(c.get("packSizeLabel")),
        "price_per": _text(c.get("pricePer")), "mrp": mrp, "price": price,
        "discount_pct": pct if pct is not None else _num(c.get("discountPercentage")), "you_save": saved,
        "offer_active": bool(c.get("offerActive")), "featured": bool(c.get("featureProducts")),
        "retailer_name": _text(c.get("retailerName")), "retailer_distance_km": _num(c.get("retailerDistanceKm")),
        "category_id": _text(c.get("categoryId")), "brand_id": _text(c.get("brandId")), "crop_id": _text(c.get("cropId")),
    }


def search_enricher(limit: int):
    """Enrich for /products/suggestions: keep the product cards only (the backend also mixes in the farmer's recent search
    phrases, which are dropped), rebuild each card, and put the page's cheapest, price range and the 'may be more' warning in
    the note. The route has no total and no paging, so a full page means there may be more."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        cards = [r for r in rows if isinstance(r, dict) and r.get("skuId")]
        dropped = len(rows) - len(cards)
        slim = [_card(c) for c in cards]
        rows[:] = slim
        priced = [p for p in slim if p["price"] is not None]
        note: dict[str, Any] = {"products_returned": len(slim), "search_phrases_dropped": dropped,
                                "may_be_more": len(cards) >= limit,
                                "paging": "this route has no total and no next page: narrow the search or raise the limit (at most 20)"}
        if priced:
            cheapest = min(priced, key=lambda p: p["price"])
            note.update(cheapest_in_results={"name": cheapest["name"], "price": cheapest["price"], "pack_size": cheapest["pack_size"]},
                        price_range={"lowest": cheapest["price"], "highest": max(p["price"] for p in priced)},
                        with_offer=sum(bool(p["offer_active"]) for p in priced))
        return {"search": note}
    return enrich


# --- product detail -----------------------------------------------------------------------------------------------
DETAIL_FIELDS: list[Any] = [
    "sku_id", "name", "brand", "category", "crop", "target_crops", "pack_size", "price_per", "mrp", "price", "discount_pct",
    "you_save", "offer_active", "offer_ends", "in_stock", "stock_label", "available_qty", "rating", "review_count",
    "short_description", "description", "how_to_use", "dosage", "when_to_use", "application_method", "composition",
    "problem_solved", "pests_diseases", "key_features", "storage", "region_suitability", "limitations", "safety",
    "compatibility", "approvals", "disclaimer", "sold_by", "retailer_count", "cheapest_retailer", "nearest_retailer",
    "price_range", ("retailers", ["retailer_name", "city", "state", "distance_km", "price", "mrp", "discount_pct", "is_cheapest"]),
    ("recent_reviews", ["rating", "review_text", "reviewer", "date"]), ("related_products", ["sku_id", "name", "price", "pack_size"]),
]
_TOP_RETAILERS = 5


def _retailer_brief(r: dict[str, Any]) -> dict[str, Any]:
    p = r.get("pricing") if isinstance(r.get("pricing"), dict) else {}
    price, mrp = _money(p.get("sellingPrice")), _money(p.get("mrp"))
    saved, pct = _saving(mrp, price)
    return {"retailer_name": _text(r.get("retailerName")), "city": _text(r.get("city")), "state": _text(r.get("state")),
            "distance_km": _num(r.get("distanceKm")), "price": price, "mrp": mrp,
            "discount_pct": pct if pct is not None else _num(p.get("discountPercentage")), "is_cheapest": bool(r.get("lowestPrice"))}


def _review_brief(r: dict[str, Any]) -> dict[str, Any]:
    return {"rating": _num(r.get("rating")), "review_text": _long(r.get("reviewText"), 300), "reviewer": _text(r.get("buyerName")),
            "date": str(om._day(r.get("createdAt")) or "") or None}


def _pick(*values: Any) -> Any:
    return next((v for v in values if v not in (None, "")), None)


def _block(rec: dict[str, Any], key: str) -> dict[str, Any]:
    return rec[key] if isinstance(rec.get(key), dict) else {}


def retailer_summary(retailers: list[dict[str, Any]]) -> dict[str, Any]:
    """Cheapest, nearest and the price range over a list of slimmed retailers (_retailer_brief rows)."""
    priced = [r for r in retailers if r["price"] is not None]
    out: dict[str, Any] = {}
    if priced:
        low = min(priced, key=lambda r: (r["price"], r["retailer_name"] or ""))
        high = max(r["price"] for r in priced)
        out["cheapest"] = {k: low[k] for k in ("retailer_name", "city", "price", "mrp", "distance_km")}
        out["price_range"] = {"lowest": low["price"], "highest": high, "spread": round(high - low["price"], 2),
                              "average": round(sum(r["price"] for r in priced) / len(priced), 2)}
    near = [r for r in retailers if r["distance_km"] is not None]
    if near:
        n = min(near, key=lambda r: (r["distance_km"], r["retailer_name"] or ""))
        out["nearest"] = {k: n[k] for k in ("retailer_name", "city", "price", "distance_km")}
    return out


def add_product_detail_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild the nested mobile product payload as one flat, readable record, in place."""
    rec = rows[0] if rows and isinstance(rows[0], dict) else None
    if rec is None:
        return {}
    meta, head, pricing = _block(rec, "meta"), _block(rec, "productHeader"), _block(rec, "pricing")
    stock, reviews = _block(rec, "availability"), _block(rec, "reviews")
    desc, tax = _block(rec, "description"), _block(rec, "taxonomy")
    merchant = _block(rec, "merchant")
    price = _money(_pick(pricing.get("finalPrice"), head.get("finalPrice"), pricing.get("sellingPrice"), head.get("sellingPrice")))
    mrp = _money(_pick(pricing.get("standardPrice"), head.get("standardPrice")))
    saved, pct = _saving(mrp, price)
    retailers = [_retailer_brief(r) for r in _rows(rec.get("retailers"))]
    summary = retailer_summary(retailers)
    sections = {s.get("key"): s.get("value") for s in _rows(rec.get("accordionSections"))}

    def text(name_meta: str, section: str | None = None) -> str | None:
        return _long(_pick(meta.get(name_meta), sections.get(section) if section else None), 600)

    fresh = {
        "sku_id": _text(head.get("skuId")), "name": _text(head.get("name")), "brand": _text(_block(rec, "brand").get("brandName")),
        "category": _text(_pick(tax.get("categoryName"), meta.get("categoryName"))), "crop": _text(_pick(tax.get("cropName"), meta.get("cropName"))),
        "target_crops": _text(meta.get("targetCrops")), "pack_size": _text(_pick(tax.get("packSizeLabel"), meta.get("packSizeLabel"))),
        "price_per": _text(_pick(pricing.get("pricePer"), head.get("pricePer"))), "mrp": mrp, "price": price,
        "discount_pct": pct if pct is not None else _num(pricing.get("discountPercentage")), "you_save": saved,
        "offer_active": bool(_pick(pricing.get("offerActive"), head.get("offerActive"))),
        "offer_ends": str(om._day(pricing.get("offerTo")) or "") or None if pricing.get("offerActive") else None,
        "in_stock": _pick(stock.get("inStock"), head.get("inStock")), "stock_label": _text(_pick(stock.get("label"), head.get("availability"))),
        "available_qty": _num(_pick(stock.get("availableQty"), head.get("availableQty"))),
        "rating": _num(_pick(reviews.get("averageRating"), head.get("rating"))),
        "review_count": _pick(reviews.get("reviewCount"), head.get("reviewCount")),
        "short_description": _long(_pick(desc.get("shortDescription"), meta.get("shortDescription")), 300),
        "description": _long(_pick(desc.get("longDescription"), meta.get("longDescription"))),
        "how_to_use": text("usageInstructions", "howToUse"), "dosage": text("dosage"), "when_to_use": text("applicationStage", "whenToUse"),
        "application_method": text("applicationMethod"), "composition": text("composition", "activeIngredientComposition"),
        "problem_solved": text("problemStatement", "problemStatement"), "pests_diseases": text("pestsDiseases"),
        "key_features": text("keyFeatures", "keyFeatures"), "storage": text("storageGuidelines", "storageGuidelines"),
        "region_suitability": text("regionSuitability", "regionSuitability"), "limitations": text("limitations", "limitations"),
        "safety": text("safetyMeasures", "safetyMeasures"), "compatibility": text("compatibility", "compatibility"),
        "approvals": text("regulatoryApprovals", "regulatoryApprovals"), "disclaimer": text("disclaimer", "disclaimer"),
        "sold_by": _text(merchant.get("partnerName")),
        "retailer_count": _pick(rec.get("retailerTotalCount"), len(retailers)),
        "cheapest_retailer": summary.get("cheapest"), "nearest_retailer": summary.get("nearest"), "price_range": summary.get("price_range"),
        "retailers": retailers[:_TOP_RETAILERS],
        "recent_reviews": [_review_brief(r) for r in _rows(reviews.get("items"))],
        "related_products": [{"sku_id": _text(p.get("skuId")), "name": _text(p.get("name")),
                              "price": _money(_pick(p.get("finalPrice"), p.get("sellingPrice"))), "pack_size": _text(p.get("packSizeLabel"))}
                             for p in _rows(rec.get("recommendedProducts"))[:5]],
    }
    rec.clear()
    rec.update({k: v for k, v in fresh.items() if v not in (None, [], "")} | {"retailers": fresh["retailers"]})
    return {"retailers_listed_here": f"only the {_TOP_RETAILERS} closest or cheapest; use list_retailers_selling_product for all"}


# --- retailers ----------------------------------------------------------------------------------------------------
RETAILER_ROW: list[Any] = ["retailer_name", "address", "city", "state", "postal_code", "distance_km", "min_order_qty", "mrp",
                              "price", "discount_pct", "you_save", "gst", "offer_active", "is_cheapest"]
RETAILER_FIELDS: list[Any] = [("retailers", RETAILER_ROW)]


def _retailer(r: dict[str, Any]) -> dict[str, Any]:
    p = r.get("pricing") if isinstance(r.get("pricing"), dict) else {}
    price, mrp = _money(p.get("sellingPrice")), _money(p.get("mrp"))
    saved, pct = _saving(mrp, price)
    return {"retailer_name": _text(r.get("retailerName")), "address": _long(r.get("fullAddress"), 200), "city": _text(r.get("city")),
            "state": _text(r.get("state")), "postal_code": _text(r.get("postalCode")), "distance_km": _num(r.get("distanceKm")),
            "min_order_qty": r.get("minOrderQty"), "mrp": mrp, "price": price,
            "discount_pct": pct if pct is not None else _num(p.get("discountPercentage")), "you_save": saved, "gst": _num(p.get("gst")),
            "offer_active": bool(p.get("offerActive")), "is_cheapest": bool(r.get("lowestPrice"))}


def retailers_enricher(place: str | None, limit: int, max_price: float | None = None):
    """Enrich for /cart/retailers/{sku}: the route lists every retailer, so totals, the cheapest, the nearest and the price range
    are worked out over all of them, then the rows are filtered (place, max price) and cut to `limit`."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        rec = rows[0] if rows and isinstance(rows[0], dict) else None
        listed = rec.get("retailers") if rec else None
        if not isinstance(listed, list):
            return {}
        slim = [_retailer(r) for r in listed if isinstance(r, dict)]
        note: dict[str, Any] = {"retailers_total": len(slim), **retailer_summary(slim)}
        if place:
            needle = place.strip().lower()
            slim = [r for r in slim if needle in " ".join(str(r.get(k) or "") for k in ("city", "state", "postal_code", "address")).lower()]
            note["place_filter"] = place
        if max_price is not None:
            slim = [r for r in slim if r["price"] is not None and r["price"] <= max_price]
            note["max_price_filter"] = max_price
        note["retailers_matching"] = len(slim)
        if slim and (place or max_price is not None):
            note["cheapest_matching"] = min((r for r in slim if r["price"] is not None), key=lambda r: r["price"], default=None)
        note["retailers_with_offer"] = sum(r["offer_active"] for r in slim)
        listed[:] = slim[:limit]
        note["retailers_shown"] = len(listed)
        return {"retailers": note}
    return enrich


# --- categories and crops ------------------------------------------------------------------------------------------
CATEGORY_FIELDS: list[Any] = ["category_id", "name", "type", "description", "gst_pct", "children"]


def _node(n: dict[str, Any], depth: int = 0) -> dict[str, Any]:
    kids = [_node(c, depth + 1) for c in _rows(n.get("children"))] if depth < 6 else []
    out = {"category_id": _text(n.get("category_id")), "name": _text(n.get("name")), "type": _text(n.get("category_type")),
           "description": _long(n.get("description"), 160), "gst_pct": _num(n.get("gst_percentage"))}
    if kids:
        out["children"] = kids
    return out


def _count(nodes: list[dict[str, Any]]) -> int:
    return sum(1 + _count(n.get("children") or []) for n in nodes)


def add_category_figures(rows: list[Any]) -> dict[str, Any]:
    """Slim the category tree in place and say how many categories there are."""
    fresh = [_node(n) for n in rows if isinstance(n, dict)]
    rows[:] = fresh
    return {"categories": {"top_level": [n["name"] for n in fresh], "top_level_count": len(fresh), "all_levels_count": _count(fresh)}}


CROP_FIELDS: list[Any] = ["crop_id", "name", "crop_category", "crop_category_id", "scientific_name", "growing_season", "description"]
CROP_CATEGORY_FIELDS: list[Any] = ["category_id", "name", "crop_count"]


def add_crop_figures(rows: list[Any]) -> dict[str, Any]:
    fresh = [{"crop_id": _text(r.get("cropId")), "name": _text(r.get("cropName")), "crop_category": _text(r.get("cropCategoryName")),
              "crop_category_id": _text(r.get("cropCategoryId")), "scientific_name": _text(r.get("scientificName")),
              "growing_season": _text(r.get("growingSeason")), "description": _long(r.get("description"), 200)}
             for r in rows if isinstance(r, dict)]
    rows[:] = fresh
    seasons: dict[str, int] = {}
    for r in fresh:
        seasons[r["growing_season"] or "Not set"] = seasons.get(r["growing_season"] or "Not set", 0) + 1
    return {"crops": {"on_this_page_by_season": dict(sorted(seasons.items(), key=lambda kv: (-kv[1], kv[0])))}} if fresh else {}


def add_crop_category_figures(rows: list[Any]) -> dict[str, Any]:
    fresh = [{"category_id": _text(r.get("categoryId")), "name": _text(r.get("categoryName")), "crop_count": r.get("cropCount")}
             for r in rows if isinstance(r, dict)]
    rows[:] = fresh
    return {"crop_categories": {"categories": len(fresh), "crops_in_all": sum(int(r["crop_count"] or 0) for r in fresh)}}


# --- reviews ------------------------------------------------------------------------------------------------------
def _review(r: dict[str, Any]) -> dict[str, Any]:
    return {"rating": _num(r.get("rating")), "review_text": _long(r.get("reviewText"), 500), "reviewer": _text(r.get("buyerName")),
            "date": str(om._day(r.get("createdAt")) or "") or None, "has_photos": bool(r.get("photoUrls"))}


def review_figures(reviews: list[dict[str, Any]], average: Any, count: Any, *, stars: int | None = None, with_text: bool = False,
                   skip: int = 0, limit: int = 10) -> dict[str, Any]:
    """The rating answer from every review read: average, count, the 1 to 5 star breakdown with shares, positive and negative
    shares, how many reviews have text or photos, the newest date, and one page of reviews (filtered by stars or text)."""
    slim = [_review(r) for r in reviews]
    rated = [r for r in slim if r["rating"] is not None]
    breakdown = {str(s): sum(round(r["rating"]) == s for r in rated) for s in (5, 4, 3, 2, 1)}
    n = len(rated)
    pct = lambda part: round(part * 100 / n, 1) if n else None  # noqa: E731
    matching = [r for r in slim if (stars is None or (r["rating"] is not None and round(r["rating"]) == stars)) and (not with_text or r["review_text"])]
    return {
        "average_rating": _num(average) if average is not None else (round(sum(r["rating"] for r in rated) / n, 1) if n else None),
        "review_count": count if count is not None else len(slim), "reviews_read": len(slim),
        "rating_breakdown": breakdown, "rating_breakdown_pct": {k: pct(v) for k, v in breakdown.items()},
        "positive_pct": pct(breakdown["5"] + breakdown["4"]), "negative_pct": pct(breakdown["2"] + breakdown["1"]),
        "reviews_with_text": sum(bool(r["review_text"]) for r in slim), "reviews_with_photos": sum(r["has_photos"] for r in slim),
        "latest_review_date": max((r["date"] for r in slim if r["date"]), default=None),
        "filter": {"stars": stars, "with_text": with_text}, "reviews_matching": len(matching), "reviews_shown": len(matching[skip:skip + limit]),
        "reviews": [{k: v for k, v in r.items()} for r in matching[skip:skip + limit]],
    }

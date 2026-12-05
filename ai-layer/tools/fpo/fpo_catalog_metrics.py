"""What the FPO catalog tools return, and the figures worked out for them (catalogue home, filter options, product page, crops).

An FPO is priced differently from a farmer (product_service/router.py, pricing_service.py, b2c_pricing.py):
  * a VERIFIED FPO buys directly from the Partner: the price is the Partner's catalogue price, restated per bulk sales unit
    (for example per tonne) when the product has one, with the per-pack price kept as unit_price; there is no retailer and no dealer;
  * an FPO NOT YET VERIFIED buys from a Dealer: the price, stock and the seller list come from the dealers that stock the product
    (dealer price, bulk unit), so the cards and the product page name a dealer;
  * an FPO never sees retailers or retailer prices, so none of the farmer's retailer figures apply.
The tools work out the cheapest product and the price range of each rail, the cheapest and nearest dealer of a product, the
saving against MRP, and the totals the filter options only give as per-facet counts. Left out on purpose: every id the FPO cannot
use, image and document links, the seller's phone, email and GPS point, partner legal details, the wishlist and cart flags (they
describe the FPO's own shopping state). The full lists, per tool, are in tasks/2026-12-04/fpo-catalog-fpocatalog/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from ..farmer import farmer_catalog_metrics as fcm
from ..farmer.farmer_learn_metrics import plain_text
from ..farmer.farmer_catalog_metrics import _block, _long, _money, _num, _pick, _rows, _saving, _text
from ..partner import order_metrics as om

RAIL_ROWS = 10
BACKEND_RAIL_MAX = 50       # the dashboard route accepts at most 50 per rail
TOP_DEALERS = 5

CARD_FIELDS: list[Any] = [
    "sku_id", "name", "brand", "category", "crop", "target_crops", "partner_name", "description", "pack_size", "price_per", "mrp", "price",
    "unit_price", "discount_pct", "you_save", "offer_active", "featured", "in_stock", "available_qty", "rating", "review_count",
    "dealer_name",
]


def card(c: dict[str, Any]) -> dict[str, Any]:
    """One product card of the dashboard or a related-products shelf, slimmed and with the saving worked out."""
    price = _money(c.get("finalPrice") if c.get("finalPrice") is not None else c.get("sellingPrice"))
    mrp = _money(c.get("standardPrice"))
    saved, pct = _saving(mrp, price)
    return {
        "sku_id": _text(c.get("skuId")), "name": _text(c.get("name")), "brand": _text(c.get("brandName")),
        "category": _text(c.get("categoryName")), "crop": _text(c.get("cropName")), "target_crops": _text(c.get("targetCrops")),
        "partner_name": _text(c.get("partnerName")), "description": _long(c.get("shortDescription"), 200),
        "pack_size": _text(c.get("packSizeLabel")), "price_per": _text(c.get("pricePer")), "mrp": mrp, "price": price,
        "unit_price": _money(c.get("unitPrice")), "discount_pct": pct if pct is not None else _num(c.get("discountPercentage")),
        "you_save": saved, "offer_active": bool(c.get("offerActive")), "featured": bool(c.get("featureProducts")),
        "in_stock": c.get("inStock") if isinstance(c.get("inStock"), bool) else None, "available_qty": _num(c.get("availableQty")),
        "rating": _num(c.get("rating")), "review_count": c.get("reviewCount") if isinstance(c.get("reviewCount"), int) else None,
        "dealer_name": _text(c.get("dealerName")),
    }


def rail_figures(cards: list[dict[str, Any]], shown: int) -> dict[str, Any]:
    """Counts and prices over every card read for one rail (the rows kept are the first `shown`)."""
    priced = [c for c in cards if c["price"] is not None]
    out: dict[str, Any] = {"products": len(cards), "shown": min(shown, len(cards)),
                           "may_be_more": len(cards) >= BACKEND_RAIL_MAX}
    if priced:
        low = min(priced, key=lambda c: (c["price"], c["name"] or ""))
        out["cheapest"] = {k: low[k] for k in ("name", "pack_size", "price_per", "price")}
        out["price_range"] = {"lowest": low["price"], "highest": max(c["price"] for c in priced)}
    out["with_offer"] = sum(c["offer_active"] for c in cards)
    discounts = [c["discount_pct"] for c in cards if c["discount_pct"] is not None]
    out["best_discount_pct"] = max(discounts) if discounts else None
    out["in_stock"] = sum(c["in_stock"] is True for c in cards)
    out["out_of_stock"] = sum(c["in_stock"] is False for c in cards)
    return out


# --- catalogue home -------------------------------------------------------------------------------------------------
HOME_FIELDS: list[Any] = [
    ("best_sellers", CARD_FIELDS), ("todays_offers", CARD_FIELDS), ("recommended", CARD_FIELDS), ("recently_viewed", CARD_FIELDS),
    ("growth_promoters", CARD_FIELDS), ("categories", ["category_id", "name", "type"]),
    ("crops", ["crop_id", "name"]), ("suppliers", ["partner_id", "name", "partner_code", "discount_pct"]),
    "catalogue_summary",
]
_RAILS = (("best_sellers", "bestSellers"), ("todays_offers", "todayOffers"), ("recommended", "recommendedProducts"),
          ("recently_viewed", "recentlyViewed"), ("growth_promoters", "growthPromoters"))


def home_enricher(rail_rows: int, category: str | None = None):
    """Rebuild the dashboard payload as slim rails, with per-rail figures in `catalogue_summary` and the notes in the tool note."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        rec = rows[0] if rows and isinstance(rows[0], dict) else None
        if rec is None:
            return {}
        fresh: dict[str, Any] = {}
        summary: dict[str, Any] = {}
        sellers: set[str] = set()
        for out_key, src_key in _RAILS:
            cards = [card(c) for c in _rows(rec.get(src_key))]
            sellers.update(c["dealer_name"] for c in cards if c["dealer_name"])
            fresh[out_key] = cards[:rail_rows]
            summary[out_key] = rail_figures(cards, rail_rows)
        cats = [{"category_id": _text(c.get("categoryId")), "name": _text(c.get("categoryName")), "type": _text(c.get("categoryType"))}
                for c in _rows(rec.get("categories"))]
        crops = [{"crop_id": _text(c.get("cropId")), "name": _text(c.get("cropName"))} for c in _rows(rec.get("crops"))]
        parts = [{"partner_id": _text(p.get("parentId")), "name": _text(p.get("name")), "partner_code": _text(p.get("partnerCode")),
                  "discount_pct": _num(p.get("discountPercentage"))} for p in _rows(rec.get("partners"))]
        fresh.update(categories=cats, crops=crops, suppliers=parts)
        all_cards = {c["sku_id"]: c for out_key, _ in _RAILS for c in fresh[out_key] if c["sku_id"]}
        summary["lists"] = {"categories": len(cats), "crops": len(crops), "suppliers": len(parts),
                            "may_be_more": max(len(cats), len(crops), len(parts)) >= BACKEND_RAIL_MAX}
        summary["buying_from"] = ("Dealer (the FPO is not verified yet: price and stock are the dealer's)" if sellers
                                  else "Partner (price is the Partner's catalogue price, per bulk unit where the product has one)")
        summary["distinct_products_shown"] = len(all_cards)
        fresh["catalogue_summary"] = summary
        rec.clear()
        rec.update(fresh)
        return {"home": {"rows_per_rail": f"first {rail_rows} of each rail are listed; catalogue_summary counts every card the backend "
                                          f"sent (at most {BACKEND_RAIL_MAX} per rail)"}}
    return enrich


# --- filter options --------------------------------------------------------------------------------------------------
FILTER_FIELDS: list[Any] = [
    ("categories", ["category_id", "name", "products"]), ("crops", ["crop_id", "name", "products"]),
    ("brands", ["brand_id", "name", "products"]), ("suppliers", ["partner_id", "name", "products"]),
    "price_range", "totals",
]


def add_filter_figures(rows: list[Any]) -> dict[str, Any]:
    """Rename the four facets, keep the price range, and add the totals the backend leaves to the reader: products in the catalogue
    (a product has one category, so the category counts add up to it), how many facets there are, the biggest of each."""
    rec = rows[0] if rows and isinstance(rows[0], dict) else None
    if rec is None:
        return {}

    def facet(key: str, id_key: str, name_key: str, out_id: str) -> list[dict[str, Any]]:
        got = [{out_id: _text(r.get(id_key)), "name": _text(r.get(name_key)), "products": r.get("count") if isinstance(r.get("count"), int) else None}
               for r in _rows(rec.get(key))]
        return sorted(got, key=lambda r: (-(r["products"] or 0), r["name"] or ""))

    cats = facet("categories", "categoryId", "categoryName", "category_id")
    crops = facet("crops", "cropId", "cropName", "crop_id")
    brands = facet("brands", "brandId", "brandName", "brand_id")
    suppliers = facet("partners", "partnerId", "partnerName", "partner_id")
    price = rec.get("priceRange") if isinstance(rec.get("priceRange"), dict) else {}
    top = lambda rows_: (rows_[0]["name"] if rows_ else None)  # noqa: E731
    fresh = {
        "categories": cats, "crops": crops, "brands": brands, "suppliers": suppliers,
        "price_range": {"lowest": _money(price.get("min")), "highest": _money(price.get("max")),
                        "note": "the catalogue price per pack; the home and product page quote bulk-unit prices for products that have one"},
        "totals": {"products": sum(r["products"] or 0 for r in cats), "categories": len(cats), "crops": len(crops), "brands": len(brands),
                   "suppliers": len(suppliers), "biggest_category": top(cats), "biggest_brand": top(brands), "biggest_crop": top(crops)},
    }
    rec.clear()
    rec.update(fresh)
    return {}


# --- product page ----------------------------------------------------------------------------------------------------
DETAIL_FIELDS: list[Any] = [
    "sku_id", "name", "brand", "category", "crop", "target_crops", "sold_by", "buying_from", "pack_size", "price_per", "mrp", "price",
    "unit_price", "pack_price_label", "discount_pct", "you_save", "offer_active", "offer_ends", "bulk", "in_stock", "stock_label",
    "available_qty", "rating", "review_count", "short_description", "description", "how_to_use", "dosage", "when_to_use",
    "application_method", "composition", "problem_solved", "pests_diseases", "key_features", "storage", "region_suitability",
    "limitations", "safety", "compatibility", "approvals", "disclaimer", "dealer_count", "cheapest_dealer", "nearest_dealer",
    "price_range",
    ("dealers", ["dealer_name", "city", "state", "distance_km", "min_order_qty", "in_stock", "available_qty", "price", "mrp", "discount_pct",
                 "is_cheapest"]),
    ("recent_reviews", ["rating", "review_text", "reviewer", "date"]),
    ("related_products", ["sku_id", "name", "price", "price_per", "pack_size"]),
]
BULK_FIELDS = ("applicable", "reason", "sales_unit", "pack_unit", "pack_to_bulk_ratio", "bulk_price", "bulk_mrp", "price_per", "gst_pct")


def _bulk(b: dict[str, Any]) -> dict[str, Any] | None:
    if not b:
        return None
    sales, content = b.get("salesUom") if isinstance(b.get("salesUom"), dict) else {}, b.get("contentUom") if isinstance(b.get("contentUom"), dict) else {}
    return {"applicable": bool(b.get("applicable")), "reason": _text(b.get("reason")), "sales_unit": _text(sales.get("uomName")),
            "pack_unit": _text(content.get("uomName")), "pack_to_bulk_ratio": _num(b.get("conversionFactor")),
            "bulk_price": _money(b.get("bulkPrice")), "bulk_mrp": _money(b.get("bulkMrp")), "price_per": _text(b.get("pricePer")),
            "gst_pct": _num(b.get("gstPercentage"))}


def _dealer(d: dict[str, Any]) -> dict[str, Any]:
    p = d.get("pricing") if isinstance(d.get("pricing"), dict) else {}
    price, mrp = _money(p.get("sellingPrice")), _money(p.get("mrp"))
    saved, pct = _saving(mrp, price)
    return {"dealer_name": _text(d.get("dealerName")), "city": _text(d.get("city")), "state": _text(d.get("state")),
            "distance_km": _num(d.get("distanceKm")), "min_order_qty": d.get("minOrderQty"),
            "in_stock": d.get("inStock") if isinstance(d.get("inStock"), bool) else None, "available_qty": _num(d.get("availableQty")),
            "price": price, "mrp": mrp, "discount_pct": pct if pct is not None else _num(p.get("discountPercentage")),
            "is_cheapest": bool(d.get("lowestPrice"))}


def dealer_summary(dealers: list[dict[str, Any]]) -> dict[str, Any]:
    priced = [d for d in dealers if d["price"] is not None]
    out: dict[str, Any] = {}
    if priced:
        low = min(priced, key=lambda d: (d["price"], d["dealer_name"] or ""))
        high = max(d["price"] for d in priced)
        out["cheapest"] = {k: low[k] for k in ("dealer_name", "city", "price", "mrp", "distance_km")}
        out["price_range"] = {"lowest": low["price"], "highest": high, "spread": round(high - low["price"], 2)}
    near = [d for d in dealers if d["distance_km"] is not None]
    if near:
        n = min(near, key=lambda d: (d["distance_km"], d["dealer_name"] or ""))
        out["nearest"] = {k: n[k] for k in ("dealer_name", "city", "price", "distance_km")}
    return out


def add_product_detail_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild the nested mobile product payload as one flat, readable record, in place."""
    rec = rows[0] if rows and isinstance(rows[0], dict) else None
    if rec is None:
        return {}
    meta, head, pricing = _block(rec, "meta"), _block(rec, "productHeader"), _block(rec, "pricing")
    stock, reviews = _block(rec, "availability"), _block(rec, "reviews")
    desc, tax, merchant = _block(rec, "description"), _block(rec, "taxonomy"), _block(rec, "merchant")
    price = _money(_pick(pricing.get("finalPrice"), head.get("finalPrice"), pricing.get("sellingPrice"), head.get("sellingPrice")))
    mrp = _money(_pick(pricing.get("standardPrice"), head.get("standardPrice")))
    saved, pct = _saving(mrp, price)
    dealers = [_dealer(d) for d in _rows(rec.get("dealers"))]
    summary = dealer_summary(dealers)
    sections = {s.get("key"): s.get("value") for s in _rows(rec.get("accordionSections"))}
    unit_price = _money(_pick(pricing.get("unitPrice"), head.get("unitPrice")))
    pack_label = None
    if unit_price is not None:
        pack_label = f"Rs {unit_price:g} per {_text(_pick(tax.get('uomName'), meta.get('uomName'))) or 'pack'} pack"

    def text(name_meta: str, section: str | None = None) -> str | None:
        return plain_text(_pick(meta.get(name_meta), sections.get(section) if section else None), 600)[0]

    fresh = {
        "sku_id": _text(head.get("skuId")), "name": _text(head.get("name")), "brand": _text(_block(rec, "brand").get("brandName")),
        "category": _text(_pick(tax.get("categoryName"), meta.get("categoryName"))), "crop": _text(_pick(tax.get("cropName"), meta.get("cropName"))),
        "target_crops": _text(meta.get("targetCrops")), "sold_by": _text(merchant.get("partnerName")),
        "buying_from": "Dealer" if dealers or _pick(head.get("dealerId"), pricing.get("dealerId")) else "Partner",
        "pack_size": _text(_pick(tax.get("packSizeLabel"), meta.get("packSizeLabel"))),
        "price_per": _text(_pick(pricing.get("priceUomName"), head.get("priceUomName"), pricing.get("pricePer"), head.get("pricePer"))),
        "mrp": mrp, "price": price, "unit_price": unit_price, "pack_price_label": pack_label,
        "discount_pct": pct if pct is not None else _num(pricing.get("discountPercentage")), "you_save": saved,
        "offer_active": bool(_pick(pricing.get("offerActive"), head.get("offerActive"))),
        "offer_ends": str(om._day(pricing.get("offerTo")) or "") or None if pricing.get("offerActive") else None,
        "bulk": _bulk(rec.get("bulkPricing") if isinstance(rec.get("bulkPricing"), dict) else {}),
        "in_stock": _pick(stock.get("inStock"), head.get("inStock")), "stock_label": _text(_pick(stock.get("label"), head.get("availability"))),
        "available_qty": _num(_pick(stock.get("availableQty"), head.get("availableQty"))),
        "rating": _num(_pick(reviews.get("averageRating"), head.get("rating"))),
        "review_count": _pick(reviews.get("reviewCount"), head.get("reviewCount")),
        "short_description": plain_text(_pick(desc.get("shortDescription"), meta.get("shortDescription")), 300)[0],
        "description": plain_text(_pick(desc.get("longDescription"), meta.get("longDescription")), fcm.TEXT_LIMIT)[0],
        "how_to_use": text("usageInstructions", "howToUse"), "dosage": text("dosage"), "when_to_use": text("applicationStage", "whenToUse"),
        "application_method": text("applicationMethod"), "composition": text("composition", "activeIngredientComposition"),
        "problem_solved": text("problemStatement", "problemStatement"), "pests_diseases": text("pestsDiseases"),
        "key_features": text("keyFeatures", "keyFeatures"), "storage": text("storageGuidelines", "storageGuidelines"),
        "region_suitability": text("regionSuitability", "regionSuitability"), "limitations": text("limitations", "limitations"),
        "safety": text("safetyMeasures", "safetyMeasures"), "compatibility": text("compatibility", "compatibility"),
        "approvals": text("regulatoryApprovals", "regulatoryApprovals"), "disclaimer": text("disclaimer", "disclaimer"),
        "dealer_count": _pick(rec.get("dealerTotalCount"), len(dealers)) if dealers else None,
        "cheapest_dealer": summary.get("cheapest"), "nearest_dealer": summary.get("nearest"), "price_range": summary.get("price_range"),
        "dealers": dealers[:TOP_DEALERS],
        "recent_reviews": [fcm._review_brief(r) for r in _rows(reviews.get("items"))],
        "related_products": [{"sku_id": _text(p.get("skuId")), "name": _text(p.get("name")),
                              "price": _money(_pick(p.get("finalPrice"), p.get("sellingPrice"))), "price_per": _text(p.get("pricePer")),
                              "pack_size": _text(p.get("packSizeLabel"))} for p in _rows(rec.get("recommendedProducts"))[:5]],
    }
    rec.clear()
    rec.update({k: v for k, v in fresh.items() if v not in (None, [], "")})
    return {"dealers_listed_here": f"only the {TOP_DEALERS} nearest or cheapest dealers (dealer_count is the real number)"} if dealers else {}

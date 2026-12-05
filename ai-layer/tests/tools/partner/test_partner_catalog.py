"""The partner catalog tools (PRT003): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import catalog as F
from tests.helpers import CTX, invoke
from tools.partner.catalog import metrics as M
from tools.partner.orders import metrics as order_metrics

P = {p["name"]: p for p in F.ALL_PRODUCTS}
SKU = lambda name: P[name]["sku_id"]


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def wrapped(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, wrapped), seen


def names(out):
    return [r["name"] for r in out["data"]]


def by_name(out):
    return {r["name"]: r for r in out["data"]}


# =================================== get_catalog_stats ===================================
def test_stats_keep_the_backend_counts_and_add_published_archived_and_shares():
    d = run("get_catalog_stats")["data"]
    assert (d["total"], d["active"], d["inactive"], d["seasonal_count"]) == (14, 13, 1, 4)
    assert (d["published"], d["unpublished"], d["archived"]) == (12, 2, 2)
    assert (d["active_pct"], d["inactive_pct"], d["seasonal_pct"]) == (92.9, 7.1, 28.6)


def test_stats_still_answer_when_the_extra_counts_cannot_be_read():
    def handler(request):
        return F.backend(request) if request.url.path.endswith("/stats") else httpx.Response(500, json={"detail": "boom"})

    out = run("get_catalog_stats", handler=handler)
    assert out["ok"] is True and out["data"]["total"] == 14 and "published" not in out["data"] and "not here" in out["note"]["split"]


# =================================== list_catalog_products ===================================
def test_list_keeps_28_fields_adds_10_and_drops_the_rest():
    out = run("list_catalog_products")
    row = by_name(out)["Urea 50kg"]
    assert set(row) == set(M.PRODUCT_LIST_KEPT) | set(M.PRODUCT_FLAG_FIELDS)
    for gone in ("image_url", "brand_id", "parent_id", "catalog_source", "sap_material_code", "featuredProduct", "offerPercentage", "smartFarming",
                 "long_description", "document_urls", "video_urls", "pricing_metadata", "actual_weight", "share_percentage", "brand_auth_document_url"):
        assert gone not in row, gone


def test_list_is_newest_first_and_asks_for_25_rows_by_default():
    out, seen = recorded("list_catalog_products")
    assert names(out)[:3] == ["Bio Fertiliser", "Neem Oil 1L", "Sprayer Pump"] and out["note"]["rows_total"] == 14
    products_call = [r for r in seen if r.url.path.rstrip("/").endswith("/partner/products")][0]
    assert products_call.url.params["limit"] == "25"


def test_list_gives_the_category_names_the_backend_leaves_out():
    rows = by_name(run("list_catalog_products"))
    assert (rows["Urea 50kg"]["category"], rows["Urea 50kg"]["subcategory"], rows["Urea 50kg"]["child_category"]) == ("Fertilisers", "Urea", "Neem Coated Urea")
    assert (rows["Sprayer Pump"]["category"], rows["Sprayer Pump"]["subcategory"]) == (None, None)
    assert rows["Urea 50kg"]["category_id"] == "CAT0001"


def test_list_works_out_prices_stock_offers_and_what_needs_attention():
    rows = by_name(run("list_catalog_products"))
    assert (rows["Urea 50kg"]["mrp_discount_pct"], rows["Urea 50kg"]["is_on_offer"], rows["Urea 50kg"]["attention"], rows["Urea 50kg"]["days_since_added"]) == (10.0, True, [], 11)
    assert rows["Urea 5kg"]["attention"] == ["low stock"] and rows["DAP 50kg"]["attention"] == ["out of stock"] and rows["DAP 50kg"]["mrp_discount_pct"] == 11.1
    assert rows["Neem Oil 1L"]["attention"] == ["no image"] and rows["Neem Oil 1L"]["has_image"] is False
    imid = rows["Imidacloprid 100ml"]
    assert (imid["has_price"], imid["mrp_discount_pct"], imid["attention"]) == (False, None, ["no price", "not published"])
    cotton = rows["Cotton Hybrid Seeds"]
    assert (cotton["selling_above_mrp"], cotton["mrp_discount_pct"], cotton["attention"]) == (True, -6.2, ["selling price above MRP"])
    assert rows["Zinc Sulphate"]["attention"] == ["inactive"]                       # inactive, so not also "not published"
    assert rows["Fungicide X"]["is_on_offer"] is False                               # the offer window ended in October
    assert rows["Paddy Seeds"]["stock_quantity"] is None and rows["Paddy Seeds"]["attention"] == []     # no stock figure is not out of stock
    assert rows["Sprayer Pump"]["attention"] == ["no HSN code", "no GST"]               # exactly 10 units is not low stock
    assert rows["Bio Fertiliser"]["attention"] == ["above ceiling price"]                # selling 200, ceiling 190


def test_list_page_totals():
    t = run("list_catalog_products")["note"]["page_totals"]
    assert t == {"scope": t["scope"], "products": 14, "published": 12, "active": 13, "out_of_stock": 2, "low_stock": 2, "no_price": 1,
                 "no_image": 1, "on_offer": 1, "needing_attention": 10} and "this page" in t["scope"]


def test_list_sort_search_and_paging_go_to_the_backend():
    out = run("list_catalog_products", {"sort_by": "selling_price", "sort_dir": "asc", "limit": 3})
    assert names(out) == ["Urea 5kg", "Seed Tray", "Zinc Sulphate"]
    assert names(run("list_catalog_products", {"search": "PRD0003"})) == ["DAP 50kg"]
    assert run("list_catalog_products", {"search": "SKU0003"})["data"] == []          # the item code is not searched (CT2)
    assert names(run("list_catalog_products", {"skip": 12, "limit": 5})) == ["Zinc Sulphate", "Maize Seeds"]
    assert run("list_catalog_products", {"archived": True})["note"]["rows_total"] == 2
    out, seen = recorded("list_catalog_products", {"category_id": "CAT0004", "is_published": False, "is_active": True})
    assert names(out) == ["Imidacloprid 100ml"]
    q = [r for r in seen if r.url.path.rstrip("/").endswith("/partner/products")][0].url.params
    assert (q["category_id"], q["is_published"], q["is_active"]) == ("CAT0004", "false", "true")


def test_list_brand_stock_and_issue_filters_read_every_product_and_give_an_exact_total():
    brand = run("list_catalog_products", {"brand": "agri", "limit": 100})
    assert sorted(names(brand)) == ["Cotton Hybrid Seeds", "Maize Seeds", "Seed Tray", "Urea 50kg", "Urea 5kg"] and brand["note"]["rows_total"] == 5
    assert brand["note"]["scan"] == {"orders_read": 14, "orders_matching": 14, "complete": True}
    assert sorted(names(run("list_catalog_products", {"stock": "out_of_stock"}))) == ["DAP 50kg", "Herbicide Y"]
    assert sorted(names(run("list_catalog_products", {"stock": "low"}))) == ["Maize Seeds", "Urea 5kg"]
    assert names(run("list_catalog_products", {"issue": "no_price"})) == ["Imidacloprid 100ml"]
    assert names(run("list_catalog_products", {"issue": "on_offer"})) == ["Urea 50kg"]
    assert names(run("list_catalog_products", {"issue": "selling_above_mrp"})) == ["Cotton Hybrid Seeds"]
    assert names(run("list_catalog_products", {"issue": "not_published"})) == ["Imidacloprid 100ml"]
    assert names(run("list_catalog_products", {"issue": "no_image"})) == ["Neem Oil 1L"]
    assert names(run("list_catalog_products", {"brand": "greenleaf", "stock": "out_of_stock"})) == ["DAP 50kg"]
    page = run("list_catalog_products", {"brand": "agri", "skip": 4, "limit": 3})
    assert len(page["data"]) == 1 and page["note"]["rows_total"] == 5


def test_list_still_answers_without_category_names_when_the_categories_cannot_be_read():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if "/categories" in request.url.path else F.backend(request)

    row = by_name(run("list_catalog_products", handler=handler))["Urea 50kg"]
    assert row["category"] is None and row["category_id"] == "CAT0001"


# =================================== get_catalog_product ===================================
def test_detail_keeps_the_descriptions_and_drops_links_aliases_and_dimensions():
    d = run("get_catalog_product", {"sku_id": SKU("Urea 50kg")})["data"]
    assert d["dosage"] == "50 kg per acre" and d["composition"] == "46% N" and d["short_description"].startswith("Urea 50kg")
    for gone in ("image_url", "image_urls", "video_urls", "document_url", "brand_auth_document_url", "featuredProduct", "offerFrom", "smartFarming",
                 "feature_order", "offer_percentage", "length", "breadth", "actual_weight", "parent_id", "sap_material_code", "status_id", "pack_size_id",
                 "pricing_metadata", "share_percentage", "farmer_address", "crop_id"):
        assert gone not in d, gone
    assert set(d) == set(M.PRODUCT_DETAIL_KEPT) | set(M.PRODUCT_FLAG_FIELDS) | {"seasonal_availability", "seasonal_windows", "active_seasonal_price", "next_offer_start"}


def test_detail_seasonal_windows_and_figures():
    d = run("get_catalog_product", {"sku_id": SKU("Urea 50kg")})["data"]
    assert d["seasonal_availability"] == [{"seasonal_price": 250.0, "start_date": "2026-11-25", "end_date": "2026-12-10", "festival": "Rabi sowing", "states": ["Telangana"]}]
    assert (d["seasonal_windows"], d["active_seasonal_price"], d["next_offer_start"]) == (1, 250.0, None)
    assert (d["category"], d["mrp_discount_pct"], d["is_on_offer"]) == ("Fertilisers", 10.0, True)
    later = run("get_catalog_product", {"sku_id": SKU("Neem Oil 1L")})["data"]
    assert (later["active_seasonal_price"], later["next_offer_start"], later["attention"]) == (None, "2026-12-15", ["no image"])
    none = run("get_catalog_product", {"sku_id": SKU("Urea 5kg")})["data"]
    assert (none["seasonal_windows"], none["seasonal_availability"]) == (0, [])


def test_detail_of_an_unknown_product_is_a_clear_error():
    out = run("get_catalog_product", {"sku_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== list_seasonal_offers ===================================
def test_offers_keep_16_fields_and_drop_the_image_and_season_id():
    rows = run("list_seasonal_offers")["data"]
    assert [r["name"] for r in rows] == ["Neem Oil 1L", "Urea 50kg", "Maize Seeds", "Cotton Hybrid Seeds"]
    assert set(rows[0]) == {f for f in M.PARTNER_SEASONAL_OFFER_FIELDS}
    assert "image_url" not in rows[0] and "season_id" not in rows[0]


def test_offers_figures():
    rows = by_name(run("list_seasonal_offers"))
    neem, urea, maize, cotton = rows["Neem Oil 1L"], rows["Urea 50kg"], rows["Maize Seeds"], rows["Cotton Hybrid Seeds"]
    assert (neem["status_today"], neem["days_to_start"], neem["days_left"], neem["seasonal_discount_pct"], neem["seasonal_vs_mrp_pct"]) == ("upcoming", 14, None, 11.1, 20.0)
    assert (urea["status_today"], urea["days_left"], urea["seasonal_discount_pct"], urea["seasonal_vs_mrp_pct"]) == ("active", 9, 7.4, 16.7)
    assert (maize["status_today"], maize["days_left"], maize["seasonal_discount_pct"], maize["states"]) == ("active", 30, 5.0, ["Telangana", "Maharashtra"])
    assert (cotton["status_today"], cotton["days_left"], cotton["days_to_start"]) == ("expired", None, None)
    assert (urea["category"], urea["child_category"]) == ("Fertilisers", "Neem Coated Urea")


def test_offers_page_totals_and_the_status_filter_reads_every_offer():
    out = run("list_seasonal_offers")
    t = out["note"]["page_totals"]
    assert t["offers"] == 4 and t["by_status"] == {"upcoming": 1, "active": 2, "expired": 1} and abs(t["avg_seasonal_discount_pct"] - 10.3) < 0.06
    active = run("list_seasonal_offers", {"status": "active"})
    assert sorted(names(active)) == ["Maize Seeds", "Urea 50kg"] and active["note"]["rows_total"] == 2 and active["note"]["scan"]["complete"] is True
    assert names(run("list_seasonal_offers", {"status": "expired"})) == ["Cotton Hybrid Seeds"]
    assert names(run("list_seasonal_offers", {"search": "seed"})) == ["Maize Seeds", "Cotton Hybrid Seeds"]


# =================================== list_categories ===================================
def test_categories_keep_9_fields_add_4_and_warn_the_count_is_platform_wide():
    out = run("list_categories")
    rows = {r["name"]: r for r in out["data"]}
    assert len(rows) == 8 and out["note"]["rows_total"] == 8
    assert set(rows["Seeds"]) == set(M.PARTNER_CATEGORY_FIELDS)
    assert "description" not in rows["Seeds"] and "category_image" not in rows["Seeds"]
    assert "every product on the platform" in out["note"]["product_count"]
    assert rows["Seeds"]["product_count"] == 300                                   # the platform's count, not the partner's 4


def test_categories_level_path_and_parent():
    rows = {r["name"]: r for r in run("list_categories")["data"]}
    neem = rows["Neem Coated Urea"]
    assert (neem["level"], neem["path"], neem["parent_name"]) == ("child category", "Fertilisers > Urea > Neem Coated Urea", "Urea")
    assert (rows["Urea"]["level"], rows["Urea"]["path"]) == ("sub-category", "Fertilisers > Urea")
    assert (rows["Seeds"]["level"], rows["Seeds"]["parent_name"], rows["Hybrid Seeds"]["days_since_created"]) == ("category", None, 11)
    t = run("list_categories")["note"]["page_totals"]
    assert t["by_level"] == {"category": 4, "sub-category": 3, "child category": 1} and t["active"] == 7


def test_categories_filters_and_sort_go_to_the_backend():
    assert [r["name"] for r in run("list_categories", {"only_roots": True})["data"]] == ["Fertilisers", "Old Seeds", "Pesticides", "Seeds"]
    assert [r["name"] for r in run("list_categories", {"status": "inactive"})["data"]] == ["Old Seeds"]
    assert [r["name"] for r in run("list_categories", {"created_from": "2026-01-01"})["data"]] == ["Hybrid Seeds", "Seeds"]
    assert [r["name"] for r in run("list_categories", {"sort_by": "name", "sort_order": "desc", "limit": 2})["data"]] == ["Urea", "Seeds"]
    _, seen = recorded("list_categories", {"search": "seed"})
    listing = [r for r in seen if r.url.params.get("search")][0]
    assert listing.url.params["limit"] == "25"


# =================================== get_category_tree ===================================
def test_tree_is_one_flat_list_with_levels_paths_and_counts():
    out = run("get_category_tree")
    rows = {r["name"]: r for r in out["data"]}
    assert [r["name"] for r in out["data"]] == ["Fertilisers", "Urea", "Neem Coated Urea", "Pesticides", "Insecticides", "Seeds", "Hybrid Seeds"]
    assert out["note"]["rows_total"] == 7 and "Old Seeds" not in rows                   # the backend tree drops inactive categories
    assert (rows["Fertilisers"]["children_count"], rows["Fertilisers"]["descendants_count"], rows["Fertilisers"]["is_leaf"]) == (1, 2, False)
    assert (rows["Neem Coated Urea"]["level"], rows["Neem Coated Urea"]["path"], rows["Neem Coated Urea"]["is_leaf"]) == ("child category", "Fertilisers > Urea > Neem Coated Urea", True)
    for gone in ("description", "category_image", "created_date", "sub_category_count", "product_count"):
        assert gone not in rows["Seeds"], gone
    assert out["note"]["roots"] == 3


def test_tree_for_one_category_or_a_name():
    sub = run("get_category_tree", {"category_id": "CAT0002"})
    assert [r["name"] for r in sub["data"]] == ["Urea", "Neem Coated Urea"]
    assert [r["path"] for r in run("get_category_tree", {"search": "seeds"})["data"]] == ["Seeds", "Seeds > Hybrid Seeds"]
    assert [r["name"] for r in run("get_category_tree", {"skip": 5, "limit": 5})["data"]] == ["Seeds", "Hybrid Seeds"]


# =================================== list_brands ===================================
def test_brands_keep_6_fields_and_count_the_partners_own_products():
    out = run("list_brands")
    rows = by_name(out)
    assert set(rows["AgriGold"]) == set(M.PARTNER_BRAND_FIELDS)
    for gone in ("partner_id", "image_url", "is_deleted", "updated_at"):
        assert gone not in rows["AgriGold"], gone
    assert (rows["AgriGold"]["product_count"], rows["AgriGold"]["published_count"]) == (5, 5)
    assert (rows["GreenLeaf"]["product_count"], rows["GreenLeaf"]["published_count"]) == (4, 3)
    assert (rows["Kisan Pro"]["product_count"], rows["Kisan Pro"]["published_count"]) == (4, 3)
    assert (rows["Unused Brand"]["product_count"], rows["Unused Brand"]["has_products"]) == (0, False)
    assert out["note"]["page_totals"] == {"scope": out["note"]["page_totals"]["scope"], "brands": 4, "active": 4, "without_products": 1}


def test_brands_search_and_the_default_page():
    out, seen = recorded("list_brands", {"search": "green"})
    assert names(out) == ["GreenLeaf"]
    assert [r for r in seen if r.url.path.rstrip("/").endswith("/brands")][0].url.params["limit"] == "25"


def test_brands_without_the_catalog_have_empty_counts_not_zero():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if "/partner/products" in request.url.path else F.backend(request)

    row = by_name(run("list_brands", handler=handler))["AgriGold"]
    assert (row["product_count"], row["published_count"], row["has_products"]) == (None, None, None)


# =================================== get_catalog_totals ===================================
def test_totals_counts_and_pricing():
    d = run("get_catalog_totals")["data"]
    assert d["products"] == {"count": 14, "active": 13, "inactive": 1, "published": 12, "unpublished": 2, "featured": 1, "on_offer": 1, "needing_attention": 10}
    p = d["pricing"]
    assert (p["with_price"], p["no_price"], p["avg_mrp"], p["avg_selling_price"], p["avg_discount_pct"]) == (13, 1, 515.38, 473.31, 8.1)
    assert (p["selling_above_mrp"], p["selling_above_ceiling"]) == (1, 1)
    assert p["cheapest"] == {"name": "Urea 5kg", "selling_price": 38.0} and p["dearest"] == {"name": "DAP 50kg", "selling_price": 1200.0}


def test_totals_stock_and_data_quality():
    d = run("get_catalog_totals")["data"]
    assert d["stock"] == {"units_on_hand": 864.0, "out_of_stock": 2, "low_stock": 2, "healthy": 9, "no_stock_figure": 1}
    assert d["data_quality"] == {"no_image": 1, "no_hsn_code": 1, "no_gst": 1}


def test_totals_by_category_brand_and_type_use_names():
    d = run("get_catalog_totals")["data"]
    assert [(c["name"], c["products"]) for c in d["by_category"]] == [("Fertilisers", 5), ("Pesticides", 4), ("Seeds", 4), ("Not set", 1)]
    assert d["by_category"][0] == {"name": "Fertilisers", "products": 5, "published": 4, "out_of_stock": 1, "avg_discount_pct": 8.4}
    assert [(b["name"], b["products"]) for b in d["by_brand"]] == [("AgriGold", 5), ("GreenLeaf", 4), ("Kisan Pro", 4), ("Not set", 1)]
    assert {t["name"]: t["products"] for t in d["by_product_type"]} == {"Fertiliser": 5, "Pesticide": 4, "Seed": 3, "Equipment": 2}


def test_totals_recent_and_attention():
    d = run("get_catalog_totals")["data"]
    assert d["recent"]["days"] == 30 and d["recent"]["added"] == 7 and d["recent"]["updated"] == 7
    assert [n["name"] for n in d["recent"]["newest"]] == ["Bio Fertiliser", "Neem Oil 1L", "Sprayer Pump", "Urea 50kg", "Fungicide X"]
    assert d["attention"] == {
        "no price": {"count": 1, "examples": ["Imidacloprid 100ml"]}, "selling price above MRP": {"count": 1, "examples": ["Cotton Hybrid Seeds"]},
        "above ceiling price": {"count": 1, "examples": ["Bio Fertiliser"]}, "no image": {"count": 1, "examples": ["Neem Oil 1L"]},
        "no HSN code": {"count": 1, "examples": ["Sprayer Pump"]}, "no GST": {"count": 1, "examples": ["Sprayer Pump"]}, "out of stock": {"count": 2, "examples": ["Herbicide Y", "DAP 50kg"]},
        "low stock": {"count": 2, "examples": ["Urea 5kg", "Maize Seeds"]}, "not published": {"count": 1, "examples": ["Imidacloprid 100ml"]},
        "inactive": {"count": 1, "examples": ["Zinc Sulphate"]}}


def test_totals_filters():
    pest = run("get_catalog_totals", {"category_id": "CAT0004"})["data"]
    assert pest["products"]["count"] == 4 and pest["scope"] == {"category_id": "CAT0004"}
    assert run("get_catalog_totals", {"is_published": False})["data"]["products"]["count"] == 2
    archived = run("get_catalog_totals", {"archived": True})["data"]
    assert archived["products"]["count"] == 2 and archived["products"]["inactive"] == 2
    recent = run("get_catalog_totals", {"added_from": "2026-11-15"})["data"]
    assert recent["products"]["count"] == 5 and recent["scope"] == {"added_from": "2026-11-15"}
    assert run("get_catalog_totals", {"added_to": "2026-06-30"})["data"]["products"]["count"] == 2            # 1 Jun 2026 and 1 Dec 2025
    assert run("get_catalog_totals", {"added_from": "2026-11-15", "added_to": "2026-11-22"})["data"]["products"]["count"] == 3


def test_totals_say_how_much_they_read_and_cope_with_no_categories_or_no_products():
    out = run("get_catalog_totals")
    assert out["note"]["scan"] == {"orders_read": 14, "orders_matching": 14, "complete": True}

    def no_cats(request):
        return httpx.Response(500, json={"detail": "boom"}) if "/categories" in request.url.path else F.backend(request)

    d = run("get_catalog_totals", handler=no_cats)
    assert d["data"]["by_category"][0]["name"] == "Not set" and "could not be read" in d["note"]["categories"]
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    z = run("get_catalog_totals", handler=empty)["data"]
    assert z["products"]["count"] == 0 and z["pricing"]["avg_selling_price"] is None and z["pricing"]["cheapest"] is None and z["attention"] == {}


def test_a_failed_page_is_an_error_not_a_short_total():
    def handler(request):
        if "/partner/products" in request.url.path and request.url.params.get("skip") == "100":
            return httpx.Response(500, json={"detail": "boom"})
        if "/partner/products" in request.url.path and request.url.params.get("limit") == "100" and request.url.params.get("skip") == "0":
            return httpx.Response(200, json={"data": F.PRODUCTS, "total": 250})
        return F.backend(request)

    out = run("get_catalog_totals", handler=handler)
    assert out["ok"] is False and "500" in out["error"]


def test_list_finds_a_product_by_item_code_which_the_backend_search_does_not_match():
    out = run("list_catalog_products", {"item_code": "sku0003"})
    assert names(out) == ["DAP 50kg"] and out["note"]["scan"]["complete"] is True
    assert run("list_catalog_products", {"item_code": "SKU000"})["note"]["rows_total"] == 9               # SKU0001 to SKU0009


def test_list_highest_price_first_puts_products_with_no_price_last():
    out = run("list_catalog_products", {"sort_by": "selling_price", "sort_dir": "desc", "limit": 4})
    assert names(out) == ["DAP 50kg", "Sprayer Pump", "Cotton Hybrid Seeds", "Herbicide Y"] and out["note"]["rows_total"] == 14
    everything = names(run("list_catalog_products", {"sort_by": "selling_price", "sort_dir": "desc", "limit": 100}))
    assert everything[-1] == "Imidacloprid 100ml"                                          # no price: last, not first
    assert names(run("list_catalog_products", {"sort_by": "standard_price", "sort_dir": "desc", "limit": 2})) == ["DAP 50kg", "Sprayer Pump"]


def test_list_issue_filters_for_the_new_problems_and_for_any_problem():
    assert names(run("list_catalog_products", {"issue": "above_ceiling"})) == ["Bio Fertiliser"]
    assert names(run("list_catalog_products", {"issue": "no_hsn"})) == ["Sprayer Pump"] and names(run("list_catalog_products", {"issue": "no_gst"})) == ["Sprayer Pump"]
    anything = run("list_catalog_products", {"issue": "any_problem", "limit": 100})
    assert anything["note"]["rows_total"] == 10 and "Urea 50kg" not in names(anything) and "Paddy Seeds" not in names(anything)

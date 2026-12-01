"""Dealer catalog (DLR005): flags, totals over every page, and nothing private in the answer."""
import json

import httpx

from tests.test_core import CTX, invoke


def prod(i, cat="C1", mrp=100.0, buy=80.0, farmer=None, pending=False, image=True, brand="Acme"):
    return {"sku_id": f"sku-{i}", "product_name": f"Product {i}", "sku_code": f"SKU{i}", "product_code": f"PC{i}",
            "image_url": f"https://img/{i}.png" if image else None, "brand_name": brand, "category_id": cat,
            "category_name": {"C1": "Pesticide", "C2": "Seed"}[cat], "sub_category_id": "S1", "sub_category_name": "Sub",
            "mapping_id": f"map-{i}", "mrp": mrp, "dsp": buy, "is_pending": pending, "discount_pct": 0,
            "gst_percentage": 18.0, "is_mapped": not pending, "end_user_selling_price": farmer,
            "end_user_discount_percentage": None}


PRODUCTS = [
    prod(1, mrp=100, buy=80, farmer=95),                                   # margin 20%, farmer margin 18.75%
    prod(2, mrp=200, buy=150),                                              # margin 25%, no farmer price
    prod(3, cat="C2", mrp=50, buy=40, farmer=60),                           # farmer price above MRP
    prod(4, cat="C2", mrp=100, buy=90, farmer=85, brand="Beta"),            # farmer price below buying price
    prod(5, mrp=100, buy=None, pending=True, image=False),                  # pending, no buying price, no image
    prod(6, cat="C2", mrp=80, buy=60, farmer=70, brand="Beta"),             # margin 25%, farmer margin 16.7%
]
CALLS = []


def backend(request):
    CALLS.append(request)
    q = dict(request.url.params)
    path = request.url.path
    if path.endswith("/my-catalog"):
        return httpx.Response(200, json={"data": {"catalogs": [
            {"category_id": "C1", "category_name": "Pesticide", "sub_category_count": 1, "product_count": 3},
            {"category_id": "C2", "category_name": "Seed", "sub_category_count": 2, "product_count": 9}]}})
    if path.endswith("/my-catalog-products"):
        rows = PRODUCTS
        if q.get("category_id"):
            rows = [r for r in rows if r["category_id"] == q["category_id"]]
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 20))
        return httpx.Response(200, json={"data": {"categories": [{"category_id": "C1", "name": "Pesticide"}],
                                                  "sub_categories": [], "products": rows[skip:skip + limit], "total": len(rows)}})
    if path.endswith("/end-user-price"):
        rows = [{"mapping_id": "m1", "sku_id": "s1", "product_name": "P1", "image_url": "x", "catalog_source": "partner",
                 "buying_price": 80.0, "mrp": 100.0, "gst": 18.0, "discount": 5.0, "discount_percentage": 5.0,
                 "selling_price": 95.0, "updated_at": "2026-11-01 10:00:00", "is_price_set": True},
                {"mapping_id": "m2", "sku_id": "s2", "product_name": "P2", "buying_price": 50.0, "mrp": 60.0, "gst": 5.0,
                 "discount": None, "discount_percentage": None, "selling_price": None, "updated_at": None,
                 "is_price_set": False}]
        return httpx.Response(200, json={"data": {"data": rows, "total": 2}})
    return httpx.Response(404)


def run(tool, args=None):
    CALLS.clear()
    return json.loads(invoke(tool, args or {}, backend, CTX).content)


def test_categories_are_ranked_with_share_and_totals():
    out = run("list_my_catalog_categories")["data"]
    assert [c["category_id"] for c in out["catalogs"]] == ["C2", "C1"]          # 9 products before 3
    assert out["catalogs"][0]["share_pct"] == 75.0 and out["catalogs"][1]["share_pct"] == 25.0
    assert (out["category_count"], out["product_count"], out["sub_category_count"]) == (2, 12, 3)
    assert CALLS[0].url.path.endswith("/dealers/PRT00001/my-catalog")


def test_product_rows_carry_margins_and_flags_and_no_ids():
    out = run("list_my_catalog_products")
    by = {p["sku_code"]: p for p in out["data"]["products"]}
    assert out["data"]["total"] == 6 and CALLS[0].url.params["limit"] == "25"       # 25 by default, not the backend's 20
    assert by["SKU1"]["buying_price"] == 80 and by["SKU1"]["margin_on_mrp_pct"] == 20.0
    assert abs(by["SKU1"]["farmer_margin_pct"] - 18.75) < 0.06 and by["SKU1"]["attention"] == []
    assert by["SKU2"]["farmer_price_set"] is False and by["SKU2"]["attention"] == ["no farmer price"]
    assert by["SKU3"]["farmer_price_above_mrp"] is True and by["SKU4"]["farmer_price_below_buying"] is True
    assert by["SKU5"]["margin_on_mrp_pct"] is None
    assert by["SKU5"]["attention"] == ["not mapped to me yet", "no buying price", "no farmer price", "no image"]
    text = json.dumps(out["data"]["products"])
    for gone in ("sku_id", "mapping_id", "product_code", "image_url", "dsp", "https://img"):
        assert gone not in text
    pt = out["note"]["page_totals"]
    assert (pt["products"], pt["pending_mapping"], pt["with_farmer_price"], pt["without_farmer_price"]) == (6, 1, 4, 2)
    assert pt["needing_attention"] == 4 and pt["by_category"] == {"Pesticide": 3, "Seed": 3}


def test_only_reads_every_page_and_filters():
    out = run("list_my_catalog_products", {"only": "not_priced", "limit": 1})
    assert out["data"]["total"] == 2 and [p["sku_code"] for p in out["data"]["products"]] == ["SKU2"]
    assert out["note"]["scan"]["complete"] is True and out["note"]["scan"]["products_matching"] == 6
    out = run("list_my_catalog_products", {"only": "attention"})
    assert [p["sku_code"] for p in out["data"]["products"]] == ["SKU2", "SKU3", "SKU4", "SKU5"]
    assert run("list_my_catalog_products", {"only": "pending"})["data"]["total"] == 1


def test_totals_work_out_the_whole_catalog():
    out = run("get_my_catalog_totals")
    d = out["data"]
    margins = [(100 - 80) / 100 * 100, (200 - 150) / 200 * 100, (50 - 40) / 50 * 100, (100 - 90) / 100 * 100,
               (80 - 60) / 80 * 100]                                   # products 1, 2, 3, 4, 6 (5 has no buying price)
    farmer = [(95 - 80) / 80 * 100, (60 - 40) / 40 * 100, (85 - 90) / 90 * 100, (70 - 60) / 60 * 100]
    assert d["products"] == 6 and d["mapped"] == 5 and d["pending_mapping"] == 1
    fp = d["farmer_price"]
    assert (fp["set"], fp["not_set"], fp["set_pct"], fp["above_mrp"], fp["below_buying_price"]) == (4, 2, 66.7, 1, 1)
    assert abs(fp["average_margin_pct"] - sum(farmer) / 4) < 0.1
    m = d["margin_on_mrp"]
    assert abs(m["average_pct"] - sum(margins) / 5) < 0.1 and m["lowest_pct"] == 10.0 and m["highest_pct"] == 25.0
    assert m["lowest_products"][0]["product_name"] == "Product 4"
    assert d["by_category"] == {"Pesticide": 3, "Seed": 3} and d["by_brand"] == {"Acme": 4, "Beta": 2}
    assert d["attention"]["by_issue"]["no farmer price"] == 2 and d["attention"]["products_needing_attention"] == 4
    assert out["note"]["scan"] == {"products_read": 6, "products_matching": 6, "complete": True}


def test_totals_read_several_pages_and_say_when_the_cap_cuts_them_short():
    big = [prod(i) for i in range(1, 251)]

    def pages(request):
        q = dict(request.url.params)
        skip, limit = int(q["skip"]), int(q["limit"])
        return httpx.Response(200, json={"data": {"products": big[skip:skip + limit], "total": 250}})
    out = json.loads(invoke("get_my_catalog_totals", {}, pages, CTX).content)
    assert out["data"]["products"] == 250 and out["note"]["scan"]["complete"] is True      # three pages

    def endless(request):
        return httpx.Response(200, json={"data": {"products": big[:100], "total": 5000}})
    out = json.loads(invoke("get_my_catalog_totals", {}, endless, CTX).content)
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["products_read"] == 2000 and "partial" in scan["warning"]


def test_end_user_prices_get_margin_and_stay_honest_about_no_price():
    out = run("list_my_end_user_prices", {"price_filter": "priced"})
    assert CALLS[0].url.params["price_filter"] == "priced" and CALLS[0].url.params["limit"] == "25"
    a, b = out["data"]["data"]
    assert a["margin_amount"] == 15.0 and abs(a["margin_pct"] - 18.75) < 0.06 and a["selling_above_mrp"] is False
    assert b["margin_amount"] is None and b["is_price_set"] is False
    assert "mapping_id" not in a and "sku_id" not in a and "image_url" not in a
    pt = out["note"]["page_totals"]
    assert (pt["priced"], pt["not_priced"], pt["below_buying"]) == (1, 1, 0)


def test_a_failed_read_is_handed_back_not_swallowed():
    out = json.loads(invoke("get_my_catalog_totals", {}, lambda r: httpx.Response(403, json={"detail": "no"}), CTX).content)
    assert out["ok"] is False

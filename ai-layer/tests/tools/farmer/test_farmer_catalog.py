"""Farmer catalog tools: product search, detail, retailers, categories, crops, reviews. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.farmer.catalog import CATEGORIES, CROPS, DETAIL, RETAILERS, SUGGESTIONS, make_reviews
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="FRM00001", org_type="FARMER", allowed_modules=set())
SECRETS = ("98765", "9876543210", "shop@example.com", "ret-secret", "map-secret", "u-secret", "https://store", "PRT00001", "GST22", "SAP-1",
           "my private recent search", "IC-S")
TOOLS = ("search_farmer_products", "get_farmer_product_details", "list_retailers_selling_product", "list_farmer_product_categories",
         "list_farmer_crops", "list_farmer_crop_categories", "list_farmer_product_reviews")


def make_backend(reviews=None):
    reviews = make_reviews() if reviews is None else reviews
    seen = []

    def backend(request):
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        if path.endswith("/products/suggestions"):
            return httpx.Response(200, json={"data": {"query": q.get("query", ""), "items": SUGGESTIONS}})
        if path.endswith("/products/public/S1"):
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/cart/retailers/S1"):
            return httpx.Response(200, json={"data": {"retailers": RETAILERS, "total": len(RETAILERS)}})
        if path.endswith("/categories/tree"):
            return httpx.Response(200, json={"data": CATEGORIES})
        if path.endswith("/crops/categories"):
            return httpx.Response(200, json={"data": [{"categoryId": "CC1", "categoryName": "Cereals", "cropCount": 3},
                                                       {"categoryId": "CC2", "categoryName": "Pulses", "cropCount": 5}]})
        if path.endswith("/crops/"):
            return httpx.Response(200, json={"data": CROPS, "total": 3})
        if path.endswith("/reviews/products/S1"):
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 20))
            avg = round(sum(r["rating"] for r in reviews) / len(reviews), 1) if reviews else None
            return httpx.Response(200, json={"data": {"reviews": reviews[skip:skip + limit], "total": len(reviews),
                                                       "averageRating": avg, "reviewCount": len(reviews)}})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def test_all_tools_are_farmer_tools():
    for name in TOOLS:
        assert BY_NAME[name].metadata["roles"] == ["farmer"]


def test_search_keeps_products_only_and_works_out_prices():
    out, text, backend = run("search_farmer_products", {"query": "urea"})
    rows, note = out["data"]["items"], out["note"]["search"]
    assert [r["name"] for r in rows] == ["Urea 46", "DAP", "Potash"]            # the recent-search phrase row is dropped
    assert rows[0]["price"] == 300 and rows[0]["mrp"] == 360 and rows[0]["you_save"] == 60 and rows[0]["discount_pct"] == 16.7
    assert rows[1]["you_save"] is None and rows[2]["you_save"] == 100
    assert note["cheapest_in_results"]["name"] == "Urea 46" and note["price_range"] == {"lowest": 300, "highest": 1350}
    assert note["with_offer"] == 1 and note["search_phrases_dropped"] == 1 and note["may_be_more"] is False
    for s in SECRETS:
        assert s not in text, s
    assert backend.seen[0][1]["limit"] == "20"


def test_search_warns_when_the_page_is_full():
    out, _, _ = run("search_farmer_products", {"limit": 3})
    assert out["note"]["search"]["may_be_more"] is True


def test_product_detail_is_flat_and_readable():
    out, text, _ = run("get_farmer_product_details", {"sku_id": "S1"})
    d = out["data"]
    assert d["name"] == "Urea 46" and d["brand"] == "Agtive" and d["category"] == "Fertilizers" and d["pack_size"] == "50 KG"
    assert (d["mrp"], d["price"], d["you_save"]) == (360, 300, 60)
    assert d["dosage"] == "2 bags per acre" and d["how_to_use"] == "Broadcast 50 kg per acre" and d["storage"] == "Keep dry"
    assert d["in_stock"] is True and d["available_qty"] == 120 and d["rating"] == 4.0 and d["offer_ends"] == "2026-12-10"
    assert d["retailer_count"] == 7 and d["cheapest_retailer"]["retailer_name"] == "Green Agro" and d["nearest_retailer"]["retailer_name"] == "Farm Mart"
    assert d["price_range"] == {"lowest": 300, "highest": 360, "spread": 60, "average": 327.5}
    assert d["recent_reviews"][0] == {"rating": 4.0, "review_text": "Good", "reviewer": "Sita", "date": "2026-11-20"}
    assert d["related_products"][0]["name"] == "DAP" and d["sold_by"] == "Agtive Partner"
    for s in SECRETS:
        assert s not in text, s


def test_retailers_totals_cover_every_retailer_even_when_few_are_shown():
    out, text, _ = run("list_retailers_selling_product", {"sku_id": "S1", "limit": 2})
    note = out["note"]["retailers"]
    prices = [r["pricing"]["sellingPrice"] for r in RETAILERS]
    assert note["retailers_total"] == 4 and note["retailers_shown"] == 2 and len(out["data"]["retailers"]) == 2
    assert note["cheapest"]["retailer_name"] == "Green Agro" and note["nearest"]["retailer_name"] == "Farm Mart"
    assert note["price_range"] == {"lowest": min(prices), "highest": max(prices), "spread": max(prices) - min(prices), "average": sum(prices) / 4}
    assert note["retailers_with_offer"] == 3
    for s in SECRETS:
        assert s not in text, s
    assert out["data"]["retailers"][0]["you_save"] == 50


def test_retailers_filter_by_place_and_price():
    out, _, _ = run("list_retailers_selling_product", {"sku_id": "S1", "place": "nashik"})
    names = sorted(r["retailer_name"] for r in out["data"]["retailers"])
    assert names == ["Farm Mart", "Kisan Store"] and out["note"]["retailers"]["cheapest_matching"]["retailer_name"] == "Kisan Store"
    out, _, _ = run("list_retailers_selling_product", {"sku_id": "S1", "max_price": 320})
    assert sorted(r["retailer_name"] for r in out["data"]["retailers"]) == ["Green Agro", "Kisan Store"]
    assert out["note"]["retailers"]["retailers_total"] == 4


def test_categories_are_nested_and_counted():
    out, _, _ = run("list_farmer_product_categories")
    assert out["data"][0]["name"] == "Fertilizers" and out["data"][0]["children"][0]["name"] == "Urea"
    assert "product_count" not in out["data"][0] and "category_image" not in json.dumps(out["data"])
    assert out["note"]["categories"] == {"top_level": ["Fertilizers", "Seeds"], "top_level_count": 2, "all_levels_count": 3}


def test_crops_ask_only_for_active_and_group_by_season():
    out, _, backend = run("list_farmer_crops")
    assert backend.seen[0][1]["is_active"] == "true" and backend.seen[0][1]["limit"] == "25"
    assert out["data"][0] == {"crop_id": "C0", "name": "Paddy", "crop_category": "Cereals", "crop_category_id": "CC1", "scientific_name": "Oryza",
                              "growing_season": "Kharif", "description": "d"}
    assert out["note"]["crops"]["on_this_page_by_season"] == {"Kharif": 2, "Rabi": 1} and out["note"]["rows_total"] == 3


def test_crop_categories():
    out, _, _ = run("list_farmer_crop_categories")
    assert out["data"][1] == {"category_id": "CC2", "name": "Pulses", "crop_count": 5}
    assert out["note"]["crop_categories"] == {"categories": 2, "crops_in_all": 8}


def test_reviews_breakdown_reads_every_page():
    reviews = make_reviews(230)
    backend = make_backend(reviews)
    out, text, _ = run("list_farmer_product_reviews", {"sku_id": "S1"}, backend)
    d = out["data"]
    counts = {s: sum(r["rating"] == s for r in reviews) for s in (5, 4, 3, 2, 1)}
    assert d["rating_breakdown"] == {str(k): v for k, v in counts.items()} and d["review_count"] == 230 and d["reviews_read"] == 230
    assert d["positive_pct"] == round((counts[5] + counts[4]) * 100 / 230, 1) and d["negative_pct"] == round((counts[2] + counts[1]) * 100 / 230, 1)
    assert d["reviews_with_text"] == sum(bool(r["reviewText"]) for r in reviews) == 77
    assert d["reviews_with_photos"] == sum(bool(r["photoUrls"]) for r in reviews)
    assert len(d["reviews"]) == 10 and d["reviews_shown"] == 10 and out["note"]["scan"]["complete"] is True
    assert len([p for p, q in backend.seen if p.endswith("/reviews/products/S1")]) == 3        # 230 reviews, 100 a page
    for s in ("98765", "u1", "rv1", "o1", "d1"):
        assert f'"{s}"' not in text and "98765" not in text


def test_reviews_filter_by_stars_and_text():
    reviews = make_reviews(60)
    out, _, _ = run("list_farmer_product_reviews", {"sku_id": "S1", "stars": 1, "with_text": True, "limit": 100}, make_backend(reviews))
    expected = [r for r in reviews if r["rating"] == 1 and r["reviewText"]]
    assert out["data"]["reviews_matching"] == len(expected) and all(r["rating"] == 1 for r in out["data"]["reviews"])


def test_reviews_say_when_the_cap_is_hit():
    out, _, _ = run("list_farmer_product_reviews", {"sku_id": "S1"}, make_backend(make_reviews(1050)))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["reviews_read"] == 1000 and "1050" in scan["warning"]


def test_a_product_without_reviews_does_not_divide_by_zero():
    out, _, _ = run("list_farmer_product_reviews", {"sku_id": "S1"}, make_backend([]))
    assert out["ok"] and out["data"]["review_count"] == 0 and out["data"]["positive_pct"] is None


def test_odd_shapes_do_not_raise():
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"items": "x", "retailers": 5, "reviews": "x"}}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            args = {"sku_id": "S1"} if tool in ("get_farmer_product_details", "list_retailers_selling_product", "list_farmer_product_reviews") else {}
            assert "ok" in json.loads(invoke(tool, args, handler, CTX).content), tool
    for tool in TOOLS:
        args = {"sku_id": "S1"} if tool in ("get_farmer_product_details", "list_retailers_selling_product", "list_farmer_product_reviews") else {}
        assert json.loads(invoke(tool, args, lambda r: httpx.Response(500), CTX).content)["ok"] is False

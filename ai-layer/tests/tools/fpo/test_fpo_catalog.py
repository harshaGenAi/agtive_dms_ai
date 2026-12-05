"""FPO catalog tools, checked against plain code over the made-up data in fpo_catalog_fixture.py."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.fpo import catalog as fx
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

FPO = UserContext(token="t", user_id="user-fpo", org_id="user-fpo", org_type="FPO", allowed_modules=set())
TOOLS = ("get_fpo_catalog_home", "get_fpo_product_filter_options", "get_fpo_product_details", "list_fpo_crops")
PRIVATE = (fx.SECRET_PHONE, fx.SECRET_EMAIL, "https://store", "legalEntityName", "Kisan Partner Pvt", "latitude")


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=date(2026, 12, 4)):
        text = invoke(tool, args or {}, backend, FPO).content
    out = json.loads(text)
    out["_calls"], out["_text"] = backend.calls, text
    return out


def test_tools_are_fpo_only():
    for name in TOOLS:
        assert BY_NAME[name].metadata["portals"] == ["FPO"] and "fpo" in BY_NAME[name].metadata["roles"]


def test_home_rails_are_slim_and_counted_over_every_card():
    out = run("get_fpo_catalog_home")
    d, s = out["data"], out["data"]["catalogue_summary"]
    rail = fx.VERIFIED_RAIL
    assert [c["name"] for c in d["best_sellers"]] == [r["name"] for r in rail]
    assert s["best_sellers"]["products"] == 4 and s["best_sellers"]["cheapest"]["name"] == "Urea"
    assert s["best_sellers"]["price_range"] == {"lowest": 6000.0, "highest": 27000.0}
    assert s["best_sellers"]["with_offer"] == sum(r["offerActive"] for r in rail) == 2
    assert s["best_sellers"]["in_stock"] == 3 and s["best_sellers"]["out_of_stock"] == 1
    assert s["best_sellers"]["best_discount_pct"] == max(round((r["standardPrice"] - r["finalPrice"]) * 100 / r["standardPrice"], 1) for r in rail)
    urea = d["best_sellers"][0]
    assert urea["you_save"] == 500.0 and urea["price_per"] == "MT" and urea["unit_price"] == 300.0 and urea["partner_name"] == "Kisan Partner Ltd"
    assert s["buying_from"].startswith("Partner")
    assert [c["name"] for c in d["categories"]] == ["Fertilizers", "Seeds"] and d["suppliers"][0]["discount_pct"] == 5.0
    for secret in PRIVATE + ("wishlisted", "cartQuantity", "imageUrl", "parentId", "legal"):
        assert secret not in out["_text"], secret


def test_home_asks_the_backend_for_full_rails_and_lists_ten():
    out = run("get_fpo_catalog_home", {"partner_id": "partner-1"}, fx.Backend(big=60))
    q = out["_calls"][0][1]
    assert q["best_seller_limit"] == "50" and q["parent_id"] == "partner-1"
    assert len(out["data"]["best_sellers"]) == 10 and out["data"]["catalogue_summary"]["best_sellers"]["products"] == 64
    assert out["data"]["catalogue_summary"]["best_sellers"]["may_be_more"] is True
    more = run("get_fpo_catalog_home", {"rows_per_rail": 3})
    assert len(more["data"]["best_sellers"]) == 3 and more["data"]["catalogue_summary"]["best_sellers"]["shown"] == 3


def test_home_for_an_unverified_fpo_names_the_dealer():
    out = run("get_fpo_catalog_home", backend=fx.Backend(verified=False))
    assert out["data"]["best_sellers"][0]["dealer_name"] == "Sri Dealer" and out["data"]["catalogue_summary"]["buying_from"].startswith("Dealer")


def test_filter_options_have_totals_and_biggest_first():
    d = run("get_fpo_product_filter_options")["data"]
    assert [c["name"] for c in d["categories"]] == ["Fertilizers", "Pesticides", "Seeds"]
    t = d["totals"]
    assert t["products"] == 12 + 5 + 9 and t["categories"] == 3 and t["brands"] == 2 and t["suppliers"] == 1
    assert t["biggest_brand"] == "Agri Co" and t["biggest_crop"] == "Paddy" and d["price_range"]["lowest"] == 120.0
    assert d["brands"][0] == {"brand_id": "B1", "name": "Agri Co", "products": 15}


def test_product_page_for_a_verified_fpo_has_bulk_price_and_no_sellers():
    out = run("get_fpo_product_details", {"sku_id": "SKU001"})
    d = out["data"]
    assert d["buying_from"] == "Partner" and d["price"] == 6000.0 and d["mrp"] == 6500.0 and d["you_save"] == 500.0 and d["price_per"] == "Metric Tonne"
    assert d["unit_price"] == 300.0 and "dealers" not in d and "retailers" not in d and "dealer_count" not in d
    b = d["bulk"]
    assert b["applicable"] is True and b["bulk_price"] == 6000.0 and b["pack_to_bulk_ratio"] == 20.0 and b["gst_pct"] == 5.0 and b["sales_unit"] == "Metric Tonne"
    assert d["how_to_use"] == "Broadcast 50 kg per acre." and d["description"] == "Nitrogen fertiliser." and d["offer_ends"] == "2026-12-20"
    assert d["sold_by"] == "Kisan Partner Ltd" and [p["name"] for p in d["related_products"]] == ["DAP", "Zinc"]
    for secret in PRIVATE:
        assert secret not in out["_text"], secret


def test_product_page_for_an_unverified_fpo_lists_dealers_without_contacts():
    out = run("get_fpo_product_details", {"sku_id": "SKU001"}, fx.Backend(verified=False))
    d = out["data"]
    assert d["buying_from"] == "Dealer" and d["dealer_count"] == 5 and len(d["dealers"]) == 3
    assert d["cheapest_dealer"]["dealer_name"] == "Nova Agro" and d["cheapest_dealer"]["price"] == 6100.0
    assert d["nearest_dealer"]["dealer_name"] == "Sri Dealer" and d["price_range"] == {"lowest": 6100.0, "highest": 6900.0, "spread": 800.0}
    by = {x["dealer_name"]: x for x in d["dealers"]}
    assert by["Nova Agro"]["is_cheapest"] is True and by["Nova Agro"]["in_stock"] is False and by["Sri Dealer"]["distance_km"] == 12.5
    for secret in PRIVATE + ("contactMobile", "dealerId"):
        assert secret not in out["_text"], secret


def test_crops_ask_for_active_only_with_25_default():
    out = run("list_fpo_crops")
    q = out["_calls"][0][1]
    assert q["is_active"] == "true" and q["limit"] == "25" and out["note"]["rows_total"] == 3
    assert out["note"]["crops"]["on_this_page_by_season"] == {"Kharif": 2, "Rabi": 1}
    assert out["data"][0] == {"crop_id": "C1", "name": "Paddy", "crop_category": "Cereals", "crop_category_id": "CC1",
                              "scientific_name": "Oryza sativa", "growing_season": "Kharif", "description": "Rice crop"}
    assert [r["name"] for r in run("list_fpo_crops", {"search": "whe"})["data"]] == ["Wheat"]


def test_odd_shapes_do_not_raise():
    args = {"get_fpo_product_details": {"sku_id": "S"}}
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"data": "x"}, "total": "n"},
                    {"data": {"bestSellers": "x", "categories": [1], "priceRange": 3, "dealers": [1], "meta": 4}}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            assert "ok" in json.loads(invoke(tool, args.get(tool, {}), handler, FPO).content), tool
    for tool in TOOLS:
        assert json.loads(invoke(tool, args.get(tool, {}), lambda r: httpx.Response(500), FPO).content)["ok"] is False

"""The retailer catalog tools (RET003): flags on products, selling prices, stock, and the catalog joined to the stock.

Expected values are worked out here from the fixture rows in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx
import pytest

from tests import retailer_catalog_fixture as F
from tests.test_core import invoke
from tools._base import UserContext
from tools.partner import order_metrics

RETAILER = UserContext(token="t", user_id="r1", org_id="RET00007", org_type="RETAILER", allowed_modules={"RET003"})
CALLS = []


def run(tool, args=None, handler=None):
    def backend(request):
        CALLS.append(request)
        return (handler or F.backend)(request)

    CALLS.clear()
    with mock.patch.object(order_metrics, "_today", return_value=date(2026, 12, 4)):
        return json.loads(invoke(tool, args or {}, backend, RETAILER).content)


def pct(a, b):
    return round(a * 100 / b, 1)


def test_categories_ranked_with_share_and_the_own_id_from_login():
    out = run("list_retailer_catalog_categories")
    assert CALLS[0].url.path.endswith("/dealers/RET00007/my-catalog")
    cats = out["data"]["catalogs"]
    assert [c["category_name"] for c in cats] == ["Seed", "Pesticide"]
    assert cats[0]["share_pct"] == pct(9, 12) and out["data"]["product_count"] == 12 and out["data"]["category_count"] == 2


def test_category_products_flags_ceiling_and_nothing_private():
    out = run("list_retailer_catalog_category_products", {"category_id": "C2"})
    assert CALLS[0].url.path.endswith("/my-catalog/C2/products") and dict(CALLS[0].url.params)["limit"] == "25"
    text = json.dumps(out)
    for hidden in ("sku_id", "mapping_id", "image_url", "product_code", "sku-3", "img/"):
        assert hidden not in text
    rows = {r["product_name"]: r for r in out["data"]["products"]}
    p3, p4, p6 = rows["Product 3"], rows["Product 4"], rows["Product 6"]
    assert p3["farmer_price_above_mrp"] and p3["farmer_price_above_ceiling"] and "farmer price above the ceiling price" in p3["attention"]
    assert p4["farmer_price_below_buying"] and p4["margin_on_mrp_pct"] == 10.0
    assert p6["margin_on_mrp_pct"] == pct(80 - 60, 80) and p6["farmer_margin_pct"] == pct(70 - 60, 60)
    assert out["data"]["total"] == 3 and [s["name"] for s in out["data"]["sub_categories"]] == ["Sub"]
    assert out["note"]["page_totals"]["needing_attention"] == 2


def test_products_flat_page_and_flags():
    out = run("list_retailer_catalog_products", {"search": "Product"})
    assert dict(CALLS[0].url.params)["limit"] == "25"
    rows = {r["product_name"]: r for r in out["data"]["products"]}
    assert rows["Product 1"]["margin_on_mrp_pct"] == 20.0 and rows["Product 1"]["farmer_price_set"] is True
    assert rows["Product 2"]["farmer_price_set"] is False and "no farmer price" in rows["Product 2"]["attention"]
    p5 = rows["Product 5"]
    assert p5["is_pending"] and "not mapped to me yet" in p5["attention"] and "no buying price" in p5["attention"] and "no image" in p5["attention"]
    pt = out["note"]["page_totals"]
    assert pt["products"] == 6 and pt["with_farmer_price"] == 4 and pt["without_farmer_price"] == 2 and pt["pending_mapping"] == 1


def test_only_filters_read_every_product_and_the_total_is_exact():
    out = run("list_retailer_catalog_products", {"only": "not_priced"})
    assert sorted(r["product_name"] for r in out["data"]["products"]) == ["Product 2", "Product 5"] and out["data"]["total"] == 2
    assert out["note"]["scan"]["complete"] is True
    out = run("list_retailer_catalog_products", {"only": "attention", "limit": 2})
    attention = [p for p in F.PRODUCTS if p["is_pending"] or p["end_user_selling_price"] is None or not p["dsp"] or not p["image_url"]
                 or (p["end_user_selling_price"] or 0) > p["mrp"] or (p["end_user_selling_price"] or 1e9) < (p["dsp"] or 0)]
    assert len(out["data"]["products"]) == 2 and out["data"]["total"] == len(attention)
    assert run("list_retailer_catalog_products", {"only": "pending"})["data"]["total"] == 1


def test_totals_over_every_page():
    # a page of 2 would hide the rest: the totals still count all six
    with mock.patch("tools.dealer.dealer_network_totals.PAGE", 2):
        out = run("get_retailer_catalog_totals")
    d = out["data"]
    prods = F.PRODUCTS
    assert d["products"] == 6 and out["note"]["scan"]["complete"] is True
    priced = [p for p in prods if p["end_user_selling_price"] is not None]
    assert d["farmer_price"]["set"] == len(priced) == 4 and d["farmer_price"]["set_pct"] == pct(4, 6)
    assert d["farmer_price"]["above_mrp"] == 1 and d["farmer_price"]["below_buying_price"] == 1
    margins = [pct(p["mrp"] - p["dsp"], p["mrp"]) for p in prods if p["dsp"] and p["mrp"]]
    assert d["margin_on_mrp"]["average_pct"] == round(sum(margins) / len(margins), 1)
    assert d["margin_on_mrp"]["lowest_products"][0]["margin_on_mrp_pct"] == min(margins)
    assert d["by_category"] == {"Pesticide": 3, "Seed": 3} and d["pending_mapping"] == 1


def test_totals_cap_is_reported():
    with mock.patch("tools.dealer.dealer_network_totals.PAGE", 2), mock.patch("tools.dealer.dealer_network_totals.read_pages.__defaults__", (None, None, 1)):
        out = run("get_retailer_catalog_totals")
    scan = out["note"]["scan"]
    assert (scan["products_read"], scan["products_matching"], scan["complete"]) == (2, 6, False) and "partial" in scan["warning"]


def test_selling_prices_margin_and_filter():
    out = run("list_retailer_selling_prices", {"price_filter": "priced"})
    assert CALLS[0].url.path.endswith("/dealers/RET00007/end-user-price") and dict(CALLS[0].url.params) == {"price_filter": "priced", "limit": "25"}
    out = run("list_retailer_selling_prices")
    rows = {r["product_name"]: r for r in out["data"]["data"]}
    p1, p2 = rows["Product 1"], rows["Product 2"]
    assert p1["margin_amount"] == 15.0 and p1["margin_pct"] == pct(15, 80) and p1["days_since_priced"] == 30
    assert p2["margin_pct"] is None and p2["is_price_set"] is False
    assert "image_url" not in p1 and "mapping_id" not in p1 and out["note"]["page_totals"]["not_priced"] == 1


def test_stock_list_renames_prices_sorts_low_first_and_filters():
    out = run("list_retailer_stock_products")
    rows = out["data"]
    assert [r["sku_code"] for r in rows] == ["SKU2", "SKU6", "SKU9", "SKU4", "SKU1"]
    r1 = rows[-1]
    assert r1["catalogue_price"] == 90.0 and r1["mrp"] == 100.0 and r1["warehouse_count"] == 2
    assert "selling_price" not in r1 and "image_url" not in r1 and "sku_id" not in r1
    assert "warehouse_id" not in json.dumps(rows) and r1["warehouses"][0] == {"warehouse_name": "Shop", "available_qty": 30.0}
    st = out["note"]["stock_totals"]
    assert st["products"] == 5 and st["total_units"] == sum(s["total_available_qty"] for s in F.STOCK) == 107
    assert st["in_more_than_one_warehouse"] == 1 and st["units_by_category"]["Pesticide"] == 54
    low = run("list_retailer_stock_products", {"low_below": 10})
    assert [r["sku_code"] for r in low["data"]] == ["SKU2", "SKU6"] and low["note"]["rows_total"] == 2
    seed = run("list_retailer_stock_products", {"category": "seed", "limit": 1})
    assert len(seed["data"]) == 1 and seed["note"]["rows_total"] == 2
    assert dict(CALLS[0].url.params) == {}
    run("list_retailer_stock_products", {"search": "Loose"})
    assert dict(CALLS[0].url.params) == {"search": "Loose"}


def test_stock_summary_joins_catalog_and_stock():
    out = run("get_retailer_stock_summary")
    d = out["data"]
    assert d["catalog"] == {"products": 6, "in_stock": 4, "not_in_stock": 2, "in_stock_pct": pct(4, 6)}
    assert d["stock"] == {"products": 5, "total_units": 107.0}
    sv = d["stock_value"]
    assert sv["at_buying_price"] == 50 * 80 + 4 * 150 + 30 * 90 + 8 * 60 == 7780
    assert sv["at_farmer_price"] == 50 * 95 + 30 * 85 + 8 * 70 == 7860
    assert sv["potential_margin"] == 50 * 15 + 30 * (85 - 90) + 8 * 10 == 680
    assert d["in_stock_without_farmer_price"] == {"count": 1, "products": ["Product 2"]}
    assert d["in_stock_priced_below_buying"] == {"count": 1, "products": ["Product 4"]}
    assert sorted(d["not_in_stock"]["products"]) == ["Product 3", "Product 5"] and d["not_in_stock"]["pending_mapping"] == 1
    assert d["low_stock"]["count"] == 2 and [p["product_name"] for p in d["low_stock"]["products"]] == ["Product 2", "Product 6"]
    assert d["stock_not_in_catalog"] == {"count": 1, "products": ["Loose Item"]}
    assert d["units_by_category"] == {"Pesticide": 54.0, "Seed": 38.0, "Not set": 15.0}
    d5 = run("get_retailer_stock_summary", {"low_below": 5})["data"]["low_stock"]
    assert d5["count"] == 1 and d5["below_units"] == 5.0


TOOLS = [("list_retailer_catalog_categories", {}), ("list_retailer_catalog_category_products", {"category_id": "C1"}),
         ("list_retailer_catalog_products", {}), ("list_retailer_catalog_products", {"only": "attention"}),
         ("get_retailer_catalog_totals", {}), ("list_retailer_selling_prices", {}), ("list_retailer_stock_products", {}),
         ("list_retailer_stock_products", {"low_below": 3, "category": "x"}), ("get_retailer_stock_summary", {})]


@pytest.mark.parametrize("payload", [[], None, "text", {"data": None}, {"data": "x"}, {"data": [None, 3, "a"]}, {"data": {"odd": 1}},
                                     {"data": {"products": "x", "total": "many"}}])
def test_odd_replies_do_not_raise(payload):
    def handler(request):
        return httpx.Response(200, json=payload)
    for name, args in TOOLS:
        assert isinstance(run(name, args, handler=handler), dict), name

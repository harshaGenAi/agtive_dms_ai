"""The sub-dealer catalog tools (SDL010): what each keeps, drops and adds.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json

import httpx

from tests import sub_dealer_catalog_fixture as F
from tests import sub_dealer_inventory_fixture as INV
from tests.test_core import BASE_PATH, invoke
from tools._base import UserContext

SD = UserContext(token="t", user_id="u1", org_id="SDL00007", org_type="SUB_DEALER", role="Sub-Dealer", allowed_modules={"SDL010"})


def run(tool, args=None, handler=F.backend):
    return json.loads(invoke(tool, args or {}, handler, SD).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def wrapper(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, wrapper), seen


def margin(mrp, dsp):
    return round((mrp - dsp) * 100 / mrp, 1)


# =================================== categories ===================================
def test_categories_biggest_first_with_shares():
    out, seen = recorded("list_sub_dealer_catalog_categories")
    assert seen[0].url.path == BASE_PATH + "/dealers/SDL00007/my-catalog"
    d = out["data"]
    assert [c["category_name"] for c in d["catalogs"]] == ["Fertiliser", "Micro", "Pesticide"]
    assert d["product_count"] == 5 and d["category_count"] == 3 and d["sub_category_count"] == 2
    assert d["catalogs"][0]["share_pct"] == 60.0 and d["catalogs"][1]["share_pct"] == 20.0


# =================================== products ===================================
def test_products_buying_side_figures_and_no_ids_or_farmer_price():
    out, seen = recorded("list_sub_dealer_catalog_products")
    assert dict(seen[0].url.params)["limit"] == "25" and seen[0].url.path == BASE_PATH + "/dealers/SDL00007/my-catalog-products"
    rows = {r["product_name"]: r for r in out["data"]["products"]}
    assert rows["Urea"]["buying_price"] == 288.0 and rows["Urea"]["margin_on_mrp_pct"] == margin(320, 288) == 10.0
    assert rows["DAP"]["margin_on_mrp_pct"] == margin(1200, 1100) == 8.3
    assert rows["Neem Oil"]["buying_above_mrp"] is True and rows["Neem Oil"]["margin_on_mrp_pct"] == margin(330, 340)
    assert "buying price above MRP" in rows["Neem Oil"]["attention"] and "no image" not in rows["Urea"]["attention"]
    assert rows["Zinc"]["is_pending"] is True and rows["Zinc"]["buying_price"] is None and rows["Zinc"]["margin_on_mrp_pct"] is None
    assert rows["Zinc"]["attention"] == ["not mapped to me yet", "no buying price"]
    text = json.dumps(out)
    for gone in ("sku-1", "mapping_id", "image_url", "img/u.png", "product_code", "end_user_selling_price", "farmer_price", "dsp"):
        assert gone not in text, gone
    assert out["data"]["total"] == 5 and out["data"]["categories"]
    pt = out["note"]["page_totals"]
    assert pt["products"] == 5 and pt["pending_mapping"] == 1 and pt["needing_attention"] == 3
    assert pt["average_margin_on_mrp_pct"] == round((10.0 + 8.3 + margin(330, 340) + margin(60, 50)) / 4, 1)


def test_products_filters_and_paging():
    out = run("list_sub_dealer_catalog_products", {"category_id": "c1", "search": "-50", "limit": 100})
    assert sorted(r["product_name"] for r in out["data"]["products"]) == ["DAP", "Urea"] and out["data"]["total"] == 2
    assert run("list_sub_dealer_catalog_products", {"category_id": "c1"})["data"]["total"] == 3
    out = run("list_sub_dealer_catalog_products", {"limit": 2, "skip": 2})
    assert [r["product_name"] for r in out["data"]["products"]] == ["Zinc", "Neem Oil"] and out["data"]["total"] == 5


def test_only_filters_read_every_product_so_the_total_is_exact():
    out = run("list_sub_dealer_catalog_products", {"only": "pending"})
    assert [r["product_name"] for r in out["data"]["products"]] == ["Zinc"] and out["data"]["total"] == 1
    assert run("list_sub_dealer_catalog_products", {"only": "mapped"})["data"]["total"] == 4
    assert sorted(r["product_name"] for r in run("list_sub_dealer_catalog_products", {"only": "attention"})["data"]["products"]) == ["Neem Oil", "Sulphur", "Zinc"]
    assert sorted(r["product_name"] for r in run("list_sub_dealer_catalog_products", {"only": "no_image"})["data"]["products"]) == ["Neem Oil", "Sulphur"]
    many = [{**F.CATALOG[0], "sku_code": f"X{i}", "product_name": f"Item {i}", "is_pending": i % 5 == 0, "is_mapped": i % 5 != 0} for i in range(230)]
    out = run("list_sub_dealer_catalog_products", {"only": "pending", "limit": 100}, F.make_backend(catalog=many))
    assert out["data"]["total"] == 46 and len(out["data"]["products"]) == 46 and out["note"]["scan"]["complete"] is True


# =================================== totals ===================================
def test_totals_over_every_product():
    out = run("get_sub_dealer_catalog_totals")
    d = out["data"]
    assert d["products"] == 5 and d["mapped"] == 4 and d["pending_mapping"] == 1 and d["with_buying_price"] == 4 and d["buying_above_mrp"] == 1
    margins = [10.0, 8.3, margin(330, 340), margin(60, 50)]
    assert d["margin_on_mrp"]["average_pct"] == round(sum(margins) / 4, 1)
    assert d["margin_on_mrp"]["highest_pct"] == max(margins) and d["margin_on_mrp"]["lowest_pct"] == min(margins)
    assert d["margin_on_mrp"]["lowest_products"][0]["product_name"] == "Neem Oil"
    assert d["by_category"] == {"Fertiliser": 3, "Micro": 1, "Pesticide": 1}
    assert d["attention"]["products_needing_attention"] == 3
    assert d["attention"]["by_issue"] == {"not mapped to me yet": 1, "no buying price": 1, "buying price above MRP": 1, "no image": 2}
    assert out["note"]["scan"] == {"products_read": 5, "products_matching": 5, "complete": True}


def test_totals_read_every_page():
    many = [{**F.CATALOG[0], "sku_code": f"X{i}", "product_name": f"Item {i}"} for i in range(230)]
    out = run("get_sub_dealer_catalog_totals", handler=F.make_backend(catalog=many))
    assert out["data"]["products"] == 230 and out["note"]["scan"]["complete"] is True


# =================================== catalog and stock side by side ===================================
def test_stock_summary_joins_catalog_and_stock_by_sku_code():
    extra = {**INV.PRODUCTS[0], "sku_code": "OLD-1", "product_name": "Old Stock", "total_available_qty": 3.0}
    out = run("get_sub_dealer_catalog_stock_summary", handler=F.make_backend(stock_products=[*INV.PRODUCTS, extra]))
    d = out["data"]
    assert d["catalog"] == {"products": 5, "in_stock": 3, "not_in_stock": 2, "in_stock_pct": 60.0}
    assert sorted(d["not_in_stock"]["products"]) == ["Sulphur", "Zinc"] and d["not_in_stock"]["pending_mapping"] == 1
    assert d["stock_value"]["at_buying_price"] == 115 * 288 + 20 * 1100 + 7 * 340 == 57500
    assert d["stock_value"]["at_mrp"] == 115 * 320 + 20 * 1200 + 7 * 330
    assert d["stock_value"]["potential_margin"] == 115 * 32 + 20 * 100 + 7 * (330 - 340) == 5610
    assert d["low_stock"]["count"] == 2 and d["low_stock"]["products"][0] == {"product_name": "Old Stock", "units": 3.0}
    assert d["stock_not_in_catalog"] == {"count": 1, "products": ["Old Stock"]}
    assert out["note"]["scan"]["complete"] is True


def test_stock_summary_reads_past_100_stocked_products_and_honours_low_below():
    many = [{**INV.PRODUCTS[1], "sku_code": f"X{i}", "product_name": f"Item {i}", "total_available_qty": float(i + 1)} for i in range(150)]
    out = run("get_sub_dealer_catalog_stock_summary", {"low_below": 5}, F.make_backend(stock_products=many))
    assert out["data"]["stock"]["products"] == 150 and out["data"]["low_stock"]["count"] == 4 and out["data"]["stock_not_in_catalog"]["count"] == 150


# =================================== odd shapes ===================================
def test_odd_shapes_never_raise():
    names = ("list_sub_dealer_catalog_categories", "list_sub_dealer_catalog_products", "get_sub_dealer_catalog_totals",
             "get_sub_dealer_catalog_stock_summary")
    for reply in ([], None, "text", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"products": 3, "total": "x"}},
                  {"data": {"products": [{"dsp": "x", "mrp": [], "is_pending": 1}], "total": 1}}, {"data": {"catalogs": "x"}}):
        for name in names:
            args = {"only": "attention"} if name == "list_sub_dealer_catalog_products" else {}
            msg = invoke(name, args, lambda r, reply=reply: httpx.Response(200, json=reply), SD)
            assert msg.status != "error", (name, reply)
            json.loads(msg.content)

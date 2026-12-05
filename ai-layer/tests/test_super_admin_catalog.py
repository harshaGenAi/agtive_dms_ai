"""The Super Admin catalogue tools: what each keeps, drops and adds.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json

import httpx
import pytest

from tests import super_admin_catalog_fixture as F
from tests.test_core import BASE_PATH, invoke
from tools._base import UserContext

SA = UserContext(token="t", user_id="u1", org_id="PLT1", org_type="PLATFORM", role="Super Admin", allowed_modules=set())
ARGS = {"partner_id": "PRT00009"}
LEAKS = ("sku-1", "image_url", "https://", "farmer_address", "Guntur", "SAP1", "sap_material_code", "document_url", "brand_auth",
         "9876543210", "audit_id", "owner_phone", "old/u.png", "new/u.png")


def run(tool, args=None, handler=F.backend):
    return json.loads(invoke(tool, args or {}, handler, SA).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def wrapper(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, wrapper), seen


def live():
    return [p for p in F.PRODUCTS if not p["is_archived"]]


# =================================== stat cards ===================================
def test_stats_shares_and_scope():
    out, seen = recorded("admin_get_catalog_stats")
    assert seen[0].url.path == BASE_PATH + "/products/admin-catalog/stats"
    d = out["data"]
    assert (d["active_pct"], d["inactive_pct"], d["seasonal_pct"]) == (round(6 * 100 / 8, 1), round(2 * 100 / 8, 1), round(2 * 100 / 8, 1))
    assert "database" in d["scope"] and d["total"] == 8


def test_partner_summary_shares_location_and_no_raw_source():
    out, seen = recorded("admin_get_partner_catalog_summary", ARGS)
    assert seen[0].url.path == BASE_PATH + "/products/admin-catalog/partners/PRT00009/summary"
    d = out["data"]
    assert d["archived_pct_of_all"] == round(1 * 100 / 5, 1) == 20.0 and d["active_pct"] == 75.0
    assert d["catalog_location"] == "the partner's own database" and "source" not in d


# =================================== products ===================================
def test_product_list_keeps_a_few_fields_names_categories_and_flags():
    out, seen = recorded("admin_list_partner_catalog_products", ARGS)
    product_calls = [r for r in seen if r.url.path.endswith("/products")]
    assert dict(product_calls[0].url.params)["limit"] == "25"
    rows = {r["name"]: r for r in out["data"]}
    assert set(rows) == {p["name"] for p in live()}
    urea = rows["Urea"]
    assert urea["category"] == "Fertiliser" and urea["mrp_discount_pct"] == round((300 - 270) * 100 / 300, 1) == 10.0
    assert urea["is_on_offer"] is True and urea["has_image"] is True and urea["attention"] == []
    assert rows["DAP"]["selling_above_mrp"] is True and "selling price above MRP" in rows["DAP"]["attention"]
    assert rows["Zinc"]["has_price"] is False and {"no price", "no image", "no HSN code", "no GST", "inactive"} <= set(rows["Zinc"]["attention"])
    text = json.dumps(out)
    for gone in LEAKS + ("long_description", "brand_id", "stock"):
        assert gone not in text, gone
    pt = out["note"]["page_totals"]
    assert (pt["products"], pt["no_price"], pt["no_image"], pt["on_offer"]) == (4, 1, 1, 1)


def test_product_list_passes_filters():
    out, seen = recorded("admin_list_partner_catalog_products", {**ARGS, "category_id": "c3", "limit": 2, "archived": True})
    q = dict([r for r in seen if r.url.path.endswith("/products")][0].url.params)
    assert q["category_id"] == "c3" and q["limit"] == "2" and q["archived"] == "true"
    assert [r["name"] for r in out["data"]] == ["Old Seed"]


def test_partner_totals_are_over_every_row_and_have_no_stock():
    many = [dict(p, sku_id=f"s{i}", name=f"P{i}", is_archived=False, category_id="c1") for i, p in enumerate(F.PRODUCTS * 46)]  # 230 rows
    out, seen = recorded("admin_get_partner_catalog_totals", ARGS, F.make_backend(products=many))
    d = out["data"]
    assert d["products"]["count"] == 230 and len([r for r in seen if r.url.path.endswith("/products")]) == 3
    assert out["note"]["scan"]["complete"] is True and out["note"]["scan"]["orders_read"] == 230
    assert "stock" not in d
    assert d["by_category"][0]["name"] == "Fertiliser" and d["by_category"][0]["products"] == 230
    assert d["products"]["active"] == sum(bool(p["is_active"]) for p in many)
    assert "out_of_stock" not in json.dumps(d)


def test_partner_totals_figures_for_the_small_catalog():
    d = run("admin_get_partner_catalog_totals", ARGS)["data"]
    rows = live()
    priced = [p for p in rows if p["selling_price"] > 0]
    assert d["products"]["count"] == 4 and d["pricing"]["no_price"] == 1 and d["pricing"]["with_price"] == len(priced)
    assert d["pricing"]["avg_selling_price"] == round(sum(p["selling_price"] for p in priced) / len(priced), 2)
    assert d["pricing"]["selling_above_mrp"] == 1 and d["data_quality"]["no_image"] == 1 and d["data_quality"]["no_hsn_code"] == 1
    assert {g["name"]: g["products"] for g in d["by_category"]} == {"Fertiliser": 2, "Micronutrient": 1, "Crop Protection": 1}
    assert d["attention"]["no price"]["examples"] == ["Zinc"]


# =================================== seasonal offers ===================================
def status_of(o):
    return "upcoming" if o["start_date"] > F.day(0) else "expired" if o["end_date"] < F.day(0) else "active"


def test_offer_list_names_category_and_status_today_without_ids_or_links():
    out, seen = recorded("admin_list_seasonal_offers")
    offer_calls = [r for r in seen if r.url.path.endswith("/admin-catalog/seasonal-offers")]
    assert dict(offer_calls[0].url.params)["limit"] == "25"
    rows = {r["name"]: r for r in out["data"]}
    assert {n: r["status_today"] for n, r in rows.items()} == {o["name"]: status_of(o) for o in F.OFFERS}
    assert rows["Urea"]["seasonal_discount_pct"] == round((270 - 243) * 100 / 270, 1) == 10.0 and rows["Urea"]["days_left"] == 3
    assert rows["Neem Oil"]["days_to_start"] == 5 and rows["Urea"]["category"] == "Fertiliser"
    for gone in ("sku-", "image_url", "season_id", "catalog_source", "https://"):
        assert gone not in json.dumps(out), gone
    assert out["note"]["page_totals"]["by_status"] == {"active": 2, "upcoming": 1, "expired": 1}


def test_offer_status_filter_reads_everything_and_totals_exactly():
    out = run("admin_list_seasonal_offers", {"status": "active", "limit": 1})
    assert [r["name"] for r in out["data"]] == ["Urea"] and out["note"]["rows_total"] == 2
    assert out["note"]["scan"]["complete"] is True


def test_offer_totals_group_everything():
    d = run("admin_get_seasonal_offer_totals")["data"]
    assert d["offers"] == 4 and d["by_status"] == {"active": 2, "upcoming": 1, "expired": 1}
    assert d["products_with_offers"] == 4 and d["owners_with_offers"] == 2
    assert d["by_owner"] == {"DLR00001": 2, "PRT00009": 2} and d["by_festival"]["Kharif"] == 2
    assert d["ending_within_7_days"] == {"count": 1, "examples": [{"name": "Urea", "days_left": 3}]}
    disc = [round((s - sea) * 100 / s, 1) for _, _, _, _, _, s, sea, *_ in F.OFFER_SPEC]
    assert d["avg_seasonal_discount_pct"] == round(sum(disc) / 4, 1) and d["biggest_discount_pct"] == max(disc)


def test_offer_totals_for_one_partner_use_the_partner_route():
    out, seen = recorded("admin_get_seasonal_offer_totals", ARGS)
    assert any("/partners/PRT00009/seasonal-offers" in r.url.path for r in seen)


# =================================== audit trail ===================================
def test_audit_rows_keep_names_and_changed_fields_and_hide_links_and_contacts():
    out, seen = recorded("admin_list_catalog_audit_logs")
    assert dict([r for r in seen if r.url.path.endswith("/audit-logs")][0].url.params)["limit"] == "25"
    first = out["data"][0]
    assert first["performed_by_name"] == "Asha Rao" and first["days_ago"] == 1 and first["created_on"] == F.day(-1)
    assert "selling_price" in first["changed_fields"]
    shown = {c["field"]: c for c in first["change_details"]}
    assert shown["selling_price"]["from"] == "260" and shown["selling_price"]["to"] == "270"
    text = json.dumps(out)
    for gone in ("audit_id", "9876543210", '"changes"', "old/u.png", "new/u.png", "https://"):
        assert gone not in text, gone
    pt = out["note"]["page_totals"]
    assert pt["entries"] == 5 and pt["by_record_type"]["PRODUCT"] == 3 and pt["by_person"] == {"Ravi Kumar": 3, "Asha Rao": 2}


def test_audit_filter_is_sent():
    out, seen = recorded("admin_list_catalog_audit_logs", {"entity_type": "BRAND"})
    assert dict(seen[-1].url.params)["entity_type"] == "BRAND" and len(out["data"]) == 1


def test_audit_totals_count_every_entry():
    d = run("admin_get_catalog_audit_totals")["data"]
    assert d["entries"] == 5 and d["last_7_days"] == 2 and d["last_30_days"] == 3
    assert d["by_record_type"] == {"PRODUCT": 3, "BRAND": 1, "CATEGORY": 1} and d["by_action"] == {"UPDATE": 3, "CREATE": 1, "DELETE": 1}
    assert d["by_person"] == {"Ravi Kumar": 3, "Asha Rao": 2} and d["most_changed_products"] == {"Urea": 2, "DAP": 1}
    assert d["newest_on"] == F.day(-1) and d["oldest_on"] == F.day(-60)
    assert "9876543210" not in json.dumps(d)


def test_audit_totals_read_every_page():
    many = [dict(F.AUDIT[0], audit_id=f"x{i}") for i in range(230)]
    out = run("admin_get_catalog_audit_totals", {}, F.make_backend(audit_rows=many))
    assert out["data"]["entries"] == 230 and out["note"]["scan"]["complete"] is True


# =================================== odd replies ===================================
CATALOG_TOOLS = ["admin_get_catalog_stats", "admin_list_seasonal_offers", "admin_get_partner_catalog_summary", "admin_list_partner_catalog_products",
                 "admin_list_partner_seasonal_offers", "admin_list_catalog_audit_logs", "admin_get_partner_catalog_totals",
                 "admin_get_seasonal_offer_totals", "admin_get_catalog_audit_totals"]


@pytest.mark.parametrize("body", [None, [], "x", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"total": "n"}}])
@pytest.mark.parametrize("tool", CATALOG_TOOLS)
def test_odd_replies_never_raise(tool, body):
    handler = lambda request: httpx.Response(200, json=body)
    result = invoke(tool, {"partner_id": "P1"}, handler, SA)
    assert isinstance(result.content, str) and json.loads(result.content)["ok"] in (True, False)

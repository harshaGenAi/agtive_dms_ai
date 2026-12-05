"""Super Admin partner directory tools, checked against plain code over the made-up data in super_admin_partner_directory_fixture.py."""
import json
from unittest import mock

import httpx
import pytest

from tests.fixtures.super_admin import partner_directory as fx
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

SA = UserContext(token="t", user_id="u1", org_id=None, org_type="PLATFORM", allowed_modules=set())
TOOLS = ("admin_list_partner_directory", "admin_get_partner_directory_totals", "admin_list_available_partner_databases",
         "admin_list_active_partners_with_db_status", "admin_get_partner_directory_entry", "admin_list_partner_isolated_products",
         "admin_get_partner_isolated_product_totals")
ARGS = {"admin_get_partner_directory_entry": {"entry_id": "3"}, "admin_list_partner_isolated_products": {"partner_id": "p-1"},
        "admin_get_partner_isolated_product_totals": {"partner_id": "p-1"}}
PRIVATE = (fx.DB_USER, fx.STAFF_ID, fx.FARMER_ADDRESS, "db_user", "db_port", "created_by", "updated_by", "secret_provider", "farmer_address",
           "document_url", "sap_material", "secret.pdf")


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or ARGS.get(tool, {}), backend, SA).content
    out = json.loads(text)
    out["_text"], out["_calls"] = text, backend.calls
    return out


def clean(out):
    for s in PRIVATE:
        assert s not in out["_text"], s


def test_directory_page_has_stage_flags_and_no_login_or_staff_ids():
    out = run("admin_list_partner_directory")
    clean(out)
    rows = out["data"]
    assert out["_calls"][-1][0].endswith("/partner-directory/") and out["_calls"][-1][1]["limit"] == "25" and len(rows) == 25
    assert set(rows[0]) == {"partner_directory_id", "partner_id", "name", "db_host", "db_name", "status", "partner_synced", "total_schemas", "created_at",
                            "updated_at", "stage", "is_assigned", "is_usable", "is_free", "days_since_created", "days_since_updated"}
    first = rows[0]  # i=0: failed, NEW, linked to p-0
    assert first["stage"] == "connection or provisioning failed" and first["is_usable"] is False and first["days_since_created"] == 0
    live = next(r for r in rows if r["status"] == "active" and r["partner_synced"] == "ACTIVE")
    assert live["stage"] == "live" and live["is_usable"] is True and live["is_assigned"] is True
    pt = out["note"]["page_totals"]
    assert pt["entries"] == 25 and sum(pt["by_status"].values()) == 25 and pt["usable"] == sum(r["is_usable"] for r in rows)
    assert out["note"]["rows_total"] == 130


def test_directory_totals_read_every_page_and_match_plain_counts():
    out = run("admin_get_partner_directory_totals")
    clean(out)
    d, rows = out["data"], fx.ENTRIES
    assert out["note"]["scan"] == {"entries_read": 130, "entries_matching": 130, "complete": True}
    assert len([c for c in out["_calls"] if c[0].endswith("/partner-directory/")]) == 2
    assert d["entries"] == 130 and d["by_status"]
    assert d["by_status"]["failed"] == sum(r["status"] == "failed" for r in rows) == d["failed"]["count"]
    assert d["by_partner_synced"]["NEW"] == sum(r["partner_synced"] == "NEW" for r in rows)
    free = sum(r["status"] == "active" and r["partner_synced"] == "NEW" and not r["partner_id"] for r in rows)
    usable = sum(r["status"] == "active" and r["partner_synced"] != "NEW" for r in rows)
    assert d["free_databases"] == free and d["usable"] == usable and d["total_schemas"] == sum(r["total_schemas"] for r in rows)
    assert d["linked_to_a_partner"] == sum(bool(r["partner_id"]) for r in rows) and d["created_last_30_days"] == 31
    assert d["status_by_partner_synced"]["failed"]["NEW"] == sum(r["status"] == "failed" and r["partner_synced"] == "NEW" for r in rows)
    assert len(d["failed"]["names"]) == 10 and d["inactive"]["names"][0].startswith("Partner DB")
    only = run("admin_get_partner_directory_totals", {"status": "failed"})
    assert only["data"]["entries"] == d["failed"]["count"] and only["_calls"][0][1]["status"] == "failed"


def test_directory_totals_say_when_the_page_cap_is_hit():
    out = run("admin_get_partner_directory_totals", backend=fx.Backend(entries=fx.make_entries(2100)))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["entries_read"] == 2000 and scan["entries_matching"] == 2100 and "entries" in scan["warning"]


def test_entry_and_available_lists_carry_flags_and_counts():
    out = run("admin_get_partner_directory_entry")
    clean(out)
    assert out["data"]["partner_directory_id"] == 3 and out["data"]["stage"] and "db_name" in out["data"]
    av = run("admin_list_available_partner_databases")
    clean(av)
    assert av["note"]["totals"]["available_databases"] == len(av["data"]) and all(r["partner_synced"] == "NEW" for r in av["data"])
    assert av["note"]["totals"]["already_linked_to_a_partner"] == sum(r["is_assigned"] for r in av["data"])


def test_reachability_totals_labels_and_no_port():
    out = run("admin_list_active_partners_with_db_status")
    clean(out)
    t = out["note"]["totals"]
    assert t["partners_checked"] == 4 and t["reachable"] == 2 and t["unreachable"] == 2 and t["unreachable_pct"] == 50.0
    assert t["unreachable_partners"] == ["Bharat Seeds", "Odd Co"] and t["by_reason"] == {"something_new": 1, "timeout": 1}
    assert t["avg_response_ms"] == 250.0 and t["max_response_ms"] == 380 and t["slowest_reachable"][0] == {"name": "Quiet Co", "response_time_ms": 380}
    labels = {r["name"]: r["reason_label"] for r in out["data"]}
    assert labels["Bharat Seeds"] == "the server did not answer in time" and labels["Odd Co"] == "an unclassified connection problem"


def test_isolated_products_page_flags_problems_and_hides_private_fields():
    out = run("admin_list_partner_isolated_products")
    clean(out)
    rows = out["data"]
    assert out["_calls"][-1][1]["limit"] == "25" and out["_calls"][-1][0].endswith("/partner-directory/p-1/products") and len(rows) == 25
    assert "category" not in rows[0] and "stock_quantity" not in rows[0]
    first = rows[0]  # i=0: no price, no image, no hsn, unpublished
    assert first["has_price"] is False and first["has_image"] is False
    assert {"no price", "no image", "no HSN code", "inactive"} <= set(first["attention"])
    assert rows[1]["mrp_discount_pct"] == 10.0
    pt = out["note"]["page_totals"]
    assert pt["products"] == 25 and pt["no_price"] == sum(i % 20 == 0 for i in range(25)) == 2 and pt["no_image"] == 5


def test_isolated_product_totals_read_every_page_and_match_plain_counts():
    out = run("admin_get_partner_isolated_product_totals")
    clean(out)
    d, rows = out["data"], fx.PRODUCTS
    assert out["note"]["scan"] == {"products_read": 130, "products_matching": 130, "complete": True}
    assert d["products"]["count"] == 130 and d["products"]["published"] == sum(r["is_published"] for r in rows)
    assert d["products"]["inactive"] == sum(not r["is_active"] for r in rows) and d["products"]["featured"] == sum(r["feature_products"] for r in rows)
    assert d["pricing"]["no_price"] == sum(r["selling_price"] == 0 for r in rows) and d["pricing"]["avg_discount_pct"] == 10.0
    assert d["data_quality"]["no_image"] == sum(r["image_url"] is None for r in rows) and d["data_quality"]["no_hsn_code"] == sum(r["hsn_code"] is None for r in rows)
    assert "by_category" not in d and "stock" not in d and "out of stock" not in d["attention"]
    assert {g["name"] for g in d["by_brand"]} == {"Brand 0", "Brand 1", "Brand 2"} and d["attention"]["no price"]["count"] == d["pricing"]["no_price"]


def test_a_partner_database_that_is_not_active_is_a_clear_failure_not_a_crash():
    out = run("admin_list_partner_isolated_products", backend=fx.Backend(product_status=400))
    assert out["ok"] is False and "400" in out["error"]
    out = run("admin_get_partner_isolated_product_totals", backend=fx.Backend(product_status=400))
    assert out["ok"] is False


ODD = ({"data": []}, {"data": None}, {"data": [1, "x"]}, {"data": {"status": "x"}}, {"data": [None, 3, {"created_at": "bad", "total_schemas": "n"}], "total": 3},
       {"data": [{"is_reachable": None, "response_time_ms": "slow"}]}, [], None)


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("body", ODD)
def test_odd_shapes_never_raise(tool, body):
    out = json.loads(invoke(tool, ARGS.get(tool, {}), lambda r: httpx.Response(200, json=body), SA).content)
    assert isinstance(out, dict) and "ok" in out

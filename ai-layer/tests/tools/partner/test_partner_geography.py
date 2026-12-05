"""The partner geography and territory tools (PRT013): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import geography as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


by_name = lambda out: {r["name"]: r for r in out["data"]}


# =================================== list_territories ===================================
def test_list_keeps_20_fields_adds_4_and_drops_the_rest():
    row = by_name(run("list_territories"))["Hyderabad Central"]
    base = [k for k in row if k not in ("dealer_count", "network_size", "is_split_child", "days_since_created")]
    assert len(base) == 20 and len(row) == 24
    for gone in ("zone_id", "custom_zone_id", "district_id", "pincode_id", "division_id", "is_deleted", "updated_at", "created_by", "zone_name",
                 "district_name", "pincode_code", "division_name", "division_ids", "district_ids", "mandal_ids", "mandal_names", "district_mandals",
                 "selected_village_ids", "selected_village_names", "selected_village_count", "dealer"):
        assert gone not in row, gone
    assert row["dealers"] == [{"dealer_name": "Green Agro", "dealer_code": "DC001"}, {"dealer_name": "Sunrise Traders", "dealer_code": "DC002"}]


def test_list_figures():
    rows = by_name(run("list_territories"))
    hc, hn = rows["Hyderabad Central"], rows["Hyderabad North"]
    assert (hc["dealer_count"], hc["network_size"], hc["is_split_child"], hc["days_since_created"]) == (2, 11, False, 183)
    assert (hn["is_split_child"], hn["parent_territory_id"], hn["level"]) == (True, 1, "SUBZONE")
    assert (rows["Guntur"]["status"], rows["Guntur"]["dealer_count"], rows["Guntur"]["network_size"]) == ("Unassigned", 0, 0)


def test_list_page_totals_and_the_page_size_default():
    out, seen = recorded("list_territories")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25" and out["note"]["rows_total"] == 6
    assert t["territories"] == 6 and t["by_level"] == {"REGION": 1, "TERRITORY": 4, "SUBZONE": 1}
    assert t["by_status"] == {"Assigned": 4, "Unassigned": 2}
    assert (t["dealers"], t["sub_dealers"], t["retailers"], t["mandals"], t["villages"]) == (5, 6, 9, 16, 295)
    assert "this page" in t["scope"]


def test_list_sends_every_filter_and_the_status_filter_works():
    _, seen = recorded("list_territories", {"state_id": "STA-001", "level": "TERRITORY", "division_id": 20, "parent_territory_id": 1,
                                            "status": "Assigned", "search": "hyd", "zone_id": "Z1", "district_id": "D1", "skip": 5, "limit": 10})
    q = seen[0].url.params
    assert (q["state_id"], q["level"], q["division_id"], q["parent_territory_id"], q["status"], q["skip"], q["limit"]) == \
           ("STA-001", "TERRITORY", "20", "1", "Assigned", "5", "10")
    un = run("list_territories", {"status": "Unassigned"})
    assert sorted(by_name(un)) == ["Guntur", "Vijayawada"] and un["note"]["rows_total"] == 2


# =================================== get_territory ===================================
def test_detail_has_the_mandals_and_still_drops_the_id_lists():
    d = run("get_territory", {"territory_id": 1})["data"]
    assert d["mandal_names"] == [f"Mandal 1.{i}" for i in range(5)] and d["selected_village_count"] == 1
    assert (d["zone_name"], d["district_name"], d["dealer_count"], d["days_since_created"]) == (None, "Hyderabad", 2, 183)
    for gone in ("mandal_ids", "district_ids", "selected_village_names", "district_mandals", "dealer", "created_by", "division_ids"):
        assert gone not in d, gone


def test_detail_of_an_unknown_territory_is_a_clear_error():
    out = run("get_territory", {"territory_id": 99})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_territory_overview ===================================
def test_overview_keeps_the_numbers_adds_the_coverage_figures_and_drops_total_partners():
    d = run("get_territory_overview")["data"]
    assert (d["active_territories"], d["total_dealers"]) == (5, 5) and "total_partners" not in d
    assert (d["states_covered"], d["states_without_dealers"], d["dealers_per_territory"]) == (3, 1, 1.0)
    assert d["top_state"] == {"state_name": "Telangana", "dealer_count": 4}
    assert d["state_coverage"][0] == {"state_id": "STA-001", "state_name": "Telangana", "dealer_count": 4, "percentage": 80.0}


def test_overview_explains_what_it_left_out():
    assert "total_partners" in run("get_territory_overview")["note"]["note"]


def test_overview_with_no_territories_has_no_division_error():
    empty = lambda r: httpx.Response(200, json={"data": {"active_territories": 0, "total_dealers": 0, "total_partners": 1, "state_coverage": []}})
    d = run("get_territory_overview", handler=empty)["data"]
    assert d["dealers_per_territory"] is None and d["top_state"] is None and d["states_covered"] == 0


# =================================== get_top_territories ===================================
def test_top_territories_keeps_only_the_partners_own_and_ranks_them():
    out = run("get_top_territories")
    d = out["data"]
    assert [(t["rank"], t["territory_name"]) for t in d["items"]] == [(1, "Hyderabad Central"), (2, "Hyderabad North"), (3, "Bengaluru East")]
    assert [t["share_of_my_sales_pct"] for t in d["items"]] == [62.5, 25.0, 12.5]
    assert [t["avg_order_value"] for t in d["items"]] == [12500.0, 20000.0, None]
    assert d["total_sales"] == 800000.0 and d["period_label"] == "This Month"
    assert "Other Partner" not in json.dumps(out) and "TRT-901" not in json.dumps(out) and "900000" not in json.dumps(out)
    assert out["note"]["only_my_territories"].startswith("2 territories of other partners were left out")


def test_top_territories_reads_the_top_50_and_applies_the_limit_afterwards():
    out, seen = recorded("get_top_territories", {"limit": 2})
    assert [r.url.params.get("limit") for r in seen if "top-performing" in r.url.path] == ["50"]
    assert [t["territory_name"] for t in out["data"]["items"]] == ["Hyderabad Central", "Hyderabad North"]


def test_top_territories_show_nothing_when_the_partners_own_ids_cannot_be_read():
    def handler(request):
        if request.url.path.endswith("/top-performing"):
            return F.backend(request)
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_top_territories", handler=handler)
    assert out["ok"] is False and "Other Partner" not in json.dumps(out)


# =================================== get_territory_totals ===================================
def test_totals_counts_assigned_unassigned_and_levels():
    d = run("get_territory_totals")["data"]
    assert d["territories"] == {"count": 6, "active": 5, "assigned": 4, "unassigned": 2, "unassigned_pct": 33.3, "split_children": 1}
    assert d["unassigned_names"] == ["Guntur", "Vijayawada"] and d["by_level"] == {"TERRITORY": 4, "SUBZONE": 1, "REGION": 1}


def test_totals_by_state_and_zone():
    d = run("get_territory_totals")["data"]
    assert list(d["by_state"]) == ["Telangana", "Andhra Pradesh", "Karnataka"]
    assert d["by_state"]["Telangana"] == {"territories": 3, "assigned": 3, "dealers": 4, "mandals": 10}
    assert d["by_state"]["Andhra Pradesh"] == {"territories": 2, "assigned": 0, "dealers": 0, "mandals": 4}
    assert d["by_zone"]["South Zone"] == {"territories": 5, "assigned": 3, "dealers": 4, "mandals": 14} and d["by_zone"]["West Zone"]["dealers"] == 1


def test_totals_network_and_coverage():
    d = run("get_territory_totals")["data"]
    assert (d["network"]["dealers"], d["network"]["sub_dealers"], d["network"]["retailers"], d["network"]["dealers_per_territory"]) == (5, 6, 9, 0.8)
    assert d["network"]["most_dealers"] == [{"territory": "Hyderabad Central", "dealers": 2}, {"territory": "Bengaluru East", "dealers": 1},
                                            {"territory": "Hyderabad North", "dealers": 1}, {"territory": "Warangal", "dealers": 1}]
    assert d["coverage"] == {"districts": 5, "mandals": 16, "villages": 295, "territories_with_no_mandals": 1}


def test_totals_for_one_state_and_the_scan_note():
    out, seen = recorded("get_territory_totals", {"state_id": "STA-002"})
    assert out["data"]["territories"]["count"] == 2 and out["data"]["scope"] == {"state_id": "STA-002"}
    assert out["note"]["scan"] == {"orders_read": 2, "orders_matching": 2, "complete": True}
    assert seen[0].url.params["state_id"] == "STA-002"


def test_totals_with_no_territories_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_territory_totals", handler=empty)["data"]
    assert d["territories"]["unassigned_pct"] is None and d["network"]["dealers_per_territory"] is None


# =================================== zones, divisions, states, districts ===================================
def test_zones_keep_and_drop_fields_and_add_figures():
    rows = by_name(run("list_custom_zones"))
    south = rows["South Zone"]
    for gone in ("state_ids", "created_by", "is_deleted", "updated_at"):
        assert gone not in south, gone
    assert (south["state_count"], south["days_since_created"], south["state_names"]) == (2, 244, ["Telangana", "Andhra Pradesh"])
    assert (rows["Empty Zone"]["state_count"], rows["Empty Zone"]["is_active"]) == (0, False)


def test_zone_detail_and_default_page():
    out, seen = recorded("list_custom_zones", {"search": "south"})
    assert seen[0].url.params["limit"] == "25" and seen[0].url.params["search"] == "south"
    d = run("get_custom_zone", {"custom_zone_id": 11})["data"]
    assert (d["name"], d["state_count"], d["mandal_count"]) == ("West Zone", 1, 2)


def test_divisions_get_district_names_from_the_map_and_lose_the_id_lists():
    rows = by_name(run("list_divisions"))
    hyd = rows["Hyderabad Division"]
    assert hyd["district_names"] == ["Hyderabad", "Warangal"] and rows["Spare Division"]["district_names"] == []
    for gone in ("mandal_ids", "district_mandals", "created_by", "is_deleted", "updated_at"):
        assert gone not in hyd, gone
    assert run("list_divisions", {"state_id": "STA-002"})["note"]["rows_total"] == 1
    assert run("get_division", {"division_id": 21})["data"]["district_names"] == ["Guntur"]


def test_states_and_districts_keep_the_lookup_fields_and_ask_for_100():
    out, seen = recorded("list_states")
    assert seen[0].url.params["limit"] == "100"
    assert out["data"][0] == {"state_id": "STA-001", "name": "Telangana", "is_active": True}
    districts, seen = recorded("list_districts", {"state_id": "STA-001"})
    assert [d["name"] for d in districts["data"]] == ["Hyderabad", "Warangal"] and seen[0].url.params["limit"] == "100"
    assert districts["data"][0] == {"district_id": "DIS-001", "name": "Hyderabad", "state_id": "STA-001", "is_active": True, "in_use": True}


def test_geography_totals():
    out = run("get_geography_totals")
    z, d = out["data"]["zones"], out["data"]["divisions"]
    assert (z["count"], z["active"], z["zones_with_no_states"], z["mandals"]) == (3, 2, 1, 16)
    assert z["states_covered"] == ["Andhra Pradesh", "Karnataka", "Telangana"]
    assert (d["count"], d["active"], d["divisions_with_no_mandals"], d["mandals"]) == (3, 2, 1, 12)
    assert d["per_state"] == {"Telangana": 2, "Andhra Pradesh": 1}
    assert out["note"]["zones_scan"]["complete"] is True and out["note"]["divisions_scan"]["complete"] is True

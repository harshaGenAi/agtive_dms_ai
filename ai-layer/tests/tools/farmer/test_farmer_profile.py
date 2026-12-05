"""Farmer profile tools: slimmed record, land totals, crop totals, privacy. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.farmer.profile import ACCOUNT, CROPS, LAND
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="FRM00001", org_type="FARMER", allowed_modules=set())
SECRETS = ("9876543210", "9123456780", "ramesh@example.com", "ABCDE1234F", "123412341234", "000111222", "BANK0001", "u-secret",
           "FRM0001", "DOC-99", "doc.pdf", "Plot 4", "geo_fence", "reportingManager", "Boss")


def make_backend(account=None):
    seen = []

    def backend(request):
        seen.append(dict(request.url.params))
        if request.url.path.endswith("/users/me/details"):
            body = ACCOUNT if account is None else account
            wanted = {k.strip() for k in request.url.params.get("fields", "").split(",") if k.strip()}
            return httpx.Response(200, json={"data": {k: v for k, v in body.items() if not wanted or k in wanted}})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, backend=None, ctx=CTX):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, {}, backend, ctx).content
    return json.loads(text), text, backend


def acres(a, unit):
    return a * {"Acre": 1, "Hectare": 2.47105, "Guntha": 0.025}[unit]


def test_profile_has_name_address_and_no_contact_or_ids():
    out, text, backend = run("get_my_farmer_profile")
    d = out["data"]
    assert d["name"] == "Ramesh Patil" and d["age_years"] == 35          # born 1990-12-05, birthday is tomorrow
    assert d["address"] == {"village": "Khed", "city": "Nashik", "state": "Maharashtra", "pincode": "422001"}
    assert d["preferred_dealer"] == "Green Agro" and d["fpo_member_of"] == "Nashik Growers FPO" and d["member_since"] == "2026-03-14"
    assert d["kyc_status"] == "VERIFIED"
    for s in SECRETS:
        assert s not in text, s
    assert "bank_detail" not in backend.seen[0]["fields"] and "panNumber" not in backend.seen[0]["fields"]


def test_profile_farm_summary_matches_plain_sums():
    d = run("get_my_farmer_profile")[0]["data"]["farm_summary"]
    total = sum(acres(p["area"], p["area_unit"]) for p in LAND if p["area"])
    assert d["parcels"] == 4 and d["total_acres"] == round(total, 2) and d["crops_count"] == 4
    assert d["crop_names"] == sorted({c["crop"] for c in CROPS})


def test_land_and_crops_totals():
    out, text, _ = run("get_my_farm_land_and_crops")
    d = out["data"]
    ls, cs = d["land_summary"], d["crop_summary"]
    assert ls["total_acres"] == round(4 + 2 * 2.47105 + 40 * 0.025, 2) == 9.94
    assert ls["parcels"] == 4 and ls["parcels_without_area"] == 1
    assert ls["acres_by_ownership"]["Own"] == 4.0 and ls["acres_by_ownership"]["Leased"] == 5.94
    assert ls["leases_expired"] == 1                                      # ended 2026-11-01
    assert [x["lease_expiry_date"] for x in ls["leases_ending_soon"]] == ["2027-01-10"]   # 37 days left
    assert ls["leases_ending_soon"][0]["lease_days_left"] == 37
    assert cs["crops_count"] == 4 and cs["crop_names"] == ["Onion", "Paddy", "Wheat"]
    assert cs["acres_by_crop"]["Paddy"] == 4.5 and cs["acres_by_season"]["Rabi"] == round(2 + 1.5 + 2.47105, 2)
    for s in SECRETS:
        assert s not in text, s
    assert d["land_holdings"][1]["acres"] == 4.942 and d["land_holdings"][2]["acres"] == 1.0


def test_unknown_unit_is_not_added():
    acct = {**ACCOUNT, "land_holdings": [{"area": 5, "area_unit": "Bigha"}, {"area": 2, "area_unit": None}]}
    d = run("get_my_farm_land_and_crops", make_backend(acct))[0]["data"]["land_summary"]
    assert d["total_acres"] == 2.0 and d["parcels_without_area"] == 1


def test_odd_shapes_do_not_raise():
    for body in ({}, {"land_holdings": None, "crop_details": "x"}, {"land_holdings": [1, None]}, {"data": 1}):
        for tool in ("get_my_farmer_profile", "get_my_farm_land_and_crops"):
            assert run(tool, make_backend(body))[0]["ok"] is True
    for payload in ([], "text"):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in ("get_my_farmer_profile", "get_my_farm_land_and_crops"):
            assert json.loads(invoke(tool, {}, handler, CTX).content)["ok"] is True
    for tool in ("get_my_farmer_profile", "get_my_farm_land_and_crops"):     # an empty body is a clean failure, not a raise
        assert json.loads(invoke(tool, {}, lambda r: httpx.Response(200), CTX).content)["ok"] is False


def test_tools_are_farmer_only():
    for name in ("get_my_farmer_profile", "get_my_farm_land_and_crops"):
        assert BY_NAME[name].metadata["roles"] == ["farmer"]

"""FPO profile tools: whitelisted answers, tax and contact privacy, crop totals, odd shapes. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.fpo.profile import ADDRESSES, BASIC, CONTACTS, OPERATIONAL, SECRETS, SUMMARY, TAX
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="FPO00001", org_type="FPO", allowed_modules=set())
ROUTES = {"/fpo/organization/basic-details": BASIC, "/fpo/organization/contacts": CONTACTS, "/fpo/organization/addresses": ADDRESSES,
          "/fpo/organization/operational-details": OPERATIONAL, "/fpo/organization/tax-details": TAX,
          "/users/me/farmer-management/summary": SUMMARY}


def make_backend(override=None):
    routes = {**ROUTES, **(override or {})}
    seen = []

    def backend(request):
        seen.append(request.url.path)
        for path, body in routes.items():
            if request.url.path.endswith(path):
                return httpx.Response(200, json={"data": body})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, override=None):
    backend = make_backend(override)
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, {}, backend, CTX).content
    return json.loads(text), text, backend


def no_secrets(text):
    for s in SECRETS:
        assert s not in text, s


def test_basic_details():
    out, text, _ = run("get_my_fpo_basic_details")
    d = out["data"]
    assert d["fpo_name"] == "Nashik Growers FPO" and d["registration_number"] == "REG-2019-0042"
    assert d["registered_years"] == 7.0 and d["submitted_on"] == "2026-11-20" and d["days_since_submitted"] == 14
    assert d["is_verified"] is True and d["remarks"] == "All documents checked"
    no_secrets(text)


def test_contacts_have_names_only():
    out, text, _ = run("get_my_fpo_contacts")
    d = out["data"]
    assert d["authorized_person"] == {"name": "Suresh Jadhav", "designation": "Chairman", "has_phone": True}
    assert d["contact_person"]["name"] == "Meena Kale" and d["contact_person"]["same_as_authorized"] is False
    no_secrets(text)


def test_addresses_no_gps_and_same_flag():
    out, text, _ = run("get_my_fpo_addresses")
    d = out["data"]
    assert d["registered_address"]["one_line"] == "12 Market Road, Near bus stand, Nashik, Nashik, Maharashtra, 422001"
    assert d["same_address"] is True and d["address_summary"]["registered_state"] == "Maharashtra"
    no_secrets(text)
    changed = {"correspondenceAddress": {**ADDRESSES["correspondenceAddress"], "city": "Pune"}}
    assert run("get_my_fpo_addresses", {"/fpo/organization/addresses": {**ADDRESSES, **changed}})[0]["data"]["same_address"] is False


def test_operational_crop_totals_and_roster():
    out, text, backend = run("get_my_fpo_operational_details")
    d = out["data"]
    total = 300 + 50 * 2.47105
    assert d["declared_farmers"] == 520 and d["declared_land_acres"] == 1000 and d["crops_count"] == 3
    assert d["crop_summary"]["total_crop_acres"] == round(total, 2)
    assert d["crop_summary"]["acres_by_crop"] == {"Onion": 300.0, "Grapes": round(50 * 2.47105, 2)}
    assert d["crop_summary"]["crops_without_area"] == 1
    assert d["crop_names"] == ["Grapes", "Onion", "Tomato"]
    assert d["roster"] == {"farmers_on_roster": 500, "declared_minus_roster": 20}
    no_secrets(text)


def test_tax_gives_status_never_numbers():
    out, text, _ = run("get_my_fpo_tax_details")
    d = out["data"]
    assert d["pan_on_file"] is True and d["gst_registered"] is True and d["gst_certificate_status"] == "VERIFIED"
    assert d["gst_jurisdiction"] == "Nashik Range" and d["verified_on"] == "2026-11-25" and d["missing"] == []
    no_secrets(text)
    out, text, _ = run("get_my_fpo_tax_details", {"/fpo/organization/tax-details": {"panNumber": None, "gstCertificate": None}})
    assert out["data"]["gst_registered"] is False and "GST certificate" in out["data"]["missing"]


def test_odd_shapes_do_not_raise_or_leak():
    for tool, path in (("get_my_fpo_basic_details", "basic-details"), ("get_my_fpo_contacts", "contacts"),
                       ("get_my_fpo_addresses", "addresses"), ("get_my_fpo_operational_details", "operational-details"),
                       ("get_my_fpo_tax_details", "tax-details")):
        for odd in ([], None, "text", [{"panNumber": "ABCDE1234F", "mobile": "9811122233"}], {"unexpected": 1},
                    {"authorizedPerson": "x", "contactPerson": [1], "registeredAddress": 5, "crops": "bad", "farmersAndLand": []}):
            _, text, _ = run(tool, {f"/fpo/organization/{path}": odd})
            no_secrets(text)

"""Influencer profile, onboarding and referral tools: facts not values, no sensitive field, totals over every member, odd replies."""
import json
from unittest import mock

import httpx

from tests.fixtures.influencer import profile as fx
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

INF = UserContext(token="t", user_id="u1", org_id=None, org_type="INFLUENCER", allowed_modules=set())
TOOLS = ("get_influencer_my_profile", "get_influencer_my_onboarding", "get_influencer_my_referral_code",
         "get_influencer_referral_summary", "get_influencer_referral_member_stats", "list_influencer_referral_history")
SENSITIVE_KEYS = {"email", "mobile", "phone", "address", "aadhar_number", "pan_number", "documents", "bank_facilities_data",
                  "latitude", "longitude", "whatsapp_number", "alternate_contact_number", "photo_url", "postal_code", "pincode",
                  "father_spouse_name", "signature_image", "upi_id", "user_id", "influencer_id", "city", "address_line1"}


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or {}, backend, INF).content
    out = json.loads(text)
    out["_text"], out["_calls"] = text, backend.calls
    return out


def keys(obj, found=None):
    found = set() if found is None else found
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            keys(v, found)
    elif isinstance(obj, list):
        for v in obj:
            keys(v, found)
    return found


def no_secret(out):
    for s in fx.SECRETS + ("m1@example.com", "98000000", "a1.png", "u-admin"):
        assert s not in out["_text"], s


def test_profile_keeps_facts_and_no_sensitive_value():
    out = run("get_influencer_my_profile")
    d = out["data"]
    no_secret(out)
    assert not keys(d) & SENSITIVE_KEYS
    assert d["name"] == "Ravi Kumar" and d["state"] == "Telangana" and d["district"] == "Nalgonda"
    assert d["age_years"] == 35 and d["member_since"] == "2026-09-01" and d["member_days"] == 94
    assert d["kyc_complete"] is False and d["profile_check"] is False
    assert d["national_id_on_file"] is True and d["tax_id_on_file"] is True and d["documents_uploaded"] == 2
    assert d["bank_account_on_file"] is True and d["bank_accounts"] == 1 and d["payout_method_set"] is True
    assert d["languages_spoken"] == ["Telugu", "Hindi"] and d["crops_dealt"] == ["Paddy", "Cotton"]
    assert out["_calls"] == ["/api/v1/admin/influencers/u1"] or out["_calls"][0].endswith("/admin/influencers/u1")


def test_profile_with_nothing_on_file_and_verified_kyc():
    bare = {"name": "New Person", "status": "active", "kyc_status": "VERIFIED", "date_of_birth": None, "documents": {},
            "bank_facilities_data": [], "created_at": None}
    d = run("get_influencer_my_profile", backend=fx.Backend(profile=bare))["data"]
    assert d["kyc_complete"] is True and d["profile_check"] is True and d["age_years"] is None and d["member_since"] is None
    assert d["national_id_on_file"] is False and d["bank_account_on_file"] is False and d["bank_accounts"] == 0
    assert d["documents_uploaded"] == 0 and d["crops_dealt"] == []


def test_onboarding_gives_progress_not_form_values():
    out = run("get_influencer_my_onboarding")
    d = out["data"]
    no_secret(out)
    assert not keys(d) & SENSITIVE_KEYS and "fullName" not in d and "primaryContactNumber" not in d
    assert d["influencer_code"] == "INF0042" and d["approval_status"] == "PENDING" and d["verification_status"] == "Submitted"
    assert d["completed_steps"] == 5 and d["total_steps"] == 6 and d["completion_percent"] == 83 and d["steps_left"] == 1
    assert d["next_incomplete_step"] == "declaration_consent" and d["missing_mandatory_fields"] == ["declarationDate"]
    assert d["steps"][1]["missing_fields"] == ["declarationAccepted", "declarationDate"]
    assert d["national_id_on_file"] and d["tax_id_on_file"] and d["bank_details_on_file"] and d["photo_on_file"]
    assert d["declaration_accepted"] is False and d["kyc_complete"] is False
    assert "Please resend the PAN card" in d["remarks"] and fx.PHONE not in d["remarks"] and fx.EMAIL not in d["remarks"]


def test_referral_code_and_summary_reuse_the_farmer_figures():
    code = run("get_influencer_my_referral_code")["data"]
    assert code["referral_code"] == "RAVI123" and code["has_code"] is True and code["points_check"] is True
    assert "user_id" not in code
    s = run("get_influencer_referral_summary")["data"]
    assert s["member_count"] == 4 and s["not_yet_awarded"] == 2 and s["awarded_pct"] == 50.0 and "user_id" not in s


def test_member_stats_cover_every_member_and_hide_contacts():
    out = run("get_influencer_referral_member_stats")
    d = out["data"]
    no_secret(out)
    assert d["total_members"] == 4 and d["awarded_members"] == 2 and d["not_yet_awarded"] == 2 and d["awarded_pct"] == 50.0
    assert d["points_awarded"] == 200 and d["by_org_type"] == {"FARMER": 3, "RETAILER": 1} and d["latest_referral_on"] == "2026-12-01"
    assert [m["name"] for m in d["members"]] == ["Dev Shop", "Chitra Farmer", "Bala Farmer", "Anil Farmer"]
    assert not keys(d["members"]) & {"email", "mobile", "user_id", "first_name", "last_name", "avatar", "display_user_id"}
    short = run("get_influencer_referral_member_stats", {"limit": 2})["data"]
    assert len(short["members"]) == 2 and short["members_shown"] == 2 and short["members_listed_of"] == 4 and short["total_members"] == 4
    many = dict(fx.MEMBER_STATS, members=[fx.member(i, f"Person {i}", "SIGNED_UP", "AWARDED", 10, f"2026-10-{i % 28 + 1:02d}T09:00:00")
                                          for i in range(60)], total_members=60, awarded_members=60)
    big = run("get_influencer_referral_member_stats", backend=fx.Backend(members=many))["data"]
    assert len(big["members"]) == 25 and big["points_awarded"] == 600 and big["members_listed_of"] == 60


def test_history_names_the_person_and_totals_every_record():
    out = run("list_influencer_referral_history")
    no_secret(out)
    rows = out["data"]
    assert not keys(rows) & {"referrer_user_id", "new_user_id", "email", "mobile"}
    by = {r["farmer_name"]: r for r in rows}
    assert by["Anil Farmer"]["is_rewarded"] is True and by["Anil Farmer"]["days_to_reward"] == 11
    assert by["Chitra Farmer"]["is_rewarded"] is False and by["Chitra Farmer"]["days_to_reward"] is None
    assert by["Chitra Farmer"]["days_since_referred"] == 14
    t = out["note"]["all_records_totals"]
    assert t["records"] == 4 and t["rewarded"] == 2 and t["not_yet_rewarded"] == 2 and t["points_awarded"] == 200
    assert t["by_referral_status"] == {"SIGNED_UP": 3, "PENDING": 1}
    # a member list that cannot be read only costs the names
    def no_members(request):
        return httpx.Response(500, json={}) if request.url.path.endswith("/members/me") else fx.Backend()(request)
    out = json.loads(invoke("list_influencer_referral_history", {}, no_members, INF).content)
    assert out["ok"] and out["data"][0]["farmer_name"] is None


def test_odd_replies_never_raise():
    for name in TOOLS:
        for body in ([], None, "text", {"data": None}, {"data": [1, "x"]}, {"data": {"members": "x", "total_members": "x"}},
                     {"data": {"registration": [], "onboarding": 3}}, {"data": {"documents": [1], "bank_facilities_data": "x"}}):
            def backend(request, body=body):
                return httpx.Response(200, json=body)
            assert isinstance(json.loads(invoke(name, {}, backend, INF).content), dict), (name, body)
        assert json.loads(invoke(name, {}, lambda r: httpx.Response(500, json={}), INF).content)["ok"] is False

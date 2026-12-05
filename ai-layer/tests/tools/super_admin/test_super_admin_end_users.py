"""Super Admin end-user tools: worked-out figures, totals over every page, and nothing sensitive in any answer."""
import json
from unittest import mock

import pytest

from tests.fixtures.super_admin.end_users import (ACTIVITIES, FEEDBACK, ORDERS, SECRETS, TODAY, USERS, make_backend)
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u9", org_id="", org_type="PLATFORM", allowed_modules=set(), role="Super Admin") \
    if "role" in UserContext.__dataclass_fields__ else UserContext(token="t", user_id="u9", org_id="", org_type="PLATFORM", allowed_modules=set())
ARGS = {"type_name": "Farmer", "user_id": "u-1"}
TOOLS = (("admin_list_end_users", {"type_name": "Farmer"}), ("admin_get_end_user_totals", {"type_name": "Farmer"}),
         ("admin_get_end_user_metrics", {"type_name": "Farmer"}), ("admin_get_end_user", ARGS), ("admin_list_end_user_activities", ARGS),
         ("admin_get_end_user_activity", {**ARGS, "activity_id": "ACT2"}), ("admin_list_end_user_feedback", ARGS),
         ("admin_list_end_user_groups", ARGS), ("admin_list_end_user_members", ARGS), ("admin_list_end_user_orders", ARGS),
         ("admin_get_end_user_order_totals", ARGS))


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def no_secrets(text):
    for s in SECRETS:
        assert s not in text, s


def test_list_is_slim_asks_for_25_and_hides_contacts():
    out, text, backend = run("admin_list_end_users", {"type_name": "Farmer"})
    assert backend.seen[0]["limit"] == "25" and len(out["data"]) == 25
    live = [u for u in USERS if not u["is_deleted"]]
    assert out["note"]["rows_total"] == len(live)
    row = out["data"][0]
    assert row["user_id"] == "u-0" and row["name"] == "Farmer 0" and row["account_status"] == "active" and row["state"] == "Karnataka"
    assert row["kyc_complete"] is True and row["needs_kyc"] is False and row["has_dealer"] is True and row["member_days"] == 0
    assert set(row) <= {"user_id", "name", "account_status", "is_active", "deactivation_reason", "kyc_status", "kyc_complete", "needs_kyc", "state",
                        "village", "is_fpo_member", "fpo_name", "mapped_dealer_name", "has_dealer", "territory_id", "member_since", "member_days"}
    no_secrets(text)
    for gone in ("email", "mobile", "password", "pincode", "org_id", "role_id"):
        assert gone not in text


def test_list_page_totals_and_suspension_reason_masked():
    out, text, _ = run("admin_list_end_users", {"type_name": "Farmer", "limit": 100, "account_status": "all"})
    t = out["note"]["page_totals"]
    page = USERS[:100]
    assert t["users"] == 100 and t["by_account_status"]["suspended"] == sum(u["account_status"] == "suspended" for u in page)
    assert t["by_account_status"]["deactivated"] == sum(u["account_status"] == "deactivated" for u in page)
    assert t["active_needing_kyc"] == sum(u["account_status"] == "active" and u["kyc_status"] != "verified" for u in page)
    reasons = [r["deactivation_reason"] for r in out["data"] if r["deactivation_reason"]]
    assert reasons and all("9876543210" not in r for r in reasons)


def test_filters_reach_the_backend():
    _, _, backend = run("admin_list_end_users", {"type_name": "Farmer", "kyc_status": "pending", "account_status": "suspended", "skip": 25, "limit": 5,
                                                 "search": "ram", "territory_id": 5})
    assert backend.seen[0] == {"path": "Farmer", "kyc_status": "pending", "account_status": "suspended", "skip": "25", "limit": "5", "search": "ram",
                               "territory_id": "5"}


def test_totals_read_every_page_and_match_plain_counts():
    out, text, backend = run("admin_get_end_user_totals", {"type_name": "Farmer"})
    d = out["data"]
    assert len(backend.seen) == 3 and backend.seen[0]["account_status"] == "all"   # 230 users = 3 pages of 100
    assert out["note"]["scan"]["complete"] is True
    assert d["users"] == 230
    for status in ("active", "suspended", "deactivated"):
        assert d["by_account_status"][status] == sum(u["account_status"] == status for u in USERS)
    assert d["by_kyc_status"] == {"pending": sum(u["kyc_status"] == "pending" for u in USERS), "verified": sum(u["kyc_status"] == "verified" for u in USERS)}
    assert d["active_needing_kyc"] == sum(u["account_status"] == "active" and u["kyc_status"] != "verified" for u in USERS)
    assert d["by_state"]["Karnataka"] == sum(u["state"] == "Karnataka" for u in USERS)
    assert d["fpo_members"] == sum(u["is_fpo_member"] for u in USERS) and d["with_mapped_dealer"] == sum(bool(u["mapped_dealer_name"]) for u in USERS)
    assert d["top_dealers"]["Green Dealer"] == sum(u["mapped_dealer_name"] == "Green Dealer" for u in USERS)
    assert d["joined_this_month"] == 4 and d["joined_last_30_days"] == 31 and d["last_joined_on"] == "2026-12-04"
    assert d["fpo_member_pct"] == round(100 * sum(u["is_fpo_member"] for u in USERS) / 230, 1)
    no_secrets(text)


def test_totals_date_filter_and_cap_is_reported():
    out, _, _ = run("admin_get_end_user_totals", {"type_name": "Farmer", "date_from": "2026-11-25"})
    assert out["data"]["users"] == 10                              # joined 0..9 days ago
    out, _, backend = run("admin_get_end_user_totals", {"type_name": "Farmer"}, make_backend(fake_total=3500))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and "partial" in scan["warning"] and len(backend.seen) == 30


def test_metrics_are_worked_out_and_empty_fields_listed():
    d = run("admin_get_end_user_metrics", {"type_name": "Farmer"})[0]["data"]
    assert d["total_users"] == 230 and d["inactive_users"] == 46 and d["active_users"] == 184 and d["active_pct"] == 80.0 and d["inactive_pct"] == 20.0
    assert d["pending_verification"] == 80 and d["new_this_month"] == 4 and d["growth_rate_pct"] == 12.5 and d["activity_participation_pct"] == 18.3
    assert "daily_active_users" in d["not_tracked"] and "daily_active_users" not in {k for k in d if k != "not_tracked"}


def test_detail_is_safe():
    out, text, _ = run("admin_get_end_user", ARGS)
    d = out["data"]
    assert d["name"] == "Farmer 1" and d["kyc_complete"] is True and d["national_id_on_file"] is True and d["tax_id_on_file"] is True
    assert d["bank_account_on_file"] is True and d["documents_uploaded"] == 1 and d["age_years"] == 36 and d["member_days"] == 183
    assert d["land_parcels"] == 2 and d["land_area"] == {"Acre": 4.0} and d["crops_grown"] == ["Paddy", "Maize"] and d["crop_count"] == 2
    assert d["state"] == "Karnataka" and d["village"] == "Hosur" and d["mapped_dealer_name"] == "Green Dealer"
    no_secrets(text)
    for gone in ("email", "mobile", "address", "latitude", "pincode", "date_of_birth"):
        assert gone not in text


def test_activities_listed_with_totals():
    out, _, _ = run("admin_list_end_user_activities", ARGS)
    assert [r["activity_id"] for r in out["data"]] == ["ACT3", "ACT2", "ACT1"] and out["data"][0]["is_upcoming"] is True and "rating" not in out["data"][0]
    t = out["note"]["activity_totals"]
    assert out["note"]["rows_total"] == 3 and t["upcoming"] == 1 and t["past"] == 2 and t["last_on"] == "2026-10-10" and t["days_since_last"] == 55
    assert t["by_year"] == {"2025": 1, "2026": 2} and t["top_locations"] == {"Hosur": 2, "Kolar": 1}
    assert len(run("admin_list_end_user_activities", {**ARGS, "limit": 1})[0]["data"]) == 1


def test_activity_detail_drops_participants_and_organiser_contacts():
    out, text, _ = run("admin_get_end_user_activity", {**ARGS, "activity_id": "ACT2"})
    d = out["data"]
    assert d["participants_count"] == 2 and d["target_dealers"] == ["Green Dealer"] and d["organiser"] == "Asha Rao" and d["timing"] == "ended"
    assert d["duration_hours"] == 4.5 and d["days_since_end"] == 55 and d["sections"] == {"demo_plots": 2, "feedback": 0} and d["status"] == "Completed"
    assert d["history_events"] == 1 and d["history"][0]["acted_on"] == "2026-10-01" and "boss@" not in text and "9876543210" not in text
    no_secrets(text)
    for gone in ("participants\"", "employee_mobile", "geo_lat", "geo_address", "asha@example"):
        assert gone not in text


def test_feedback_shares():
    out, text, _ = run("admin_list_end_user_feedback", ARGS)
    d = out["data"]
    assert d["overall_rating"] == 3.5 and d["total_reviews"] == 4 and d["positive_pct"] == 75.0 and d["negative_pct"] == 25.0
    assert d["distribution_pct"]["5"] == 50.0 and d["latest_review_on"] == "2026-11-10" and len(d["reviews"]) == 4
    assert "review_id" not in text and "9876543210" not in text
    assert len(run("admin_list_end_user_feedback", {**ARGS, "limit": 2})[0]["data"]["reviews"]) == 2


def test_groups_and_members():
    g = run("admin_list_end_user_groups", ARGS)[0]["data"][0]
    assert g["group_name"] == "Kisan FPO" and g["leader"] == "Ramesh" and g["members_count"] == 3 and g["created_on"] == "2026-01-15"
    out, text, _ = run("admin_list_end_user_members", ARGS)
    t = out["note"]["member_totals"]
    assert [r["name"] for r in out["data"]] == ["Member One", "Member Three", "Member Two"] and out["data"][0]["days_since_joined"] == 3
    assert t["members"] == 3 and t["active"] == 2 and t["inactive"] == 1 and t["joined_last_30_days"] == 2 and t["top_villages"] == {"Hosur": 2, "Kolar": 1}
    assert "9876543210" not in text and "user_id" not in text
    only = run("admin_list_end_user_members", {**ARGS, "is_active": False})[0]
    assert [r["name"] for r in only["data"]] == ["Member Two"] and only["note"]["rows_total"] == 1


def test_orders_page_and_totals_over_every_page():
    out, text, backend = run("admin_list_end_user_orders", ARGS)
    assert backend.seen[0]["limit"] == "25" and out["note"]["rows_total"] == 130 and len(out["data"]) == 25
    assert out["data"][0]["order_number"] == "SO000" and out["data"][0]["order_value"] == 100.0 and "ind-secret" not in text and "order_id" not in text
    t = out["note"]["page_totals"]
    assert t["orders"] == 25 and t["order_value"] == sum(o["order_value"] for o in ORDERS[:25])
    out, _, backend = run("admin_get_end_user_order_totals", ARGS)
    d = out["data"]
    live = [o for o in ORDERS if o["status"] != "Cancelled"]
    assert len(backend.seen) == 2 and out["note"]["scan"]["complete"] is True
    assert d["orders"] == 130 and d["orders_excluding_cancelled"] == len(live) and d["order_value"] == sum(o["order_value"] for o in live)
    assert d["cancelled"]["orders"] == 130 - len(live) and d["cancelled"]["value"] == sum(o["order_value"] for o in ORDERS if o["status"] == "Cancelled")
    assert d["avg_order_value"] == round(d["order_value"] / len(live), 2) and d["by_status"]["Delivered"]["orders"] == sum(o["status"] == "Delivered" for o in ORDERS)
    assert d["largest_order"]["order_number"] == "SO129" and d["last_order_on"] == "2026-12-04" and d["days_since_last_order"] == 0
    assert d["orders_last_30_days"] == 11 and d["total_quantity"] == sum(o["quantity"] for o in live)


@pytest.mark.parametrize("tool,args", TOOLS)
def test_odd_replies_never_raise(tool, args):
    import httpx
    for body in ({"data": []}, {"data": None}, {"data": [1, "x", None]}, [], {"data": {"unexpected": 1}}, {}):
        out = json.loads(invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
        assert "ok" in out


@pytest.mark.parametrize("tool,args", TOOLS)
def test_no_sensitive_key_in_any_answer(tool, args):
    text = run(tool, args)[1]
    no_secrets(text)
    for gone in ("password", "email", "\"mobile\"", "aadhar", "pan_number", "latitude", "geo_"):
        assert gone not in text

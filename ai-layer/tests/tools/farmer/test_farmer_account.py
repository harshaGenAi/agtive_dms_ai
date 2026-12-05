"""Farmer account tools: cart, wishlist, coupons, notifications, points, tickets, QR scans, checked against plain code
over the made-up data in farmer_account_fixture.py."""
import json
from collections import Counter
from datetime import date
from unittest import mock

import httpx
import pytest

from app.session.context import UserContext
from tests.fixtures.farmer import account as fx
from tests.helpers import BY_NAME, invoke
from tools.farmer.account import tools as account
from tools.farmer.account import totals as farmer_account_totals
from tools.partner.orders import metrics as order_metrics

FARMER = UserContext(token="t", user_id="user-1", org_id="user-1", org_type="FARMER", allowed_modules=set())


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY), mock.patch.object(order_metrics, "_now", return_value=fx.NOW):
        out = json.loads(invoke(tool, args or {}, backend, FARMER).content)
    out["_calls"] = backend.calls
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


def age(stamp):
    return (fx.TODAY - date.fromisoformat(stamp[:10])).days


# ---- cart and wishlist ---------------------------------------------------------------------------

def test_cart_summary_matches_the_lines_and_hides_ids():
    d = run("get_my_farmer_cart")["data"]
    assert d["summary"] == {"lines": 3, "total_quantity": sum(l["quantity"] for l in fx.CART_LINES), "net_payable": 3400.5,
                            "you_save": 260.0, "coupon_code": "SAVE50", "is_empty": False, "lines_repriced": 1}
    by_name = {i["name"]: i for i in d["items"]}
    assert by_name["Urea 50kg"]["line_total"] == 540.0 and by_name["Urea 50kg"]["line_saving"] == 60.0
    assert by_name["Neem Oil 1L"]["line_saving"] == 0.0 and by_name["Urea 50kg"]["brand_name"] == "Agri Co"
    assert d["price_changes"] == [{"name": "DAP 50kg", "old_price": 1250.0, "new_price": 1200.0, "change": -50.0}]
    assert d["bill"]["net_price"] == 3400.5 and d["coupon"]["you_saved"] == 50.0
    assert not keys(d) & {"cartItemId", "skuId", "userId", "orgId", "retailerId", "productSnapshot", "imageUrl"}


def test_empty_cart_is_reported_as_empty():
    empty = lambda r: httpx.Response(200, json={"data": {"cart": None, "items": [], "total": 0, "priceChanges": []}})
    d = json.loads(invoke("get_my_farmer_cart", {}, empty, FARMER).content)["data"]
    assert d["summary"]["is_empty"] is True and d["summary"]["lines"] == 0 and d["items"] == []


def test_wishlist_totals_cover_every_product():
    out = run("get_my_farmer_wishlist")
    t = out["note"]["wishlist_totals"]
    rows = fx.WISHLIST
    assert t["products"] == 4 and t["in_stock"] == sum(w["inStock"] for w in rows) and t["out_of_stock"] == 1
    assert t["already_in_cart"] == 1 and t["total_price"] == sum(w["finalPrice"] for w in rows) and t["on_discount"] == 2
    by = {r["name"]: r for r in out["data"]}
    assert by["Urea"]["discount_percent"] == 10.0 and by["Urea"]["days_on_wishlist"] == 1 and by["Seed Paddy"]["days_on_wishlist"] == 30
    assert not keys(out["data"]) & {"wishlistId", "skuId", "retailerId", "savedRetailerId", "imageUrl"}
    assert run("get_my_farmer_wishlist", {"stock": "in_stock"})["_calls"][0][1] == {"stock": "in_stock"}


# ---- coupons -------------------------------------------------------------------------------------

def test_coupon_totals_and_flags():
    out = run("list_my_farmer_coupons")
    by = {c["couponCode"]: c for c in out["data"]}
    assert {k for k, c in by.items() if c["is_usable_now"]} == {"A1", "A2", "A6"}
    assert by["A5"]["is_expired"] is True and by["A5"]["is_usable_now"] is False       # the date passed though the status is still ISSUED
    assert by["A2"]["days_to_expiry"] == 3 and by["A2"]["expires_soon"] is True and by["A1"]["expires_soon"] is False
    assert by["A1"]["value_label"] == "Rs 100 off" and by["A2"]["value_label"] == "10% off"
    t = out["note"]["coupon_totals"]
    assert t["coupons"] == 6 and t["usable_now"] == 3 and t["expiring_within_7_days"] == 1 and t["used"] == 1 and t["expired"] == 2
    assert t["value_flat_usable"] == 100.0 and t["saved_with_used_coupons"] == 75.0
    assert t["next_to_expire"] == {"coupon": "A2", "days": 3} and t["usable_by_partner"] == {"Geetha Agro": 2, "Sai Seeds": 1}
    assert not keys(out["data"]) & {"campaignId", "orderId", "partnerCode", "issuedAt"}


@pytest.mark.parametrize("word,expected", [("active", {"A1", "A2", "A6"}), ("used", {"A3"}), ("EXPIRED", {"A4", "A5"}), ("claimed", {"A6"})])
def test_coupon_status_words(word, expected):
    out = run("list_my_farmer_coupons", {"status": word})
    assert {c["couponCode"] for c in out["data"]} == expected
    assert out["note"]["coupon_totals"]["coupons"] == 6        # totals ignore the filter
    assert out["_calls"][0][1] == {}                            # the backend is asked for everything


# ---- notifications -------------------------------------------------------------------------------

def test_notification_list_asks_for_25_and_masks_the_message():
    out = run("list_my_farmer_notifications")
    assert out["_calls"][0][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    first = out["data"][0]
    assert first["created_on"] == fx.day(0) and first["age_days"] == 0
    assert fx.PHONE not in json.dumps(out) and fx.EMAIL not in json.dumps(out)
    assert "notification_id" not in keys(out["data"])


def test_notification_totals_read_every_page_and_match_plain_counts():
    out = run("get_my_farmer_notification_totals")
    d = out["data"]
    rows = fx.NOTIFICATIONS
    assert d["notifications"] == 130 and d["unread"] == sum(not n["is_read"] for n in rows) and d["read"] == 130 - d["unread"]
    truth = Counter(n["source"] for n in rows if not n["is_read"])
    assert d["unread_by_source"] == dict(sorted(truth.items()))
    assert d["by_source"]["ORDER"]["total"] == sum(n["source"] == "ORDER" for n in rows)
    assert d["received_today"] == sum(age(n["created_at"]) == 0 for n in rows)
    assert d["received_last_7_days"] == sum(age(n["created_at"]) <= 7 for n in rows)
    assert d["oldest_unread_days"] == max(age(n["created_at"]) for n in rows if not n["is_read"])
    assert d["unread_count_backend"] == d["unread"] and d["unread_matches"] is True
    assert out["note"]["scan"] == {"notifications_read": 130, "notifications_matching": 130, "complete": True}
    assert len([c for c in out["_calls"] if c[0].endswith("/notifications/")]) == 2          # 100 + 30


def test_notification_totals_for_one_source():
    d = run("get_my_farmer_notification_totals", {"source": "order"})["data"]
    assert d["notifications"] == sum(n["source"] == "ORDER" for n in fx.NOTIFICATIONS)
    assert d["unread_matches"] is None


# ---- points and referral -------------------------------------------------------------------------

def test_reward_summary():
    out = run("get_my_farmer_reward_points")
    assert out["data"]["summary"] == {"loyalty_available": 200, "referral_available": 50, "total_available": 250, "loyalty_locked": 30,
                                       "total_earned_ever": 500, "total_used_ever": 220, "partners": 2, "total_matches": True}
    assert out["data"]["total_reward_points"] == 250 and len(out["data"]["loyalty_members"]) == 2
    assert not keys(out["data"]) & {"dealer_id", "referral_user_id", "member_id", "program_id", "partner_code", "current_tier_id"}


def test_referral_figures():
    code = run("get_my_farmer_referral_code")["data"]
    assert code["referral_code"] == "FRM-RAVI" and code["points_check"] is True and "user_id" not in code
    s = run("get_my_farmer_referral_summary")["data"]
    assert s["not_yet_awarded"] == 2 and s["awarded_pct"] == 60.0 and s["member_count"] == 5 and "user_id" not in s


# ---- support -------------------------------------------------------------------------------------

def test_ticket_list_has_names_and_no_personal_fields():
    out = run("list_my_farmer_support_tickets")
    assert out["_calls"][-1][1]["limit"] == "25"
    assert not keys(out["data"]) & {"raised_by_name", "raised_by_code", "raised_by_user_name", "raised_by_org_id", "assigned_user_name",
                                    "description", "comments", "attachment_url", "freescout_conversation_id", "assigned_org_id"}
    assert fx.PHONE not in json.dumps(out) and fx.EMAIL not in json.dumps(out)
    by = {t["ticket_number"]: t for t in out["data"]}
    assert by["SUP-0001"]["age_days"] == 12 and by["SUP-0001"]["category"] == "Payments" and by["SUP-0001"]["priority"] == "High"
    assert by["SUP-0003"]["days_to_resolve"] == 3 and by["SUP-0003"]["is_open"] is False and by["SUP-0002"]["escalation_count"] == 1
    assert out["note"]["page_totals"]["open"] == 3


def test_ticket_filters_by_name_and_open_only():
    out = run("list_my_farmer_support_tickets", {"status": "resolved"})
    assert [t["ticket_number"] for t in out["data"]] == ["SUP-0003"]
    bad = run("list_my_farmer_support_tickets", {"status": "Bogus"})
    assert bad["ok"] is False and "Open" in bad["error"]
    openish = run("list_my_farmer_support_tickets", {"open_only": True})
    assert sorted(t["ticket_number"] for t in openish["data"]) == ["SUP-0001", "SUP-0002", "SUP-0004"] and openish["note"]["rows_total"] == 3
    old = run("list_my_farmer_support_tickets", {"older_than_days": 7})
    assert [t["ticket_number"] for t in old["data"]] == ["SUP-0001"]


def test_ticket_totals_match_plain_counts():
    d = run("get_my_farmer_support_totals")["data"]
    assert d["tickets"]["count"] == 5 and d["tickets"]["open"] == 3 and d["tickets"]["resolved_or_closed"] == 2
    assert d["open"]["unassigned"] == 1 and d["open"]["older_than_7_days"] == 1 and d["open"]["oldest"]["ticket_number"] == "SUP-0001"
    assert d["open"]["by_age"]["8-14 days"] == 1 and d["open"]["by_age"]["0-2 days"] == 1 and d["open"]["by_age"]["3-7 days"] == 1
    assert d["resolution"]["avg_days_to_resolve"] == 2.5 and d["by_category"] == {"Orders": 3, "Payments": 2}
    assert "top_raisers" not in d and "open_by_assignee" not in d
    assert run("get_my_farmer_support_totals", {"category": "payments"})["data"]["tickets"]["count"] == 2


def test_ticket_detail_masks_text_and_names():
    out = run("get_my_farmer_support_ticket", {"ticket_id": "t-2"})
    d = out["data"]
    text = json.dumps(out)
    assert fx.PHONE not in text and fx.EMAIL not in text and "ABCDE1234F" not in text
    assert d["comment_count"] == 1 and d["last_comment_by"] == "RETAILER" and d["first_response_hours"] is not None
    assert d["comments"][0]["commented_by_org_type"] == "RETAILER" and not keys(d) & {"commented_by_user_name", "raised_by_name", "can_edit"}


def test_lookups_and_contact():
    d = run("get_farmer_support_lookups")["data"]
    assert d["counts"]["categories"] == 2 and "resolution_types" not in d and "help_topics" not in d
    c = run("get_farmer_support_contact")["data"]
    assert c["customer_care_number"] == "1800-120-4567" and c["open_now"] is True and c["today_hours"] == "9:00 AM - 6:00 PM"


# ---- QR scans ------------------------------------------------------------------------------------

def test_qr_list_flattens_and_hides_ids():
    out = run("list_my_farmer_qr_scans")
    assert out["_calls"][0][1]["page_size"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 230
    first = out["data"][0]
    assert first["scan_result"] == "Genuine" and first["product_name"] == "Urea" and first["batch"] == "B0" and first["scanned_on"] == fx.day(0)
    assert not keys(out["data"]) & {"scanId", "scannedById", "qrId", "productId", "scanAddress", "scanDistrict", "composition"}
    assert fx.PHONE not in json.dumps(out)
    assert out["note"]["paging"]["total_pages"] == 10


def test_qr_status_words():
    out = run("list_my_farmer_qr_scans", {"status": "duplicate, blacklisted", "page_size": 100})
    assert out["_calls"][0][1]["status"] == "VERIFIED_DUPLICATE,BLACKLISTED"
    assert out["note"]["rows_total"] == sum(s["verificationStatus"] != "VERIFIED_GENUINE" for s in fx.SCANS)


def test_qr_totals_read_all_pages_and_match_plain_counts():
    out = run("get_my_farmer_qr_scan_totals")
    d = out["data"]
    truth = Counter(s["verificationStatus"] for s in fx.SCANS)
    named = {"Genuine": truth["VERIFIED_GENUINE"], "Duplicate": truth["VERIFIED_DUPLICATE"], "Blacklisted": truth["BLACKLISTED"]}
    assert d["scans"] == 230 and d["by_result"] == dict(sorted(named.items())) and d["exact_by_result"] == named
    assert d["genuine_pct"] == round(named["Genuine"] * 100 / 230, 1) and d["problem_scans"] == named["Duplicate"] + named["Blacklisted"]
    assert d["suspicious"] == named["Blacklisted"] and d["distinct_codes"] == 150
    assert d["expired_product_scans"] == sum(i % 7 == 0 for i in range(230))
    assert sum(p["scans"] for p in d["by_product"]) == 230 and d["distinct_products"] == 3
    assert d["scans_last_30_days"] == sum(i // 3 <= 30 for i in range(230)) and d["last_scan_days_ago"] == 0
    assert out["note"]["scan"] == {"scans_read": 230, "scans_matching": 230, "complete": True}


def test_qr_totals_say_when_the_cap_is_hit():
    with mock.patch.object(farmer_account_totals, "MAX_PAGES", 2):
        out = run("get_my_farmer_qr_scan_totals")
    assert out["data"]["scans"] == 200 and out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"]


def test_qr_totals_with_dates():
    d = run("get_my_farmer_qr_scan_totals", {"date_from": fx.day(10), "date_to": fx.day(5)})["data"]
    assert d["scans"] == sum(5 <= i // 3 <= 10 for i in range(230)) and "exact_by_result" not in d


# ---- shape tolerance and privacy -----------------------------------------------------------------

ACCOUNT_TOOLS = [n for n, t in BY_NAME.items() if getattr(t.coroutine, "__module__", "") == account.__name__]


def test_the_module_has_its_tools():
    assert len(ACCOUNT_TOOLS) == 15
    assert {"get_my_farmer_notification_totals", "get_my_farmer_support_totals", "get_my_farmer_qr_scan_totals"} <= set(ACCOUNT_TOOLS)


@pytest.mark.parametrize("reply", [[], None, "text", {}, {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"items": "x"}}])
@pytest.mark.parametrize("name", ACCOUNT_TOOLS)
def test_odd_replies_never_raise(name, reply):
    props = BY_NAME[name].tool_call_schema.model_json_schema().get("properties", {})
    args = {"ticket_id": "t-1"} if "ticket_id" in props else {}
    msg = invoke(name, args, lambda r: httpx.Response(200, json=reply), FARMER)
    assert msg.status != "error"
    json.loads(msg.content)


def test_no_phone_or_email_in_any_tool_output():
    for name in ACCOUNT_TOOLS:
        props = BY_NAME[name].tool_call_schema.model_json_schema().get("properties", {})
        text = json.dumps(run(name, {"ticket_id": "t-2"} if "ticket_id" in props else {}))
        assert fx.PHONE not in text and fx.EMAIL not in text, name

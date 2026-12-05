"""Influencer campaign tools, checked against plain code on made-up data (tests/influencer_campaigns_fixture.py)."""
import json
from collections import Counter, defaultdict
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.influencer import campaigns as fx
from tests.helpers import BY_NAME, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

INF = UserContext(token="t", user_id="user-inf", org_id=None, org_type="INFLUENCER", allowed_modules=set())
TOOLS = ("list_influencer_my_campaigns", "get_influencer_campaign_summary", "list_influencer_campaign_partners", "list_influencer_new_campaigns",
         "get_influencer_campaign_detail", "list_influencer_referral_links", "get_influencer_product_referral_links",
         "list_influencer_campaign_orders", "get_influencer_commission_totals")
SENSITIVE = (fx.PHONE, fx.EMAIL, "98765 43210", "desk@example.com", "partner.desk@", "gf@", "cg@", "sita@", "9123456789", "referral_link_id", "rl-", "attribution_id",
             "influencer_id", "inf-1", "https://store/doc.pdf", "mapping_id")


def run(tool, args=None, backend=None):
    backend = backend or fx.make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or {}, backend, INF).content
    return json.loads(text), text, backend


def test_all_tools_are_influencer_tools():
    for name in TOOLS:
        assert BY_NAME[name].metadata["portals"] == ["INFLUENCER"] and BY_NAME[name].metadata["roles"] == ["influencer"]
        assert "influencer" in name


# ---- joined campaigns ----------------------------------------------------------------------------------

def test_joined_list_has_flags_totals_and_no_contacts():
    out, text, _ = run("list_influencer_my_campaigns")
    by = {r["campaign_id"]: r for r in out["data"]}
    assert by["C1"]["days_left"] == 3 and by["C1"]["is_ending_soon"] is True and by["C1"]["product_count"] == 3
    assert by["C1"]["product_names"] == ["Booster", "Seed Pack", "Bio Gel"]
    assert by["C1"]["avg_commission_per_order"] == round(840.5 / 12, 2)
    assert by["C4"]["days_to_start"] == 12 and by["C4"]["is_live"] is False and by["C3"].get("days_left") is None
    t = out["note"]["totals"]
    assert (t["campaigns"], t["live"], t["ending_soon"], t["orders"], t["campaigns_with_no_orders"]) == (5, 3, 2, 23, 2)
    assert t["commission"] == round(sum(r["commission"] for r in fx.JOINED), 2)
    assert t["avg_commission_per_order"] == round(t["commission"] / 23, 2)
    assert t["by_status"] == dict(Counter(r["effective_status_name"] for r in fx.JOINED))
    assert t["top_by_commission"][0]["name"] == "Kharif Booster Drive"
    assert {g["partner"]: g["campaigns"] for g in t["by_partner"]} == {"Agri Seeds Ltd": 2, "Green Fields Co": 2, "Crop Guard Pvt": 1}
    for gone in SENSITIVE + ("product_url", "description"):
        assert gone not in text, gone


def test_joined_filters_sort_and_paging():
    live, _, _ = run("list_influencer_my_campaigns", {"live_only": True, "sort_by": "orders"})
    assert [r["campaign_id"] for r in live["data"]] == ["C1", "C5", "C2"] and live["note"]["rows_total"] == 3
    soon, _, _ = run("list_influencer_my_campaigns", {"ending_within_days": 7})
    assert sorted(r["campaign_id"] for r in soon["data"]) == ["C1", "C5"]
    assert soon["note"]["totals"]["campaigns"] == 2
    page2, _, _ = run("list_influencer_my_campaigns", {"skip": 4, "limit": 2, "sort_by": "commission"})
    assert [r["campaign_id"] for r in page2["data"]] and page2["note"]["rows_total"] == 5 and len(page2["data"]) == 1
    sent, _, backend = run("list_influencer_my_campaigns", {"search": "rabi", "partner_name": "agri"})
    assert [r["campaign_id"] for r in sent["data"]] == ["C2"] and backend.seen[0][1] == {"search": "rabi", "partner_name": "agri"}


def test_phone_in_description_is_masked_in_the_detail_not_the_list():
    _, text, _ = run("list_influencer_my_campaigns", {"search": "rabi"})
    assert "98765" not in text


def test_campaign_summary_counts_joined_and_new():
    out, text, backend = run("get_influencer_campaign_summary")
    d = out["data"]
    assert (d["campaigns"], d["live"], d["orders"], d["new_campaigns_available"]) == (5, 3, 23, 130)
    assert d["by_tier"] == {"Silver": 2, "Gold": 1, "Bronze": 1}
    assert any(p.endswith("/campaigns/my/new") and q == {"skip": "0", "limit": "1"} for p, q in backend.seen)
    assert fx.EMAIL not in text


# ---- partners ------------------------------------------------------------------------------------------

def test_partners_drop_contacts_and_get_campaign_figures():
    out, text, _ = run("list_influencer_campaign_partners")
    by = {r["name"]: r for r in out["data"]}
    assert (by["Agri Seeds Ltd"]["campaigns_joined"], by["Agri Seeds Ltd"]["live_campaigns"], by["Agri Seeds Ltd"]["orders"]) == (2, 2, 16)
    assert by["Agri Seeds Ltd"]["commission"] == 970.5 and by["Idle Partner"]["campaigns_joined"] == 0
    assert out["data"][0]["name"] == "Agri Seeds Ltd"
    for gone in (fx.PHONE, fx.EMAIL, "mobile", "email", "9123456789", "gf@"):
        assert gone not in text, gone


def test_partners_without_the_joined_list_still_answer():
    def backend(request):
        if request.url.path.endswith("joined-partners"):
            return httpx.Response(200, json={"data": fx.PARTNERS})
        return httpx.Response(500)
    out = json.loads(invoke("list_influencer_campaign_partners", {}, backend, INF).content)
    assert out["ok"] and out["data"][0]["campaigns_joined"] is None and len(out["data"]) == 4


# ---- new campaigns -------------------------------------------------------------------------------------

def test_new_campaigns_ask_for_25_and_have_flags_and_masked_text():
    out, text, backend = run("list_influencer_new_campaigns")
    assert backend.seen[0][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 130
    by = {r["campaign_id"]: r for r in out["data"]}
    assert by["N000"]["days_left"] == 20 and by["N001"]["days_to_start"] == 9 and by["N003"]["objective"].endswith("3210") and fx.PHONE not in by["N003"]["objective"]
    for gone in (fx.PHONE, "targeted_revenue", "campaign_document", "created_at", "description"):
        assert gone not in text, gone


def test_new_campaign_filters_read_every_page():
    out, _, backend = run("list_influencer_new_campaigns", {"live_only": True, "open_only": True})
    want = [c for c in fx.NEW if c["is_live"] and c["is_open"]]
    assert out["note"]["rows_total"] == len(want) and out["note"]["scan"]["complete"] is True
    assert len([c for c in backend.seen if c[0].endswith("/my/new")]) == 2
    named, _, _ = run("list_influencer_new_campaigns", {"search": "drive 12", "limit": 100})
    assert sorted(r["name"] for r in named["data"]) == sorted(c["name"] for c in fx.NEW if "drive 12" in c["name"].lower())


# ---- one campaign --------------------------------------------------------------------------------------

def test_campaign_detail_has_joined_links_and_ratios_and_no_internal_ids():
    out, text, _ = run("get_influencer_campaign_detail", {"campaign_id": "C1"})
    d = out["data"]
    assert d["joined"] is True and (d["products_allocated"], d["products_not_allocated"]) == (1, 1) and d["days_left"] == 3
    assert d["performance_overview"]["avg_commission_per_order"] == round(840.5 / 12, 2)
    assert d["has_document"] is True and "Mail" in d["objective"] and "desk@example.com" not in text
    for gone in SENSITIVE + ("targeted_revenue", "partner_id", "created_at"):
        assert gone not in text, gone
    other, _, _ = run("get_influencer_campaign_detail", {"campaign_id": "C4"})
    assert other["data"]["joined"] is True       # C4 is in the joined list of the fixture
    missing, _, _ = run("get_influencer_campaign_detail", {"campaign_id": "NOPE"})
    assert missing["ok"] is False


def test_detail_says_not_joined_for_a_campaign_outside_the_joined_list():
    out, _, _ = run("get_influencer_campaign_detail", {"campaign_id": "C1"}, backend=fx.make_backend(joined_rows=[]))
    assert out["data"]["joined"] is False


# ---- referral links ------------------------------------------------------------------------------------

def test_referral_links_totals_cover_every_link_and_sort_by_clicks():
    out, text, _ = run("list_influencer_referral_links")
    clicks = [l["click_count"] for l in fx.LINKS]
    t = out["note"]["totals"]
    assert (t["links"], t["total_clicks"], t["links_with_no_clicks"]) == (60, sum(clicks), clicks.count(0))
    assert t["links_with_clicks"] == 60 - clicks.count(0) and t["avg_clicks_per_link"] == round(sum(clicks) / 60, 1)
    assert [r["click_count"] for r in out["data"]] == sorted(clicks, reverse=True)[:25] and len(out["data"]) == 25
    by = defaultdict(int)
    for l in fx.LINKS:
        by[l["campaign_name"]] += l["click_count"]
    assert {g["campaign"]: g["clicks"] for g in t["by_campaign"]} == dict(by)
    assert out["data"][0]["click_share_pct"] == round(max(clicks) * 100 / sum(clicks), 1)
    assert "referral_link_id" not in text and "rl-" not in text and out["note"]["rows_total"] == 60


def test_referral_links_filter_by_campaign_and_text():
    out, _, _ = run("list_influencer_referral_links", {"campaign_id": "C2", "limit": 100})
    assert {r["campaign_id"] for r in out["data"]} == {"C2"} and out["note"]["totals"]["links"] == sum(l["campaign_id"] == "C2" for l in fx.LINKS)
    one, _, _ = run("list_influencer_referral_links", {"search": "product 17"})
    assert [r["product_name"] for r in one["data"]] == ["Product 17"]
    newest, _, _ = run("list_influencer_referral_links", {"sort_by": "newest"})
    assert newest["data"][0]["created_at"] >= newest["data"][-1]["created_at"]


def test_product_links_count_joined_promotable_and_clicks():
    out, text, _ = run("get_influencer_product_referral_links", {"sku_id": "sku-1"})
    d = out["data"]
    assert (d["campaignCount"], d["joined_count"], d["promotable_count"], d["total_clicks"]) == (3, 2, 1, 13)
    assert d["referralUrl"].endswith("CODE1")
    for gone in ("influencerId", "inf-1", "productUrl", "referralLinkId", "rl-"):
        assert gone not in text, gone


# ---- campaign orders -----------------------------------------------------------------------------------

def test_order_list_asks_for_25_and_has_page_totals_flags_and_names_only():
    out, text, backend = run("list_influencer_campaign_orders")
    assert backend.seen[0][1]["limit"] == "25" and len(out["data"]) == 25 and out["note"]["rows_total"] == 230
    by = {r["order_number"]: r for r in out["data"]}
    assert by["SO-2026-00005"]["farmer_name"] == "Sita Devi"
    assert by["SO-2026-00000"]["is_pending"] is True and by["SO-2026-00000"]["commission_pct"] == 5.0 and by["SO-2026-00001"]["days_pending"] is None
    page = out["note"]["page_totals"]
    assert page["orders"] == 25 and page["commission"] == round(sum(o["commission_amount"] for o in fx.ORDERS[:25]), 2)
    for gone in SENSITIVE + ("order_id", "ord-", "influencer_name", "Me Myself", "referral_id"):
        assert gone not in text, gone


def test_commission_totals_read_every_page_and_match_plain_sums():
    out, _, backend = run("get_influencer_commission_totals")
    d, rows = out["data"], fx.ORDERS
    assert d["orders"] == 230 and out["note"]["scan"]["orders_read"] == 230 and out["note"]["scan"]["complete"] is True
    assert len([c for c in backend.seen if c[0].endswith("/my/orders")]) == 3
    assert d["order_value"] == round(sum(r["order_value"] for r in rows), 2) and d["commission"] == round(sum(r["commission_amount"] for r in rows), 2)
    pend = [r for r in rows if r["commission_status_id"] == "CS001"]
    assert d["pending_commission"] == round(sum(r["commission_amount"] for r in pend), 2) and d["pending"]["orders"] == len(pend)
    assert d["pending"]["oldest_days"] == max((fx.TODAY - date.fromisoformat(r["created_at"][:10])).days for r in pend)
    assert d["approved_commission"] == round(sum(r["commission_amount"] for r in rows if r["commission_status_id"] == "CS002"), 2)
    assert d["rejected_commission"] == round(sum(r["commission_amount"] for r in rows if r["commission_status_id"] == "CS003"), 2)
    assert d["by_order_status"] == {k: {"orders": v, "order_value": round(sum(r["order_value"] for r in rows if r["order_status"] == k), 2)}
                                    for k, v in Counter(r["order_status"] for r in rows).items()}
    assert sum(m["orders"] for m in d["by_month"]) == 230
    assert {c["name"]: c["orders"] for c in d["by_campaign"]["top"]} == dict(Counter(r["campaign_name"] for r in rows))
    assert d["by_farmer"]["farmers"] == 7 and sum(f["orders"] for f in d["by_farmer"]["top"]) == 230
    assert d["commission_pct_of_value"] == round(d["commission"] * 100 / d["order_value"], 1)


def test_commission_totals_filters_go_to_the_backend_and_stay_exact():
    out, _, backend = run("get_influencer_commission_totals", {"commission_status_id": "CS001", "from_date": "2026-11-01", "to_date": "2026-11-30"})
    want = [r for r in fx.ORDERS if r["commission_status_id"] == "CS001" and "2026-11-01" <= r["created_at"][:10] <= "2026-11-30"]
    assert out["data"]["orders"] == len(want) and out["data"]["commission"] == round(sum(r["commission_amount"] for r in want), 2)
    assert backend.seen[0][1]["from_date"] == "2026-11-01" and out["data"]["scope"]["commission_status_id"] == "CS001"


def test_scan_cap_is_reported():
    many = [fx.order_row(i) for i in range(2300)]
    out, _, _ = run("get_influencer_commission_totals", backend=fx.make_backend(orders=many))
    assert out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"]


# ---- never raise ---------------------------------------------------------------------------------------

def test_odd_shapes_do_not_raise():
    args = {"get_influencer_campaign_detail": {"campaign_id": "C"}, "get_influencer_product_referral_links": {"sku_id": "S"},
            "list_influencer_new_campaigns": {"live_only": True}}
    for payload in ([], {}, "text", {"data": None}, {"data": [1, None]}, {"data": {"data": "x"}, "total": "n"}, {"data": [{"products": "x", "orders": "n"}]}):
        def handler(request, payload=payload):
            return httpx.Response(200, json=payload)
        for tool in TOOLS:
            assert "ok" in json.loads(invoke(tool, args.get(tool, {}), handler, INF).content), tool
    for tool in TOOLS:
        assert json.loads(invoke(tool, args.get(tool, {}), lambda r: httpx.Response(500), INF).content)["ok"] is False

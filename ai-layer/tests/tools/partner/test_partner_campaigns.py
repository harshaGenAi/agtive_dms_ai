"""The partner campaign tools (PRT019): what each keeps, drops and adds, and that nothing private reaches the model."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import campaigns as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

C = F.CID
I = F.IID


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def by(out, key):
    return {r[key]: r for r in out["data"]}


# =================================== get_campaign_summary ===================================
def test_summary_keeps_the_four_numbers_and_adds_the_split():
    d = run("get_campaign_summary")["data"]
    assert (d["total_campaigns"], d["total_active_campaigns"], d["total_commission"], d["pending_commission"]) == (6, 2, 6480.0, 1350.0)
    assert d["by_status"] == {"Active": 2, "Upcoming": 1, "Expired": 1, "Draft": 1, "Completed": 1}
    assert (d["open_campaigns"], d["ending_within_7_days"], d["without_products"], d["live_targeted_revenue"]) == (5, 1, 2, 160000.0)


def test_summary_says_how_much_of_the_total_was_rejected():
    d = run("get_campaign_summary")["data"]
    assert (d["approved_commission"], d["rejected_commission"]) == (3720.0, 1410.0)       # 6480 less 3720 less 1350
    assert (d["pending_pct"], d["approved_pct"]) == (20.8, 57.4)


def test_summary_still_answers_when_the_extra_reads_fail():
    def handler(request):
        if request.url.path.endswith("/campaigns/summary"):
            return httpx.Response(200, json={"data": {"total_campaigns": 6, "total_active_campaigns": 2, "total_commission": 6480.0, "pending_commission": 1350.0}})
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_campaign_summary", handler=handler)
    assert out["ok"] is True and out["data"]["total_campaigns"] == 6 and "by_status" not in out["data"] and "not here" in out["note"]["split"]


# =================================== list_campaigns ===================================
def test_list_keeps_16_fields_adds_4_and_drops_the_rest():
    out = run("list_campaigns")
    row = by(out, "name")["Kharif Boost"]
    assert len([k for k in row if k not in ("days_left", "days_to_start", "duration_days", "is_ending_soon")]) == 16
    for gone in ("campaign_type_id", "partner_id", "description", "objective", "campaign_document", "updated_at", "effective_status"):
        assert gone not in row, gone
    assert row["effective_status_name"] == "Active" and row["status_id"] == "ACT" and row["promocode"] == "KHARIF10"


def test_list_works_out_the_dates_from_today():
    rows = by(run("list_campaigns"), "name")
    assert (rows["Kharif Boost"]["days_left"], rows["Kharif Boost"]["duration_days"], rows["Kharif Boost"]["is_ending_soon"]) == (30, 92, False)
    assert (rows["Pesticide Push"]["days_left"], rows["Pesticide Push"]["is_ending_soon"]) == (4, True)
    assert (rows["Rabi Launch"]["days_to_start"], rows["Rabi Launch"]["days_left"], rows["Rabi Launch"]["duration_days"]) == (9, None, 81)
    assert rows["Diwali Dhamaka"]["days_left"] is None and rows["Diwali Dhamaka"]["effective_status_name"] == "Expired"
    assert rows["Winter Draft"]["duration_days"] is None


def test_list_page_totals_and_the_default_page():
    out, seen = recorded("list_campaigns")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25"
    assert (t["campaigns"], t["live"], t["ending_soon"], t["open"], t["targeted_revenue"]) == (6, 2, 1, 5, 280000.0)
    assert t["by_status"]["Active"] == 2 and "this page" in t["scope"]


def test_list_filters_by_how_a_campaign_reads_today_not_by_its_stored_status():
    expired = run("list_campaigns", {"status": "Expired"})
    assert [r["name"] for r in expired["data"]] == ["Diwali Dhamaka"] and expired["note"]["rows_total"] == 1
    assert sorted(r["name"] for r in run("list_campaigns", {"live_only": True})["data"]) == ["Kharif Boost", "Pesticide Push"]
    assert [r["name"] for r in run("list_campaigns", {"ending_within_days": 7})["data"]] == ["Pesticide Push"]
    assert sorted(r["name"] for r in run("list_campaigns", {"ending_within_days": 40})["data"]) == ["Kharif Boost", "Pesticide Push"]
    assert run("list_campaigns", {"status": "active", "is_open": False})["note"]["rows_total"] == 1          # the backend filter still applies
    assert run("list_campaigns", {"status": "Expired"})["note"]["scan"]["complete"] is True


def test_list_sends_its_backend_filters():
    _, seen = recorded("list_campaigns", {"search": "kharif", "status_id": "ACT", "type_id": "TYP1", "sort_by": "name", "sort_dir": "asc"})
    q = seen[0].url.params
    assert (q["search"], q["status_id"], q["type_id"], q["sort_by"], q["sort_dir"]) == ("kharif", "ACT", "TYP1", "name", "asc")


# =================================== get_campaign ===================================
def test_detail_keeps_the_story_and_the_products_and_drops_ids_and_links():
    d = run("get_campaign", {"campaign_id": C["c1"]})["data"]
    for gone in ("campaign_type_id", "status_id", "partner_id", "campaign_document", "updated_at", "effective_status"):
        assert gone not in d, gone
    assert d["description"].startswith("Kharif Boost") and d["objective"] and d["targeted_revenue"] == 100000
    assert d["products"][0] == {"product_name": "Urea 50kg", "item_code": "UREA50", "selling_price": 300.0, "standard_price": 330.0,
                                "discount_pct": 9.1, "discount_amount": 30.0}
    assert [p["discount_pct"] for p in d["products"]] == [9.1, 8.3, 0.0]
    assert (d["has_document"], d["days_left"], d["duration_days"]) == (True, 30, 92) and "storage.example.com" not in json.dumps(d)


def test_detail_without_a_document_or_products():
    d = run("get_campaign", {"campaign_id": C["c4"]})["data"]
    assert d["has_document"] is False and d["products"] == [] and d["effective_status_name"] == "Draft"


def test_detail_of_an_unknown_campaign_is_a_clear_error():
    out = run("get_campaign", {"campaign_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_campaign_performance ===================================
def test_performance_ranks_influencers_and_adds_shares_and_totals():
    d = run("get_campaign_performance", {"campaign_id": C["c1"]})["data"]
    names = [p["influencer_name"] for p in d["influencers"]]
    assert names == ["Asha Rao", "Meena Kale", "Ravi Patil", "Sunil Verma"]                     # by revenue
    first = d["influencers"][0]
    assert (first["rank"], first["total_orders"], first["total_revenue"], first["share_of_revenue_pct"]) == (1, 3, 60000.0, 43.5)
    assert (first["avg_order_value"], first["commission_pct"], first["orders_per_100_clicks"]) == (20000.0, 3.0, 2.5)
    assert d["influencers"][3]["avg_order_value"] is None and d["influencers"][3]["share_of_revenue_pct"] == 0.0
    assert d["totals"] == {"influencers": 4, "influencers_with_no_orders": 1, "orders": 7, "revenue": 138000.0, "commission": 4140.0,
                           "reach": 270, "avg_order_value": 19714.29}
    assert d["top_influencer"] == {"name": "Asha Rao", "revenue": 60000.0}


def test_performance_explains_that_reach_is_clicks():
    note = run("get_campaign_performance", {"campaign_id": C["c1"]})["note"]
    assert "clicks" in note["definitions"]["reach"]


# =================================== get_campaign_trends ===================================
def test_trends_drop_the_flat_click_figure_and_summarise_the_window():
    out, seen = recorded("get_campaign_trends", {"campaign_id": C["c1"], "days": 7})
    d = out["data"]
    assert seen[0].url.params["days"] == "7" and d["period_days"] == 7 and len(d["trend"]) == 7
    assert "average_click_count" not in json.dumps(d)
    assert d["trend_summary"] == {"days": 7, "orders": 1, "revenue": 10000.0, "commission": 300.0, "avg_orders_per_day": 0.14, "days_with_orders": 1,
                                  "best_day": {"date": "2026-11-27", "revenue": 10000.0, "orders": 1}, "second_half_vs_first_half_pct": -100.0}


def test_trends_with_no_orders_have_no_best_day():
    d = run("get_campaign_trends", {"campaign_id": C["c2"]})["data"]
    assert d["trend_summary"]["orders"] == 0 and d["trend_summary"]["best_day"] is None and d["trend_summary"]["second_half_vs_first_half_pct"] is None


# =================================== get_campaign_analytics ===================================
def test_analytics_period_average_and_dropped_fields():
    out = run("get_campaign_analytics")
    d = out["data"]
    assert d["period"] == {"date_from": "2026-11-02", "date_to": "2026-12-01", "days": 30, "basis": "last 30 days, no dates were given"}
    assert d["summary"]["avg_order_value"] == 14666.67 and "total_participants_change_pct" not in d["summary"]
    assert d["participation_trend"][0] == {"week_start": "2026-11-02", "orders": 2}                # week label and the duplicate dropped
    assert d["participation_trend_summary"] == {"weeks": 4, "orders": 6, "avg_per_week": 1.5, "busiest_week": {"week_start": "2026-11-23", "orders": 3},
                                                "weeks_with_no_orders": 1}
    assert d["top_campaign"] == {"name": "Kharif Boost", "revenue": 60000.0, "pct": 68.2}
    assert d["revenue_contribution"][0] == {"name": "Kharif Boost", "revenue": 60000.0, "pct": 68.2}


def test_analytics_says_that_participants_are_clicks():
    defs = run("get_campaign_analytics")["note"]["definitions"]
    assert "not people" in defs["total_participants"] and "lifetime clicks" in defs["campaign_conversion_rate"]


def test_analytics_sends_the_new_zone_filter_and_asked_dates():
    out, seen = recorded("get_campaign_analytics", {"date_from": "2026-10-01", "date_to": "2026-10-31", "zone_name": "South", "top_campaigns_limit": 3})
    q = seen[0].url.params
    assert (q["zone_name"], q["top_campaigns_limit"], q["date_from"]) == ("South", "3", "2026-10-01")
    assert out["data"]["period"]["basis"] == "as asked" and out["data"]["period"]["days"] == 31


# =================================== get_campaign_scorecard (new) ===================================
def test_scorecard_gives_revenue_target_and_pace_for_every_campaign():
    out = run("get_campaign_scorecard")
    lines = by({"data": out["data"]["campaigns"]}, "name")
    assert [l["name"] for l in out["data"]["campaigns"]] == ["Kharif Boost", "Diwali Dhamaka", "Pesticide Push", "Seed Week", "Rabi Launch", "Winter Draft"]
    k = lines["Kharif Boost"]
    assert (k["orders"], k["revenue"], k["commission"], k["pending_commission"], k["influencers_selling"]) == (7, 138000.0, 4140.0, 750.0, 3)
    assert (k["target_achieved_pct"], k["elapsed_pct"], k["pace_pct"], k["days_left"]) == (138.0, 67.4, 70.6, 30)
    p = lines["Pesticide Push"]
    assert (p["target_achieved_pct"], p["elapsed_pct"], p["pace_pct"]) == (33.3, 88.6, -55.3)                     # 31 of its 35 days are gone
    assert lines["Diwali Dhamaka"]["elapsed_pct"] == 100.0 and lines["Diwali Dhamaka"]["pace_pct"] == -5.0
    assert lines["Rabi Launch"]["elapsed_pct"] is None and lines["Rabi Launch"]["pace_pct"] is None            # not started
    assert lines["Winter Draft"]["target_achieved_pct"] is None and lines["Winter Draft"]["orders"] == 0


def test_scorecard_totals_say_which_live_campaigns_are_behind():
    t = run("get_campaign_scorecard")["data"]["totals"]
    assert (t["campaigns"], t["live"], t["orders"], t["revenue"], t["commission"]) == (6, 2, 14, 216000.0, 6480.0)
    assert (t["campaigns_with_no_orders"], t["live_with_no_orders"], t["live_behind_target"]) == (2, 0, ["Pesticide Push"])
    assert t["top_by_revenue"] == {"name": "Kharif Boost", "revenue": 138000.0}


def test_scorecard_filters_and_limit():
    live = run("get_campaign_scorecard", {"live_only": True})
    assert [l["name"] for l in live["data"]["campaigns"]] == ["Kharif Boost", "Pesticide Push"] and live["note"]["campaigns_matching"] == 2
    few = run("get_campaign_scorecard", {"limit": 2})
    assert len(few["data"]["campaigns"]) == 2 and few["note"]["campaigns_listed"] == 2 and few["note"]["campaigns_matching"] == 6
    assert [l["name"] for l in run("get_campaign_scorecard", {"status": "Expired"})["data"]["campaigns"]] == ["Diwali Dhamaka"]


# =================================== list_campaign_products ===================================
def test_products_keep_the_price_and_add_the_discount():
    out = run("list_campaign_products", {"campaign_id": C["c1"]})
    row = out["data"][0]
    assert set(row) == {"product_name", "item_code", "selling_price", "standard_price", "discount_pct", "discount_amount"}
    assert out["note"]["page_totals"] == {"products": 3, "avg_discount_pct": 5.8, "unresolved": 0}
    assert "image_url" not in json.dumps(out) and "mapping_id" not in json.dumps(out)


def test_products_of_a_campaign_with_none():
    out = run("list_campaign_products", {"campaign_id": C["c4"]})
    assert out["data"] == [] and out["ok"] is True


# =================================== types and statuses ===================================
def test_types_and_statuses_are_unchanged_and_statuses_explain_upcoming_and_expired():
    assert run("list_campaign_types")["data"] == F.TYPES
    out = run("list_campaign_statuses")
    assert out["data"] == F.STATUSES and "Upcoming and Expired" in out["note"]["not_stored"]


# =================================== list_campaign_orders ===================================
def test_orders_keep_15_fields_and_drop_the_referral_link():
    out = run("list_campaign_orders")
    row = by(out, "order_number")["SO-2026-00003"]
    assert len([k for k in row if k not in ("commission_pct", "is_pending", "days_pending")]) == 15 and "referral_id" not in row
    assert (row["is_pending"], row["days_pending"], row["commission_pct"]) == (True, 11, 3.0)
    assert by(out, "order_number")["SO-2026-00001"]["is_pending"] is False and by(out, "order_number")["SO-2026-00001"]["days_pending"] is None


def test_orders_read_every_row_and_total_the_page():
    out, seen = recorded("list_campaign_orders")
    t = out["note"]["page_totals"]
    assert out["note"]["rows_total"] == 14 and len(out["data"]) == 14 and "limit" not in seen[0].url.params
    assert (t["orders"], t["order_value"], t["commission"], t["pending_commission"]) == (14, 216000.0, 6480.0, 1350.0)
    assert t["by_status"] == {"Approved": {"orders": 8, "commission": 3720.0}, "Pending": {"orders": 4, "commission": 1350.0}, "Rejected": {"orders": 2, "commission": 1410.0}}


def test_orders_filters_run_in_the_tool_and_in_the_backend():
    assert run("list_campaign_orders", {"influencer": "asha"})["note"]["rows_total"] == 4
    assert run("list_campaign_orders", {"search": "dap"})["note"]["rows_total"] == 5
    assert run("list_campaign_orders", {"date_from": "2026-11-01"})["note"]["rows_total"] == 8
    assert run("list_campaign_orders", {"date_from": "2026-11-01", "date_to": "2026-11-15"})["note"]["rows_total"] == 4
    _, seen = recorded("list_campaign_orders", {"campaign_id": C["c1"], "status_id": "CS001", "order_date": "2026-11-20"})
    q = seen[0].url.params
    assert (q["campaign_id"], q["status_id"], q["order_date"]) == (C["c1"], "CS001", "2026-11-20")


def test_orders_page_with_skip_and_limit_gives_an_exact_total():
    out = run("list_campaign_orders", {"skip": 12, "limit": 5})
    assert len(out["data"]) == 2 and out["note"]["rows_total"] == 14


# =================================== get_campaign_commission_summary ===================================
def test_commission_summary_separates_rejected_and_says_what_paid_means():
    out = run("get_campaign_commission_summary")
    d = out["data"]
    assert (d["total_commission"], d["paid_commission"], d["pending_commission"], d["total_payout_requests"]) == (6480.0, 3720.0, 1350.0, 6)
    assert (d["approved_commission"], d["rejected_commission"]) == (3720.0, 1410.0)
    assert (d["pending_pct"], d["approved_pct"], d["rejected_pct"]) == (20.8, 57.4, 21.8)
    assert (d["settled_amount"], d["credited_not_paid_out"], d["open_payout_requests"]) == (2000.0, 1720.0, 3)
    assert "not necessarily paid it out" in out["note"]["definitions"]["paid_commission"]


def test_commission_summary_without_the_payout_summary_still_answers():
    def handler(request):
        if request.url.path.endswith("/payout-requests/summary"):
            return httpx.Response(500, json={"detail": "boom"})
        return F.backend(request)

    d = run("get_campaign_commission_summary", handler=handler)["data"]
    assert d["rejected_commission"] == 1410.0 and "settled_amount" not in d


# =================================== get_commission_totals (new) ===================================
def test_commission_totals_over_every_order():
    d = run("get_commission_totals")["data"]
    assert d["orders"] == {"count": 14, "order_value": 216000.0, "avg_order_value": 15428.57, "commission": 6480.0, "avg_commission_per_order": 462.86,
                           "commission_pct_of_value": 3.0, "influencers": 3, "campaigns": 4}
    assert d["by_status"]["Rejected"] == {"orders": 2, "commission": 1410.0}
    assert d["pending"] == {"orders": 4, "commission": 1350.0, "oldest_days": 11, "avg_days_waiting": 6.0}


def test_commission_totals_by_month_campaign_and_influencer():
    d = run("get_commission_totals")["data"]
    assert [(m["month"], m["orders"], m["revenue"], m["commission"]) for m in d["by_month"]] == [
        ("2026-09", 2, 20000.0, 600.0), ("2026-10", 4, 84000.0, 2520.0), ("2026-11", 8, 112000.0, 3360.0)]
    top = [(c["name"], c["orders"], c["revenue"], c["commission"]) for c in d["by_campaign"]["top_by_revenue"]]
    assert top == [("Kharif Boost", 7, 138000.0, 4140.0), ("Diwali Dhamaka", 3, 38000.0, 1140.0), ("Pesticide Push", 2, 20000.0, 600.0), ("Seed Week", 2, 20000.0, 600.0)]
    assert d["by_campaign"]["most_pending_commission"] == {"name": "Kharif Boost", "pending_commission": 750.0}
    people = [(p["name"], p["orders"], p["revenue"], p["commission"], p["pending_commission"]) for p in d["by_influencer"]["top_by_revenue"]]
    assert people == [("Asha Rao", 4, 78000.0, 2340.0, 300.0), ("Ravi Patil", 5, 72000.0, 2160.0, 870.0), ("Meena Kale", 5, 66000.0, 1980.0, 180.0)]
    assert d["by_influencer"]["most_orders"] == {"name": "Ravi Patil", "orders": 5}                    # a tie on orders, Ravi has more revenue
    assert d["by_influencer"]["most_pending_commission"] == {"name": "Ravi Patil", "pending_commission": 870.0}


def test_commission_totals_for_a_period_with_a_comparison_and_no_zero_change():
    out = run("get_commission_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    d = out["data"]
    assert d["orders"]["count"] == 8 and out["note"]["orders_read"] == 14
    assert d["compare"]["orders"] == {"now": 8, "before": 4, "change_pct": 100.0}
    assert d["compare"]["commission"] == {"now": 3360.0, "before": 2520.0, "change_pct": 33.3}
    assert d["compare"]["pending_commission"] == {"now": 1350.0, "before": 0.0, "change_pct": None}        # nothing before: empty, not 0


def test_commission_totals_filters_and_the_need_for_both_comparison_dates():
    assert run("get_commission_totals", {"influencer": "ravi"})["data"]["orders"]["count"] == 5
    only = run("get_commission_totals", {"campaign_id": C["c1"], "status_id": "CS001"})["data"]
    assert only["orders"]["count"] == 2 and only["scope"] == {"campaign_id": C["c1"], "status_id": "CS001"}
    bad = run("get_commission_totals", {"compare_from": "2026-10-01"})
    assert bad["ok"] is False and "compare_from and compare_to" in bad["error"]


def test_commission_totals_with_no_orders_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": []})
    d = run("get_commission_totals", handler=empty)["data"]
    assert d["orders"]["avg_order_value"] is None and d["orders"]["commission_pct_of_value"] is None and d["pending"]["oldest_days"] is None


# =================================== list_campaign_influencers ===================================
def test_influencers_drop_the_contact_details_and_show_what_each_sold():
    out = run("list_campaign_influencers")
    text = json.dumps(out)
    assert "example.com" not in text and "98765" not in text and "email" not in text and "mobile" not in text
    rows = by(out, "name")
    a = rows["Asha Rao"]
    assert (a["orders"], a["revenue"], a["commission"], a["pending_commission"], a["last_order_on"], a["has_orders"]) == (4, 78000.0, 2340.0, 300.0, "2026-11-27", True)
    assert (a["campaigns_joined"], a["days_since_last_joined"]) == (3, 47)
    assert (rows["Sunil Verma"]["orders"], rows["Sunil Verma"]["has_orders"], rows["Sunil Verma"]["last_order_on"]) == (0, False, None)
    assert out["note"]["page_totals"] == {"influencers": 4, "with_orders": 3, "without_orders": 1} and out["note"]["rows_total"] == 4


def test_influencers_with_no_orders_and_search():
    assert [r["name"] for r in run("list_campaign_influencers", {"no_orders_only": True})["data"]] == ["Sunil Verma"]
    assert [r["name"] for r in run("list_campaign_influencers", {"search": "meena"})["data"]] == ["Meena Kale"]


def test_influencers_of_one_campaign_count_only_that_campaigns_orders():
    rows = by(run("list_campaign_influencers", {"campaign_id": C["c1"]}), "name")
    assert (rows["Asha Rao"]["orders"], rows["Asha Rao"]["revenue"]) == (3, 60000.0)


def test_influencers_still_answer_when_the_orders_cannot_be_read():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if request.url.path.endswith("/campaigns/orders") else F.backend(request)

    out = run("list_campaign_influencers", handler=handler)
    assert out["ok"] is True and out["data"][0]["orders"] is None and "sales figures are empty" in out["note"]["orders"]


# =================================== tiers ===================================
def test_tiers_come_lowest_level_first_with_the_range_in_words():
    out = run("list_commission_tiers")
    assert [(t["level"], t["name"], t["commission_rate"]) for t in out["data"]] == [(1, "Bronze", 2.0), (2, "Silver", 3.0), (3, "Gold", 5.0)]
    assert [t["range_text"] for t in out["data"]] == ["0 to 50,000", "50,000 to 200,000", "200,000 and above"]
    assert [t["is_top_tier"] for t in out["data"]] == [False, False, True]
    for gone in ("tier_id", "partner_id", "color", "created_at", "updated_at"):
        assert gone not in out["data"][0], gone
    assert out["note"]["page_totals"] == {"tiers": 3, "active": 3}


def test_influencer_tier_shows_the_days_on_it_and_what_the_next_one_needs():
    d = run("get_influencer_commission_tier", {"influencer_id": I["i3"]})["data"]
    assert (d["name"], d["level"], d["commission_rate"], d["days_on_tier"], d["range_text"]) == ("Silver", 2, 3.0, 21, "50,000 to 200,000")
    assert (d["attributed_revenue"], d["next_tier"], d["revenue_to_next_tier"]) == (66000.0, "Gold", 134000.0)
    for gone in ("tier_id", "partner_id", "color", "is_active", "created_at", "updated_at"):
        assert gone not in d, gone


def test_influencer_already_past_the_next_tiers_minimum_needs_nothing_more():
    d = run("get_influencer_commission_tier", {"influencer_id": I["i1"]})["data"]
    assert (d["name"], d["attributed_revenue"], d["next_tier"], d["revenue_to_next_tier"]) == ("Bronze", 78000.0, "Silver", 0.0)


def test_influencer_with_no_tier_is_a_clear_error():
    out = run("get_influencer_commission_tier", {"influencer_id": I["i2"]})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== commission attributions ===================================
def test_attributions_keep_the_payment_mode_and_drop_the_referral_link_and_code():
    out = run("list_commission_attributions")
    row = by(out, "order_number")["SO-2026-00003"]
    assert len([k for k in row if k not in ("commission_pct", "is_pending", "days_pending")]) == 16 and row["payment_mode"] == "UPI"
    for gone in ("referral_link_id", "referral_code"):
        assert gone not in row, gone
    assert "REF0003" not in json.dumps(out) and out["note"]["rows_total"] == 14


def test_attributions_filter_by_status_influencer_and_date():
    assert run("list_commission_attributions", {"status_id": "CS001"})["note"]["rows_total"] == 4
    assert run("list_commission_attributions", {"influencer": "meena", "date_from": "2026-11-01"})["note"]["rows_total"] == 4
    pending = run("list_commission_attributions", {"status_id": "CS001"})["note"]["page_totals"]
    assert pending["pending_commission"] == 1350.0 and pending["by_status"] == {"Pending": {"orders": 4, "commission": 1350.0}}


def test_one_attribution():
    d = run("get_commission_attribution", {"attribution_id": F.ATTRIBUTIONS[2]["attribution_id"]})["data"]
    assert (d["order_number"], d["commission_amount"], d["is_pending"], d["days_pending"]) == ("SO-2026-00003", 450.0, True, 11)
    assert "referral_code" not in d
    assert run("get_commission_attribution", {"attribution_id": "nope"})["ok"] is False


# =================================== payout requests ===================================
def test_payout_summary_adds_what_is_waiting_and_how_fast_it_is_paid():
    d = run("get_payout_request_summary")["data"]
    assert (d["total_payout_requests"], d["pending_requests"], d["approved_requests"], d["settled_requests"], d["total_amount_settled"]) == (6, 2, 1, 2, 2000.0)
    assert (d["rejected_requests"], d["open_requests"], d["open_amount"]) == (1, 3, 2200.0)
    assert (d["pending_amount"], d["approved_amount"], d["oldest_open_days"]) == (1500.0, 700.0, 11)
    assert (d["avg_settled_amount"], d["avg_days_to_settle"]) == (1000.0, 5.0)


def test_payout_summary_still_answers_when_the_requests_cannot_be_read():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if request.url.path.endswith("/wallet/payout-requests") else F.backend(request)

    out = run("get_payout_request_summary", handler=handler)
    assert out["ok"] is True and out["data"]["total_payout_requests"] == 6 and "open_amount" not in out["data"] and "not here" in out["note"]["split"]


def test_payout_requests_keep_13_fields_add_5_and_drop_bank_and_internal_ids():
    out = run("list_payout_requests")
    row = by(out, "payout_request_id")[F.PAYOUTS[0]["payout_request_id"]]
    assert len([k for k in row if k not in ("status_label", "is_open", "days_waiting", "days_to_review", "days_to_settle")]) == 13
    for gone in ("wallet_id", "partner_id", "partner_name", "bank_account_id", "reviewed_by"):
        assert gone not in row, gone
    assert "bank-i" not in json.dumps(out)
    assert (row["status_label"], row["is_open"], row["days_to_review"], row["days_to_settle"], row["days_waiting"]) == ("Settled", False, 2, 5, None)
    waiting = by(out, "payout_request_id")[F.PAYOUTS[2]["payout_request_id"]]
    assert (waiting["status_label"], waiting["is_open"], waiting["days_waiting"], waiting["days_to_review"]) == ("Pending", True, 6, None)


def test_payout_page_totals_and_filters():
    out = run("list_payout_requests")
    assert out["note"]["page_totals"] == {
        "scope": out["note"]["page_totals"]["scope"], "requests": 6, "requested_amount": 4500.0, "open_requests": 3, "open_amount": 2200.0,
        "by_status": {"Settled": {"requests": 2, "amount": 2000.0}, "Approved": {"requests": 1, "amount": 700.0},
                      "Pending": {"requests": 2, "amount": 1500.0}, "Rejected": {"requests": 1, "amount": 300.0}}}
    assert run("list_payout_requests", {"open_only": True})["note"]["rows_total"] == 3
    assert run("list_payout_requests", {"date_from": "2026-11-20", "date_to": "2026-11-30"})["note"]["rows_total"] == 3
    assert run("list_payout_requests", {"status_id": "SETTLED", "search": "asha"})["note"]["rows_total"] == 1
    _, seen = recorded("list_payout_requests", {"status_id": "PENDING", "campaign_id": C["c1"], "requested_date": "2026-11-25"})
    q = seen[0].url.params
    assert (q["status_id"], q["campaign_id"], q["requested_date"]) == ("PENDING", C["c1"], "2026-11-25")


def test_payout_totals_open_amounts_speed_and_people():
    d = run("get_payout_totals")["data"]
    assert d["requests"] == {"count": 6, "requested": 4500.0, "settled": 2000.0}
    assert d["open"] == {"count": 3, "amount": 2200.0, "pending_review": 2, "approved_not_settled": 1, "oldest_days": 11,
                         "oldest": {"influencer": "Ravi Patil", "amount": 700.0}}
    assert d["speed"] == {"avg_days_to_review": round(7 / 4, 1), "avg_days_to_settle": 5.0}
    assert [(m["month"], m["requests"], m["requested"], m["settled"]) for m in d["by_month"]] == [("2026-10", 1, 1500.0, 1500.0), ("2026-11", 5, 3000.0, 500.0)]
    people = [(p["name"], p["requested"], p["settled"], p["open"]) for p in d["by_influencer"]["top_by_requested"]]
    assert people == [("Asha Rao", 2100.0, 1500.0, 600.0), ("Meena Kale", 1400.0, 500.0, 900.0), ("Ravi Patil", 1000.0, 0.0, 700.0)]
    assert d["by_influencer"]["most_open"] == {"name": "Meena Kale", "open": 900.0}


def test_payout_totals_filters_and_no_requests():
    d = run("get_payout_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    assert d["requests"]["count"] == 5 and d["scope"] == {"date_from": "2026-11-01", "date_to": "2026-11-30"}
    assert run("get_payout_totals", {"status_id": "PENDING"})["data"]["requests"]["count"] == 2
    empty = lambda r: httpx.Response(200, json={"data": []})
    e = run("get_payout_totals", handler=empty)["data"]
    assert e["open"]["oldest_days"] is None and e["speed"]["avg_days_to_settle"] is None and e["by_influencer"]["most_open"] is None


# =================================== wallet ledger ===================================
def test_ledger_names_the_influencer_and_says_what_each_entry_is():
    out = run("list_wallet_transactions")
    rows = out["data"]
    assert [r["transaction_date"][:10] for r in rows] == sorted((r["transaction_date"][:10] for r in rows), reverse=True)
    last = rows[0]
    assert (last["influencer_name"], last["type_label"], last["direction"], last["amount"]) == ("Meena Kale", "Commission earned", "credit", 480.0)
    payout = next(r for r in rows if r["type_label"] == "Payout" and r["influencer_name"] == "Asha Rao")
    assert (payout["direction"], payout["amount"], payout["payment_type"]) == ("debit", 1500.0, "UPI")
    for gone in ("ledger_id", "wallet_id", "partner_id", "partner_name", "transaction_type_id", "reference_id", "created_at"):
        assert gone not in last, gone
    t = out["note"]["page_totals"]
    assert (t["entries"], t["earned"], t["paid_out"], t["net"]) == (8, 2940.0, 2000.0, 940.0) and out["note"]["rows_total"] == 8


def test_ledger_filters_by_influencer_type_and_date():
    assert [r["type_label"] for r in run("list_wallet_transactions", {"type": "payout"})["data"]] == ["Payout", "Payout"]
    assert run("list_wallet_transactions", {"influencer": "asha"})["note"]["rows_total"] == 3
    assert run("list_wallet_transactions", {"influencer": "asha", "type": "earned"})["note"]["rows_total"] == 2
    assert run("list_wallet_transactions", {"date_from": "2026-11-01"})["note"]["rows_total"] == 3


def test_ledger_still_answers_when_the_influencers_cannot_be_read():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if request.url.path.endswith("/campaigns/influencers") else F.backend(request)

    out = run("list_wallet_transactions", handler=handler)
    assert out["ok"] is True and out["data"][0]["influencer_name"] is None and "not named" in out["note"]["names"]


# =================================== privacy, across every tool ===================================
PRIVATE = ("example.com", "98765", "bank-", "REF000", "storage.example.com", "img.example.com", "avatar")


def test_no_tool_lets_a_contact_a_bank_reference_a_referral_code_or_a_storage_link_through():
    calls = [("get_campaign_summary", {}), ("list_campaigns", {}), ("get_campaign", {"campaign_id": C["c1"]}),
             ("get_campaign_performance", {"campaign_id": C["c1"]}), ("get_campaign_trends", {"campaign_id": C["c1"]}), ("get_campaign_analytics", {}),
             ("get_campaign_scorecard", {}), ("list_campaign_products", {"campaign_id": C["c1"]}), ("list_campaign_orders", {}),
             ("get_campaign_commission_summary", {}), ("get_commission_totals", {}), ("list_campaign_influencers", {}), ("list_commission_tiers", {}),
             ("list_commission_attributions", {}), ("get_commission_attribution", {"attribution_id": F.ATTRIBUTIONS[0]["attribution_id"]}),
             ("get_payout_request_summary", {}), ("list_payout_requests", {}), ("get_payout_totals", {}), ("list_wallet_transactions", {}),
             ("get_influencer_commission_tier", {"influencer_id": I["i3"]})]
    for tool, args in calls:
        text = json.dumps(run(tool, args))
        for secret in PRIVATE:
            assert secret not in text, (tool, secret)

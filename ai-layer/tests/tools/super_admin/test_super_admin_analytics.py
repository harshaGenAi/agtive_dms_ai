"""Super Admin analytics tools, checked against plain code over the made-up data in super_admin_analytics_fixture.py."""
import json
from unittest import mock

import httpx
import pytest

from tests.fixtures.super_admin import analytics as fx
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

SA = UserContext(token="t", user_id="u1", org_id=None, org_type="PLATFORM", allowed_modules=set())
TOOLS = ("admin_get_order_analytics", "admin_get_invoice_analytics", "admin_get_inventory_analytics", "admin_get_campaign_analytics",
         "admin_get_reward_analytics", "admin_get_system_stats", "admin_get_partner_scorecard")
PRIVATE = (fx.OWNER_EMAIL, fx.OWNER_PHONE, fx.DEALER_GST, fx.DEALER_STREET, fx.DB_ERROR, "db-host-7", "partner_rw", "owner_email", "gst_number",
           "billed_to", "sku_id", "reward_key", "program_id", "color", "db_status")


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(order_metrics, "_today", return_value=fx.TODAY):
        text = invoke(tool, args or {}, backend, SA).content
    out = json.loads(text)
    out["_text"], out["_calls"] = text, backend.calls
    return out


def clean(out):
    for s in PRIVATE:
        assert s not in out["_text"], s


def test_orders_share_rank_and_totals_match_plain_sums():
    out = run("admin_get_order_analytics", {"date_from": "2026-11-05", "date_to": "2026-12-04"})
    clean(out)
    d = out["data"]
    rows = fx.ORDERS["partner_breakdown"]
    total = sum(r["total_orders"] for r in rows)
    assert d["period"]["days"] == 30 and d["summary"]["avg_orders_per_day"] == round(100 / 30, 1)
    assert [r["rank"] for r in d["partner_breakdown"]] == [1, 2, 3]
    assert [r["orders_share_pct"] for r in d["partner_breakdown"]] == [round(r["total_orders"] * 100 / total, 1) for r in rows]
    assert d["partner_breakdown"][0]["cancel_rate_pct"] == 10.0 and d["partner_breakdown"][2]["cancel_rate_pct"] is None
    t = d["partner_breakdown_totals"]
    assert t["partners"] == 3 and t["orders"] == 90 and t["partners_with_no_orders"] == 1 and t["cancelled"] == 10
    assert t["top_partner"] == {"partner_name": "Agro One", "total_orders": 60.0, "share_pct": 66.7}
    assert t["platform_orders_not_in_breakdown"] == 10 and "500" in t["cap"]
    assert d["order_trend_summary"]["busiest_week"]["order_count"] == 70 and d["order_trend_summary"]["weeks_with_no_orders"] == 1
    assert d["top_ordered_products"][0]["rank"] == 1 and d["top_ordered_products_totals"]["quantity"] == 100
    assert "platform" in out["note"]["definitions"]["scope"]
    assert out["_calls"][-1][1]["top_products_limit"] == "10" and "partner_id" not in out["_calls"][-1][1]


def test_one_partner_has_no_breakdown_and_passes_the_id_on():
    out = run("admin_get_order_analytics", {"partner_id": "p-1", "top_products_limit": 3})
    assert "partner_breakdown" not in out["data"] and "partner_breakdown_totals" not in out["data"]
    assert out["_calls"][-1][1] == {"partner_id": "p-1", "top_products_limit": "3"}


def test_invoices_outstanding_shares_overdue_share_and_the_others_row():
    out = run("admin_get_invoice_analytics")
    clean(out)
    d = out["data"]
    assert d["summary"]["outstanding_amount"] == 35000.0 and d["summary"]["overdue_pct_of_outstanding"] == round(10000 * 100 / 35000, 1)
    assert "receivables_vs_payables" not in d
    rows = {r["partner_name"]: r for r in d["partner_breakdown"]}
    out_total = 20000 + 12000 + 0 + 3000 + 0  # per row: pending plus overdue
    assert rows["Agro One"]["outstanding_amount"] == 20000.0 and rows["Agro One"]["outstanding_share_pct"] == round(20000 * 100 / (20000 + 12000 + 3000), 1)
    assert rows["Agro One"]["overdue_pct_of_outstanding"] == 40.0 and rows["Quiet Co"]["overdue_pct_of_outstanding"] is None
    assert out_total == 35000 and d["partner_breakdown"][0]["rank"] == 1
    t = d["partner_breakdown_totals"]
    assert t["partners"] == 3 and t["outstanding_amount"] == 35000.0 and t["invoiced_value"] == 100000.0 and t["collection_rate"] == 60.0
    assert t["partners_with_overdue"] == 2 and t["non_partner_outstanding"] == 3000.0
    assert t["top_outstanding_partner"]["partner_name"] == "Agro One"
    assert d["dealer_outstanding"][0]["dealer_name"] == "Sri Agro Traders" and d["dealer_outstanding_totals"]["dealers"] == 2
    assert d["outstanding_aging_summary"]["over_60_days"] == 5000.0
    assert out["_calls"][-1][1]["top_dealers_limit"] == "10"


def test_inventory_hides_the_raw_error_and_names_the_stale_partners():
    out = run("admin_get_inventory_analytics")
    clean(out)
    d = out["data"]
    assert d["stale_partner_count"] == 2
    assert d["stale_partners"] == [
        {"partner_id": "p-2", "partner_name": "Bharat Seeds", "last_success": "2026-12-03T05:00:00+00:00", "never_captured": False, "last_run_failed": True},
        {"partner_id": "p-3", "partner_name": "Quiet Co", "last_success": None, "never_captured": True, "last_run_failed": False}]
    rows = d["partner_breakdown"]
    assert [r["value_share_pct"] for r in rows] == [round(r["total_inventory_value"] * 100 / 500000, 1) for r in fx.INVENTORY["partner_breakdown"]]
    assert rows[0]["partner_name"] == "Agro One" and rows[0]["value_share_pct"] == 70.0 and rows[0]["low_or_out_pct_of_skus"] == round(4 * 100 / 30, 1)
    t = d["partner_breakdown_totals"]
    assert t["partners"] == 3 and t["inventory_value"] == 500000.0 and t["partners_with_no_stock"] == 1 and t["non_partner_value"] == 50000.0
    assert t["low_stock_items"] == 6 and t["out_of_stock_items"] == 3 and t["top_partner"]["share_pct"] == 70.0
    assert d["summary"]["stock_turnover_days"] == round(365 / 4, 1) and d["inventory_value_summary"]["largest_category"]["category_name"] == "Fertiliser"
    assert "snapshot" in out["note"]["definitions"]["partner_breakdown"]
    c = out["_calls"][-1][1]
    assert c["fast_moving_limit"] == "10" and c["slow_moving_limit"] == "10"


def test_campaigns_get_share_average_and_top_partner():
    out = run("admin_get_campaign_analytics")
    clean(out)
    d = out["data"]
    assert d["summary"]["avg_order_value"] == 2000.0 and d["top_campaign"]["name"] == "Rabi Push"
    assert d["participation_trend_summary"]["orders"] == 20
    rows = d["partner_breakdown"]
    assert [r["revenue_share_pct"] for r in rows] == [75.0, 25.0, 0.0] and rows[0]["avg_order_value"] == 2000.0 and rows[2]["avg_order_value"] is None
    t = d["partner_breakdown_totals"]
    assert t["campaign_revenue"] == 40000.0 and t["campaign_orders"] == 20 and t["partners_with_campaign_orders"] == 2 and t["active_campaigns"] == 4
    assert "participants" not in json.dumps(d["participation_trend"])


def test_rewards_net_points_shares_and_no_internal_keys():
    out = run("admin_get_reward_analytics")
    clean(out)
    d = out["data"]
    assert d["has_data"] is True and d["period"]["days"] == 30
    assert d["summary"]["net_points_outstanding"] == 6000 and d["summary"]["avg_points_per_member"] == 40.0
    assert d["points_trend_summary"] == {"buckets": 3, "issued": 10000, "redeemed": 4000,
                                         "busiest_issue_bucket": {"label": "W1", "issued": 6000}, "buckets_with_no_activity": 1}
    assert [r["redemptions_share_pct"] for r in d["top_redeemed_rewards"]] == [75.0, 25.0] and d["top_redeemed_rewards_totals"]["points"] == 4000
    assert d["program_performance"][0]["redemption_rate"] == 40.0 and d["tier_distribution"]["tiers"][0] == {"label": "Gold", "members": 50, "pct": 20.0}
    assert d["partner_breakdown"][0]["net_points_outstanding"] == 5000 and d["partner_breakdown"][0]["issued_share_pct"] == 80.0
    assert d["partner_breakdown_totals"]["points_issued"] == 10000 and d["stale_partners"][0]["partner_name"] is None
    empty = {"period": {"date_from": "2026-11-05", "date_to": "2026-12-04"}, "summary": {"total_points_issued": 0, "total_points_redeemed": 0, "active_members": 0}}
    one = json.loads(invoke("admin_get_reward_analytics", {"partner_id": "p-9"}, lambda r: httpx.Response(200, json={"data": empty}), SA).content)
    assert one["data"]["has_data"] is False and one["data"]["summary"]["avg_points_per_member"] is None


def test_system_stats_derive_inactive_and_other_and_drop_the_hardcoded_status():
    out = run("admin_get_system_stats")
    clean(out)
    assert out["data"] == {"total_users": 1000, "active_users": 900, "inactive_users": 100, "active_users_pct": 90.0, "admin_count": 4,
                           "super_admin_count": 2, "other_users": 994}
    assert "NOT who is online" in out["note"]["definitions"]["active_users"]


def test_scorecard_joins_the_four_breakdowns_and_totals_cover_every_partner():
    out = run("admin_get_partner_scorecard", {"limit": 2, "sort_by": "outstanding"})
    clean(out)
    d = out["data"]
    assert d["sorted_by"] == "outstanding" and d["rows_shown"] == 2 and d["rows_total"] == 4 and d["unavailable"] == []
    first = d["partners"][0]
    assert first["partner_name"] == "Agro One" and first["rank"] == 1 and first["is_partner"] is True
    assert (first["orders"], first["cancelled_orders"], first["cancel_rate_pct"]) == (60, 6, 10.0)
    assert (first["invoiced_value"], first["outstanding_amount"], first["overdue_amount"]) == (70000.0, 20000.0, 8000.0)
    assert first["overdue_pct_of_invoiced"] == round(8000 * 100 / 70000, 1) and first["stock_value"] == 350000.0 and first["campaign_revenue"] == 30000.0
    t = d["totals"]
    assert t["partners"] == 3 and t["orders"] == 90 and t["invoiced_value"] == 100000.0 and t["outstanding_amount"] == 35000.0
    assert t["stock_value"] == 500000.0 and t["campaign_revenue"] == 40000.0 and t["partners_with_overdue"] == 2
    assert t["partners_with_no_orders"] == 1 and t["partners_with_out_of_stock"] == 2
    assert [c[0].rsplit("/", 1)[1] for c in out["_calls"]] == ["orders", "invoices", "inventory", "campaigns"]
    default = run("admin_get_partner_scorecard")["data"]
    assert default["sorted_by"] == "orders" and default["partners"][0]["partner_name"] == "Agro One" and default["rows_shown"] == 4


def test_scorecard_names_a_part_it_could_not_read_and_fails_only_when_all_fail():
    out = run("admin_get_partner_scorecard", backend=fx.Backend(down={"/inventory"}))
    d = out["data"]
    assert d["unavailable"] == ["stock"] and d["partners"][0]["stock_value"] is None and d["totals"]["stock_value"] is None
    assert d["totals"]["orders"] == 90
    dead = json.loads(invoke("admin_get_partner_scorecard", {}, lambda r: httpx.Response(500, json={}), SA).content)
    assert dead["ok"] is False


ODD = ({"data": []}, {"data": None}, {"data": [1, "x"]}, {"data": {"summary": "x", "partner_breakdown": "x", "stale_partners": 5}},
       {"data": {"summary": {"total_orders": "n/a"}, "partner_breakdown": [None, 3, {"partner_id": 1}]}}, [], None)


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("body", ODD)
def test_odd_shapes_never_raise(tool, body):
    out = json.loads(invoke(tool, {}, lambda r: httpx.Response(200, json=body), SA).content)
    assert isinstance(out, dict) and "ok" in out

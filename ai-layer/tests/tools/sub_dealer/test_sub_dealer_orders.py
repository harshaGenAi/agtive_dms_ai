"""Sub-dealer orders (SDL003): direction, totals by direction, every-page filters, summary split, privacy."""
import json
from datetime import datetime, timezone
from unittest import mock

from tests.fixtures.sub_dealer.orders import ORDERS, SECRETS, TODAY, Backend
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY),             mock.patch.object(order_metrics, "_now", return_value=datetime(2026, 11, 30, 12, tzinfo=timezone.utc)):
        return json.loads(invoke(tool, args or {}, backend or Backend(), CTX).content)


def leaked(out) -> list[str]:
    text = json.dumps(out)
    return [s for s in SECRETS if s in text]


def test_every_order_says_which_way_it_went():
    out = run("list_sub_dealer_orders")
    got = {r["order_number"]: r["direction"] for r in out["data"]}
    assert got == {o["order_number"]: ("bought" if o["requester_type"] == "SUB_DEALER" else "sold") for o in ORDERS}
    assert out["note"]["page_totals"]["by_direction"] == {"bought": 3, "sold": 5}
    assert out["note"]["rows_total"] == 8


def test_list_asks_for_25_rows_by_default_and_a_field_list_drops_the_contacts():
    backend = Backend()
    out = run("list_sub_dealer_orders", {}, backend)
    assert backend.requests[0].url.params["limit"] == "25"
    assert not leaked(out)
    assert "farmer_mobile" not in out["data"][0] and "dealer_otp" not in out["data"][0]


def test_direction_bought_is_asked_of_the_backend_and_sold_is_filtered_here():
    backend = Backend()
    bought = run("list_sub_dealer_orders", {"direction": "bought"}, backend)
    assert backend.requests[0].url.params["requester_type"] == "SUB_DEALER"
    assert sorted(r["order_number"] for r in bought["data"]) == ["SO-001", "SO-002", "SO-003"]
    sold = run("list_sub_dealer_orders", {"direction": "sold"})
    assert len(sold["data"]) == 5 and sold["note"]["rows_total"] == 5 and sold["note"]["scan"]["complete"]


def test_overdue_and_open_flags_are_worked_out():
    out = run("list_sub_dealer_orders")
    by = {r["order_number"]: r for r in out["data"]}
    assert by["SO-002"]["is_overdue"] is True and by["SO-002"]["days_late"] == 5      # due 25 Nov, today 30 Nov
    assert by["SO-001"]["is_open"] is False and by["SO-008"]["days_late"] == 25


def test_totals_keep_what_was_bought_apart_from_what_was_sold():
    out = run("get_sub_dealer_order_totals")["data"]
    assert out["bought"]["sales"]["orders"] == 2 and out["bought"]["sales"]["net_amount"] == 1500.0      # 1000 + 500, cancelled apart
    assert out["bought"]["sales"]["cancelled_orders"] == 1
    sold_net = sum(o["net_amount"] for o in ORDERS if o["requester_type"] == "RETAILER" and o["order_status"] != "CANCELLED")
    assert out["sold"]["sales"]["net_amount"] == sold_net == 1400.0
    assert out["sold"]["sales"]["orders"] == 4


def test_totals_read_every_page_not_one():
    many = [dict(ORDERS[3], order_id=f"x{i}", order_number=f"X-{i}") for i in range(130)]
    out = run("get_sub_dealer_order_totals", {}, Backend(many))
    assert out["data"]["sold"]["sales"]["orders"] == 130
    assert out["note"]["scan"] == {"orders_read": 130, "orders_matching": 130, "complete": True}


def test_totals_compare_both_directions_and_need_both_dates():
    earlier = [dict(ORDERS[0], order_id="e1", order_number="E-1", created_at="2026-10-10T08:00:00+00:00")]
    out = run("get_sub_dealer_order_totals", {"date_from": "2026-11-01", "compare_from": "2026-10-01", "compare_to": "2026-10-31"},
              Backend(ORDERS + earlier))
    assert set(out["data"]["compare"]) >= {"bought", "sold", "earlier_period"}
    assert run("get_sub_dealer_order_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_by_date_filter():
    out = run("get_sub_dealer_order_totals", {"date_from": "2026-11-20", "date_to": "2026-11-30"})["data"]
    assert out["bought"]["sales"]["orders"] == 1 and out["sold"]["sales"]["orders"] == 2      # SO-2 / SO-5, SO-6


def test_summary_reads_the_statuses_the_backend_leaves_out():
    out = run("get_sub_dealer_order_summary")["data"]
    assert out["total"] == 8 and out["cancelled"] == 2 and out["approved"] == 1 and out["ready_for_pickup"] == 1
    assert out["delivered"] == 2 and out["in_transit"] == 1 and out["pending_approval"] == 1
    assert out["cancelled_value"] == 390.0


def test_summary_survives_an_empty_book():
    out = run("get_sub_dealer_order_summary", {}, Backend([]))
    assert out["ok"] is True


def test_stuck_orders_use_the_status_history():
    out = run("list_sub_dealer_stuck_orders")
    by = {r["order_number"]: r for r in out["data"]}
    assert by["SO-002"]["days_in_current_status"] == 6.1            # In Transit since 24 Nov
    assert by["SO-008"]["days_in_current_status"] == 29.1           # APPROVED since 1 Nov
    assert by["SO-006"]["direction"] == "sold" and by["SO-002"]["direction"] == "bought"
    assert out["data"][0]["days_in_current_status"] >= out["data"][-1]["days_in_current_status"]
    only_bought = run("list_sub_dealer_stuck_orders", {"direction": "bought", "min_days": 3})
    assert [r["order_number"] for r in only_bought["data"]] == ["SO-002"]
    assert not leaked(out)


def test_history_filters_by_direction_and_delivery_day():
    sold = run("list_sub_dealer_order_history", {"direction": "sold"})
    assert [r["order_number"] for r in sold["data"]] == ["SO-004"] and sold["data"][0]["direction"] == "sold"
    late = run("list_sub_dealer_order_history", {"delivered_from": "2026-11-11", "delivered_to": "2026-11-30"})
    assert [r["order_number"] for r in late["data"]] == ["SO-004"]
    assert late["data"][0]["delivery_delay_days"] == 4 and late["data"][0]["delivered_on_time"] is False


def test_order_detail_drops_every_contact_and_says_direction():
    out = run("get_sub_dealer_order", {"order_id": "id4"})
    assert out["ok"] and not leaked(out), leaked(out)
    data = out["data"]
    assert data["direction"] == "sold" and data["buyer_name"] == "Green Retail"
    assert set(data["dealer_info"]) <= {"dealer_code", "name", "dealer_type", "credit_period", "territory"}
    assert "delivered_address" not in data["delivery_details"]
    assert data["delivery_delay_days"] == 4 and data["qty_ordered"] == 4
    assert "fpo_contact_person" not in data


def test_bought_order_has_no_buyer_name():
    out = run("get_sub_dealer_order", {"order_id": "id1"})["data"]
    assert out["direction"] == "bought" and out["buyer_name"] is None


def test_tracking_drops_contacts_and_says_direction():
    out = run("get_sub_dealer_order_tracking", {"order_id": "id2"})
    assert out["ok"] and not leaked(out)
    assert out["data"]["direction"] == "bought" and out["data"]["days_in_current_status"] == 6.1
    assert set(out["data"]["dealer_info"]) <= {"dealer_code", "name", "dealer_type", "territory"}


def test_no_tool_raises_on_an_odd_reply():
    import httpx
    for body in ([], None, "x", {"data": None}, {"data": {"odd": 1}}, {"data": [1, "a", None]}):
        for tool, args in (("list_sub_dealer_orders", {}), ("list_sub_dealer_orders", {"direction": "sold"}),
                           ("get_sub_dealer_order_totals", {}), ("list_sub_dealer_order_history", {"direction": "sold"}),
                           ("list_sub_dealer_stuck_orders", {}), ("get_sub_dealer_order_summary", {}),
                           ("get_sub_dealer_order", {"order_id": "a"}), ("get_sub_dealer_order_tracking", {"order_id": "a"})):
            out = invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX)
            json.loads(out.content)

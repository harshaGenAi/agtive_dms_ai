"""Sub-dealer returns (SDL011): direction, who has to decide, totals by direction over every page, privacy."""
import json
from unittest import mock

import httpx

from tests.fixtures.sub_dealer.returns import RETURNS, SECRETS, TODAY, Backend
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args or {}, backend or Backend(), CTX).content)


def leaked(out):
    text = json.dumps(out)
    return [s for s in SECRETS if s in text] + [k for k in ("from_entity_id", "sku_id", "file_path", "blob/x") if k in text]


def test_every_return_says_which_way_it_went_and_with_whom():
    out = run("list_sub_dealer_returns")
    by = {r["return_number"]: r for r in out["data"]}
    assert by["RET-001"]["direction"] == "raised" and by["RET-001"]["counterparty_name"] == "North Dealer"
    assert by["RET-004"]["direction"] == "received" and by["RET-004"]["counterparty_name"] == "Green Retail"
    assert out["note"]["page_totals"]["by_direction"] == {"raised": 3, "received": 4}
    assert out["note"]["rows_total"] == 7


def test_default_page_is_25_and_nothing_sensitive_comes_out():
    backend = Backend()
    out = run("list_sub_dealer_returns", {}, backend)
    assert backend.requests[0].url.params["limit"] == "25"
    assert not leaked(out), leaked(out)
    assert out["data"][0]["remarks"]                        # the remark is masked, not dropped


def test_awaiting_my_decision_is_only_received_and_submitted():
    out = run("list_sub_dealer_returns", {"awaiting_my_decision": True})
    assert sorted(r["return_number"] for r in out["data"]) == ["RET-004", "RET-005"]
    assert all(r["awaiting_my_decision"] for r in out["data"])
    page = run("list_sub_dealer_returns")
    assert page["note"]["page_totals"]["awaiting_my_decision"] == 2


def test_direction_counterparty_product_filters_read_every_return():
    assert [r["return_number"] for r in run("list_sub_dealer_returns", {"direction": "raised"})["data"]] == ["RET-002", "RET-003", "RET-001"]
    kisan = run("list_sub_dealer_returns", {"counterparty": "kisan"})
    assert sorted(r["return_number"] for r in kisan["data"]) == ["RET-005", "RET-006"] and kisan["note"]["scan"]["complete"]
    dap = run("list_sub_dealer_returns", {"product": "dap"})
    assert sorted(r["return_number"] for r in dap["data"]) == ["RET-002", "RET-005"]


def test_totals_keep_raised_apart_from_received():
    d = run("get_sub_dealer_return_totals")["data"]
    assert d["raised"]["returns"]["count"] == 2 and d["raised"]["returns"]["value"] == 1500.0         # rejected is not counted
    assert d["raised"]["not_counted"]["REJECTED"] == 1
    assert d["received"]["returns"]["count"] == 3 and d["received"]["returns"]["value"] == 400 + 900 + 300
    assert d["received"]["waiting_for_decision"]["count"] == 2 and d["received"]["waiting_for_decision"]["value"] == 1300.0
    assert d["received"]["waiting_for_decision"]["oldest_days"] == 12            # RET-004 raised 18 Nov
    assert d["received"]["by_counterparty"]["top_by_value"][0]["dealer"] == "Kisan Mart"
    assert d["raised"]["decisions"]["approved"] == 1 and d["raised"]["decisions"]["avg_days_to_decision"] == 3.0


def test_totals_read_every_page_and_respect_the_period_and_the_end_day():
    many = [dict(RETURNS[3], return_id=f"m{i}", return_number=f"M-{i}") for i in range(120)]
    out = run("get_sub_dealer_return_totals", {}, Backend(many))
    assert out["data"]["received"]["returns"]["count"] == 120
    assert out["note"]["scan"] == {"orders_read": 120, "orders_matching": 120, "complete": True}
    tight = run("get_sub_dealer_return_totals", {"date_from": "2026-11-18", "date_to": "2026-11-18"})["data"]
    assert tight["received"]["returns"]["count"] == 1      # date_to is included


def test_totals_compare_and_direction_filter():
    earlier = [dict(RETURNS[0], return_id="e1", return_number="E-1", created_on="2026-10-05T08:00:00+00:00")]
    out = run("get_sub_dealer_return_totals", {"date_from": "2026-11-01", "compare_from": "2026-10-01", "compare_to": "2026-10-31"},
              Backend(RETURNS + earlier))
    assert out["data"]["compare"]["raised"]["earlier"]["returns"]["count"] == 1
    only = run("get_sub_dealer_return_totals", {"direction": "received"})["data"]
    assert only["raised"]["returns"]["count"] == 0
    assert run("get_sub_dealer_return_totals", {"compare_to": "2026-10-31"})["ok"] is False


def test_return_detail_masks_free_text_and_drops_links():
    out = run("get_sub_dealer_return", {"return_id": "r5"})
    assert out["ok"] and not leaked(out), leaked(out)
    d = out["data"]
    assert d["direction"] == "received" and d["awaiting_my_decision"] is True and d["has_credit_note"] is True
    assert d["approved_by_name"] is None
    done = run("get_sub_dealer_return", {"return_id": "r1"})["data"]
    assert done["approved_by_name"] == "Asha" and done["days_to_decision"] == 3.0


def test_returnable_orders_figures_and_no_internal_ids():
    out = run("list_sub_dealer_returnable_orders")
    assert out["ok"] and "warehouse_id" not in json.dumps(out) and "sku_id" not in json.dumps(out)
    row = out["data"][0]
    assert row["item_count"] == 2 and row["expired_item_count"] == 1 and row["expired_batch_count"] == 1
    assert row["has_expired_batch"] is True and row["total_quantity"] == 12.0
    assert out["note"]["page_totals"]["with_expired_batch"] == 1
    one = run("get_sub_dealer_returnable_order", {"order_id": "o9", "return_reason": "EXPIRED"})
    assert one["data"]["has_return"] is True and "url" not in json.dumps(one) and "blob" not in json.dumps(one)


def test_no_tool_raises_on_an_odd_reply():
    for body in ([], None, "x", {"data": None}, {"data": {"odd": 1}}, {"data": [1, "a", None]}):
        for tool, args in (("list_sub_dealer_returns", {}), ("list_sub_dealer_returns", {"direction": "raised"}),
                           ("get_sub_dealer_return_totals", {}), ("list_sub_dealer_returnable_orders", {}),
                           ("get_sub_dealer_return", {"return_id": "a"}), ("get_sub_dealer_returnable_order", {"order_id": "a"})):
            out = invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX)
            json.loads(out.content)

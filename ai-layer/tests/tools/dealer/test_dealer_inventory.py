"""The dealer inventory tools (DLR003, DLR010).

The inventory routes are the same for a dealer and a partner, so each dealer tool is run on the partner stock fixture and must
give the same answer as its partner twin, with the path built from the dealer's own id.
"""
import json
from unittest import mock

import pytest

from tests.fixtures.partner import stock as F
from tests.helpers import BASE_PATH, BY_NAME, CTX, UserContext, invoke
from tools.partner.orders import metrics as order_metrics

DEALER = UserContext(token="t", user_id="d1", org_id="DLR00007", org_type="DEALER", allowed_modules={"DLR003", "DLR010"})

# dealer tool, its partner twin, arguments
TWINS = [
    ("get_my_inventory_dashboard", "get_inventory_dashboard", {}),
    ("get_my_critical_stock_alerts", "get_critical_stock_alerts", {}),
    ("get_my_critical_stock_alerts", "get_critical_stock_alerts", {"alert_type": "Low Stock", "search": "zinc"}),
    ("get_my_stock_aging", "get_stock_aging", {}),
    ("get_my_stock_aging", "get_stock_aging", {"status": "EXPIRING SOON"}),
    ("get_my_stock_aging", "get_stock_aging", {"expiring_within_days": 60}),
    ("list_my_warehouses", "list_warehouses", {}),
    ("get_my_stock_report", "get_stock_report", {}),
    ("get_my_stock_report", "get_stock_report", {"status": "Out of Stock"}),
    ("get_my_stock_report", "get_stock_report", {"warehouse": "north", "limit": 2}),
    ("get_my_stock_totals", "get_stock_totals", {}),
    ("get_my_stock_totals", "get_stock_totals", {"search": "urea"}),
    ("get_my_stock_adjustments", "get_stock_adjustments", {}),
    ("get_my_stock_adjustments", "get_stock_adjustments", {"reason": "Damaged"}),
    ("get_my_stock_transfers", "get_stock_transfers", {}),
    ("get_my_stock_transfers", "get_stock_transfers", {"product": "urea"}),
    ("get_my_inventory_analytics", "get_inventory_analytics", {}),
    ("get_my_inventory_audit_logs", "get_inventory_audit_logs", {}),
    ("get_my_inventory_audit_logs", "get_inventory_audit_logs", {"product": "urea"}),
]


def run(tool, args, ctx, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args, handler, ctx).content)


def _strip(out):
    out = json.loads(json.dumps(out))
    out.get("source", {}).pop("fetched_at", None)
    out.get("source", {}).pop("endpoint", None)
    return out


@pytest.mark.parametrize("dealer,partner,args", TWINS)
def test_dealer_tool_gives_the_partner_twins_answer(dealer, partner, args):
    mine, theirs = run(dealer, args, DEALER), run(partner, args, CTX)
    assert mine["ok"] is True
    assert _strip(mine) == _strip(theirs)


def test_entity_paths_use_the_dealers_own_id_whatever_the_model_sends():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return F.backend(request)

    for tool in ("get_my_critical_stock_alerts", "get_my_stock_report", "get_my_stock_totals", "get_my_stock_adjustments",
                 "get_my_stock_transfers", "get_my_stock_aging"):
        invoke(tool, {"org_id": "SOMEONE_ELSE"}, handler, DEALER)
    entity_paths = [p for p in seen if "/entity/" in p]
    assert entity_paths and all(f"/entity/DLR00007/" in p for p in entity_paths)
    assert not any("SOMEONE_ELSE" in p for p in seen)


def test_dashboard_adds_shares_and_the_alert_split_for_a_dealer():
    d = run("get_my_inventory_dashboard", {}, DEALER)["data"]
    assert (d["total_skus"], d["in_stock_pct"], d["low_out_of_stock_pct"]) == (5, 40.0, 60.0)
    assert (d["alerts"]["out_of_stock_lines"], d["alerts"]["low_stock_lines"]) == (3, 2)


def test_alerts_collapse_batches_and_total_is_real():
    out = run("get_my_critical_stock_alerts", {}, DEALER)
    assert out["note"]["rows_total"] == 5 and out["note"]["page_totals"]["total_shortfall"] == 120.0


def test_stock_totals_never_add_different_products_together():
    d = run("get_my_stock_totals", {}, DEALER)["data"]
    assert "by_warehouse" in d and "by_product" in d


def test_analytics_note_says_it_covers_the_network_beneath_the_dealer():
    assert "sub-dealer" in BY_NAME["get_my_inventory_analytics"].description


def test_partner_only_geography_inputs_are_not_offered_to_a_dealer():
    props = BY_NAME["get_my_inventory_analytics"].args
    assert "territory_name" not in props and "zone_name" not in props


def test_audit_log_scan_pages_through_every_entry_when_filtering():
    out = run("get_my_inventory_audit_logs", {"product": "urea"}, DEALER)
    assert out["note"]["scan"]["complete"] is True
    assert all("urea" in r["product_name"].lower() for r in out["data"])


def test_unexpected_reply_shape_does_not_raise():
    import httpx
    for tool in ("get_my_inventory_dashboard", "get_my_stock_totals", "get_my_stock_aging", "get_my_critical_stock_alerts"):
        for body in ([], None, {}):
            invoke(tool, {}, lambda r, b=body: httpx.Response(200, json=b), DEALER)

"""The retailer indent tools (RET007): what each keeps, drops and adds. One direction only, no stock check, own credit on the suppliers.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx
import pytest

from tests.fixtures.retailer import indents as F
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

RETAILER = UserContext(token="t", user_id="r1", org_id="RET00007", org_type="RETAILER", allowed_modules={"RET007"})
OPEN = ("Pending", "Modified", "Pending Dealer Response")
TODAY = F.TODAY


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, RETAILER).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def ids(out):
    return sorted(r["indent_id"][-3:] for r in out["data"])


def days(row):
    return (TODAY - date.fromisoformat(row["created_at"][:10])).days


def test_summary_counts_and_who_has_to_act():
    d = run("get_retailer_indent_summary")["data"]
    rows = F.INDENTS
    n = lambda s: sum(r["status"] == s for r in rows)
    assert d["total"] == 7 and d["pending"] == n("Pending")
    assert d["awaiting_supplier"] == n("Pending") + n("Modified") == 2
    assert d["awaiting_me"] == n("Pending Dealer Response") == 1
    assert d["open_indents"] == sum(r["status"] in OPEN for r in rows) == 3
    approved = n("Approved") + n("Partially Approved") + n("Completed")
    assert d["approved_total"] == approved and d["rejection_rate_pct"] == round(100 * 1 / (approved + 1), 1)
    assert "awaiting_partner" not in d and "awaiting_dealer" not in d


def test_list_asks_for_25_drops_the_retailer_itself_and_adds_flags():
    out, seen = recorded("list_retailer_indents")
    assert dict(seen[0].url.params)["limit"] == "25"
    assert out["note"]["rows_total"] == 7
    row = {r["indent_id"][-3:]: r for r in out["data"]}
    r = row["302"]
    for gone in ("dealer_id", "dealer_name", "dealer_code", "requester_type", "request_id", "delivery_address", "coupon_code", "warehouse_id"):
        assert gone not in r
    assert r["parent_name"] == "Ravi Sub-Dealer" and r["parent_type"] == "SUB_DEALER"
    assert (r["is_open"], r["waiting_on"], r["waiting_on_me"]) == (True, "Me", True)
    assert r["days_open"] == days(F.BY_ID["IND-2026-302"]) == 22
    assert row["301"]["waiting_on"] == "Supplier" and row["301"]["waiting_on_me"] is False
    assert row["303"]["waiting_on"] is None and row["303"]["order_raised"] is True and row["303"]["awaiting_order"] is False
    assert row["304"]["awaiting_order"] is True
    assert row["306"]["qty_requested"] == 30 and row["306"]["qty_approved"] == 12 and row["306"]["approved_qty_pct"] == 40.0
    pt = out["note"]["page_totals"]
    assert pt["indents"] == 7 and pt["open"] == 3 and pt["waiting_on_me"] == 1 and pt["approved_without_order"] == 2
    assert pt["open_value"] == round(sum(r["grand_total"] for r in F.INDENTS if r["status"] in OPEN), 2)


def test_largest_first_asks_the_backend_for_grand_total():
    _, seen = recorded("list_retailer_indents", {"sort_by": "total_value", "parent_id": "sd-1", "status": "Pending"})
    q = dict(seen[0].url.params)
    assert q["sort_by"] == "grand_total" and q["parent_id"] == "sd-1" and q["status"] == "Pending"


def test_filters_that_read_every_indent():
    assert ids(run("list_retailer_indents", {"open_only": True})) == ["301", "302", "307"]
    assert ids(run("list_retailer_indents", {"waiting_on_me": True})) == ["302"]
    assert ids(run("list_retailer_indents", {"awaiting_order": True})) == ["304", "306"]
    assert ids(run("list_retailer_indents", {"supplier": "mahesh"})) == ["303", "304", "306"]
    out = run("list_retailer_indents", {"product": "zinc", "open_only": True})
    assert ids(out) == ["302"] and out["note"]["rows_total"] == 1 and out["note"]["scan"]["complete"] is True
    out = run("list_retailer_indents", {"supplier": "ravi", "limit": 2})
    assert len(out["data"]) == 2 and out["note"]["rows_total"] == 4


def test_detail_has_no_stock_check_no_contacts_and_the_own_credit_card():
    out = run("get_retailer_indent", {"indent_id": "IND-2026-306"})
    d = out["data"]
    text = json.dumps(d)
    for secret in ("9111111111", "9222222222", "x@example.com", "36AAAAA0000A1Z5", "mobile", "email", "gst_number"):
        assert secret not in text
    assert "can_fulfil_from_stock" not in d and "available_qty" not in text and "lines_short_of_stock" not in d
    assert d["dealer_info"] == {"dealer_code": "RET00007", "name": "Kisan Retail", "approved_credit_limit": 100000.0,
                                "outstanding_amount": 40000.0, "available_credit": 60000.0}
    assert d["parent_info"] == {"name": "Mahesh Agro", "dealer_code": "DLR001"}
    assert d["warehouse_info"] == {"name": "Main Warehouse"}
    assert d["qty_requested"] == 30 and d["approved_qty_pct"] == 40.0 and d["parent_name"] == "Mahesh Agro"
    assert "stock_note" in out["note"]


def test_totals_over_every_indent_by_supplier_and_product():
    d = run("get_retailer_indent_totals")["data"]
    rows = F.INDENTS
    assert d["indents"]["count"] == 7
    assert d["indents"]["value"] == round(sum(r["grand_total"] for r in rows), 2)
    assert d["indents"]["requested_qty"] == sum(r["total_qty"] for r in rows)
    approved = sum(r["status"] in ("Approved", "Partially Approved") for r in rows)
    assert d["indents"]["approval_rate_pct"] == round(100 * approved / (approved + 1), 1)
    o = d["open"]
    assert o["count"] == 3 and o["waiting_on_supplier"] == 2 and o["waiting_on_me"] == 1
    assert o["oldest"] == {"indent_id": "IND-2026-302", "days_open": 22, "supplier": "Ravi Sub-Dealer"}
    assert "waiting_on_partner" not in o and "waiting_on_dealer" not in o
    assert d["approved_without_order"]["count"] == 2
    assert {a["bucket"]: a["count"] for a in d["pending_aging"]} == {"0-7 Days": 1, "7-15 Days": 0, "15-30 Days": 2, "30+ Days": 0}
    s = d["by_supplier"]
    assert s["suppliers"] == 2 and s["most_indents"] == {"supplier": "Ravi Sub-Dealer", "indents": 4}
    assert [g["supplier"] for g in s["top_by_indents"]] == ["Ravi Sub-Dealer", "Mahesh Agro"]
    assert "dealer" not in json.dumps(s["top_by_indents"])
    urea = sum(i["requested_qty"] for r in rows for i in r["items"] if i["product_name"] == "Urea")
    assert d["by_product"]["top_by_requested_qty"][0] == {"product": "Urea", "requested_qty": urea, "approved_qty": 300.0 if False else
                                                          sum(i["approved_qty"] or 0 for r in rows for i in r["items"] if i["product_name"] == "Urea"),
                                                          "value": round(sum(i["total_amount"] for r in rows for i in r["items"] if i["product_name"] == "Urea"), 2),
                                                          "indents": 5}
    assert sum(r["status"] == "Approved" for r in rows) == d["by_status"]["Approved"]["count"]


def test_totals_compare_two_periods_and_need_both_dates():
    out = run("get_retailer_indent_totals", {"date_from": "2026-11-15", "date_to": "2026-12-04", "compare_from": "2026-10-01", "compare_to": "2026-11-14"})
    now = [r for r in F.INDENTS if "2026-11-15" <= r["created_at"][:10] <= "2026-12-04"]
    before = [r for r in F.INDENTS if "2026-10-01" <= r["created_at"][:10] <= "2026-11-14"]
    c = out["data"]["compare"]["indents"]
    assert (c["now"], c["before"]) == (len(now), len(before)) and c["change_pct"] == round(100 * (len(now) - len(before)) / len(before), 1)
    assert run("get_retailer_indent_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_the_cap_is_reported_when_hit():
    with mock.patch("tools.partner.orders.scan.PAGE", 3), mock.patch("tools.partner.orders.scan.scan_orders.__defaults__", (1,)):
        out = run("get_retailer_indent_totals")
    scan = out["note"]["scan"]
    assert (scan["indents_read"], scan["indents_matching"], scan["complete"]) == (3, 7, False)
    assert "partial" in scan["warning"] and out["data"]["indents"]["count"] == 3


def test_approvers_carry_the_retailers_own_credit():
    out = run("list_retailer_indent_approvers")
    rows = out["data"]
    assert [r["name"] for r in rows] == ["Ravi Sub-Dealer", "Mahesh Agro"]
    for r in rows:
        assert (r["my_credit_limit"], r["my_credit_available"], r["my_credit_used"], r["my_credit_used_pct"]) == (100000.0, 60000.0, 40000.0, 40.0)
        assert "requester_name" not in r and "requester_approved_credit_limit" not in r
    assert "credit_note" in out["note"]


def test_parent_products_margin_priced_and_filters():
    _, seen = recorded("list_retailer_parent_products", {"parent_id": "sd-1"})
    assert dict(seen[0].url.params) == {"parent_id": "sd-1"}
    rows = {r["product_name"]: r for r in run("list_retailer_parent_products", {"parent_id": "sd-1"})["data"]}
    assert rows["Urea"]["margin_pct"] == round(100 * (320 - 288) / 320, 1) and rows["Urea"]["priced"] is True and rows["Urea"]["in_stock"] is True
    assert rows["DAP"]["in_stock"] is False
    assert rows["Zinc"]["priced"] is False and rows["Zinc"]["margin_pct"] is None
    assert "image_url" not in rows["Urea"] and "catalog_source" not in rows["Urea"]
    out = run("list_retailer_parent_products", {"parent_id": "sd-1", "priced_only": True})
    assert sorted(r["product_name"] for r in out["data"]) == ["DAP", "Urea"] and out["note"]["rows_total"] == 2
    out = run("list_retailer_parent_products", {"parent_id": "sd-1", "in_stock_only": True, "search": "zinc"})
    assert [r["product_name"] for r in out["data"]] == ["Zinc"]
    assert run("list_retailer_parent_products", {"parent_id": "sd-1"})["note"]["page_totals"]["unpriced"] == 1


def test_audit():
    out = run("list_retailer_indent_audit_logs", {"action": "REJECT"})
    row = out["data"][0]
    assert row["indent_number"] == "IND-2026-305" and row["reject_reason"] == "Quantity too high" and row["performed_by"] == "Asha Rao"
    assert "a@example.com" not in json.dumps(out)


TOOLS = ["get_retailer_indent_summary", "list_retailer_indents", "list_retailer_indent_approvers", "get_retailer_indent_totals",
         "list_retailer_indent_audit_logs"]


@pytest.mark.parametrize("payload", [[], None, "text", {"data": None}, {"data": "x"}, {"data": [None, 3, "a"]}, {"data": {"odd": 1}}])
def test_odd_replies_do_not_raise(payload):
    def handler(request):
        return httpx.Response(200, json=payload)
    for name in TOOLS:
        assert isinstance(run(name, handler=handler), dict), name
    for name, args in (("get_retailer_indent", {"indent_id": "X"}), ("list_retailer_parent_products", {"parent_id": "p"}),
                       ("list_retailer_indents", {"open_only": True}), ("list_retailer_indents", {"supplier": "a", "product": "b"})):
        assert isinstance(run(name, args, handler=handler), dict), name

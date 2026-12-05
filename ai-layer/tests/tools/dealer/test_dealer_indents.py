"""The dealer indent tools (DLR004, DLR010): what each keeps, drops and adds, and the two directions.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx
import pytest

from tests.fixtures.dealer import indents as F
from tests.helpers import BASE_PATH, CTX, UserContext, invoke
from tools.partner.orders import metrics as order_metrics

DEALER = UserContext(token="t", user_id="d1", org_id="DLR00007", org_type="DEALER", allowed_modules={"DLR004", "DLR010"})
OPEN = ("Pending", "Modified", "Pending Dealer Response")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, DEALER).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def ids(out):
    return sorted(r["indent_id"][-3:] for r in out["data"])


def by_id(out):
    return {r["indent_id"][-3:]: r for r in out["data"]}


def mine():
    return [r for r in F.INDENTS if r["requester_type"] == "DEALER"]


def theirs():
    return [r for r in F.INDENTS if r["requester_type"] != "DEALER"]


# =================================== get_my_indent_summary ===================================
def test_summary_keeps_the_backend_counts_and_splits_them_by_direction():
    out = run("get_my_indent_summary")
    d = out["data"]
    assert d["total"] == len(F.INDENTS) == 12
    assert d["pending"] == sum(r["status"] == "Pending" for r in F.INDENTS)
    by = d["by_direction"]
    assert by["Raised by me"]["indents"] == len(mine()) and by["Raised to me"]["indents"] == len(theirs())
    assert by["Raised by me"]["by_status"] == {"Pending": 1, "Pending Dealer Response": 1, "Approved": 2, "Rejected": 1}
    assert by["Raised to me"]["by_status"]["Pending"] == 2 and by["Raised to me"]["by_status"]["Cancelled"] == 1
    assert out["note"]["scan"]["complete"] is True


def test_summary_counts_what_waits_for_me_from_both_sides():
    w = run("get_my_indent_summary")["data"]["by_direction"]["waiting_on_me"]
    # raised to me and Pending or Modified: 201, 202, 203. Raised by me and Pending Dealer Response: 102.
    assert w["count"] == 4
    assert w["oldest"]["indent_id"] == "IND-2026-201" and w["oldest"]["days_open"] == (F.TODAY - date(2026, 11, 10)).days


def test_summary_still_answers_when_the_indents_cannot_be_read():
    def handler(request):
        return F.backend(request) if request.url.path.endswith("/indent-summary") else httpx.Response(500, json={"detail": "x"})

    out = run("get_my_indent_summary", handler=handler)
    assert out["ok"] and out["data"]["total"] == 12 and "by_direction" not in out["data"] and "not here" in out["note"]["by_direction"]


def test_summary_passes_the_dates_on():
    _, seen = recorded("get_my_indent_summary", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert seen[0].url.params["date_from"] == "2026-11-01" and seen[0].url.params["date_to"] == "2026-11-30"


# =================================== list_my_indents ===================================
def test_list_marks_the_direction_and_the_counterparty_of_each_indent():
    rows = by_id(run("list_my_indents", {"limit": 100}))
    assert rows["101"]["direction"] == "Raised by me" and rows["101"]["counterparty"] == "Geetha Partner"
    assert rows["201"]["direction"] == "Raised to me" and rows["201"]["counterparty"] == "Ravi Sub-Dealer"
    assert rows["203"]["counterparty"] == "Kisan Retail" and rows["206"]["counterparty"] == "Shiva FPO"


def test_list_says_who_each_open_indent_waits_for():
    rows = by_id(run("list_my_indents", {"limit": 100}))
    expect = {"101": ("Partner", False), "102": ("Me", True), "201": ("Me", True), "202": ("Me", True), "203": ("Me", True)}
    for k, (who, on_me) in expect.items():
        assert (rows[k]["waiting_on"], rows[k]["waiting_on_me"]) == (who, on_me), k
    assert rows["103"]["waiting_on"] is None and rows["103"]["waiting_on_me"] is False       # decided
    assert rows["105"]["waiting_on"] is None


def test_list_keeps_the_flags_of_the_partner_tool():
    rows = by_id(run("list_my_indents", {"limit": 100}))
    one = rows["101"]
    assert (one["is_open"], one["days_open"], one["is_past_expected_date"], one["qty_requested"], one["qty_approved"]) == (True, 3, False, 105.0, 0.0)
    assert (rows["201"]["days_open"], rows["201"]["is_past_expected_date"]) == (21, True)
    assert (rows["103"]["order_raised"], rows["103"]["days_to_decide"], rows["103"]["approved_qty_pct"]) == (True, 2, 100.0)
    assert (rows["104"]["awaiting_order"], rows["205"]["awaiting_order"], rows["205"]["approved_qty_pct"]) == (True, True, 40.0)


def test_list_fields_kept_and_dropped():
    row = run("list_my_indents", {"limit": 100})["data"][0]
    for gone in ("request_id", "partner_id", "partner_name", "partner_code", "parent_id", "coupon_code", "points_to_redeem", "redemption_id",
                 "delivery_address", "warehouse_id", "ship_to_id", "ship_to_type", "org_type"):
        assert gone not in row, gone
    for kept in ("parent_name", "parent_code", "parent_type", "dealer_name", "dealer_code", "requester_type", "direction", "counterparty",
                 "waiting_on_me", "grand_total", "items"):
        assert kept in row, kept
    assert set(row["items"][0]) == {"product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount"}


def test_list_direction_narrows_through_the_backend():
    out, seen = recorded("list_my_indents", {"direction": "Raised by me", "limit": 100})
    assert seen[0].url.params["requester_type"] == "DEALER" and ids(out) == sorted(r["indent_id"][-3:] for r in mine())
    out, seen = recorded("list_my_indents", {"direction": "Raised to me", "limit": 100})
    assert seen[0].url.params["requester_type"] == "REQUESTED" and ids(out) == sorted(r["indent_id"][-3:] for r in theirs())
    out, seen = recorded("list_my_indents", {"raised_by": "RETAILER", "limit": 100})
    assert seen[0].url.params["requester_type"] == "RETAILER" and ids(out) == ["203", "204", "207"]
    _, seen = recorded("list_my_indents")
    assert "requester_type" not in seen[0].url.params and seen[0].url.params["limit"] == "25"


def test_list_filters_that_read_every_page():
    assert ids(run("list_my_indents", {"open_only": True, "limit": 100})) == sorted(r["indent_id"][-3:] for r in F.INDENTS if r["status"] in OPEN)
    on_me = run("list_my_indents", {"waiting_on_me": True, "limit": 100})
    assert ids(on_me) == ["102", "201", "202", "203"] and on_me["note"]["rows_total"] == 4 and on_me["note"]["scan"]["complete"]
    assert ids(run("list_my_indents", {"awaiting_order": True, "limit": 100})) == ["104", "205"]
    zinc = ids(run("list_my_indents", {"product": "zinc", "limit": 100}))
    assert zinc == sorted(r["indent_id"][-3:] for r in F.INDENTS if any(i["product_name"] == "Zinc" for i in r["items"]))
    assert ids(run("list_my_indents", {"product": "zinc", "waiting_on_me": True, "direction": "Raised to me", "limit": 100})) == ["203"]


def test_list_page_totals():
    t = run("list_my_indents", {"limit": 100})["note"]["page_totals"]
    assert t["indents"] == 12 and t["by_direction"] == {"Raised by me": 5, "Raised to me": 7}
    assert t["grand_total"] == round(sum(r["grand_total"] for r in F.INDENTS), 2)
    assert t["open"] == sum(r["status"] in OPEN for r in F.INDENTS) and t["waiting_on_me"] == 4 and "this page" in t["scope"]


def test_sorting_by_value_sends_the_real_column():
    _, seen = recorded("list_my_indents", {"sort_by": "total_value"})
    assert seen[0].url.params["sort_by"] == "grand_total"


# =================================== get_my_indent ===================================
def test_detail_of_an_indent_i_raised_names_the_partner_and_drops_contact_details():
    d = run("get_my_indent", {"indent_id": "IND-2026-101"})["data"]
    assert (d["direction"], d["counterparty"], d["waiting_on"], d["waiting_on_me"]) == ("Raised by me", "Geetha Partner", "Partner", False)
    assert set(d["dealer_info"]) == {"dealer_code", "name", "dealer_type", "approved_credit_limit", "outstanding_amount", "available_credit"}
    assert set(d["parent_info"]) <= {"name", "dealer_code", "partner_code"} and d["parent_info"]["name"] == "Geetha Partner"
    text = json.dumps(d)
    for private in ("9111111111", "9222222222", "x@example.com", "36AAAAA0000A1Z5"):
        assert private not in text
    assert (d["lines_short_of_stock"], d["short_units"], d["can_fulfil_from_stock"]) == (0, 0, True)    # Urea 100 of 120, DAP 5 of 6


def test_detail_stock_check_matches_the_lines():
    d = run("get_my_indent", {"indent_id": "IND-2026-202"})["data"]                     # raised to me: 200 Urea asked, 120 in stock
    assert (d["direction"], d["waiting_on"], d["waiting_on_me"]) == ("Raised to me", "Me", True)
    assert (d["lines_short_of_stock"], d["short_units"], d["can_fulfil_from_stock"]) == (1, 80.0, False)
    assert (d["days_open"], d["qty_requested"], d["qty_approved"]) == (16, 200.0, 150.0)


def test_detail_unknown_indent_is_reported_not_raised():
    assert run("get_my_indent", {"indent_id": "IND-NOPE"})["ok"] is False


# =================================== get_my_indent_totals ===================================
def test_totals_split_by_direction_and_group_by_counterparty():
    d = run("get_my_indent_totals")["data"]
    for key, part in (("raised_by_me", mine()), ("raised_to_me", theirs())):
        s = d[key]
        assert s["indents"]["count"] == len(part)
        assert s["indents"]["value"] == round(sum(r["grand_total"] for r in part), 2)
        assert s["open"]["count"] == sum(r["status"] in OPEN for r in part)
        assert sum(v["count"] for v in s["by_status"].values()) == len(part)
    assert d["raised_by_me"]["by_counterparty"]["dealers"] == 1 and d["raised_by_me"]["by_counterparty"]["most_indents"]["dealer"] == "Geetha Partner"
    cp = d["raised_to_me"]["by_counterparty"]
    assert cp["dealers"] == 3 and cp["most_indents"] == {"dealer": "Ravi Sub-Dealer", "indents": 3}
    assert d["waiting_on_me"] == {"count": 4, "value": round(sum(r["grand_total"] for r in F.INDENTS if r["indent_id"][-3:] in ("102", "201", "202", "203")), 2),
                                  "raised_to_me": 3, "raised_by_me": 1, "oldest_days": 21}


def test_totals_by_product_adds_requested_quantities_per_direction():
    d = run("get_my_indent_totals", {"product": "urea"})["data"]
    want = sum(i["requested_qty"] for r in mine() for i in r["items"] if i["product_name"] == "Urea")
    assert d["raised_by_me"]["by_product"]["matching"][0]["requested_qty"] == want == 750.0
    want2 = sum(i["requested_qty"] for r in theirs() for i in r["items"] if i["product_name"] == "Urea")
    assert d["raised_to_me"]["by_product"]["matching"][0]["requested_qty"] == want2


def test_totals_open_indents_by_age():
    aging = {b["bucket"]: b["count"] for b in run("get_my_indent_totals")["data"]["raised_to_me"]["pending_aging"]}
    # raised to me and open: 201 (21 days), 202 (16), 203 (11)
    assert aging == {"0-7 Days": 0, "7-15 Days": 1, "15-30 Days": 2, "30+ Days": 0}


def test_totals_filters_and_compare():
    d = run("get_my_indent_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    inside = [r for r in F.INDENTS if "2026-11-01" <= r["created_at"][:10] <= "2026-11-30"]
    assert d["raised_by_me"]["indents"]["count"] + d["raised_to_me"]["indents"]["count"] == len(inside)
    c = run("get_my_indent_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    before = [r for r in mine() if r["created_at"][:10] < "2026-11-01"]
    assert c["data"]["compare"]["raised_by_me"]["indents"]["before"] == len(before)
    assert run("get_my_indent_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_with_nothing_does_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_my_indent_totals", handler=empty)["data"]
    assert d["raised_by_me"]["indents"]["count"] == 0 and d["raised_by_me"]["indents"]["avg_value"] is None and d["waiting_on_me"]["count"] == 0


# =================================== audit logs, analytics, partners ===================================
def test_audit_log_names_only_and_reads_the_reason():
    rows = {r["indent_number"]: r for r in run("list_my_indent_audit_logs")["data"]}
    assert rows["IND-2026-105"]["reject_reason"] == "Quantity too high" and rows["IND-2026-105"]["performed_by"] == "Asha Rao"
    assert "a@example.com" not in json.dumps(rows)


def test_analytics_passes_the_period_and_filters_on():
    _, seen = recorded("get_my_indent_analytics", {"date_from": "2026-11-01", "parent_id": "PRT00001", "top_products_limit": 10})
    q = seen[0].url.params
    assert seen[0].url.path == f"{BASE_PATH}/indents/analytics" and (q["date_from"], q["parent_id"], q["top_products_limit"]) == ("2026-11-01", "PRT00001", "10")


def test_partners_get_credit_used():
    for tool in ("list_my_partners", "list_my_indent_approvers"):
        rows = run(tool)["data"]
        first, second = rows
        assert (first["credit_used"], first["credit_used_pct"]) == (40000.0, 40.0)
        assert (second["credit_used"], second["credit_used_pct"]) == (None, None)               # no limit set
        assert "requester_name" not in first and first["partner_id"] == "PRT00001"


def test_partner_products_adds_stock_and_margin_and_filters():
    out = run("list_my_partner_products", {"partner_id": "PRT00001"})
    rows = {r["product_name"]: r for r in out["data"]}
    assert (rows["Urea"]["in_stock"], rows["DAP"]["in_stock"], rows["Zinc"]["in_stock"]) == (True, False, None)
    assert rows["Urea"]["margin_pct"] == round((320 - 288) * 100 / 320, 1) and rows["Zinc"]["margin_pct"] is None
    assert "image_url" not in rows["Urea"] and out["note"]["page_totals"] == {"products": 3, "in_stock": 1, "out_of_stock": 1}
    stocked = run("list_my_partner_products", {"partner_id": "PRT00001", "in_stock_only": True})
    assert [r["product_name"] for r in stocked["data"]] == ["Urea"] and stocked["note"]["rows_total"] == 1
    assert [r["product_name"] for r in run("list_my_partner_products", {"partner_id": "PRT00001", "search": "micro"})["data"]] == ["Zinc"]


@pytest.mark.parametrize("tool,args", [("get_my_indent_summary", {}), ("list_my_indents", {}), ("list_my_indents", {"open_only": True}),
                                       ("get_my_indent_totals", {}), ("get_my_indent", {"indent_id": "x"}), ("list_my_partners", {}),
                                       ("list_my_partner_products", {"partner_id": "p"}), ("list_my_indent_audit_logs", {})])
@pytest.mark.parametrize("body", [[], None, {}])
def test_unexpected_reply_shapes_do_not_raise(tool, args, body):
    invoke(tool, args, lambda r: httpx.Response(200, json=body), DEALER)

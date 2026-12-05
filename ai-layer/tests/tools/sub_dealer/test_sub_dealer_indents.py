"""The sub-dealer indent tools (SDL009): what each keeps, drops and adds, and the two directions.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json
import re
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.sub_dealer import indents as F
from tests.helpers import BASE_PATH, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

SD = UserContext(token="t", user_id="u1", org_id="SDL00007", org_type="SUB_DEALER", role="Sub-Dealer Admin", allowed_modules={"SDL009"})
OPEN = ("Pending", "Modified", "Pending Dealer Response")
PHONE = re.compile(r"\d{10}")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, SD).content)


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
    return [r for r in F.INDENTS if r["requester_type"] == "SUB_DEALER"]


def theirs():
    return [r for r in F.INDENTS if r["requester_type"] == "RETAILER"]


def days(r, key="created_at"):
    return (F.TODAY - date.fromisoformat(r[key][:10])).days


# =================================== get_sub_dealer_indent_summary ===================================
def test_summary_keeps_the_backend_counts_and_splits_them_by_direction():
    out = run("get_sub_dealer_indent_summary")
    d = out["data"]
    assert d["total"] == len(F.INDENTS) == 12
    assert d["pending"] == sum(r["status"] == "Pending" for r in F.INDENTS) == 3
    by = d["by_direction"]
    assert by["Raised by me"]["indents"] == len(mine()) == 5 and by["Raised to me"]["indents"] == len(theirs()) == 7
    assert by["Raised by me"]["by_status"] == {"Pending": 1, "Pending Dealer Response": 1, "Approved": 2, "Rejected": 1}
    assert by["Raised to me"]["by_status"]["Pending"] == 2 and by["Raised to me"]["by_status"]["Cancelled"] == 1
    assert by["Raised by me"]["value"] == round(sum(r["grand_total"] for r in mine()), 2)


def test_summary_waiting_on_me_counts_each_direction_by_its_own_rule():
    d = run("get_sub_dealer_indent_summary")["data"]["by_direction"]["waiting_on_me"]
    # raised to me: Pending and Modified; raised by me: Pending Dealer Response
    wait = [r for r in theirs() if r["status"] in ("Pending", "Modified")] + [r for r in mine() if r["status"] == "Pending Dealer Response"]
    oldest = max(wait, key=lambda r: days(r))
    assert d["count"] == len(wait) == 4
    assert d["oldest"] == {"indent_id": oldest["indent_id"], "counterparty": oldest["dealer_name"], "days_open": days(oldest)}


def test_summary_date_range_reaches_the_backend_and_the_split():
    out, seen = recorded("get_sub_dealer_indent_summary", {"date_from": "2026-11-01"})
    inside = [r for r in F.INDENTS if r["created_at"][:10] >= "2026-11-01"]
    assert out["data"]["total"] == len(inside)
    assert out["data"]["by_direction"]["Raised by me"]["indents"] + out["data"]["by_direction"]["Raised to me"]["indents"] == len(inside)
    assert all(dict(r.url.params).get("date_from") == "2026-11-01" for r in seen)


# =================================== list_sub_dealer_indents ===================================
def test_list_asks_for_25_and_adds_the_direction_figures():
    out, seen = recorded("list_sub_dealer_indents")
    assert dict(seen[0].url.params)["limit"] == "25"
    assert out["note"]["rows_total"] == 12 and len(out["data"]) == 12
    rows = by_id(out)
    assert rows["101"]["direction"] == "Raised by me" and rows["101"]["counterparty"] == F.PARENT["name"]
    assert rows["101"]["waiting_on"] == "Parent" and rows["101"]["waiting_on_me"] is False
    assert rows["201"]["direction"] == "Raised to me" and rows["201"]["counterparty"] == "Kisan Retail"
    assert rows["201"]["waiting_on"] == "Me" and rows["201"]["waiting_on_me"] is True and rows["201"]["days_open"] == days(F.BY_ID["IND-2026-201"])
    assert rows["102"]["waiting_on"] == "Me" and rows["102"]["waiting_on_me"] is True            # the parent counter-offered
    assert rows["103"]["is_open"] is False and rows["103"]["waiting_on"] is None


def test_list_page_totals_by_direction():
    pt = run("list_sub_dealer_indents")["note"]["page_totals"]
    assert pt["indents"] == 12 and pt["by_direction"] == {"Raised by me": 5, "Raised to me": 7}
    assert pt["grand_total"] == round(sum(r["grand_total"] for r in F.INDENTS), 2)
    assert pt["open"] == sum(r["status"] in OPEN for r in F.INDENTS)
    assert pt["approved_without_order"] == sum(r["status"] in ("Approved", "Partially Approved") and not r["sale_order_id"] for r in F.INDENTS)


def test_requester_type_narrows_to_one_direction_and_total_value_sorts_by_grand_total():
    out, seen = recorded("list_sub_dealer_indents", {"requester_type": "RETAILER", "sort_by": "total_value", "limit": 3})
    params = dict(seen[0].url.params)
    assert params["requester_type"] == "RETAILER" and params["sort_by"] == "grand_total" and params["limit"] == "3"
    expected = sorted(theirs(), key=lambda r: -r["grand_total"])[:3]
    assert [r["indent_id"] for r in out["data"]] == [r["indent_id"] for r in expected]
    assert out["note"]["rows_total"] == len(theirs())


def test_list_drops_ids_contacts_and_masks_remarks():
    out = run("list_sub_dealer_indents", {"status": "Rejected"})
    text = json.dumps(out)
    assert not PHONE.search(text) and "a@example.com" not in text and "9876543210" not in text
    row = by_id(out)["207"]
    assert "Rate too high" in row["remarks"]
    for gone in ("request_id", "delivery_address", "coupon_code", "partner_name", "dealer_id", "warehouse_id", "ship_to_id", "points_to_redeem"):
        assert gone not in row


def test_filters_that_need_every_indent_read_them_all_and_the_total_is_exact():
    out = run("list_sub_dealer_indents", {"waiting_on_me": True})
    assert ids(out) == ["102", "201", "202", "203"] and out["note"]["rows_total"] == 4
    assert out["note"]["scan"]["complete"] is True
    out = run("list_sub_dealer_indents", {"open_only": True})
    assert ids(out) == sorted(r["indent_id"][-3:] for r in F.INDENTS if r["status"] in OPEN)
    out = run("list_sub_dealer_indents", {"awaiting_order": True})
    assert ids(out) == ["104", "205"]
    out = run("list_sub_dealer_indents", {"product": "zinc"})
    assert ids(out) == sorted(r["indent_id"][-3:] for r in F.INDENTS if any(i["product_name"] == "Zinc" for i in r["items"]))


def test_parent_filter_by_name_keeps_only_indents_raised_up():
    out = run("list_sub_dealer_indents", {"parent": "second"})
    assert ids(out) == ["104"]
    out = run("list_sub_dealer_indents", {"parent": "sub-dealer"})      # my own name: raised to me are not "raised to a parent"
    assert out["data"] == [] and out["note"]["rows_total"] == 0


def test_a_scan_filter_pages_over_the_filtered_set():
    first = run("list_sub_dealer_indents", {"open_only": True, "limit": 2})
    second = run("list_sub_dealer_indents", {"open_only": True, "limit": 2, "skip": 2})
    assert len(first["data"]) == 2 and first["note"]["rows_total"] == 5
    assert not set(ids(first)) & set(ids(second))


# =================================== get_sub_dealer_indent ===================================
def test_detail_stock_check_uses_the_approvers_stock():
    out = run("get_sub_dealer_indent", {"indent_id": "IND-2026-201"})
    d = out["data"]
    # a retailer asked 10 DAP and the sub-dealer has 6: short by 4
    assert d["direction"] == "Raised to me" and d["lines_short_of_stock"] == 1 and d["short_units"] == 4.0 and d["can_fulfil_from_stock"] is False
    assert d["qty_requested"] == 10.0 and d["waiting_on_me"] is True
    assert "approver's stock" in out["note"]["stock_note"]
    out = run("get_sub_dealer_indent", {"indent_id": "IND-2026-103"})["data"]
    assert out["can_fulfil_from_stock"] is False and out["lines_short_of_stock"] == 1       # Zinc 20 asked, 6 there; Urea 100 of 120 is covered
    assert out["qty_approved"] == 120.0 and out["approved_qty_pct"] == 100.0 and out["order_raised"] is True


def test_detail_never_carries_contacts_gst_or_pan():
    text = json.dumps(run("get_sub_dealer_indent", {"indent_id": "IND-2026-201"}))
    for secret in ("9111111111", "9222222222", "x@example.com", "36AAAAA0000A1Z5", "AAAAA0000A", "contact_person", "mobile", "gst_number", "pan_number"):
        assert secret not in text, secret
    card = run("get_sub_dealer_indent", {"indent_id": "IND-2026-201"})["data"]["dealer_info"]
    assert card["available_credit"] == 41000.0 and card["name"] == "Kisan Retail"


def test_detail_masks_remarks_and_a_missing_indent_is_a_plain_failure():
    out = run("get_sub_dealer_indent", {"indent_id": "IND-2026-207"})
    assert "9876543210" not in json.dumps(out) and "Rate too high" in out["data"]["remarks"]
    assert run("get_sub_dealer_indent", {"indent_id": "IND-NOPE"})["ok"] is False


# =================================== get_sub_dealer_indent_totals ===================================
def test_totals_split_by_direction_over_every_indent():
    out = run("get_sub_dealer_indent_totals")
    d = out["data"]
    assert d["raised_by_me"]["indents"]["count"] == 5 and d["raised_to_me"]["indents"]["count"] == 7
    assert d["raised_by_me"]["indents"]["value"] == round(sum(r["grand_total"] for r in mine()), 2)
    assert d["raised_to_me"]["indents"]["value"] == round(sum(r["grand_total"] for r in theirs()), 2)
    assert out["note"]["scan"] == {"indents_read": 12, "indents_matching": 12, "complete": True}
    assert d["raised_to_me"]["open"]["count"] == sum(r["status"] in OPEN for r in theirs()) == 3
    assert d["waiting_on_me"]["count"] == 4 and d["waiting_on_me"]["raised_to_me"] == 3 and d["waiting_on_me"]["raised_by_me"] == 1
    assert d["waiting_on_me"]["oldest_days"] == max(days(r) for r in theirs() if r["status"] in ("Pending", "Modified"))
    assert d["raised_to_me"]["approved_without_order"]["count"] == 1                    # 205 partially approved, no order


def test_totals_group_by_counterparty_and_product():
    d = run("get_sub_dealer_indent_totals", {"product": "DAP"})["data"]
    mine_parents = {g["dealer"]: g["indents"] for g in d["raised_by_me"]["by_counterparty"]["top_by_indents"]}
    assert mine_parents == {F.PARENT["name"]: 4, F.OTHER_PARENT["name"]: 1}
    theirs_by = {g["dealer"]: g["indents"] for g in d["raised_to_me"]["by_counterparty"]["top_by_indents"]}
    assert theirs_by == {"Kisan Retail": 4, "Shiva Stores": 3}
    dap = next(p for p in d["raised_to_me"]["by_product"]["matching"] if p["product"] == "DAP")
    assert dap["requested_qty"] == 10 + 8 + 20 and dap["indents"] == 3


def test_totals_period_compare_and_status_filter():
    out = run("get_sub_dealer_indent_totals", {"date_from": "2026-11-15", "compare_from": "2026-10-01", "compare_to": "2026-11-14"})
    now = [r for r in F.INDENTS if r["created_at"][:10] >= "2026-11-15"]
    before = [r for r in F.INDENTS if "2026-10-01" <= r["created_at"][:10] <= "2026-11-14"]
    cmp_ = out["data"]["compare"]
    assert cmp_["raised_to_me"]["indents"]["now"] == sum(r["requester_type"] == "RETAILER" for r in now)
    assert cmp_["raised_to_me"]["indents"]["before"] == sum(r["requester_type"] == "RETAILER" for r in before)
    assert run("get_sub_dealer_indent_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_read_every_page_not_one():
    many = []
    for n in range(230):
        base = F.INDENTS[5 + n % 7] if n % 7 < 7 else F.INDENTS[5]
        many.append({**base, "indent_id": f"IND-9-{n}"})

    def handler(request):
        if request.url.path.endswith("/indents/list-indents"):
            q = dict(request.url.params)
            lo = int(q.get("skip", 0))
            return httpx.Response(200, json={"data": many[lo:lo + int(q.get("limit", 10))], "total": len(many)})
        return F.backend(request)

    out = run("get_sub_dealer_indent_totals", handler=handler)
    assert out["note"]["scan"]["indents_read"] == 230 and out["note"]["scan"]["complete"] is True
    assert out["data"]["raised_to_me"]["indents"]["count"] == sum(r["requester_type"] == "RETAILER" for r in many)


# =================================== audit logs, approvers, parent products ===================================
def test_audit_logs_names_only_and_masked_reasons():
    out = run("list_sub_dealer_indent_audit_logs")
    text = json.dumps(out)
    assert "a@example.com" not in text and "9876543210" not in text
    rows = {r["action"]: r for r in out["data"]}
    assert rows["REJECT"]["performed_by"] == "Asha Rao" and rows["REJECT"]["indent_number"] == "IND-2026-207"
    assert "Quantity too high" in rows["REJECT"]["reject_reason"]
    assert out["note"]["page_totals"]["entries"] == 2 and out["note"]["page_totals"]["by_action"] == {"Approved": 1, "Rejected": 1}


def test_audit_logs_ask_for_25():
    _, seen = recorded("list_sub_dealer_indent_audit_logs")
    assert dict(seen[0].url.params)["limit"] == "25"


def test_approvers_show_my_own_credit_once_and_no_contacts():
    out = run("list_sub_dealer_indent_approvers")
    assert "9000000001" not in json.dumps(out) and "mobile" not in json.dumps(out)
    first = out["data"][0]
    assert first["my_credit_limit"] == 100000.0 and first["my_credit_available"] == 60000.0
    assert first["my_credit_used"] == 40000.0 and first["my_credit_used_pct"] == 40.0
    assert "requester_name" not in first and first["parent_type"] == "DEALER"
    assert "not a limit per parent" in out["note"]["credit_note"]


def test_parent_products_margin_stock_priced_and_paging():
    out = run("list_sub_dealer_parent_products", {"parent_id": F.PARENT["id"]})
    rows = {r["product_name"]: r for r in out["data"]}
    assert rows["Urea"]["margin_pct"] == round((320 - 288) * 100 / 320, 1) and rows["Urea"]["in_stock"] is True and rows["Urea"]["priced"] is True
    assert rows["DAP"]["in_stock"] is False
    assert rows["Zinc"]["priced"] is False and rows["Zinc"]["margin_pct"] is None
    assert out["note"]["rows_total"] == 3 and out["note"]["page_totals"]["unpriced"] == 1
    assert [r["product_name"] for r in run("list_sub_dealer_parent_products", {"parent_id": F.PARENT["id"], "priced_only": True})["data"]] == ["Urea", "DAP"]
    assert [r["product_name"] for r in run("list_sub_dealer_parent_products", {"parent_id": F.PARENT["id"], "in_stock_only": True})["data"]] == ["Urea"]
    assert [r["product_name"] for r in run("list_sub_dealer_parent_products", {"parent_id": F.PARENT["id"], "search": "micro"})["data"]] == ["Zinc"]
    assert len(run("list_sub_dealer_parent_products", {"parent_id": F.PARENT["id"], "limit": 1, "skip": 1})["data"]) == 1


def test_parent_products_refuses_an_id_that_is_not_one_of_my_approvers():
    out, seen = recorded("list_sub_dealer_parent_products", {"parent_id": "dealer-SOMEONE-ELSE"})
    assert out["ok"] is False and "approvers" in out["error"]
    assert all(not r.url.path.endswith("/parent-products") for r in seen)
    ok, seen = recorded("list_sub_dealer_parent_products", {"parent_id": F.OTHER_PARENT["id"]})
    assert ok["ok"] is True and seen[-1].url.path == BASE_PATH + "/indents/parent-products"
    assert dict(seen[-1].url.params) == {"parent_id": F.OTHER_PARENT["id"]}


# =================================== odd shapes ===================================
def test_odd_shapes_never_raise():
    import tools
    names = ("get_sub_dealer_indent_summary", "list_sub_dealer_indents", "get_sub_dealer_indent", "get_sub_dealer_indent_totals",
             "list_sub_dealer_indent_audit_logs", "list_sub_dealer_indent_approvers", "list_sub_dealer_parent_products")
    assert {t.name for t in tools.REGISTRY} >= set(names)
    for reply in ([], None, "text", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"items": 3}}, {"data": [{"items": "x", "status": 5}], "total": 1}):
        for name in names:
            args = {"indent_id": "X", "parent_id": "X", "open_only": True, "compare_from": None}
            msg = invoke(name, args, lambda r, reply=reply: httpx.Response(200, json=reply), SD)
            assert msg.status != "error", (name, reply)
            json.loads(msg.content)

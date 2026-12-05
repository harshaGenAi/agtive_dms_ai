"""The partner purchase-return tools (PRT008): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import returns as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

R = {r["return_number"][-3:]: r for r in F.RETURNS}                   # "001" -> row


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def by_number(out):
    return {r["return_number"][-3:]: r for r in out["data"]}


def numbers(out):
    return sorted(r["return_number"][-3:] for r in out["data"])


# =================================== list_returns ===================================
def test_list_keeps_20_fields_the_items_and_the_flags_and_drops_the_rest():
    row = run("list_returns", {"limit": 100})["data"][0]
    plain = [k for k in row if k not in ("items", "is_open", "is_waiting_for_decision", "days_since_raised", "days_waiting", "decision",
                                        "decided_on", "days_to_decision", "item_count", "attachment_count", "has_evidence")]
    assert len(plain) == 20
    for gone in ("return_type", "from_entity_id", "to_entity_id", "partner_name", "partner_code", "from_warehouse_id", "to_warehouse_id",
                 "indent_id", "delivery_id", "grn_id", "purchase_order_id", "approved_by", "created_by", "parent_type",
                 "dealer_location", "status_history", "attachments"):
        assert gone not in row, gone
    assert set(row["items"][0]) == {"product_name", "category_name", "batch_number", "expiry_date", "quantity", "unit_price", "total_amount",
                                    "damage_type", "damage_severity"}


def test_list_works_out_waiting_and_decision_figures():
    rows = by_number(run("list_returns", {"limit": 100}))
    assert (rows["003"]["is_waiting_for_decision"], rows["003"]["days_waiting"], rows["003"]["decision"]) == (True, 11, None)
    assert (rows["010"]["days_waiting"], rows["005"]["days_waiting"]) == (26, 3)
    assert (rows["001"]["decision"], rows["001"]["decided_on"], rows["001"]["days_to_decision"], rows["001"]["is_open"]) == ("APPROVED", "2026-11-04", 2, False)
    assert (rows["004"]["decision"], rows["004"]["decided_on"], rows["004"]["days_to_decision"]) == ("REJECTED", "2026-11-17", 2)
    assert (rows["002"]["is_open"], rows["002"]["days_waiting"]) == (True, None)               # approved, not waiting any more
    assert (rows["006"]["is_open"], rows["006"]["days_since_raised"], rows["006"]["decision"]) == (True, 1, None)   # a draft has no submit date
    assert rows["008"]["is_open"] is False and rows["008"]["decision"] is None
    assert (rows["002"]["attachment_count"], rows["002"]["has_evidence"], rows["001"]["has_evidence"], rows["005"]["item_count"]) == (2, True, False, 2)


def test_list_page_totals_and_the_default_page_size():
    out, seen = recorded("list_returns")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25"
    assert (t["returns"], t["units"], t["value"]) == (10, 71.0, 20100.0)
    assert (t["waiting_for_decision"], t["waiting_value"], t["oldest_waiting_days"]) == (3, 5600.0, 26)
    assert t["by_status"]["SUBMITTED"] == {"returns": 3, "value": 5600.0} and t["by_reason"]["EXPIRED"]["returns"] == 3
    assert "this page" in t["scope"]


def test_list_sends_the_backend_filters_and_sort():
    out, seen = recorded("list_returns", {"status": "SUBMITTED", "sort_by": "created_on", "sort_dir": "asc", "requester_type": "DEALER",
                                          "return_reason": "OTHER", "search": "RET"})
    q = seen[0].url.params
    assert (q["status"], q["sort_by"], q["sort_dir"], q["requester_type"], q["return_reason"], q["search"]) == \
           ("SUBMITTED", "created_on", "asc", "DEALER", "OTHER", "RET")
    assert [r["return_number"][-3:] for r in run("list_returns", {"status": "SUBMITTED", "sort_by": "created_on", "sort_dir": "asc"})["data"]] == ["010", "003", "005"]


def test_list_filters_that_read_every_page_give_an_exact_total():
    mode = run("list_returns", {"return_mode": "REPLACEMENT", "limit": 100})
    assert numbers(mode) == ["002", "006", "010"] and mode["note"]["rows_total"] == 3 and mode["note"]["scan"]["complete"] is True
    assert numbers(run("list_returns", {"dealer": "sunrise", "limit": 100})) == ["002", "005", "009"]
    assert numbers(run("list_returns", {"dealer": "DC003", "limit": 100})) == ["004", "007"]                  # by dealer code
    assert numbers(run("list_returns", {"product": "ZINC", "limit": 100})) == ["003", "005", "008", "010"]
    assert numbers(run("list_returns", {"min_days_waiting": 10, "limit": 100})) == ["003", "010"]              # only returns still waiting
    assert numbers(run("list_returns", {"min_days_waiting": 0, "limit": 100})) == ["003", "005", "010"]
    both = run("list_returns", {"dealer": "green", "product": "zinc", "status": "SUBMITTED", "limit": 100})
    assert numbers(both) == ["003", "010"]


def test_list_scan_filters_page_the_filtered_rows():
    out = run("list_returns", {"dealer": "green", "skip": 1, "limit": 2, "sort_by": "created_on", "sort_dir": "asc"})
    assert out["note"]["rows_total"] == 5 and len(out["data"]) == 2                                          # 5 Green Agro returns
    assert [r["return_number"][-3:] for r in out["data"]] == ["001", "010"]          # oldest first: 008, 001, 010, 003, 006; skip 1, take 2


def test_the_whole_of_date_to_is_included_despite_the_backend_reading_it_as_midnight():
    out, seen = recorded("list_returns", {"date_from": "2026-11-01", "date_to": "2026-11-02", "limit": 100})
    assert seen[0].url.params["date_to"] == "2026-11-03"                                                     # the day after
    assert numbers(out) == ["001"]                                                                           # raised 2 Nov 09:00
    plain = F.backend(httpx.Request("GET", "https://x/api/v1/returns/list-returns", params={"date_from": "2026-11-01", "date_to": "2026-11-02"}))
    assert json.loads(plain.content)["data"] == []                                                           # the backend alone would miss it


def test_a_bad_date_to_is_passed_through_not_crashed_on():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": [], "total": 0})

    run("list_returns", {"date_to": "not-a-date"}, handler)
    assert seen[0].url.params["date_to"] == "not-a-date"


# =================================== get_return ===================================
def test_detail_keeps_what_a_question_needs_and_drops_ids_and_the_file_link():
    d = run("get_return", {"return_id": R["001"]["return_id"]})["data"]
    for gone in ("return_type", "from_entity_id", "to_entity_id", "partner_name", "dealer_location", "approved_by", "created_by", "parent_type"):
        assert gone not in d, gone
    assert (d["return_number"], d["status"], d["total_amount"], d["approved_by_name"], d["return_mode"]) == ("RET-2026-001", "COMPLETED", 3000.0, "Asha Rao", "CREDIT_NOTE")
    assert d["items"][0] == {"product_name": "Urea", "item_code": "URE", "category_name": "Fertiliser", "pack_size": "50 kg", "batch_number": "B1",
                             "expiry_date": "2026-10-20", "quantity": 10.0, "unit_price": 300.0, "total_amount": 3000.0, "damage_type": None,
                             "damage_severity": None, "remarks": None}
    assert d["credit_note"] == {"credit_note_number": "CN-2026-00011", "total_amount": 3000.0, "status": "Applied", "status_label": "Approved"}
    assert [h["status"] for h in d["status_history"]] == ["DRAFT", "SUBMITTED", "APPROVED", "COMPLETED"]
    assert set(d["status_history"][0]) == {"status", "remarks", "changed_by_name", "changed_on"}


def test_detail_never_shows_the_evidence_link():
    d = run("get_return", {"return_id": R["002"]["return_id"]})["data"]
    assert [a["file_name"] for a in d["attachments"]] == ["a.jpg", "b.jpg"] and set(d["attachments"][0]) == {"file_name", "uploaded_by_name", "uploaded_on"}
    assert "files.example.com" not in json.dumps(d) and "sig=" not in json.dumps(d)


def test_detail_figures():
    d = run("get_return", {"return_id": R["001"]["return_id"]})["data"]
    assert (d["submitted_on"], d["current_status_since"], d["days_in_current_status"]) == ("2026-11-02", "2026-11-06", 25)
    assert (d["has_credit_note"], d["batch_count"], d["damage_types"], d["highest_damage_severity"]) == (True, 1, [], None)
    assert (d["decision"], d["days_to_decision"], d["item_count"]) == ("APPROVED", 2, 1)
    two = run("get_return", {"return_id": R["005"]["return_id"]})["data"]
    assert (two["batch_count"], two["has_credit_note"], two["days_waiting"], two["is_waiting_for_decision"]) == (2, False, 3, True)
    sev = run("get_return", {"return_id": R["007"]["return_id"]})["data"]
    assert sev["highest_damage_severity"] == "CRITICAL" and sev["damage_types"] == ["Crushed"]
    mild = run("get_return", {"return_id": R["002"]["return_id"]})["data"]
    assert mild["highest_damage_severity"] == "MEDIUM" and mild["damage_types"] == ["Torn bag"]


def test_detail_of_a_rejected_return_has_the_reason_and_the_days():
    d = run("get_return", {"return_id": R["004"]["return_id"]})["data"]
    assert (d["rejection_reason"], d["decision"], d["decided_on"], d["days_to_decision"], d["has_credit_note"]) == ("Not eligible", "REJECTED", "2026-11-17", 2, False)


def test_detail_of_an_unknown_return_is_a_clear_error():
    out = run("get_return", {"return_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== audit trails ===================================
def test_one_returns_trail_is_oldest_first_with_labels_and_no_ids_or_emails():
    out = run("get_return_audit_trail", {"return_id": R["001"]["return_id"]})
    rows = out["data"]
    assert [r["action_label"] for r in rows] == ["Saved as draft", "Submitted", "Approved", "Stock deducted", "Stock received"]
    for gone in ("audit_id", "entity_id", "return_id", "return_number"):
        assert all(gone not in r for r in rows), gone
    assert rows[3]["product_name"] == "Urea" and rows[3]["quantity"] == 10.0 and rows[3]["from_warehouse_name"] == "Green WH"
    assert rows[2]["performed_by_name"] == "Asha Rao" and rows[2]["created_on"] == "2026-11-04" and rows[2]["days_ago"] == 27
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text


def test_one_returns_trail_page_totals():
    t = run("get_return_audit_trail", {"return_id": R["001"]["return_id"]})["note"]["page_totals"]
    assert t["entries"] == 5 and t["units_deducted"] == 10.0 and t["units_received"] == 10.0
    assert t["by_person"] == {"Asha Rao": 3, "Green Agro user": 2} and t["by_tier"] == {"PARTNER": 3, "DEALER": 2}


def test_trail_of_a_bad_return_id_is_an_error_and_the_default_page_is_25():
    assert run("get_return_audit_trail", {"return_id": "not-a-uuid"})["ok"] is False
    _, seen = recorded("get_return_audit_trail", {"return_id": R["002"]["return_id"], "entity_type": "DEALER"})
    assert seen[0].url.params["limit"] == "25" and seen[0].url.params["entity_type"] == "DEALER"


def test_the_org_trail_is_newest_first_with_the_return_number():
    out = run("list_return_audit_logs", {"limit": 100})
    rows = out["data"]
    assert rows[0]["return_number"] == "RET-2026-009" and rows[0]["action_label"] == "Approved" and rows[0]["performed_by_name"] == "Ravi Patil"
    assert "audit_id" not in rows[0] and "entity_id" not in rows[0] and "example.com" not in json.dumps(out)
    t = out["note"]["page_totals"]
    assert (t["entries"], t["returns_touched"], t["units_deducted"], t["units_received"]) == (14, 6, 13.0, 10.0)
    assert t["by_action"]["Approved"] == 3 and t["by_person"]["Asha Rao"] == 7


def test_the_org_trail_filters_read_every_entry_and_give_an_exact_total():
    approved = run("list_return_audit_logs", {"action": "APPROVED"})
    assert sorted(r["return_number"][-3:] for r in approved["data"]) == ["001", "002", "009"] and approved["note"]["rows_total"] == 3
    one = run("list_return_audit_logs", {"return_number": "002"})
    assert one["note"]["rows_total"] == 4 and {r["return_number"] for r in one["data"]} == {"RET-2026-002"}
    window = run("list_return_audit_logs", {"date_from": "2026-11-10", "date_to": "2026-11-12"})
    assert window["note"]["rows_total"] == 4 and window["note"]["scan"]["complete"] is True                  # date_to day included
    assert run("list_return_audit_logs", {"action": "APPROVED", "return_number": "009"})["note"]["rows_total"] == 1


def test_the_org_trail_sends_the_tier_and_the_default_page():
    _, seen = recorded("list_return_audit_logs", {"entity_type": "PARTNER"})
    assert seen[0].url.params["entity_type"] == "PARTNER" and seen[0].url.params["limit"] == "25"


# =================================== category coverage ===================================
def test_category_coverage_gets_rank_shares_and_a_name_for_uncategorised():
    out = run("get_my_returns_category_coverage")
    rows = out["data"]
    assert [(r["rank"], r["category"], r["coverage_pct"]) for r in rows] == [(1, "Pesticide", 20.0), (2, "Fertiliser", 10.0), (3, "Seeds", 10.0), (4, "Uncategorised", 0.0)]
    fert = rows[1]
    assert (fert["returned_qty"], fert["sold_qty"], fert["return_value_pct"], fert["share_of_returned_qty_pct"]) == (70.0, 700.0, 10.0, 71.4)
    assert rows[3]["return_value_pct"] is None                                                               # nothing sold: no rate
    t = out["note"]["totals"]
    assert (t["categories"], t["returned_qty"], t["sold_qty"], t["overall_return_rate_pct"], t["overall_value_rate_pct"]) == (4, 98.0, 850.0, 11.5, 11.0)
    assert t["highest_category"] == {"category": "Pesticide", "coverage_pct": 20.0} and "drafts" in t["basis"]


def test_category_coverage_with_nothing_returned_does_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": []})
    out = run("get_my_returns_category_coverage", handler=empty)
    assert out["ok"] is True and out["data"] == [] and "totals" not in out["note"]


# =================================== get_return_totals ===================================
def totals(args=None, handler=F.backend):
    return run("get_return_totals", args or {}, handler)


def test_totals_count_only_the_returns_that_went_through():
    d = totals()["data"]
    assert d["returns"]["count"] == 7 and d["returns"]["units"] == 54.0 and d["returns"]["value"] == 16500.0 and d["returns"]["avg_value"] == 2357.14
    assert d["not_counted"] == {"DRAFT": 1, "REJECTED": 1, "CANCELLED": 1}
    assert d["by_status"]["REJECTED"] == {"returns": 1, "units": 5.0, "value": 1500.0} and d["by_status"]["DRAFT"]["returns"] == 1
    assert d["returns"]["with_evidence"] == 3 and d["returns"]["evidence_rate_pct"] == 42.9


def test_totals_waiting_and_decisions():
    d = totals()["data"]
    assert d["waiting_for_decision"] == {"count": 3, "value": 5600.0, "oldest_days": 26}
    assert d["decisions"] == {"approved": 4, "rejected": 1, "approval_rate_pct": 80.0, "avg_days_to_decision": 2.0,
                              "approved_not_completed": 2, "approved_not_completed_value": 4600.0}


def test_totals_groupings():
    d = totals()["data"]
    assert d["by_reason"] == {"EXPIRED": {"returns": 2, "units": 15.0, "value": 4700.0}, "DAMAGED": {"returns": 4, "units": 33.0, "value": 10900.0},
                              "OTHER": {"returns": 1, "units": 6.0, "value": 900.0}}
    assert d["by_mode"]["CREDIT_NOTE"]["returns"] == 5 and d["by_mode"]["REPLACEMENT"] == {"returns": 2, "units": 8.0, "value": 3100.0}
    assert [(m["month"], m["returns"]) for m in d["by_month"]] == [("2026-10", 1), ("2026-11", 6)]
    assert d["by_damage_severity_units"] == {"MEDIUM": 2.0, "HIGH": 20.0, "CRITICAL": 3.0, "LOW": 8.0}
    assert d["by_category"] == {"Fertiliser": {"units": 54.0, "value": 16500.0}}


def test_totals_by_dealer_name_who_returns_and_who_is_waiting_or_rejected():
    dealers = totals()["data"]["by_dealer"]
    assert dealers["dealers"] == 3
    assert [(g["dealer"], g["returns"], g["value"], g["waiting"]) for g in dealers["top_by_value"]] == \
           [("Green Agro", 3, 6900.0, 2), ("Sunrise Traders", 3, 6300.0, 1), ("Kisan Mart", 1, 3300.0, 0)]
    assert dealers["most_returns"] == {"dealer": "Green Agro", "returns": 3} and dealers["most_value"] == {"dealer": "Green Agro", "value": 6900.0}
    assert dealers["most_waiting"] == {"dealer": "Green Agro", "waiting": 2} and dealers["most_rejected"] == {"dealer": "Kisan Mart", "rejected": 1}


def test_totals_by_product_and_the_product_asked_for_wherever_it_ranks():
    out = totals({"product": "dap"})["data"]["by_product"]
    assert [(p["product"], p["units"], p["value"], p["returns"]) for p in out["top_by_units"]] == [("Zinc", 30.0, 4500.0, 3), ("Urea", 18.0, 5400.0, 2), ("DAP", 6.0, 6600.0, 3)]
    assert out["matching"] == [{"product": "DAP", "units": 6.0, "value": 6600.0, "returns": 3}]


def test_totals_by_order_with_the_order_numbers_and_the_return_rate():
    d = totals()["data"]["by_order"]
    assert d["orders_with_returns"] == 4 and d["returns_without_an_order"] == 1
    assert [(o["order_number"], o["returns"], o["units"], o["value"]) for o in d["top"]] == \
           [("SO-2026-00002", 2, 10.0, 4600.0), ("SO-2026-00003", 2, 26.0, 3900.0), ("SO-2026-00007", 1, 3.0, 3300.0), ("SO-2026-00005", 1, 5.0, 1700.0)]
    assert (d["orders_total"], d["return_rate_pct"]) == (40, 10.0) and "at least one counted return" in d["return_rate_basis"]


def test_totals_leave_out_the_return_rate_when_a_filter_changes_what_the_orders_are_compared_with():
    d = totals({"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]["by_order"]
    assert "return_rate_pct" not in d and "orders_total" not in d and d["orders_with_returns"] == 3        # orders o2, o3, o5 (R7 is October)


def test_totals_for_a_period_include_the_whole_last_day_and_compare_with_an_earlier_one():
    out = totals({"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    d = out["data"]
    assert d["returns"]["count"] == 6 and d["not_counted"] == {"DRAFT": 1, "REJECTED": 1, "CANCELLED": 0}                  # the draft raised on 30 Nov is in
    assert d["compare"]["returns"] == {"now": 6, "before": 1, "change_pct": 500.0}
    assert d["compare"]["value"]["before"] == 3300.0 and d["compare"]["earlier_period"] == {"date_from": "2026-10-01", "date_to": "2026-10-31"}
    assert out["note"]["scan"]["complete"] is True and "earlier_scan" in out["note"]


def test_totals_filters_by_dealer_reason_and_status():
    d = totals({"dealer": "sunrise"})["data"]
    assert d["returns"]["count"] == 3 and d["returns"]["value"] == 6300.0 and d["scope"] == {"dealer": "sunrise"}
    assert totals({"return_reason": "EXPIRED"})["data"]["returns"]["count"] == 2
    assert totals({"status": "SUBMITTED"})["data"]["waiting_for_decision"]["count"] == 3


def test_totals_change_is_empty_not_zero_when_the_earlier_period_had_nothing():
    d = totals({"date_from": "2026-11-01", "compare_from": "2025-01-01", "compare_to": "2025-01-31"})["data"]["compare"]
    assert d["returns"] == {"now": 6, "before": 0, "change_pct": None}


def test_totals_need_both_comparison_dates():
    out = totals({"compare_to": "2026-10-01"})
    assert out["ok"] is False and "compare_from and compare_to" in out["error"]


def test_totals_with_no_returns_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = totals(handler=empty)["data"]
    assert d["returns"]["avg_value"] is None and d["decisions"]["approval_rate_pct"] is None and d["decisions"]["avg_days_to_decision"] is None
    assert d["by_order"]["orders_with_returns"] == 0 and d["waiting_for_decision"]["oldest_days"] is None


def test_totals_still_answer_when_the_order_lookups_fail():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if "/orders/" in request.url.path else F.backend(request)

    d = totals(handler=handler)["data"]
    assert d["returns"]["count"] == 7 and all(o["order_number"] is None for o in d["by_order"]["top"]) and "return_rate_pct" not in d["by_order"]


def test_totals_say_so_when_not_every_return_could_be_read():
    many = [dict(F.RETURNS[2], return_id=F.rid(70000 + i), return_number=f"RET-X-{i}") for i in range(2500)]

    def handler(request):
        if request.url.path.endswith("/returns/list-returns"):
            skip, limit = int(request.url.params.get("skip", 0)), int(request.url.params.get("limit", 10))
            return httpx.Response(200, json={"data": many[skip:skip + limit], "total": len(many)})
        return F.backend(request)

    out = run("get_return_totals", {}, handler)
    assert out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"] and out["data"]["returns"]["count"] == 2000

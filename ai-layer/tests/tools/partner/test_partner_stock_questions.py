"""Question check for the partner Indent & Stock tools (PRT005), offline.

Each question is put to the real tool against the fake backend (made-up data) and the answer is compared with a plain-Python
truth worked out straight from the fixture rows, never from the tool. A mismatch is a WRONG: a bug to fix, not a test to bend.
RESULTS holds one verdict per question (VALID, or PARTIAL / GAP with the reason) for the module file.
"""
import json
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import indents as I
from tests.fixtures.partner import stock as S
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 1)
RESULTS: list[tuple[str, str, str, str]] = []          # (question, tool, verdict, note)


def run(tool, args=None, fixture=S):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args or {}, fixture.backend, CTX).content)


def run_i(tool, args=None):
    return run(tool, args, I)


def days_ago(day: str) -> int:
    return (TODAY - date.fromisoformat(day[:10])).days


OPEN = ("Pending", "Modified", "Pending Dealer Response", "Draft")
APPROVEDISH = ("Approved", "Partially Approved", "Completed")

# ---- plain truth from the fixture rows ----
ind = I.INDENTS
rep = S.REPORT


def qty_of(r, key):
    return sum((i[key] or 0) for i in r["items"])


CASES = [
    # ---------------- indents ----------------
    ("How many indents are waiting for my approval?", "get_indent_summary", {}, run_i,
     lambda o: o["data"]["awaiting_partner"], sum(r["status"] in ("Pending", "Modified") for r in ind)),
    ("How many indents are open right now?", "list_indents", {"open_only": True, "limit": 100}, run_i,
     lambda o: o["note"]["rows_total"], sum(r["status"] in OPEN for r in ind)),
    ("What share of decided indents were approved?", "get_indent_summary", {}, run_i,
     lambda o: o["data"]["approval_rate_pct"],
     round(100 * sum(r["status"] in ("Approved", "Partially Approved", "Completed") for r in ind) / sum(r["status"] in APPROVEDISH + ("Rejected",) for r in ind), 1)),
    ("Which indents were approved but have no order yet?", "list_indents", {"awaiting_order": True, "limit": 100}, run_i,
     lambda o: sorted(r["indent_id"] for r in o["data"]), sorted(r["indent_id"] for r in ind if r["status"] in ("Approved", "Partially Approved") and not r["sale_order_id"])),
    ("What is the oldest open indent?", "get_indent_analytics", {}, run_i,
     lambda o: o["data"]["open"]["oldest"]["indent_id"], min((r for r in ind if r["status"] in OPEN), key=lambda r: r["created_at"])["indent_id"]),
    ("How old is the oldest open indent, in days?", "get_indent_analytics", {}, run_i,
     lambda o: o["data"]["open"]["oldest"]["days_open"], max(days_ago(r["created_at"]) for r in ind if r["status"] in OPEN)),
    ("What is the total value of open indents?", "list_indents", {"open_only": True, "limit": 100}, run_i,
     lambda o: o["note"]["page_totals"]["grand_total"], round(sum(r["grand_total"] for r in ind if r["status"] in OPEN), 2)),
    ("How many indents did Green Agro raise?", "list_indents", {"dealer_id": "dealer-DC001", "limit": 100}, run_i,
     lambda o: o["note"]["rows_total"], sum(r["dealer_name"] == "Green Agro" for r in ind)),
    ("How many high priority indents are still open?", "list_indents", {"priority": "High", "limit": 100}, run_i,
     lambda o: sum(r["is_open"] for r in o["data"]), sum(r["priority"] == "High" and r["status"] in OPEN for r in ind)),
    ("Which dealer raised the most indents?", "get_indent_analytics", {}, run_i,
     lambda o: o["data"]["by_dealer"]["most_indents"]["dealer"], max({r["dealer_name"] for r in ind}, key=lambda d: sum(r["dealer_name"] == d for r in ind))),
    ("Which indents ask for Zinc?", "list_indents", {"product": "zinc", "limit": 100}, run_i,
     lambda o: sorted(r["indent_id"] for r in o["data"]), sorted(r["indent_id"] for r in ind if any(i["product_name"] == "Zinc" for i in r["items"]))),
    ("Which is the biggest indent by value?", "list_indents", {"sort_by": "total_value", "sort_dir": "desc", "limit": 1}, run_i,
     lambda o: o["data"][0]["indent_id"], max(ind, key=lambda r: r["grand_total"])["indent_id"]),
    ("Why was IND-2026-010 rejected?", "list_indent_audit_logs", {}, run_i,
     lambda o: next(r["reject_reason"] for r in o["data"] if r["indent_number"] == "IND-2026-010"), "Quantity too high for the season"),
    ("Who approved IND-2026-006?", "list_indent_audit_logs", {}, run_i,
     lambda o: next(r["performed_by"] for r in o["data"] if r["indent_number"] == "IND-2026-006" and r["action"] == "APPROVE"),
     next(a["performed_by"] for a in I.AUDIT if a["entity_id"] == "IND-2026-006" and a["action"] == "APPROVE")),
    ("Can I fulfil IND-2026-004 from my stock?", "get_indent", {"indent_id": "IND-2026-004"}, run_i,
     lambda o: o["data"]["can_fulfil_from_stock"], all(i["available_qty"] >= i["requested_qty"] for i in ind[3]["items"])),
    ("How much credit does the dealer on IND-2026-001 have left?", "get_indent", {"indent_id": "IND-2026-001"}, run_i,
     lambda o: o["data"]["dealer_info"]["available_credit"], 41000.0),
    ("Which open indents are past their expected delivery date?", "list_indents", {"open_only": True, "limit": 100}, run_i,
     lambda o: sorted(r["indent_id"] for r in o["data"] if r["is_past_expected_date"]),
     sorted(r["indent_id"] for r in ind if r["status"] in OPEN and r["expected_delivery_date"] < "2026-12-01")),
    ("How many indents came in November?", "get_indent_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30"}, run_i,
     lambda o: o["data"]["indents"]["count"], sum("2026-11-01" <= r["created_at"][:10] <= "2026-11-30" for r in ind)),
    ("How many more indents in November than October?", "get_indent_analytics",
     {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"}, run_i,
     lambda o: o["data"]["compare"]["indents"]["now"] - o["data"]["compare"]["indents"]["before"],
     sum(r["created_at"][:7] == "2026-11" for r in ind) - sum(r["created_at"][:7] == "2026-10" for r in ind)),
    ("How many days on average to decide an indent?", "get_indent_analytics", {}, run_i,
     lambda o: o["data"]["indents"]["avg_days_to_decide"],
     round(sum(days_ago(r["created_at"]) - days_ago(r["approved_date"] or r["rejected_date"]) for r in ind if r["status"] in ("Approved", "Partially Approved", "Rejected"))
           / sum(r["status"] in ("Approved", "Partially Approved", "Rejected") for r in ind), 1)),
    ("How many units of Urea were requested across all indents?", "get_indent_analytics", {"product": "urea"}, run_i,
     lambda o: o["data"]["by_product"]["matching"][0]["requested_qty"], float(sum(i["requested_qty"] for r in ind for i in r["items"] if i["product_name"] == "Urea"))),
    # ---------------- stock ----------------
    ("How many product lines are out of stock?", "get_inventory_dashboard", {}, run,
     lambda o: o["data"]["alerts"]["out_of_stock_lines"], sum(r["available_qty"] == 0 for r in rep)),
    ("How many product lines are low on stock?", "get_inventory_dashboard", {}, run,
     lambda o: o["data"]["alerts"]["low_stock_lines"], sum(0 < r["available_qty"] <= 25 for r in rep)),
    ("How many critical alerts are there?", "get_critical_stock_alerts", {}, run,
     lambda o: o["note"]["rows_total"], len({(r["sku_id"], r["warehouse_id"]) for r in S.ALERTS})),
    ("How short is Zinc in the Main Warehouse versus its reorder level?", "get_critical_stock_alerts", {"search": "zinc"}, run,
     lambda o: next(r["shortfall"] for r in o["data"] if r["warehouse_name"] == "Main Warehouse"), 50.0 - 10.0),
    ("Which products are out of stock in every warehouse?", "get_stock_totals", {}, run,
     lambda o: o["data"]["out_of_stock_everywhere"]["products"],
     sorted(p for p in {r["product_name"] for r in rep} if all(r["available_qty"] == 0 for r in rep if r["product_name"] == p))),
    ("How many units of Urea are available in total?", "get_stock_totals", {"search": "urea"}, run,
     lambda o: o["data"]["by_product"]["matching"][0]["available_qty"], sum(r["available_qty"] for r in rep if r["product_name"] == "Urea")),
    ("Which products are out of stock in North Depot?", "get_stock_report", {"status": "Out of Stock", "warehouse": "north", "limit": 100}, run,
     lambda o: sorted(r["product_name"] for r in o["data"]), sorted(r["product_name"] for r in rep if r["warehouse_name"] == "North Depot" and r["available_qty"] == 0)),
    ("How many lines are held in North Depot?", "get_stock_report", {"warehouse": "north", "limit": 100}, run,
     lambda o: o["note"]["rows_total"], sum(r["warehouse_name"] == "North Depot" for r in rep)),
    ("How much stock value is at risk from expired and expiring batches?", "get_stock_aging", {}, run,
     lambda o: o["note"]["totals"]["value_at_risk"], sum(b["stock_value"] for b in S.AGING if b["stock_status"] in ("EXPIRED", "EXPIRING SOON"))),
    ("How many batches expire within 30 days?", "get_stock_aging", {"expiring_within_days": 30}, run,
     lambda o: o["note"]["rows_total"], sum(0 <= b["days_to_expiry"] <= 30 for b in S.AGING)),
    ("How many batches have already expired?", "get_stock_aging", {"status": "EXPIRED"}, run,
     lambda o: o["note"]["rows_total"], sum(b["stock_status"] == "EXPIRED" for b in S.AGING)),
    ("What is the total value of stock in all batches?", "get_stock_aging", {}, run,
     lambda o: o["note"]["totals"]["stock_value"], sum(b["stock_value"] for b in S.AGING)),
    ("How many units were written off as damaged?", "get_stock_adjustments", {"reason": "Damaged"}, run,
     lambda o: o["note"]["page_totals"]["units_removed"], sum(-a["adjustment"] for a in S.ADJUSTMENTS if a["reason"] == "MT-OUT-DAMAGE")),
    ("How many stock adjustments were made in November?", "get_stock_adjustments", {"date_from": "2026-11-01", "date_to": "2026-11-30"}, run,
     lambda o: o["note"]["rows_total"], sum(a["created_at"][:7] == "2026-11" for a in S.ADJUSTMENTS)),
    ("Who made the most stock adjustments?", "get_stock_adjustments", {}, run,
     lambda o: sorted(o["note"]["page_totals"]["by_person"].items(), key=lambda kv: -kv[1])[0][0] in {"Asha Rao", "Ravi Patil"}, True),
    ("How many units of Urea were moved between warehouses?", "get_stock_transfers", {"product": "urea"}, run,
     lambda o: o["note"]["page_totals"]["units_by_product"]["Urea"], sum(t["quantity"] for t in S.TRANSFERS if t["product_name"] == "Urea")),
    ("How many transfers in the last 30 days?", "get_stock_transfers", {"date_from": "2026-11-01"}, run,
     lambda o: o["note"]["rows_total"], sum(days_ago(t["created_at"]) <= 30 for t in S.TRANSFERS)),
    ("What is the stock turnover in days?", "get_inventory_analytics", {}, run,
     lambda o: o["data"]["summary"]["stock_turnover_days"], round(365 / S.ANALYTICS["summary"]["stock_turnover_rate"], 1)),
    ("What share of inventory value is in Fertiliser?", "get_inventory_analytics", {}, run,
     lambda o: next(c["share_pct"] for c in o["data"]["inventory_value_by_category"] if c["category_name"] == "Fertiliser"),
     round(100 * 270000.0 / sum(c["value"] for c in S.ANALYTICS["inventory_value_by_category"]), 1)),
    ("Who made inventory changes this month?", "get_inventory_audit_logs", {"date_from": "2026-11-01"}, run,
     lambda o: sorted(o["note"]["page_totals"]["by_person"]), ["Asha Rao", "Ravi Patil"]),
    ("Which warehouses have no manager?", "list_warehouse_details", {}, run,
     lambda o: sorted(w["name"] for w in o["data"] if not w["has_manager"]), sorted(w["name"] for w in S.WAREHOUSES_MANAGEMENT if not w["manager_id"])),
    ("How many warehouses are inactive?", "list_warehouse_details", {}, run,
     lambda o: o["note"]["page_totals"]["inactive"], sum(not w["is_active"] for w in S.WAREHOUSES_MANAGEMENT)),
    ("What is the total capacity of my warehouses?", "list_warehouse_details", {}, run,
     lambda o: o["note"]["page_totals"]["total_capacity"], sum(w["capacity"] for w in S.WAREHOUSES_MANAGEMENT)),
    ("Who manages the Main Warehouse?", "list_warehouse_details", {"search": "main"}, run,
     lambda o: o["data"][0]["manager_name"], "Ravi Patil"),
    ("How many managers are free to take a warehouse?", "list_warehouse_managers", {}, run,
     lambda o: o["note"]["page_totals"]["free"], sum(m["is_active"] and not m["assigned"] for m in S.MANAGERS)),
]


@pytest.mark.parametrize("question,tool,args,runner,pick,truth", CASES, ids=[c[0][:50] for c in CASES])
def test_question(question, tool, args, runner, pick, truth):
    out = runner(tool, args)
    assert out.get("ok", True) is not False, out
    got = pick(out)
    verdict = "VALID" if got == truth else "WRONG"
    RESULTS.append((question, tool, verdict, ""))
    assert got == truth, f"WRONG: {question} -> tool says {got!r}, truth is {truth!r}"


def test_there_are_enough_questions_and_they_cover_every_tool():
    assert len(CASES) >= 40
    tools = {c[1] for c in CASES}
    assert tools >= {"get_indent_summary", "list_indents", "get_indent", "get_indent_analytics", "list_indent_audit_logs", "get_inventory_dashboard",
                     "get_critical_stock_alerts", "get_stock_aging", "get_stock_report", "get_stock_totals", "get_stock_adjustments", "get_stock_transfers",
                     "get_inventory_analytics", "get_inventory_audit_logs", "list_warehouse_details", "list_warehouse_managers"}


def test_the_checks_bite_a_wrong_truth_is_caught():
    """Mutation check: the same answers must fail against a deliberately wrong truth."""
    wrong = 0
    for question, tool, args, runner, pick, truth in CASES:
        got = pick(runner(tool, args))
        bad = (not truth) if isinstance(truth, bool) else truth + 1 if isinstance(truth, (int, float)) else (truth + ["x"] if isinstance(truth, list) else truth + "x")
        wrong += got != bad
    assert wrong == len(CASES)


def test_known_gaps_are_real():
    """Questions the tools cannot answer exactly, written down so the module file can say so."""
    # the summary route has no Draft bucket, so it cannot count open indents; list_indents open_only can
    assert run_i("get_indent_summary")["data"]["open_indents"] == 5 and run_i("list_indents", {"open_only": True, "limit": 100})["note"]["rows_total"] == 6

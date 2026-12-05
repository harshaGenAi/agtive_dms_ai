"""The partner report tools (PRT009): what each keeps, drops and adds, and the questions a partner would ask them.

Questions use the same method as the other partner question checks (fake backend, made-up data, plain-Python truth,
VALID / PARTIAL / GAP / WRONG). No live system and no LLM.
"""
import json
from unittest import mock

import httpx
import pytest

from tests.fixtures.partner import reports as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

INV, REW = F.INVENTORY, F.REWARDS
VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY), mock.patch.object(order_metrics, "_now", return_value=F.NOW):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


# =================================== get_inventory_report ===================================
def test_inventory_arguments_reach_the_backend():
    seen = []
    run("get_inventory_report", {"fromDate": "2026-11-01", "toDate": "2026-11-30", "agingCriteria": "60+", "warehouseScope": "network", "limit": 10},
        lambda r: (seen.append(r), F.backend(r))[1])
    q = seen[-1].url.params
    assert (q["fromDate"], q["toDate"], q["agingCriteria"], q["warehouseScope"], q["limit"]) == ("2026-11-01", "2026-11-30", "60+", "network", "10")


def test_inventory_is_flattened_and_raw_blocks_and_ids_are_dropped():
    out = run("get_inventory_report")
    d = out["data"]
    for gone in ("kpis", "reports", "filters", "scope", "module", "context"):
        assert gone not in d, gone
    text = json.dumps(out)
    assert "wh-1" not in text and "warehouseIds" not in text and "skuId" not in text and "#" not in text
    assert d["period"]["from_date"] == "2026-12-01" and d["scope_summary"] == {"warehouse_scope": "own", "warehouses": 2, "entities": 0, "geo_filtered": False, "unsupported_filters": []}


def test_inventory_cards_with_their_change():
    d = run("get_inventory_report")["data"]
    assert (d["total_inventory_value"], d["total_inventory_value_previous"], d["total_inventory_value_change_pct"]) == (500000.0, 400000.0, 25.0)
    assert (d["active_skus"], d["low_stock_items"], d["out_of_stock_items"]) == (40, 6, 4)
    assert (d["stock_turnover_rate"], d["stock_turnover_rate_change_pct"]) == (2.5, 25.0)


def test_inventory_stock_positions_and_categories():
    d = run("get_inventory_report")["data"]
    assert (d["stock_positions"], d["in_stock_count"], d["low_stock_count"], d["out_of_stock_count"], d["low_or_out_of_stock_pct"]) == (50, 40, 6, 4, 20.0)
    assert d["value_by_category"][0] == {"category": "Fertilisers", "inventory_value": 300000.0, "share_pct": 60.0} and d["top_category_share_pct"] == 60.0


def test_inventory_moving_items_and_aging():
    d = run("get_inventory_report")["data"]
    assert d["fast_moving"][0] == {"name": "Urea 50kg", "units_sold": 900.0} and "skuId" not in json.dumps(d["fast_moving"])
    assert d["slow_moving"][0] == {"name": "Zinc Sulphate", "units_sold": 0.0, "stock_on_hand": 300.0, "age_days": 120}
    assert (d["slow_moving_criteria"], d["no_sales_items"], d["no_sales_units"]) == ("60+", 2, 350.0)
    assert d["aging_buckets"]["90+"] == {"amount": 80000.0, "share_pct": 16.0, "batches": 8} and d["aged_over_90_share_pct"] == 16.0
    assert d["aging_by_warehouse"][0] == {"warehouse": "Main Godown", "buckets": {"0-30": 100000.0, "31-60": 50000.0, "61-90": 20000.0, "90+": 30000.0}}
    assert d["insights"][1] == {"title": "Stock Risk", "message": "4 products are out of stock and 6 products have fallen to their reorder level.", "severity": "CRITICAL"}


def test_inventory_with_no_warehouses_gives_no_ratio_not_an_error():
    empty = {"module": "INVENTORY", "filters": {"period": {}}, "scope": {}, "kpis": [], "reports": {"stockAvailability": {"total": 0, "segments": []},
             "stockAging": {"bucketTotals": {}, "bucketCounts": {}}}, "insights": []}
    d = run("get_inventory_report", handler=lambda r: httpx.Response(200, json={"data": empty}))["data"]
    assert d["low_or_out_of_stock_pct"] is None and d["aged_over_90_share_pct"] is None and d["value_by_category"] == []


# =================================== get_rewards_report ===================================
def test_rewards_summary_and_derived_figures():
    d = run("get_rewards_report", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    s = d["summary_figures"]
    assert (s["points_issued"], s["points_redeemed"], s["net_points"], s["redemption_rate_pct"], s["points_issued_per_member"]) == (10000, 4000, 6000, 40.0, 200.0)
    assert (s["points_issued_change_pct"], s["redemption_rate_change"], s["points_expiring_soon"]) == (25.0, -6.0, 1200)
    assert d["peak_issued"] == "Week 2" and len(d["trend"]) == 4


def test_rewards_rankings_tiers_and_programs_without_ids_or_colours():
    out = run("get_rewards_report")
    d = out["data"]
    assert d["top_rewards"] == [{"reward": "T-shirt", "redemptions": 30, "points": 3000, "share_pct": 75.0}, {"reward": "Cap", "redemptions": 10, "points": 1000, "share_pct": 25.0}]
    assert d["tiers"][0] == {"tier": "Bronze", "members": 30, "pct": 60.0} and d["tier_members"] == 50
    assert d["programs"][0] == {"program": "Kharif Rewards", "issued": 8000, "redeemed": 3000, "redemption_rate_pct": 37.5}
    assert "#cd7f32" not in json.dumps(out) and "P1" not in json.dumps(out) and "reward_key" not in json.dumps(out)


def test_rewards_with_no_program_do_not_divide_by_zero():
    empty = {"period": {}, "summary": {"total_points_issued": 0, "total_points_redeemed": 0, "active_members": 0}, "points_trend": [],
             "top_redeemed_rewards": [], "tier_distribution": {"total": 0, "tiers": []}, "program_performance": []}
    d = run("get_rewards_report", handler=lambda r: httpx.Response(200, json={"data": empty}))["data"]
    assert d["summary_figures"]["points_issued_per_member"] is None and d["peak_issued"] is None and d["top_rewards"] == []


# =================================== get_report_filters ===================================
def test_filters_keep_the_options_and_count_them():
    out = run("get_report_filters")
    assert out["note"]["counts"] == {"states": 2, "territories": 1, "divisions": 1, "zones": 1, "customZones": 0, "categories": 2, "agingCriteria": 2}
    assert out["data"]["states"][0] == {"stateId": "KA", "name": "Karnataka"} and "scope" not in out["data"] and "wh-1" not in json.dumps(out)


# =================================== questions ===================================
QUESTIONS: list[tuple[str, str, str, callable]] = []


def question(qid, text, expected):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __init__(self):
        self.calls = []

    def __call__(self, tool, **args):
        self.calls.append(tool)
        return run(tool, args)


ok = lambda cond, good, detail="": (VALID, good) if cond else (WRONG, detail)
inv = lambda ask, **kw: ask("get_inventory_report", **kw)["data"]
rew = lambda ask, **kw: ask("get_rewards_report", **kw)["data"]
card = lambda key: next(c for c in INV["kpis"] if c["key"] == key)


@question("Q1", "What is my total inventory value?", VALID)
def q1(ask):
    return ok(inv(ask)["total_inventory_value"] == card("totalInventoryValue")["value"], "500000")


@question("Q2", "How has inventory value changed against the period before?", VALID)
def q2(ask):
    d = inv(ask)
    return ok(d["total_inventory_value_change_pct"] == 25.0 and d["total_inventory_value_previous"] == 400000.0, "up 25%", d)


@question("Q3", "How many products are out of stock?", VALID)
def q3(ask):
    return ok(inv(ask)["out_of_stock_items"] == 4, "4")


@question("Q4", "How many products are low on stock?", VALID)
def q4(ask):
    return ok(inv(ask)["low_stock_items"] == 6, "6")


@question("Q5", "What share of my stock is at risk?", VALID)
def q5(ask):
    return ok(inv(ask)["low_or_out_of_stock_pct"] == round(100 * (6 + 4) / 50, 1), "20%")


@question("Q6", "What is my stock turnover?", VALID)
def q6(ask):
    return ok(inv(ask)["stock_turnover_rate"] == 2.5, "2.5 times")


@question("Q7", "Which products sell fastest?", VALID)
def q7(ask):
    got = [i["name"] for i in inv(ask)["fast_moving"]]
    return ok(got == [i["name"] for i in INV["reports"]["fastMovingProducts"]["items"]], ", ".join(got), got)


@question("Q8", "Which products are slow moving and how much stock do they hold?", VALID)
def q8(ask):
    got = {i["name"]: i["stock_on_hand"] for i in inv(ask)["slow_moving"]}
    return ok(got == {i["name"]: i["stockOnHand"] for i in INV["reports"]["slowMovingProducts"]["items"]}, str(got), got)


@question("Q9", "How many items are holding stock but selling nothing?", VALID)
def q9(ask):
    d = inv(ask)
    want = [i for i in INV["reports"]["slowMovingProducts"]["items"] if not i["unitsSold"]]
    return ok((d["no_sales_items"], d["no_sales_units"]) == (len(want), sum(i["stockOnHand"] for i in want)), "2 items, 350 units", d)


@question("Q10", "Which category holds the most inventory value?", VALID)
def q10(ask):
    top = inv(ask)["value_by_category"][0]
    best = max(INV["reports"]["inventoryValueByCategory"]["items"], key=lambda c: c["inventoryValue"])
    return ok(top["category"] == best["name"], f"{best['name']}, {top['share_pct']}%", top)


@question("Q11", "How much stock is older than 90 days?", VALID)
def q11(ask):
    d = inv(ask)
    totals = INV["reports"]["stockAging"]["bucketTotals"]
    return ok(d["aging_buckets"]["90+"]["amount"] == totals["90+"] and d["aged_over_90_share_pct"] == round(100 * totals["90+"] / sum(totals.values()), 1),
              f"{totals['90+']}, {d['aged_over_90_share_pct']}%", d["aging_buckets"])


@question("Q12", "Which warehouse holds the most aged stock?", VALID)
def q12(ask):
    got = max(inv(ask)["aging_by_warehouse"], key=lambda w: w["buckets"]["90+"])["warehouse"]
    want = max(INV["reports"]["stockAging"]["warehouses"], key=lambda w: w["buckets"]["90+"])["name"]
    return ok(got == want, want, got)


@question("Q13", "What does the report say I should worry about?", VALID)
def q13(ask):
    got = [i["message"] for i in inv(ask)["insights"] if i["severity"] == "CRITICAL"]
    return ok(got == [i["message"] for i in INV["insights"] if i["severity"] == "CRITICAL"], got[0], got)


@question("Q14", "Show the inventory report for the network.", VALID)
def q14(ask):
    seen = []
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        invoke("get_inventory_report", {"warehouseScope": "network"}, lambda r: (seen.append(r), F.backend(r))[1], CTX)
    return ok(seen[-1].url.params["warehouseScope"] == "network", "network scope sent")


@question("Q15", "Which states can I filter the reports by?", VALID)
def q15(ask):
    got = [s["name"] for s in ask("get_report_filters")["data"]["states"]]
    return ok(got == [s["name"] for s in F.FILTERS["states"]], ", ".join(got), got)


@question("Q16", "How many points did I issue and redeem?", VALID)
def q16(ask):
    s = rew(ask)["summary_figures"]
    return ok((s["points_issued"], s["points_redeemed"]) == (10000, 4000), "10000 issued, 4000 redeemed", s)


@question("Q17", "How many points are unredeemed this period?", VALID)
def q17(ask):
    return ok(rew(ask)["summary_figures"]["net_points"] == 10000 - 4000, "6000")


@question("Q18", "What is my redemption rate and how did it change?", VALID)
def q18(ask):
    s = rew(ask)["summary_figures"]
    return ok((s["redemption_rate_pct"], s["redemption_rate_change"]) == (40.0, -6.0), "40%, down 6 points", s)


@question("Q19", "How many active members do I have?", VALID)
def q19(ask):
    return ok(rew(ask)["summary_figures"]["active_members"] == 50, "50")


@question("Q20", "How many points expire soon?", VALID)
def q20(ask):
    s = rew(ask)["summary_figures"]
    return ok((s["points_expiring_soon"], s["points_expiring_soon_days"]) == (1200, 30), "1200 within 30 days", s)


@question("Q21", "Which reward is redeemed the most?", VALID)
def q21(ask):
    top = rew(ask)["top_rewards"][0]
    best = max(REW["top_redeemed_rewards"], key=lambda r: r["redemptions"])
    return ok(top["reward"] == best["label"], f"{best['label']} ({top['share_pct']}%)", top)


@question("Q22", "How are my members split across tiers?", VALID)
def q22(ask):
    got = {t["tier"]: t["members"] for t in rew(ask)["tiers"]}
    return ok(got == {t["label"]: t["members"] for t in REW["tier_distribution"]["tiers"]}, str(got), got)


@question("Q23", "Which week were the most points issued?", VALID)
def q23(ask):
    best = max(REW["points_trend"], key=lambda t: t["issued"])["label"]
    return ok(rew(ask)["peak_issued"] == best, best)


@question("Q24", "Which program performs best?", VALID)
def q24(ask):
    got = rew(ask)["programs"]
    best = max(REW["program_performance"], key=lambda p: p["issued"])
    return ok(got[0]["program"] == best["program_name"], f"{best['program_name']} issued {best['issued']}", got)


@question("Q25", "Which of my dealers earned the most points?", GAP)
def q25(ask):
    rew(ask)
    return GAP, "the report covers the partner's own loyalty, not a per-dealer breakdown"


@question("Q26", "What is my inventory profit margin?", GAP)
def q26(ask):
    inv(ask)
    return GAP, "stock is valued at selling or standard price; the schema has no cost price, so no margin"


@question("Q27", "Compare this month's rewards with last month's in full.", PARTIAL)
def q27(ask):
    s = rew(ask, date_from="2026-11-01", date_to="2026-11-30")["summary_figures"]
    return (PARTIAL, "the change against the period before is given for points, members and rate; the earlier period's own figures are not") if s["points_issued_change_pct"] == 25.0 else (WRONG, s)


def run_all():
    results = []
    for qid, text, want, fn in QUESTIONS:
        ask = Ask()
        verdict, detail = fn(ask)
        results.append((qid, text, want, verdict, detail, ", ".join(dict.fromkeys(ask.calls))))
    return results


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 27

"""Ask the partner territory and geography tools (PRT013) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true answer
is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or
WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from unittest import mock

import pytest

from tests.fixtures.partner import geography as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
T, Z, DV, S, DS = F.TERRITORIES, F.ZONES, F.DIVISIONS, F.STATES, F.DISTRICTS


def question(qid: str, text: str, expected: str = VALID):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __call__(self, tool: str, **args) -> dict:
        with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


def ok(cond, detail=""):
    return (VALID, str(detail)) if cond else (WRONG, str(detail))


names = lambda out: sorted(r["name"] for r in out["data"])
total = lambda out: out["note"]["rows_total"]
mine = lambda: [t for t in T if t["is_active"]]


# =================================== A. how much do I cover ===================================
@question("A1", "How many territories do I have?")
def a1(ask):
    n = ask("get_territory_totals")["data"]["territories"]["count"]
    return ok(n == len(T), n)


@question("A2", "How many of my territories are active?")
def a2(ask):
    n = ask("get_territory_totals")["data"]["territories"]["active"]
    return ok(n == len(mine()), n)


@question("A3", "How many territories have no dealer assigned, and which?")
def a3(ask):
    d = ask("get_territory_totals")["data"]
    un = [t["name"] for t in T if not t["dealers"]]
    return ok(d["territories"]["unassigned"] == len(un) and d["unassigned_names"] == sorted(un), un)


@question("A4", "What share of my territories are unassigned?")
def a4(ask):
    p = ask("get_territory_totals")["data"]["territories"]["unassigned_pct"]
    return ok(p == round(len([t for t in T if not t["dealers"]]) * 100 / len(T), 1), p)


@question("A5", "How many territories are split from another territory?")
def a5(ask):
    n = ask("get_territory_totals")["data"]["territories"]["split_children"]
    return ok(n == len([t for t in T if t["parent_territory_id"]]), n)


@question("A6", "How many territories are at each level (territory, sub zone, region)?")
def a6(ask):
    d = ask("get_territory_totals")["data"]["by_level"]
    return ok(d == dict(Counter(t["level"] for t in T)), d)


@question("A7", "How many territories do I have in Telangana?")
def a7(ask):
    d = ask("get_territory_totals")["data"]["by_state"]["Telangana"]["territories"]
    return ok(d == len([t for t in T if t["state_name"] == "Telangana"]), d)


@question("A8", "Which state has the most dealers?")
def a8(ask):
    s = ask("get_territory_overview")["data"]["top_state"]
    best = max(F.OVERVIEW["state_coverage"], key=lambda r: r["dealer_count"])
    return ok(s["state_name"] == best["state_name"] and s["dealer_count"] == best["dealer_count"], s)


@question("A9", "How many states am I present in, and in how many do I have no dealers?")
def a9(ask):
    d = ask("get_territory_overview")["data"]
    cov = F.OVERVIEW["state_coverage"]
    return ok((d["states_covered"], d["states_without_dealers"]) == (len(cov), len([r for r in cov if not r["dealer_count"]])), d["states_without_dealers"])


@question("A10", "How many dealers do I have in total across territories?")
def a10(ask):
    n = ask("get_territory_overview")["data"]["total_dealers"]
    return ok(n == F.OVERVIEW["total_dealers"], n)


@question("A11", "How many dealers per territory on average?")
def a11(ask):
    n = ask("get_territory_overview")["data"]["dealers_per_territory"]
    return ok(n == round(F.OVERVIEW["total_dealers"] / F.OVERVIEW["active_territories"], 1), n)


@question("A12", "How many dealers, sub-dealers and retailers do I have in my territories?")
def a12(ask):
    n = ask("get_territory_totals")["data"]["network"]
    want = (sum(len(t["dealers"]) for t in T), sum(t["sub_dealer_count"] for t in T), sum(t["retailer_count"] for t in T))
    return ok((n["dealers"], n["sub_dealers"], n["retailers"]) == want, want)


@question("A13", "Which territory has the most dealers?")
def a13(ask):
    top = ask("get_territory_totals")["data"]["network"]["most_dealers"][0]
    best = max(T, key=lambda t: len(t["dealers"]))
    return ok(top == {"territory": best["name"], "dealers": len(best["dealers"])}, top)


@question("A14", "How many districts, mandals and villages do my territories cover?")
def a14(ask):
    c = ask("get_territory_totals")["data"]["coverage"]
    want = (sum(t["district_count"] for t in T), sum(t["mandal_count"] for t in T), sum(t["village_count"] for t in T))
    return ok((c["districts"], c["mandals"], c["villages"]) == want, want)


@question("A15", "Which territories have no mandals mapped?")
def a15(ask):
    n = ask("get_territory_totals")["data"]["coverage"]["territories_with_no_mandals"]
    return ok(n == len([t for t in T if not t["mandal_count"]]), n)


@question("A16", "How many territories are in the South Zone?")
def a16(ask):
    n = ask("get_territory_totals")["data"]["by_zone"]["South Zone"]["territories"]
    return ok(n == len([t for t in T if t["custom_zone_name"] == "South Zone"]), n)


# =================================== B. finding territories ===================================
@question("B1", "Show my territories.")
def b1(ask):
    out = ask("list_territories")
    return ok(names(out) == sorted(t["name"] for t in T) and total(out) == len(T), total(out))


@question("B2", "Find the territory Guntur.")
def b2(ask):
    out = ask("list_territories", search="Guntur")
    return ok(names(out) == ["Guntur"], names(out))


@question("B3", "Show territories in Andhra Pradesh.")
def b3(ask):
    out = ask("list_territories", state_id="STA-002")
    return ok(names(out) == sorted(t["name"] for t in T if t["state_id"] == "STA-002"), names(out))


@question("B4", "Show only unassigned territories.")
def b4(ask):
    out = ask("list_territories", status="Unassigned")
    return ok(names(out) == sorted(t["name"] for t in T if not t["dealers"]), names(out))


@question("B5", "Show my regions.")
def b5(ask):
    out = ask("list_territories", level="REGION")
    return ok(names(out) == ["Bengaluru East"], names(out))


@question("B6", "Which territories were split off Hyderabad Central?")
def b6(ask):
    out = ask("list_territories", parent_territory_id=1)
    return ok(names(out) == ["Hyderabad North"], names(out))


@question("B7", "Show the territories in the Hyderabad Division.")
def b7(ask):
    out = ask("list_territories", division_id=20)
    return ok(names(out) == sorted(t["name"] for t in T if 20 in t["division_ids"]), names(out))


@question("B8", "Who are the dealers in Hyderabad Central?")
def b8(ask):
    row = ask("get_territory", territory_id=1)["data"]
    return ok(sorted(d["dealer_name"] for d in row["dealers"]) == ["Green Agro", "Sunrise Traders"], [d["dealer_name"] for d in row["dealers"]])


@question("B9", "How many dealers, sub dealers and retailers does Hyderabad Central have?")
def b9(ask):
    row = ask("get_territory", territory_id=1)["data"]
    return ok((row["dealer_count"], row["sub_dealer_count"], row["retailer_count"], row["network_size"]) == (2, 3, 6, 11), row["network_size"])


@question("B10", "How many days ago was Warangal created, and is it active?")
def b10(ask):
    row = ask("get_territory", territory_id=6)["data"]
    return ok(row["days_since_created"] == (F.TODAY - __import__("datetime").date(2026, 5, 20)).days and row["is_active"] is False, row["days_since_created"])


@question("B11", "Which mandals does Hyderabad North cover?")
def b11(ask):
    row = ask("get_territory", territory_id=2)["data"]
    return ok(len(row["mandal_names"]) == 3 and row["selected_village_count"] == 1, row["mandal_names"])


@question("B12", "Show the details of territory 999.", VALID)
def b12(ask):
    out = ask("get_territory", territory_id=999)
    return ok(out["ok"] is False, out.get("error"))


@question("B13", "Is Hyderabad North a sub zone of another territory?")
def b13(ask):
    row = ask("get_territory", territory_id=2)["data"]
    return ok(row["is_split_child"] is True and row["parent_territory_id"] == 1, row["parent_territory_id"])


@question("B14", "List the first 2 territories, then the next 2.")
def b14(ask):
    a, b = ask("list_territories", limit=2), ask("list_territories", skip=2, limit=2)
    both = [r["name"] for r in a["data"]] + [r["name"] for r in b["data"]]
    return ok(both == sorted(t["name"] for t in T)[:4], both)


# =================================== C. performance ===================================
@question("C1", "Which are my top performing territories this month?")
def c1(ask):
    items = ask("get_top_territories")["data"]["items"]
    own = [t["territory_name"] for t in F.TOP if t["territory_id"] in {x["territory_id"] for x in T}]
    return ok([i["territory_name"] for i in items] == own, own)


@question("C2", "What is the sales share of my best territory?")
def c2(ask):
    i = ask("get_top_territories")["data"]["items"][0]
    mine_sales = sum(t["sales"] for t in F.TOP if t["territory_id"] in {x["territory_id"] for x in T})
    return ok(i["share_of_my_sales_pct"] == round(F.TOP[1]["sales"] * 100 / mine_sales, 1), i["share_of_my_sales_pct"])


@question("C3", "What are my total sales across top territories?")
def c3(ask):
    n = ask("get_top_territories")["data"]["total_sales"]
    return ok(n == sum(t["sales"] for t in F.TOP if t["territory_id"] in {x["territory_id"] for x in T}), n)


@question("C4", "Show me other partners' best territories.")
def c4(ask):
    out = json.dumps(ask("get_top_territories"))
    return ok("Other Partner" not in out and "900000" not in out, "other partners' rows are left out")


@question("C5", "What is the average order value in Hyderabad Central?")
def c5(ask):
    i = ask("get_top_territories")["data"]["items"][0]
    return ok(i["avg_order_value"] == 500000.0 / 40, i["avg_order_value"])


@question("C6", "Which territory is declining?")
def c6(ask):
    items = ask("get_top_territories")["data"]["items"]
    return ok([i["territory_name"] for i in items if (i.get("growth_pct") or 0) < 0] == ["Hyderabad North"], "growth_pct below zero")


@question("C7", "Show territory sales for last quarter.", GAP)
def c7(ask):
    return GAP, "the backend ranks only the current period"


# =================================== D. zones, divisions, states, districts ===================================
@question("D1", "List my custom zones.")
def d1(ask):
    out = ask("list_custom_zones")
    return ok(names(out) == sorted(z["name"] for z in Z), names(out))


@question("D2", "How many zones are active?")
def d2(ask):
    z = ask("get_geography_totals")["data"]["zones"]
    return ok(z["active"] == len([x for x in Z if x["is_active"]]), z["active"])


@question("D3", "Which zones have no states mapped?")
def d3(ask):
    z = ask("get_geography_totals")["data"]["zones"]
    return ok(z["zones_with_no_states"] == len([x for x in Z if not x["state_ids"]]), z["zones_with_no_states"])


@question("D4", "Which states does the South Zone cover?")
def d4(ask):
    z = ask("list_custom_zones", search="South")["data"][0]
    return ok(sorted(z["state_names"]) == ["Andhra Pradesh", "Telangana"], z["state_names"])


@question("D5", "How many mandals are in the South Zone?")
def d5(ask):
    z = ask("get_custom_zone", custom_zone_id=10)["data"]
    return ok(z["mandal_count"] == 14, z["mandal_count"])


@question("D6", "List my divisions.")
def d6(ask):
    out = ask("list_divisions")
    return ok(names(out) == sorted(d["name"] for d in DV), names(out))


@question("D7", "Which divisions are in Telangana?")
def d7(ask):
    out = ask("list_divisions", state_id="STA-001")
    return ok(names(out) == sorted(d["name"] for d in DV if d["state_id"] == "STA-001"), names(out))


@question("D8", "Which districts are in the Hyderabad Division?")
def d8(ask):
    d = ask("get_division", division_id=20)["data"]
    return ok(sorted(d["district_names"]) == ["Hyderabad", "Warangal"], d["district_names"])


@question("D9", "How many divisions have no mandals?")
def d9(ask):
    n = ask("get_geography_totals")["data"]["divisions"]["divisions_with_no_mandals"]
    return ok(n == len([d for d in DV if not d["mandal_count"]]), n)


@question("D10", "How many divisions per state?")
def d10(ask):
    p = ask("get_geography_totals")["data"]["divisions"]["per_state"]
    return ok(p == dict(Counter(d["state_name"] for d in DV)), p)


@question("D11", "List all states.")
def d11(ask):
    out = ask("list_states")
    return ok(names(out) == sorted(s["name"] for s in S), names(out))


@question("D12", "Is Karnataka available?")
def d12(ask):
    out = ask("list_states", search="Karnataka")
    return ok(names(out) == ["Karnataka"], names(out))


@question("D13", "List the districts of Telangana.")
def d13(ask):
    out = ask("list_districts", state_id="STA-001")
    return ok(names(out) == sorted(d["name"] for d in DS if d["state_id"] == "STA-001"), names(out))


@question("D14", "Find the district Guntur.")
def d14(ask):
    out = ask("list_districts", search="Guntur")
    return ok(names(out) == ["Guntur"], names(out))


@question("D15", "How many villages are in all my zones?")
def d15(ask):
    n = ask("get_geography_totals")["data"]["zones"]["villages"]
    return ok(n == sum(z["village_count"] for z in Z), n)


@question("D16", "Which states do my zones cover together?")
def d16(ask):
    s = ask("get_geography_totals")["data"]["zones"]["states_covered"]
    return ok(s == sorted({n for z in Z for n in z["state_names"]}), s)


# =================================== E. things the tools do not do ===================================
@question("E1", "Who created the Hyderabad Division?")
def e1(ask):
    d = ask("get_division", division_id=20)["data"]
    return ok(d["created_by_name"] == "Asha Rao", d["created_by_name"])


@question("E2", "Show the pincodes inside Hyderabad Central.", GAP)
def e2(ask):
    return GAP, "pincode lookups by territory are not exposed (the by-pincode route is unscoped)"


@question("E3", "Create a new territory.", GAP)
def e3(ask):
    return GAP, "read-only module: writes are out of scope"


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 56


def test_a_wrong_tool_answer_is_caught():
    """A tool that returned the wrong count must make a check say WRONG, so the checks are not empty."""
    class Bad(Ask):
        def __call__(self, tool, **args):
            out = super().__call__(tool, **args)
            if tool == "get_territory_totals":
                out["data"]["territories"]["count"] += 1
            return out
    assert a1(Bad())[0] == WRONG

"""The partner dashboard tool (PRT001): what it keeps, drops and adds, and the questions a partner would ask it.

The questions use the same method as the other partner question checks: the real tool runs against a fake backend, the true
answer is worked out with plain Python from the data, and the two are compared (VALID / PARTIAL / GAP / WRONG).
"""
import json
from unittest import mock

import httpx
import pytest

from tests.fixtures.partner import dashboard as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

D = F.DASHBOARD
VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"


def run(args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY), mock.patch.object(order_metrics, "_now", return_value=F.NOW):
        return json.loads(invoke("get_dashboard_overview", args or {}, handler, CTX).content)


def test_the_window_controls_reach_the_backend_under_the_backend_names():
    seen = []
    run({"range": "last_month", "group_by": "week", "indent_limit": 10}, lambda r: (seen.append(r), F.backend(r))[1])
    q = seen[-1].url.params
    assert (q["range"], q["group_by"], q["indent_limit"]) == ("last_month", "week", "10")
    run({"date_from": "2026-11-01", "date_to": "2026-11-15", "trend_period": 90}, lambda r: (seen.append(r), F.backend(r))[1])
    q = seen[-1].url.params
    assert (q["from_date"], q["to_date"], q["period"]) == ("2026-11-01", "2026-11-15", "90")


def test_it_keeps_the_flat_figures_and_drops_the_raw_payload_and_ids():
    out = run()
    d = out["data"]
    assert set(d) == {"network", "revenue_by_period", "trend", "trend_totals", "window", "stock", "pending_indents_summary", "pending_indents_list"}
    assert "ind-1" not in json.dumps(out) and "stat_cards" not in d and "pending_indents" not in d


def test_network_revenue_and_stock_figures():
    d = run()["data"]
    assert d["network"] == {"dealers": 20, "dealers_change_pct": 5.0, "sub_dealers": 30, "sub_dealers_change_pct": None, "retailers": 50,
                            "retailers_change_pct": 10.0, "total": 100.0}
    assert d["revenue_by_period"]["month"] == {"value": 300000, "change_pct": 12.5, "compared_with": "vs last month"}
    assert d["stock"] == {"total_skus": 40, "healthy": 30, "low_stock": 6, "out_of_stock": 4, "healthy_pct": 75.0, "at_risk_pct": 25.0}


def test_trend_totals_and_pending_indents():
    d = run()["data"]
    assert d["trend_totals"] == {"sales_value": 40000.0, "orders": 5, "avg_order_value": 8000.0, "buckets": 3, "empty_buckets": 1,
                                 "best_bucket": {"bucket": "2026-11-30", "sales_value": 30000}}
    assert d["window"] == {"from_date": "2026-11-29", "to_date": "2026-12-01", "group_by": "day", "group_by_options": ["day", "week"]}
    assert d["pending_indents_summary"] == {"total_pending": 7, "shown": 2, "value_shown": 55000.5, "oldest_shown_days": 5}
    assert d["pending_indents_list"][0] == {"request_id": "REQ-001", "dealer": "Green Agro", "requested_date": "2026-11-26T08:00:00", "products": 12,
                                            "estimated_value": 40000, "days_waiting": 5}


def test_it_tolerates_an_empty_or_odd_payload():
    for body in ({"data": []}, {"data": {}}, {"data": None}):
        out = run(handler=lambda r, b=body: httpx.Response(200, json=b))
        assert out["ok"] is True or out["ok"] is False                    # never raises


def test_an_empty_dashboard_has_no_ratios_to_divide():
    empty = {"stat_cards": {}, "revenue": {}, "sales_order_trend": [], "stock_health": {"total_skus": 0, "buckets": {}}, "pending_indents": {"total": 0, "items": []}}
    d = run(handler=lambda r: httpx.Response(200, json={"data": empty}))["data"]
    assert d["trend_totals"]["avg_order_value"] is None and d["stock"]["healthy_pct"] is None and d["pending_indents_summary"]["oldest_shown_days"] is None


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

    def __call__(self, **args):
        self.calls.append("get_dashboard_overview")
        return run(args)["data"]


ok = lambda cond, good, detail="": (VALID, good) if cond else (WRONG, detail)


@question("Q1", "How many dealers do I have?", VALID)
def q1(ask):
    return ok(ask()["network"]["dealers"] == D["stat_cards"]["dealers"]["value"], "20")


@question("Q2", "How many sub-dealers and retailers?", VALID)
def q2(ask):
    n = ask()["network"]
    return ok((n["sub_dealers"], n["retailers"]) == (30, 50), "30 and 50", n)


@question("Q3", "How big is my whole network?", VALID)
def q3(ask):
    return ok(ask()["network"]["total"] == sum(c["value"] for c in D["stat_cards"].values()), "100")


@question("Q4", "Is my dealer count growing?", VALID)
def q4(ask):
    return ok(ask()["network"]["dealers_change_pct"] == 5.0, "up 5%")


@question("Q5", "What is my revenue this month and how does it compare?", VALID)
def q5(ask):
    m = ask()["revenue_by_period"]["month"]
    return ok((m["value"], m["change_pct"]) == (300000, 12.5), "300000, up 12.5% vs last month", m)


@question("Q6", "How much did I sell today?", VALID)
def q6(ask):
    m = ask()["revenue_by_period"]["day"]
    return ok((m["value"], m["change_pct"]) == (10000, -20.0), "10000, down 20% vs yesterday", m)


@question("Q7", "What is my total revenue this year?", VALID)
def q7(ask):
    return ok(ask()["revenue_by_period"]["year"]["value"] == 3000000, "3000000")


@question("Q8", "How many orders did I get over the last three days?", VALID)
def q8(ask):
    return ok(ask()["trend_totals"]["orders"] == sum(t["order_volume"] for t in D["sales_order_trend"]), "5")


@question("Q9", "What is my average order value in this window?", VALID)
def q9(ask):
    t = ask()["trend_totals"]
    want = round(sum(x["sales_value"] for x in D["sales_order_trend"]) / sum(x["order_volume"] for x in D["sales_order_trend"]), 2)
    return ok(t["avg_order_value"] == want, str(want), t)


@question("Q10", "Which was my best selling day?", VALID)
def q10(ask):
    b = ask()["trend_totals"]["best_bucket"]
    best = max(D["sales_order_trend"], key=lambda t: t["sales_value"])
    return ok((b["bucket"], b["sales_value"]) == (best["bucket"], best["sales_value"]), best["bucket"], b)


@question("Q11", "How many days had no orders?", VALID)
def q11(ask):
    return ok(ask()["trend_totals"]["empty_buckets"] == sum(not t["order_volume"] for t in D["sales_order_trend"]), "1")


@question("Q12", "How many products are out of stock or low?", VALID)
def q12(ask):
    s = ask()["stock"]
    return ok((s["low_stock"], s["out_of_stock"]) == (6, 4), "6 low, 4 out", s)


@question("Q13", "What share of my SKUs is healthy?", VALID)
def q13(ask):
    return ok(ask()["stock"]["healthy_pct"] == round(100 * 30 / 40, 1), "75%")


@question("Q14", "How many indents are waiting for my approval?", VALID)
def q14(ask):
    return ok(ask()["pending_indents_summary"]["total_pending"] == D["pending_indents"]["total"], "7")


@question("Q15", "Which dealers have indents pending and for how long?", PARTIAL)
def q15(ask):
    d = ask(indent_limit=50)
    got = {i["dealer"]: i["days_waiting"] for i in d["pending_indents_list"]}
    return (PARTIAL, "names and days waiting for the indents the dashboard returns (up to 50); the total pending can be larger. Use list_dealer_indents for all") if got == {"Green Agro": 5, "Kisan Mart": 1} else (WRONG, got)


@question("Q16", "Show last month's dashboard.", VALID)
def q16(ask):
    seen = []
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        invoke("get_dashboard_overview", {"range": "last_month"}, lambda r: (seen.append(r), F.backend(r))[1], CTX)
    return ok(seen[-1].url.params["range"] == "last_month", "the window is sent to the backend")


@question("Q17", "Which dealer bought the most this month?", GAP)
def q17(ask):
    ask()
    return GAP, "the dashboard has no per-dealer sales; use the order totals tool"


@question("Q18", "What is my profit?", GAP)
def q18(ask):
    ask()
    return GAP, "the dashboard has revenue only, no cost or profit"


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
    assert len(ids) == len(set(ids)) == 18

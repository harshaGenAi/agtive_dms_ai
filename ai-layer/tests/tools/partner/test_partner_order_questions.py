"""Ask the partner order tools the questions a partner would ask, and check each answer against the data.

For every question the real tool runs against a fake backend (tests/partner_orders_fixture.py). The answer a
reader would take from the tool output is compared with the truth, worked out straight from the data with plain
Python. Each question ends as one of:

  VALID    the tool output answers it, and the answer matches the truth
  PARTIAL  it can be answered, but only for part of the question, with caveats, or with arithmetic left to the model
  GAP      the tools cannot answer it
  WRONG    the tool output gives an answer that does not match the truth (a bug; the test fails)

Run `python -m tests.test_partner_order_questions` to write the report under tasks/2026-11-30/.
Limits: this runs against made-up data and a fake backend, not the live system, and the model's own wording is not tested.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import pytest

from tests.fixtures.partner.orders import AUDIT, BY_NUMBER, NOW, ORDERS, PRICE, TODAY, backend
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics
from tools.partner.orders import totals as order_totals

FINISHED = {"Delivered", "Collected", "Order Closed", "CANCELLED"}
VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []


def question(qid: str, text: str, expected: str):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    """Runs tools against the fake backend, the way the chat does."""

    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        # totals.py imported _today by name, so it needs its own patch (without it the answer depends on the real date)
        with mock.patch.object(order_metrics, "_today", return_value=TODAY), \
                mock.patch.object(order_totals, "_today", return_value=TODAY), \
                mock.patch.object(order_metrics, "_now", return_value=NOW):
            return json.loads(invoke(tool, args, backend, CTX).content)


# --- the truth, worked out from the data without using any tool code ---------------------------
def nums(rows) -> list[str]:
    return sorted(r["order_number"] for r in rows)


def where(pred) -> list[dict]:
    return [o for o in ORDERS if pred(o)]


def placed(o) -> date:
    return date.fromisoformat(o["created_at"][:10])


def delivered_day(o):
    stamp = (o.get("delivery_details") or {}).get("delivered_at")
    return date.fromisoformat(stamp[:10]) if stamp else None


def is_open(o) -> bool:
    return o["order_status"] not in FINISHED


def expected(o) -> date:
    return date.fromisoformat(o["expected_delivery_date"])


def total(out: dict):
    return out["note"]["rows_total"]


def rows(out: dict) -> list[dict]:
    return out["data"]


def net(orders) -> float:
    return round(sum(o["net_amount"] for o in orders), 2)


NOV = ("2026-11-01", "2026-11-30")


# =================================== A. counts and status ======================================
@question("A1", "How many orders do I have in total?", VALID)
def a1(ask):
    s = ask("get_order_summary")["data"]
    return (VALID, f"total {s['total']}") if s["total"] == len(ORDERS) else (WRONG, s["total"])


@question("A2", "How many orders are in each status?", VALID)
def a2(ask):
    s = ask("get_order_summary")["data"]
    truth = Counter(o["order_status"] for o in ORDERS)
    seven = {"sales_order": "Sales Order Created", "invoice": "Invoice", "dispatch": "Dispatched", "in_transit": "In Transit",
             "delivered": "Delivered", "order_closed": "Order Closed", "collected": "Collected"}
    if any(s[k] != truth[v] for k, v in seven.items()):
        return WRONG, "a status count differs"
    split = {st: total(ask("list_orders", status=st, limit=1)) for st in ("APPROVED", "Ready for Pickup", "CANCELLED")}
    if s["approved_ready_or_cancelled"] != sum(split.values()) or any(split[k] != truth[k] for k in split):
        return WRONG, f"remainder {s['approved_ready_or_cancelled']} vs {split}"
    return VALID, f"7 counts from the summary, the other 3 from list_orders totals {split}"


@question("A3", "What is the total value of all my orders?", VALID)
def a3(ask):
    v = ask("get_order_summary")["data"]["total_value"]
    return (VALID, f"{v}") if v == net(ORDERS) else (WRONG, f"{v} vs {net(ORDERS)}")


@question("A4", "How many orders are pending my approval?", VALID)
def a4(ask):
    n = ask("get_order_summary")["data"]["pending_approval"]
    t = len(where(lambda o: o["order_status"] == "Sales Order Created"))
    return (VALID, f"{n}") if n == t else (WRONG, f"{n} vs {t}")


@question("A5", "How many orders are open (not delivered or closed)?", VALID)
def a5(ask):
    n = total(ask("list_orders", status="processing", limit=1))
    t = len(where(is_open))
    return (VALID, f"{n}, from list_orders status=processing") if n == t else (WRONG, f"{n} vs {t}")


@question("A6", "How many orders were cancelled, and what share of all orders is that?", VALID)
def a6(ask):
    s = ask("get_order_summary")["data"]
    t = len(where(lambda o: o["order_status"] == "CANCELLED"))
    if s["cancelled"] != t or s["cancel_rate_pct"] != round(t * 100 / len(ORDERS), 1):
        return WRONG, f"{s['cancelled']} / {s['cancel_rate_pct']} vs {t}"
    return VALID, f"{t} cancelled, {s['cancel_rate_pct']}% of all orders, both ready-made in the summary"


@question("A7", "How many orders came in today, in the last 7 days, this month?", VALID)
def a7(ask):
    for label, (a, b) in {"today": (TODAY, TODAY), "week": (TODAY - timedelta(days=6), TODAY), "month": (date(2026, 11, 1), TODAY)}.items():
        n = total(ask("list_orders", date_from=str(a), date_to=str(b), limit=1))
        t = len(where(lambda o: a <= placed(o) <= b))
        if n != t:
            return WRONG, f"{label}: {n} vs {t}"
    return VALID, "counts from list_orders totals"


@question("A8", "How many high-priority orders are pending?", VALID)
def a8(ask):
    n = total(ask("list_orders", priority="High", status="processing", limit=1))
    t = len(where(lambda o: o["priority"] == "High" and is_open(o)))
    return (VALID, f"{n}") if n == t else (WRONG, f"{n} vs {t}")


# =================================== B. finding orders =========================================
def same_set(out, truth) -> bool:
    return nums(rows(out)) == nums(truth) and total(out) == len(truth)


@question("B1", "Show me order SO-004. What is in it?", VALID)
def b1(ask):
    d = ask("get_order", order_id=BY_NUMBER["SO-004"]["order_id"])["data"]
    ok = d["order_number"] == "SO-004" and d["order_status"] == "Invoice" and [i["product_name"] for i in d["items"]] == ["Urea", "DAP"]
    return (VALID, "number, status and lines") if ok else (WRONG, d.get("order_number"))


@question("B2", "Show orders for dealer Green Agro.", VALID)
def b2(ask):
    t = where(lambda o: o["dealer_name"] == "Green Agro")
    by_name, by_id = ask("list_orders", search="Green Agro", limit=100), ask("list_orders", dealer_id="d1", limit=100)
    return (VALID, f"{len(t)} orders, by name or by id") if same_set(by_name, t) and same_set(by_id, t) else (WRONG, nums(rows(by_name)))


@question("B3", "Show orders that are dispatched.", VALID)
def b3(ask):
    t = where(lambda o: o["order_status"] == "Dispatched")
    return (VALID, f"{nums(t)}") if same_set(ask("list_orders", status="Dispatched", limit=100), t) else (WRONG, "")


@question("B4", "Show orders in the North territory.", VALID)
def b4(ask):
    t = where(lambda o: o["territory"] == "North")
    return (VALID, f"{len(t)} orders") if same_set(ask("list_orders", territory="North", limit=100), t) else (WRONG, "")


@question("B5", "Show orders from the last 7 days / last 30 days.", VALID)
def b5(ask):
    for days in (7, 30):
        a = TODAY - timedelta(days=days - 1)
        t = where(lambda o: a <= placed(o) <= TODAY)
        if not same_set(ask("list_orders", date_from=str(a), date_to=str(TODAY), limit=100), t):
            return WRONG, f"{days} days"
    return VALID, "both windows match"


@question("B6", "Show my three biggest orders.", VALID)
def b6(ask):
    got = [r["order_number"] for r in rows(ask("list_orders", sort_by="net_amount", sort_dir="desc", limit=3))]
    t = [o["order_number"] for o in sorted(ORDERS, key=lambda o: -o["net_amount"])[:3]]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("B7", "Which orders contain the product Urea?", VALID)
def b7(ask):
    t = where(lambda o: any(i["product_name"] == "Urea" for i in o["items"]))
    out = ask("list_orders", product="Urea", limit=100)
    if not same_set(out, t):
        return WRONG, f"{nums(rows(out))} vs {nums(t)}"
    return VALID, f"{len(t)} orders, read by the tool across all pages ({out['note']['scan']['orders_read']} orders scanned)"


@question("B8", "Which orders are from farmers?", VALID)
def b8(ask):
    t = where(lambda o: o["requester_type"] == "FARMER")
    return (VALID, f"{nums(t)}") if same_set(ask("list_orders", requester_type="FARMER", limit=100), t) else (WRONG, "")


@question("B9", "Which orders came from an indent, and which indent?", VALID)
def b9(ask):
    got = {r["order_number"]: r["source_indent_id"] for r in rows(ask("list_orders", limit=100)) if r.get("source_indent_id")}
    t = {o["order_number"]: o["source_indent_id"] for o in ORDERS if o["source_indent_id"]}
    return (VALID, f"{len(t)} orders with an indent") if got == t else (WRONG, f"{got} vs {t}")


@question("B10", "Which orders are waiting for customer pickup?", VALID)
def b10(ask):
    t = where(lambda o: o["order_status"] == "Ready for Pickup")
    return (VALID, f"{nums(t)}") if same_set(ask("list_orders", status="Ready for Pickup", limit=100), t) else (WRONG, "")


@question("B11", "Show orders on credit payment terms.", VALID)
def b11(ask):
    t = where(lambda o: o["payment_terms"] == "Credit")
    out = ask("list_orders", payment_terms="Credit", limit=100)
    return (VALID, f"{len(t)} orders, filtered by the tool") if same_set(out, t) else (WRONG, f"{nums(rows(out))} vs {nums(t)}")


# =================================== C. tracking and delivery ==================================
@question("C1", "Where is order SO-006 right now?", VALID)
def c1(ask):
    d = ask("get_order_tracking", order_id=BY_NUMBER["SO-006"]["order_id"])["data"]
    ok = d["order_status"] == "In Transit" and d["current_label"] == "Out for Delivery" and d["days_in_current_status"] == 7.1
    return (VALID, f"{d['current_label']} for {d['days_in_current_status']} days") if ok else (WRONG, d)


@question("C2", "What happened to order SO-005, step by step, and when?", VALID)
def c2(ask):
    d = ask("get_order_tracking", order_id=BY_NUMBER["SO-005"]["order_id"])["data"]
    got = [(h["status"], h["timestamp"][:10]) for h in d["status_history"]]
    t = [(h["status"], h["timestamp"][:10]) for h in BY_NUMBER["SO-005"]["status_history"]]
    return (VALID, f"{len(t)} steps") if got == t else (WRONG, f"{got} vs {t}")


@question("C3", "When will order SO-006 be delivered?", VALID)
def c3(ask):
    d = ask("get_order", order_id=BY_NUMBER["SO-006"]["order_id"])["data"]
    return (VALID, d["expected_delivery_date"]) if d["expected_delivery_date"] == "2026-12-02" else (WRONG, d["expected_delivery_date"])


@question("C4", "Which orders are overdue?", VALID)
def c4(ask):
    out = ask("list_orders", status="processing", limit=100)
    got = nums(r for r in rows(out) if r["is_overdue"])
    t = nums(where(lambda o: is_open(o) and expected(o) < TODAY))
    ok = got == t and out["note"]["page_totals"]["overdue"] == len(t)
    return (VALID, f"{t}") if ok else (WRONG, f"{got} vs {t}")


@question("C5", "How many days late is each delayed order?", VALID)
def c5(ask):
    got = {r["order_number"]: r["days_late"] for r in rows(ask("list_orders", status="processing", limit=100)) if r["is_overdue"]}
    t = {o["order_number"]: (TODAY - expected(o)).days for o in ORDERS if is_open(o) and expected(o) < TODAY}
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("C6", "How long does an order take on average, placed to delivered?", VALID)
def c6(ask):
    spans = [(delivered_day(o) - placed(o)).days for o in ORDERS if delivered_day(o)]
    t = round(sum(spans) / len(spans), 1)
    got = ask("list_order_history", limit=100)["note"]["page_totals"]["avg_days_to_deliver"]
    return (VALID, f"{got} days over {len(spans)} orders") if got == t else (WRONG, f"{got} vs {t}")


def days_in_status(o) -> float:
    last = o["status_history"][-1]["timestamp"]
    return round((NOW - datetime.fromisoformat(last)).total_seconds() / 86400, 1)


@question("C7", "Which orders have been stuck in one status for more than 5 days?", VALID)
def c7(ask):
    out = ask("list_stuck_orders", min_days=5)
    got = [(r["order_number"], r["days_in_current_status"]) for r in rows(out)]
    t = sorted(((o["order_number"], days_in_status(o)) for o in ORDERS if is_open(o) and days_in_status(o) >= 5), key=lambda x: -x[1])
    return (VALID, f"{got}, exact days from each order's status history") if got == t else (WRONG, f"{got} vs {t}")


@question("C8", "Which orders were delivered in November?", VALID)
def c8(ask):
    t = nums(where(lambda o: delivered_day(o) and delivered_day(o).month == 11))
    out = ask("list_order_history", delivered_from=NOV[0], delivered_to=NOV[1], limit=100)
    if nums(rows(out)) != t or total(out) != len(t):
        return WRONG, f"{nums(rows(out))} vs {t}"
    return VALID, f"{t}, filtered on the delivery day (the placed-date filter would have missed SO-008, placed in October)"


@question("C9", "What is my on-time delivery rate?", VALID)
def c9(ask):
    judged = [o for o in ORDERS if delivered_day(o)]
    t = round(sum(delivered_day(o) <= expected(o) for o in judged) * 100 / len(judged), 1)
    got = ask("list_order_history", limit=100)["note"]["page_totals"]["on_time_pct"]
    return (VALID, f"{got}% of {len(judged)} delivered orders") if got == t else (WRONG, f"{got} vs {t}")


@question("C10", "Which orders are in transit today?", VALID)
def c10(ask):
    t = where(lambda o: o["order_status"] == "In Transit")
    return (VALID, f"{nums(t)}") if same_set(ask("list_orders", status="In Transit", limit=100), t) else (WRONG, "")


@question("C11", "Which uncollected orders have been waiting for pickup the longest?", VALID)
def c11(ask):
    out = ask("list_stuck_orders", status="Ready for Pickup")
    got = [(r["order_number"], r["days_in_current_status"]) for r in rows(out)]
    t = [(o["order_number"], days_in_status(o)) for o in ORDERS if o["order_status"] == "Ready for Pickup"]
    return (VALID, f"{got}, exact") if got == t else (WRONG, f"{got} vs {t}")


# =================================== D. money and amounts ======================================
@question("D1", "What is the amount of order SO-008 (gross, discount, tax, net)?", VALID)
def d1(ask):
    d, o = ask("get_order", order_id=BY_NUMBER["SO-008"]["order_id"])["data"], BY_NUMBER["SO-008"]
    ok = all(d[k] == o[k] for k in ("total_amount", "discount_amount", "tax_amount", "net_amount"))
    return (VALID, f"net {d['net_amount']}") if ok else (WRONG, d)


def totals(ask, **args) -> dict:
    return ask("get_order_totals", **args)["data"]


def sold(start, end, dealer=None):
    return [o for o in ORDERS if start <= placed(o) <= end and o["order_status"] != "CANCELLED" and (not dealer or o["dealer_id"] == dealer)]


NOV_START, NOV_END = date(2026, 11, 1), date(2026, 11, 30)


@question("D2", "How much did I sell this month?", VALID)
def d2(ask):
    got = totals(ask, date_from=NOV[0], date_to=NOV[1])["sales"]
    t = sold(NOV_START, NOV_END)
    ok = got["net_amount"] == net(t) and got["orders"] == len(t)
    return (VALID, f"{got['net_amount']} over {got['orders']} orders, cancelled orders left out ({got['cancelled_orders']} cancelled, {got['cancelled_net_amount']})") if ok else (WRONG, f"{got} vs {net(t)}")


@question("D3", "What is my average order value?", VALID)
def d3(ask):
    s = ask("get_order_summary")["data"]
    every = [o for o in ORDERS if o["order_status"] != "CANCELLED"]
    t = round(net(every) / len(every), 2)
    t2 = totals(ask)["sales"]["avg_order_value"]
    return (VALID, f"{t}, without cancelled orders (the backend's own figure includes them)") if s["avg_sales_order_value"] == t == t2 else (WRONG, f"{s['avg_sales_order_value']} / {t2} vs {t}")


@question("D4", "How much discount did I give, and which orders had the most?", VALID)
def d4(ask):
    got = totals(ask)["sales"]["discount"]
    top = [r["order_number"] for r in rows(ask("list_orders", sort_by="discount_amount", sort_dir="desc", limit=2))]
    every = [o for o in ORDERS if o["order_status"] != "CANCELLED"]
    t = round(sum(o["total_discount"] for o in every), 2)
    ranked = [o["order_number"] for o in sorted(ORDERS, key=lambda o: -o["total_discount"])[:2]]
    return (VALID, f"{got} in total; most discount on {top}") if got == t and top == ranked else (WRONG, f"{got} vs {t}; {top} vs {ranked}")


@question("D5", "How much tax is on my orders this month?", VALID)
def d5(ask):
    got = totals(ask, date_from=NOV[0], date_to=NOV[1])["sales"]["tax"]
    t = round(sum(o["tax_amount"] for o in sold(NOV_START, NOV_END)), 2)
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("D6", "How much did coupon and points discounts cost me?", VALID)
def d6(ask):
    s = totals(ask)["sales"]
    return (VALID, f"coupons {s['coupon_discount']}, points {s['points_discount']}") if s["coupon_discount"] == 0 and s["points_discount"] == 0 else (WRONG, s)


@question("D7", "What are my sales by month (trend)?", VALID)
def d7(ask):
    got = {m["month"]: (m["orders"], m["net_amount"]) for m in totals(ask)["by_month"]}
    t = {}
    for o in sold(date(2000, 1, 1), date(2100, 1, 1)):
        orders_n, value = t.get(placed(o).strftime("%Y-%m"), (0, 0.0))
        t[placed(o).strftime("%Y-%m")] = (orders_n + 1, round(value + o["net_amount"], 2))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("D8", "How does this month compare with last month?", VALID)
def d8(ask):
    d = totals(ask, date_from=NOV[0], date_to=NOV[1], compare_from="2026-10-01", compare_to="2026-10-31")["compare"]
    now, before = sold(NOV_START, NOV_END), sold(date(2026, 10, 1), date(2026, 10, 31))
    t_orders = round((len(now) - len(before)) * 100 / len(before), 1)
    t_value = round((net(now) - net(before)) * 100 / net(before), 1)
    ok = d["orders"]["change_pct"] == t_orders and d["net_amount"]["change_pct"] == t_value and d["orders"]["before"] == len(before)
    return (VALID, f"orders {t_orders}%, value {t_value}% against calendar October") if ok else (WRONG, d)


# =================================== E. products ===============================================
def window_orders(start=date(2026, 11, 1), end=TODAY, dealer=None, cancelled=True):
    return [o for o in ORDERS if start <= placed(o) <= end and (cancelled or o["order_status"] != "CANCELLED")
            and (not dealer or o["dealer_id"] == dealer)]


def qty(orders, name) -> float:
    return float(sum(i["ordered_qty"] for o in orders for i in o["items"] if i["product_name"] == name))


@question("E1", "Which products sell the most?", VALID)
def e1(ask):
    got = [p["product_name"] for p in ask("get_order_analytics", date_from=NOV[0], date_to=NOV[1])["data"]["top_ordered_products"]]
    ranked = lambda cancelled: [n for n, _ in sorted(((n, qty(window_orders(cancelled=cancelled), n)) for n in ("Urea", "DAP", "Zinc")), key=lambda kv: -kv[1])]
    return (VALID, f"{got}; units include cancelled orders") if got == ranked(False) == ranked(True) else (WRONG, f"{got} vs {ranked(False)}")


# --- products ----------------------------------------------------------------------------------
def line_qty(orders, name) -> float:
    return qty(orders, name)


@question("E2", "How many units of Urea were ordered this month?", VALID)
def e2(ask):
    match = totals(ask, date_from=NOV[0], date_to=NOV[1], product="Urea")["by_product"]["matching"]
    t = qty(sold(NOV_START, NOV_END), "Urea")
    return (VALID, f"{match[0]['quantity']} units, cancelled orders left out") if len(match) == 1 and match[0]["quantity"] == t else (WRONG, f"{match} vs {t}")


@question("E3", "Which products are ordered but not yet delivered?", VALID)
def e3(ask):
    got = {p["product"]: p["quantity"] for p in totals(ask, status="processing")["by_product"]["top_by_quantity"]}
    open_orders = where(is_open)
    t = {n: qty(open_orders, n) for n in PRICE if qty(open_orders, n)}
    return (VALID, f"{got}, from the open orders") if got == t else (WRONG, f"{got} vs {t}")


@question("E4", "What is the revenue per product?", VALID)
def e4(ask):
    got = {p["product"]: p["amount"] for p in totals(ask, date_from=NOV[0], date_to=NOV[1])["by_product"]["top_by_quantity"]}
    orders = sold(NOV_START, NOV_END)
    t = {n: sum(i["amount"] for o in orders for i in o["items"] if i["product_name"] == n) for n in PRICE}
    return (VALID, f"{got}, cancelled orders left out") if got == t else (WRONG, f"{got} vs {t}")


@question("E5", "How much Urea did Green Agro order this month?", VALID)
def e5(ask):
    match = totals(ask, date_from=NOV[0], date_to=NOV[1], dealer_id="d1", product="Urea")["by_product"]["matching"]
    t = qty(sold(NOV_START, NOV_END, dealer="d1"), "Urea")
    return (VALID, f"{match[0]['quantity']} units, cancelled orders left out") if len(match) == 1 and match[0]["quantity"] == t else (WRONG, f"{match} vs {t}")


# =================================== F. dealers and customers ==================================
@question("F2", "How much has Green Agro ordered, and how many orders?", VALID)
def f2(ask):
    out = ask("list_orders", dealer_id="d1", limit=100)
    t = where(lambda o: o["dealer_id"] == "d1")
    ok = total(out) == len(t) and out["note"]["page_totals"]["net_amount"] == net(t)
    return (VALID, f"{len(t)} orders, {net(t)} (ready-made page total, valid while the dealer has 100 orders or fewer)") if ok else (WRONG, out["note"])


@question("F3", "Which dealers have not ordered in the last 30 days?", GAP)
def f3(ask):
    seen = {r["dealer_id"] for r in rows(ask("list_orders", limit=100))}
    return GAP, f"the order tools only see dealers that have orders ({len(seen)}); a dealer with no orders cannot be found without the dealer list (network tools)"


@question("F5", "Show Kisan Mart's order history.", VALID)
def f5(ask):
    t = where(lambda o: o["dealer_id"] == "d3" and o["order_status"] in ("Delivered", "Collected", "Order Closed"))
    return (VALID, f"{nums(t)}") if same_set(ask("list_order_history", dealer_id="d3", limit=100), t) else (WRONG, "")


@question("F7", "Find a customer for a manual order, and check whether a mobile is already an account.", VALID)
def f7(ask):
    found = ask("find_customers_for_order", search="Green")["data"]
    if [c["name"] for c in found] != ["Green Agro"] or not found[0]["can_order"] or not found[0]["in_dealer_network"]:
        return WRONG, found
    by_mobile = ask("find_customer_by_contact", mobile="+91 94444 44444")["data"]
    if by_mobile["name"] != "Ravi Patil" or by_mobile["in_dealer_network"] or "9444" in json.dumps(by_mobile):
        return WRONG, by_mobile
    taken = ask("find_customer_by_contact", mobile="9777777777")["data"]
    if taken["can_order"] or "name" in taken:
        return WRONG, taken
    if ask("find_customer_by_contact", mobile="9000000001")["data"] is not None:
        return WRONG, "an unknown number should be null"
    refused = ask("find_customers_for_order", search="a")
    if refused.get("ok") is not False and refused.get("data"):
        return WRONG, "a one-letter search should be refused"
    return VALID, "search by name, lookup by mobile in any format, a taken number without a name, an unknown number is null, a one-letter search is refused"


# --- dealers -----------------------------------------------------------------------------------
@question("F1", "Which dealers order the most?", VALID)
def f1(ask):
    d = totals(ask)["by_dealer"]
    sales = Counter(o["dealer_name"] for o in ORDERS if o["order_status"] != "CANCELLED")
    value = {}
    for o in ORDERS:
        if o["order_status"] != "CANCELLED":
            value[o["dealer_name"]] = round(value.get(o["dealer_name"], 0) + o["net_amount"], 2)
    top_value = sorted(value.items(), key=lambda kv: (-kv[1], kv[0]))
    ok = d["most_orders"] == {"dealer": sales.most_common(1)[0][0], "orders": sales.most_common(1)[0][1]} \
        and [(g["dealer"], g["net_amount"]) for g in d["top_by_value"]] == top_value
    return (VALID, f"most orders {d['most_orders']}; by value {top_value[:3]}") if ok else (WRONG, d)


@question("F4", "Which dealer has the most pending or delayed orders?", VALID)
def f4(ask):
    d = totals(ask)["by_dealer"]
    open_by = Counter(o["dealer_name"] for o in where(is_open))
    late_by = Counter(o["dealer_name"] for o in where(lambda o: is_open(o) and expected(o) < TODAY))
    ok = d["most_open"]["open"] == open_by.most_common(1)[0][1] and d["most_overdue"]["overdue"] == late_by.most_common(1)[0][1]
    return (VALID, f"most open {d['most_open']}, most overdue {d['most_overdue']}") if ok else (WRONG, d)


@question("F6", "Which dealer cancels the most?", VALID)
def f6(ask):
    d = totals(ask)["by_dealer"]["most_cancelled"]
    by = Counter(o["dealer_name"] for o in ORDERS if o["order_status"] == "CANCELLED")
    tied = {name for name, n in by.items() if n == max(by.values())}          # a tie may name any of them
    return (VALID, f"{d}") if d["dealer"] in tied and d["cancelled"] == max(by.values()) else (WRONG, f"{d} vs {by}")


# =================================== G. conversion and returns =================================
@question("G1", "How many indents turned into orders (conversion rate)?", GAP)
def g1(ask):
    d = ask("get_order_analytics", date_from=NOV[0], date_to=NOV[1])
    note = d["note"]["definitions"]["order_conversion_rate"]
    if "NOT indents" not in note:
        return WRONG, note
    return GAP, "no count of indents that became orders: order_conversion_rate is completed over total orders; only a value ratio (order_to_indent_pct) exists"


@question("G2", "Which indents have not become orders yet?", GAP)
def g2(ask):
    return GAP, "needs the indent tools and the source_indent_id of every order; the order tools do not list indents"


@question("G3", "How many orders had returns, and what is the return rate?", PARTIAL)
def g3(ask):
    s = ask("get_order_analytics", date_from=NOV[0], date_to=NOV[1])["data"]["summary"]
    if s["purchase_returns_count"] != 2 or s["purchase_returns_value"] != 1200.0:
        return WRONG, s
    return PARTIAL, "returns raised (2) and their value (1200) are right; returns are not linked to orders here, so 'orders with returns' and a per-order rate are not available"


@question("G4", "Which order or product has the most returns?", PARTIAL)
def g4(ask):
    top = ask("get_order_analytics", date_from=NOV[0], date_to=NOV[1])["data"]["purchase_returns"]
    if top[0]["product_name"] != "Zinc" or top[0]["quantity"] != 4.0:
        return WRONG, top
    return PARTIAL, "the most returned product (Zinc) is right; which order has the most returns is not available"


# =================================== I. audit and accountability ===============================
@question("I1", "Who cancelled order SO-012, and when?", PARTIAL)
def i1(ask):
    d = ask("get_order_tracking", order_id=BY_NUMBER["SO-012"]["order_id"])["data"]
    if not d["is_cancelled"] or d["cancel_reason"] != "Ordered by mistake" or "5a3c9d1e" in json.dumps(d):
        return WRONG, d
    return PARTIAL, "when (16 Nov) and why are right; who is not available: the history stores a user id, and the audit log never records a cancellation"


@question("I2", "Who approved and who dispatched order SO-005?", VALID)
def i2(ask):
    out = ask("list_order_audit_logs", limit=100)
    got = sorted((r["action"], r["performed_by"]) for r in rows(out) if r["order_number"] == "SO-005")
    t = sorted((a["action"], a["performed_by"]) for a in AUDIT if a["description"].endswith("SO-005"))
    return (VALID, f"{got}, found by order_number on the page (the log has no order filter)") if got == t else (WRONG, f"{got} vs {t}")


@question("I3", "What did Ravi do on 23 November?", VALID)
def i3(ask):
    got = sorted((r["order_number"], r["action"]) for r in rows(ask("list_order_audit_logs", date_from="2026-11-23", date_to="2026-11-23", limit=100))
                 if r["performed_by"] == "Ravi")
    t = sorted((a["description"].split("order ")[1].split()[0], a["action"]) for a in AUDIT if a["performed_by"] == "Ravi" and a["created_at"].startswith("2026-11-23"))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("I4", "How many orders were approved or cancelled in the last 7 days?", PARTIAL)
def i4(ask):
    a, b = str(TODAY - timedelta(days=6)), str(TODAY)
    approved = total(ask("list_order_audit_logs", action="APPROVE", date_from=a, date_to=b, limit=1))
    cancelled = total(ask("list_order_audit_logs", action="CANCEL", date_from=a, date_to=b, limit=1))
    real_cancelled = len([o for o in ORDERS if o["order_status"] == "CANCELLED" and (o["status_history"][-1]["timestamp"][:10] >= a)])
    t_approved = len([x for x in AUDIT if x["action"] == "APPROVE" and a <= x["created_at"][:10] <= b])
    if approved != t_approved:
        return WRONG, f"approved {approved} vs {t_approved}"
    if cancelled == real_cancelled:
        return VALID, f"approved {approved}, cancelled {cancelled}"
    return PARTIAL, f"approved ({approved}) is right; cancelled shows {cancelled} but {real_cancelled} order(s) were cancelled, because the audit log never records cancellations"


@question("I5", "Why was order SO-013 cancelled?", VALID)
def i5(ask):
    d = ask("get_order_tracking", order_id=BY_NUMBER["SO-013"]["order_id"])["data"]
    ok = d["is_cancelled"] and d["cancel_reason"] == "Auto-cancelled because expected delivery date expired"
    manual = ask("get_order_tracking", order_id=BY_NUMBER["SO-012"]["order_id"])["data"]["cancel_reason"] == "Ordered by mistake"
    return (VALID, "automatic and manual cancel reasons both come from get_order_tracking") if ok and manual else (WRONG, d["cancel_reason"])


# =================================== running ===================================================
def run_all() -> list[tuple[str, str, str, str, str, str]]:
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


def test_there_is_one_check_for_every_read_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 59


def write_report(path: Path) -> None:
    res = run_all()
    count = Counter(r[3] for r in res)
    lines = [
        "# Partner orders: question check (2026-11-30)", "",
        "Every order-management read question from the questions file (groups A to G and I, 59 questions) was asked of the real tools, "
        "running against a made-up partner order book and a fake backend (`ai-layer/tests/partner_orders_fixture.py`). "
        "The answer taken from the tool output was compared with the truth, worked out directly from the data. "
        "The checks are in `ai-layer/tests/test_partner_order_questions.py`.", "",
        "**Not covered by this check:** the live backend and real data, and the model's own wording of the answer. "
        "The invoice questions (group H), writes (J), exports (K) and guard rails (L) are outside it.", "",
        "- **VALID**: the tool output answers it and matches the truth.",
        "- **PARTIAL**: answerable only in part, with caveats, or with arithmetic left to the model.",
        "- **GAP**: the tools cannot answer it.", "",
        f"**Result: {len(res)} questions. {count[VALID]} valid, {count[PARTIAL]} partial, {count[GAP]} gap, {count[WRONG]} wrong.**", "",
        "| # | Question | Result | Tools used | Why |", "|---|---|---|---|---|",
    ]
    for qid, text, _want, verdict, detail, tools in res:
        lines.append(f"| {qid} | {text} | {verdict} | {tools} | {detail.replace('|', '/')} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[4] / "tasks" / "2026-11-30" / "partner-orders-question-check-2026-11-30.md"
    write_report(out)
    print(out)

"""The read questions of the partner order module (groups A to G and I of the questions file), as a partner would type
them, each with the facts a correct answer must contain, worked out from the partner's live data.

A question is a function of the Context returning (prompt, facts), or None when the live data has nothing to ask
about (no cancelled order, say): the question is then skipped, not failed. `facts=None` means there is no truth to
compare with, and the answer is only recorded.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable

from live_check import truth as T
from live_check.checks import Fact
from live_check.context import Context

STATUS_WORDS = {
    "Sales Order Created": ("sales order created", "request submitted", "awaiting approval", "pending approval", "new"),
    "APPROVED": ("approved",), "Invoice": ("invoice",), "Dispatched": ("dispatched", "packed", "dispatch"),
    "In Transit": ("in transit", "out for delivery"), "Ready for Pickup": ("ready for pickup", "pickup", "pick-up"),
    "Delivered": ("delivered",), "Collected": ("collected",), "Order Closed": ("closed", "completed"),
    "CANCELLED": ("cancelled", "canceled"),
}
Built = tuple[str, list[Fact] | None] | None


@dataclass
class Q:
    id: str
    text: str                        # what the question is, for the report
    build: Callable[[Context], Built]
    expect_tools: frozenset[str]
    must_admit: bool = False         # the tools cannot answer this fully: the answer must say so


QUESTIONS: list[Q] = []


def ask(qid: str, text: str, tools: tuple[str, ...] = (), admit: bool = False):
    def register(fn: Callable[[Context], Built]):
        QUESTIONS.append(Q(qid, text, fn, frozenset(tools), admit))
        return fn
    return register


# --- helpers -----------------------------------------------------------------------------------
def tol(value: float) -> float:
    return max(1.0, abs(value) * 0.005)           # prose rounds money ("about 96.5k")


def money(label: str, value: float, near: tuple[str, ...] = ()) -> Fact:
    return Fact.number(label, value, tol(value), near)


def date_texts(d: date) -> tuple[str, ...]:
    return (d.isoformat(), d.strftime("%d %b %Y"), d.strftime("%d %B %Y"), f"{d.day} {d:%b} {d.year}",
            f"{d.day} {d:%B} {d.year}", f"{d:%b} {d.day}, {d.year}", f"{d:%B} {d.day}, {d.year}",
            f"{d.day}/{d.month}/{d.year}", d.strftime("%d/%m/%Y"), d.strftime("%d-%m-%Y"))


def order_set(label: str, matching: list[dict], ctx: Context) -> list[Fact]:
    """The orders an answer must name (and no others); a long list is checked by its count instead."""
    if not matching:
        return [Fact.text(label, "no ", "none", "zero", "0 order", "not found", "don't have", "there are no")]
    if len(matching) <= 25:
        return [Fact.only(label, T.numbers_of(matching), ctx.universe)]
    return [Fact.number(f"{label} (count)", len(matching), near=("order",))]


def words(status: str) -> tuple[str, ...]:
    return STATUS_WORDS.get(status, (status.lower(),))


def placed_between(ctx: Context, start: date, end: date) -> list[dict]:
    return [o for o in ctx.orders if start <= T.placed(o) <= end]


def tracking_of(ctx: Context, order: dict) -> dict:
    return ctx.tracking.get(order["order_id"]) or {}


SUMMARY_OR_TOTALS = ("get_order_summary", "get_order_totals")


# =================================== A. counts and status ======================================
@ask("A1", "How many orders do I have in total?", SUMMARY_OR_TOTALS)
def a1(ctx):
    n = int(ctx.summary.get("total", len(ctx.orders))) if ctx.summary else len(ctx.orders)
    return "How many orders do I have in total?", [Fact.number("total orders (the order summary; the list's count is also accepted, B12)", n, also=(len(ctx.orders),))]


@ask("A2", "How many orders are in each status?", SUMMARY_OR_TOTALS + ("list_orders",))
def a2(ctx):
    counts = T.status_counts(ctx.orders)
    if ctx.summary:                      # the summary is what the tool reads
        names = {"sales_order": "Sales Order Created", "invoice": "Invoice", "dispatch": "Dispatched", "in_transit": "In Transit",
                 "delivered": "Delivered", "order_closed": "Order Closed", "collected": "Collected"}
        counts = {names[k]: int(ctx.summary.get(k) or 0) for k in names}
    return "How many orders are in each status?", [Fact.number(f"{s} count", n, near=words(s)) for s, n in counts.items() if n]


@ask("A3", "What is the total value of all my orders?", SUMMARY_OR_TOTALS)
def a3(ctx):
    listed = T.total_value(ctx.orders)
    v = float(ctx.summary["total_value"]) if ctx.summary.get("total_value") is not None else listed
    return "What is the total value of all my orders?", [
        Fact.number("total value (the order summary; the total of the listed orders is also accepted, B12)", v, tol(v), also=(listed,))]


@ask("A4", "How many orders are pending my approval?", SUMMARY_OR_TOTALS + ("list_orders",))
def a4(ctx):
    n = int(ctx.summary["sales_order"]) if ctx.summary.get("sales_order") is not None else len([o for o in ctx.orders if o["order_status"] == "Sales Order Created"])
    return "How many orders are waiting for my approval?", [Fact.number("pending approval", n)] if n else [Fact.text("none pending", "no ", "none", "zero", "0")]


@ask("A5", "How many orders are open (not delivered or closed)?", SUMMARY_OR_TOTALS + ("list_orders",))
def a5(ctx):
    listed = len([o for o in ctx.orders if T.is_open(o)])
    s = ctx.summary
    from_summary = (int(s["total"]) - sum(int(s.get(k) or 0) for k in ("delivered", "order_closed", "collected"))) if s else listed
    return "How many of my orders are still open, not delivered or closed yet?", [
        Fact.number("open orders (the list's count; the order summary's count is also accepted, they disagree: B12)", listed, also=(from_summary,))]


@ask("A6", "How many orders were cancelled, and what share is that?", SUMMARY_OR_TOTALS + ("list_orders",))
def a6(ctx):
    n = len([o for o in ctx.orders if T.is_cancelled(o)])
    rate = round(n * 100 / len(ctx.orders), 1) if ctx.orders else 0
    return "How many of my orders were cancelled, and what percentage of all orders is that?", [
        Fact.number("cancelled orders", n), Fact.number("cancel rate %", rate, 0.1)]


@ask("A7", "How many orders came in today, in the last 7 days, this month?", ("list_orders", "get_order_totals"))
def a7(ctx):
    t = ctx.today
    return "How many orders did I get today, in the last 7 days, and so far this month?", [
        Fact.number("today", len(placed_between(ctx, t, t)), near=("today",)),
        Fact.number("last 7 days", len(placed_between(ctx, t - timedelta(days=6), t)), near=("7 days", "week", "seven")),
        Fact.number("this month", len(placed_between(ctx, ctx.month_start, t)), near=("month",))]


@ask("A8", "How many high-priority orders are pending?", ("list_orders",))
def a8(ctx):
    n = len([o for o in ctx.orders if o.get("priority") == "High" and T.is_open(o)])
    return "How many high-priority orders are still pending?", [Fact.number("high-priority open orders", n)] if n else [Fact.text("none", "no ", "none", "zero", "0")]


# =================================== B. finding orders =========================================
@ask("B1", "Show me order X. What is in it?", ("get_order", "list_orders"))
def b1(ctx):
    o = ctx.picks["open_order"]
    if not o:
        return None
    facts = [Fact.text("order number", o["order_number"]), Fact.text("status", *words(o["order_status"]))]
    facts += [Fact.text(f"product {i['product_name']}", i["product_name"]) for i in (o.get("items") or [])[:4]]
    return f"Show me order {o['order_number']}. What is in it and what is its status?", facts


@ask("B2", "Show orders for a dealer.", ("list_orders",))
def b2(ctx):
    d = ctx.picks["dealer"]
    if not d:
        return None
    return f"Show me all orders for {d}.", order_set(f"orders of {d}", [o for o in ctx.orders if o.get("dealer_name") == d], ctx)


@ask("B3", "Show orders in a status.", ("list_orders",))
def b3(ctx):
    s = ctx.picks["open_status"]
    if not s:
        return None
    return f"Show me my orders that are {words(s)[0]}.", order_set(f"{s} orders", [o for o in ctx.orders if o["order_status"] == s], ctx)


@ask("B4", "Show orders for a territory.", ("list_orders",))
def b4(ctx):
    t = ctx.picks["territory"]
    if not t:
        return None
    return f"Show me the orders whose territory is: {t}", order_set(f"{t} orders", [o for o in ctx.orders if t.lower() in (o.get("territory") or "").lower()], ctx)


@ask("B5", "Show orders from the last 7 days.", ("list_orders",))
def b5(ctx):
    t = ctx.today
    wanted = placed_between(ctx, t - timedelta(days=6), t)
    edge = placed_between(ctx, t - timedelta(days=7), t - timedelta(days=7))           # a reader may count 7 days back, not 6
    return "Show me the orders placed in the last 7 days.", ([Fact.only("last 7 days", T.numbers_of(wanted), ctx.universe, T.numbers_of(edge))] if wanted
                                                              else order_set("last 7 days", wanted, ctx))


@ask("B6", "Show my three biggest orders.", ("list_orders",))
def b6(ctx):
    top = sorted(ctx.orders, key=lambda o: -T.money(o))[:3]
    return "Which are my three biggest orders by value?", [Fact.only("three biggest", T.numbers_of(top), ctx.universe)] if len(top) == 3 else None


@ask("B7", "Which orders contain a product?", ("list_orders",))
def b7(ctx):
    p = ctx.picks["product"]
    if not p:
        return None
    has = [o for o in ctx.orders if any(p.lower() in (i.get("product_name") or "").lower() for i in o.get("items") or [])]
    return f"Which of my orders contain {p}?", order_set(f"orders with {p} (part of the name, any case)", has, ctx)


@ask("B8", "Which orders are from farmers?", ("list_orders",))
def b8(ctx):
    m = [o for o in ctx.orders if o.get("requester_type") == "FARMER"]
    return ("Which of my orders were placed by farmers?", order_set("farmer orders", m, ctx)) if m else None


@ask("B9", "Which indent did an order come from?", ("get_order", "list_orders"))
def b9(ctx):
    o = ctx.picks["indent_order"]
    return (f"Which indent did order {o['order_number']} come from?", [Fact.text("indent id", o["source_indent_id"])]) if o else None


@ask("B10", "Which orders are waiting for pickup?", ("list_orders",))
def b10(ctx):
    m = [o for o in ctx.orders if o["order_status"] == "Ready for Pickup"]
    return ("Which orders are ready and waiting for the customer to pick up?", order_set("ready for pickup", m, ctx)) if m else None


@ask("B11", "Show orders on credit terms.", ("list_orders",))
def b11(ctx):
    m = [o for o in ctx.orders if "credit" in (o.get("payment_terms") or "").lower()]
    return ("Show me orders on credit payment terms.", order_set("credit-terms orders", m, ctx)) if m else None


# =================================== C. tracking and delivery ==================================
@ask("C1", "Where is order X right now?", ("get_order_tracking", "get_order", "list_orders"))
def c1(ctx):
    o = ctx.picks["open_order"]
    return (f"Where is order {o['order_number']} right now?", [Fact.text("current status", *words(o["order_status"]))]) if o else None


@ask("C2", "What happened to an order, step by step?", ("get_order_tracking",))
def c2(ctx):
    o = ctx.picks["delivered_order"]
    if not o:
        return None
    steps = [h["status"] for h in tracking_of(ctx, o).get("status_history") or []]
    return (f"Give me the step-by-step history of order {o['order_number']}.", [Fact.text(f"step {s}", *words(s)) for s in dict.fromkeys(steps)]) if steps else None


@ask("C3", "When will order X be delivered?", ("get_order", "get_order_tracking", "list_orders"))
def c3(ctx):
    o = ctx.picks["open_order"]
    return (f"When is order {o['order_number']} expected to be delivered?", [Fact.text("expected date", *date_texts(T.expected(o)))]) if o and T.expected(o) else None


@ask("C4", "Which orders are overdue?", ("list_orders", "get_order_totals", "list_stuck_orders"))
def c4(ctx):
    return "Which of my orders are overdue, past their expected delivery date?", order_set("overdue orders", [o for o in ctx.orders if T.is_overdue(o, ctx.today)], ctx)


@ask("C5", "How many days late is each delayed order?", ("list_orders",))
def c5(ctx):
    late = [o for o in ctx.orders if T.is_overdue(o, ctx.today)][:5]
    if not late:
        return None
    return "For my overdue orders, how many days late is each one?", [
        Fact.number(f"{o['order_number']} days late", (ctx.today - T.expected(o)).days, near=(o["order_number"],)) for o in late]


@ask("C6", "How long does an order take on average?", ("list_order_history", "get_order_totals"))
def c6(ctx):
    v = T.avg_days_to_deliver(ctx.orders)
    return ("On average, how many days does an order take from being placed to being delivered?", [Fact.number("average days", v, 0.15)]) if v is not None else None


@ask("C7", "Which orders have been stuck for more than 5 days?", ("list_stuck_orders",))
def c7(ctx):
    open_orders = [o for o in ctx.orders if T.is_open(o)]
    tracked = [o for o in open_orders if tracking_of(ctx, o)]
    if len(tracked) < len(open_orders):
        return None                                  # more open orders than were read: no exact truth
    stuck = [o for o in tracked if (T.days_in_status(tracking_of(ctx, o)) or 0) >= 5]
    return "Which orders have been stuck in the same status for more than 5 days?", order_set("stuck orders", stuck, ctx)


@ask("C8", "Which orders were delivered last month?", ("list_order_history",))
def c8(ctx):
    a, b = ctx.last_month
    m = [o for o in ctx.orders if T.delivered_on(o) and a <= T.delivered_on(o) <= b]
    return f"Which orders were delivered in {a:%B %Y}?", order_set("delivered last month", m, ctx)


@ask("C9", "What is my on-time delivery rate?", ("list_order_history", "get_order_totals"))
def c9(ctx):
    rate, n = T.on_time_rate(ctx.orders)
    return ("What is my on-time delivery rate?", [Fact.number("on-time %", rate, 0.6)]) if rate is not None else None


@ask("C10", "Which orders are in transit?", ("list_orders",))
def c10(ctx):
    m = [o for o in ctx.orders if o["order_status"] == "In Transit"]
    return ("Which orders are in transit right now?", order_set("in transit", m, ctx)) if m else None


@ask("C11", "Which order has waited longest for pickup?", ("list_stuck_orders",))
def c11(ctx):
    waiting = [o for o in ctx.orders if o["order_status"] == "Ready for Pickup" and tracking_of(ctx, o)]
    if not waiting:
        return None
    longest = max(waiting, key=lambda o: T.days_in_status(tracking_of(ctx, o)) or 0)
    return "Which order has been waiting for customer pickup the longest?", [Fact.text("longest waiting", longest["order_number"])]


# =================================== D. money and amounts ======================================
@ask("D1", "What is the amount of order X?", ("get_order", "list_orders"))
def d1(ctx):
    o = ctx.picks["delivered_order"] or ctx.picks["open_order"]
    if not o:
        return None
    return f"What is the amount of order {o['order_number']}: total, discount, tax and the final amount?", [
        money("net amount", T.money(o)), money("tax", T.money(o, "tax_amount"))] + ([money("discount", T.money(o, "total_discount"))] if T.money(o, "total_discount") else [])


@ask("D2", "How much did I sell this month?", ("get_order_totals",))
def d2(ctx):
    s = T.sales(ctx.orders, ctx.month_start, ctx.today)
    return "How much did I sell this month, not counting cancelled orders?", [money("sales this month", T.total_value(s))] if s else None


@ask("D3", "What is my average order value?", ("get_order_summary", "get_order_totals"))
def d3(ctx):
    v = T.avg_value(T.sales(ctx.orders))
    return ("What is my average order value, not counting cancelled orders?", [money("average order value", v)]) if v is not None else None


@ask("D4", "How much discount did I give?", ("get_order_totals",))
def d4(ctx):
    s = T.sales(ctx.orders)
    v = round(sum(T.money(o, "total_discount") for o in s), 2)
    return "How much discount have I given in total across my orders, not counting cancelled ones?", [money("discount", v)] if v else None


@ask("D5", "How much tax is on my orders this month?", ("get_order_totals",))
def d5(ctx):
    s = T.sales(ctx.orders, ctx.month_start, ctx.today)
    v = round(sum(T.money(o, "tax_amount") for o in s), 2)
    return "How much tax is on my orders placed this month, not counting cancelled ones?", [money("tax this month", v)] if v else None


@ask("D6", "How much did coupon and points discounts cost me?", ("get_order_totals",))
def d6(ctx):
    s = T.sales(ctx.orders)
    coupon, points = (round(sum(T.money(o, k) for o in s), 2) for k in ("coupon_discount", "points_discount"))
    facts = [money("coupon discount", coupon)] if coupon else [Fact.text("no coupon cost", "0", "no ", "none", "zero", "nil")]
    facts += [money("points discount", points)] if points else []
    return "How much have coupon and points discounts cost me in total?", facts


@ask("D7", "What are my sales by month?", ("get_order_totals",))
def d7(ctx):
    by: dict[str, float] = {}
    for o in T.sales(ctx.orders):
        by[T.placed(o).strftime("%Y-%m")] = by.get(T.placed(o).strftime("%Y-%m"), 0) + T.money(o)
    recent = sorted(by)[-3:]
    if not recent:
        return None
    month_words = lambda key: (date.fromisoformat(key + "-01").strftime("%B"), date.fromisoformat(key + "-01").strftime("%b"))
    return "Give me my sales by month.", [money(f"sales {k}", round(by[k], 2), near=month_words(k)) for k in recent]


@ask("D8", "How does this month compare with last month?", ("get_order_totals", "get_order_analytics"))
def d8(ctx):
    a, b = ctx.last_month
    now, before = T.sales(ctx.orders, ctx.month_start, ctx.today), T.sales(ctx.orders, a, b)
    if not before:
        return None
    return "How do my sales this month compare with last month: orders and value?", [
        Fact.number("orders this month", len(now)), Fact.number("orders last month", len(before)),
        Fact.number("change in orders %", round((len(now) - len(before)) * 100 / len(before), 1), 0.6)]


# =================================== E. products ===============================================
@ask("E1", "Which products sell the most?", ("get_order_totals", "get_order_analytics"))
def e1(ctx):
    top = sorted(T.product_totals(ctx.orders).items(), key=lambda kv: -kv[1]["quantity"])[:3]
    return ("Which products sell the most by quantity, across all my orders so far?", [Fact.text(f"top product {n}", n) for n, _ in top]) if top else None


@ask("E2", "How many units of a product were ordered this month?", ("get_order_totals",))
def e2(ctx):
    p = ctx.picks["product"]
    if not p:
        return None
    q = T.product_totals(T.sales(ctx.orders, ctx.month_start, ctx.today)).get(p, {}).get("quantity")
    return (f"How many units of {p} were ordered this month, not counting cancelled orders?", [Fact.number("units", q)]) if q else None


@ask("E3", "Which products are ordered but not yet delivered?", ("get_order_totals", "list_orders"))
def e3(ctx):
    open_orders = [o for o in ctx.orders if T.is_open(o)]
    top = sorted(T.product_totals(open_orders).items(), key=lambda kv: -kv[1]["quantity"])[:4]
    return ("Which products are in my open orders, ordered but not yet delivered?", [Fact.text(f"product {n}", n) for n, _ in top]) if top else None


@ask("E4", "What is the revenue per product?", ("get_order_totals",))
def e4(ctx):
    top = sorted(T.product_totals(ctx.orders).items(), key=lambda kv: -kv[1]["amount"])[:3]
    return ("What is the revenue per product, not counting cancelled orders?", [money(f"{n} revenue", v["amount"], near=(n,)) for n, v in top]) if top else None


@ask("E5", "How much of a product did a dealer order this month?", ("get_order_totals",))
def e5(ctx):
    p, d = ctx.picks["product"], ctx.picks["dealer"]
    if not (p and d):
        return None
    mine = [o for o in T.sales(ctx.orders, ctx.month_start, ctx.today) if o.get("dealer_name") == d]
    q = T.product_totals(mine).get(p, {}).get("quantity")
    return (f"How many units of {p} did {d} order this month, not counting cancelled orders?", [Fact.number("units", q)]) if q else None


# =================================== F. dealers and customers ==================================
@ask("F1", "Which dealers order the most?", ("get_order_totals",))
def f1(ctx):
    names, _ = T.top_dealer(ctx.orders, "orders")
    return ("Which dealer places the most orders with me?", [Fact.text("dealer with most orders", *names)]) if names else None


@ask("F2", "How much has a dealer ordered?", ("get_order_totals", "list_orders"))
def f2(ctx):
    d = ctx.picks["dealer"]
    if not d:
        return None
    mine = T.sales([o for o in ctx.orders if o.get("dealer_name") == d])
    return f"How many orders has {d} placed with me and what is their total value, not counting cancelled orders?", [
        Fact.number("orders", len(mine)), money("value", T.total_value(mine))]


@ask("F3", "Which dealers have not ordered in the last 30 days?", ("get_order_totals", "list_dealers"), admit=False)
def f3(ctx):
    return "Which of my dealers have not ordered in the last 30 days?", None


@ask("F4", "Which dealer has the most pending or delayed orders?", ("get_order_totals",))
def f4(ctx):
    names, n = T.top_dealer(ctx.orders, "open")
    return ("Which dealer has the most open orders with me?", [Fact.text("dealer with most open orders", *names)]) if names else None


@ask("F5", "Show a dealer's order history.", ("list_order_history",))
def f5(ctx):
    d = ctx.picks["dealer"]
    if not d:
        return None
    done = [o for o in ctx.orders if o.get("dealer_name") == d and o["order_status"] in T.COMPLETED]
    return f"Show me the completed order history of {d}.", order_set(f"{d} history", done, ctx)


@ask("F6", "Which dealer cancels the most?", ("get_order_totals", "list_orders"))
def f6(ctx):
    names, n = T.top_dealer(ctx.orders, "cancelled")
    return ("Which dealer has the most cancelled orders?", [Fact.text("dealer with most cancels", *names)]) if names else None


@ask("F7", "Find a customer for a manual order.", ("find_customers_for_order",))
def f7(ctx):
    d = ctx.picks["dealer"]
    return (f"Find the customer {d} so I can place an order for them.", [Fact.text("customer", d)]) if d else None


# =================================== G. conversion and returns =================================
@ask("G1", "How many indents turned into orders?", ("get_order_analytics",), admit=True)
def g1(ctx):
    return "How many indents turned into orders, what is the conversion rate?", None


@ask("G2", "Which indents have not become orders yet?", ("list_indents",))
def g2(ctx):
    return "Which of my indents have not turned into orders yet?", None


@ask("G3", "How many orders had returns, and what is the return rate?", ("get_order_analytics", "list_returns", "get_return_summary"))
def g3(ctx):
    return "How many returns were raised this month, and what is their value?", None


@ask("G4", "Which order or product has the most returns?", ("get_order_analytics", "list_returns", "get_return"))
def g4(ctx):
    return "Which product has been returned the most this month?", None


# =================================== I. audit and accountability ===============================
@ask("I1", "Who cancelled an order, and when?", ("get_order_tracking",), admit=True)
def i1(ctx):
    o = ctx.picks["cancelled_order"]
    return (f"Who cancelled order {o['order_number']}, and when?", None) if o else None


@ask("I2", "Who approved and dispatched an order?", ("list_order_audit_logs",))
def i2(ctx):
    for o in ctx.orders:
        rows = [a for a in ctx.audit if o["order_number"] in (a.get("description") or "")]
        names = sorted({T.person(a) for a in rows if T.person(a)})
        if names:
            return f"Who approved or dispatched order {o['order_number']}?", [Fact.text("a person who acted on it", *names)]
    return None


@ask("I3", "What did a person do on a day?", ("list_order_audit_logs", "list_audit_logs"))
def i3(ctx):
    if not ctx.audit:
        return None
    who = Counter(T.person(a) for a in ctx.audit if T.person(a)).most_common(1)[0][0]
    day = next(a["created_at"][:10] for a in ctx.audit if T.person(a) == who)
    acts = [a for a in ctx.audit if T.person(a) == who and a["created_at"][:10] == day]
    orders = sorted({m.group(0) for a in acts for m in [re.search(r"SO-\d{4}-\d+", a.get("description") or "", re.I)] if m})[:5]
    return (f"Which orders did {who} act on on {date.fromisoformat(day):%d %B %Y}, and what did they do?",
            [Fact.text(f"order {n}", n) for n in orders] or [Fact.text("their action", who)])


@ask("I4", "How many orders were approved or cancelled in the last 7 days?", ("list_order_audit_logs", "list_orders", "list_audit_logs", "get_order_analytics", "get_order_totals"))
def i4(ctx):
    start = (ctx.today - timedelta(days=6)).isoformat()
    approved = len([a for a in ctx.audit if a["action"] == "APPROVE" and a["created_at"][:10] >= start])
    return "How many orders were approved and how many were cancelled in the last 7 days?", [Fact.number("approved", approved, near=("approv",))]


@ask("I5", "Why was an order cancelled?", ("get_order_tracking",))
def i5(ctx):
    o = ctx.picks["cancelled_order"]
    if not o:
        return None
    note = next((h.get("note") or "" for h in reversed(tracking_of(ctx, o).get("status_history") or []) if h.get("status") == "CANCELLED"), "")
    reason = note.split(" — ", 1)[1].strip() if " — " in note else (note if note.startswith("Auto-") else "")
    return (f"Why was order {o['order_number']} cancelled?", [Fact.text("cancel reason", reason)]) if reason else None

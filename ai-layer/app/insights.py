"""Insight cards: a few deterministic observations worked out from the tool results of one answer.

`build_insights(results)` takes the parsed tool messages ({"tool", "ok", "data", "note"}) and returns at most
MAX_CARDS cards, strongest first. Every figure in a card is copied or divided from the tool output, never invented,
and a detector stays quiet when the base is too small (tiny numbers are noise). No names of people and no contacts:
only counts, amounts, months and percentages.
"""
from __future__ import annotations

from typing import Any, Callable

MAX_CARDS = 3
CHANGE_WARN_PCT = 20            # a drop or rise this big against the earlier period is worth a card
CHANGE_ALERT_PCT = 40
MIN_COUNT_BASE = 10             # orders, invoices or returns in the earlier period
MIN_AMOUNT_BASE = 10_000        # money in the earlier period
OVERDUE_SHARE_PCT = 20          # overdue as a share of open orders
OVERDUE_ALERT_PCT = 40
MIN_OPEN_ORDERS = 10
CONCENTRATION_PCT = 50          # one buyer's share of the total
CONCENTRATION_ALERT_PCT = 70
MIN_BUYERS = 3
PAST_DUE_SHARE_PCT = 30         # past due as a share of unpaid
PAST_DUE_ALERT_PCT = 60
MIN_UNPAID_INVOICES = 3
CANCEL_RATE_PCT = 10
MIN_ORDERS_FOR_RATE = 20
LOW_STOCK_MIN = 3               # alerts worth a card
STUCK_MIN = 3
STUCK_DAYS = 7

_RANK = {"alert": 0, "warning": 1, "info": 2}
# compare entries where a fall is bad, and where a rise is bad
_GOOD_UP = {"orders": "orders", "net_amount": "sales", "invoiced": "invoiced amount", "paid_in_cash": "cash collected",
            "order_value": "order value", "indents": "indents", "value": "value"}
_BAD_UP = {"cancelled_orders": "cancelled orders", "outstanding": "outstanding amount",
           "past_due_amount": "past-due amount", "returns": "returns"}
_AMOUNT_KEYS = {"net_amount", "invoiced", "paid_in_cash", "order_value", "outstanding", "past_due_amount", "value"}


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _pct(part: float, whole: float) -> float:
    return round(part * 100 / whole, 1)


def _card(severity: str, title: str, detail: str, figures: dict[str, Any], tool: str, score: float) -> dict[str, Any]:
    return {"type": "insight", "severity": severity, "title": title, "detail": detail, "figures": figures,
            "tool": tool, "_score": score}


# ---- detectors: each takes (tool, data, note) and returns a list of cards ------------------------------
def period_change(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    """A totals tool given an earlier period to compare with: {"compare": {key: {now, before, change_pct}}}."""
    out = []
    for key, move in _dict(data.get("compare")).items():
        if key not in _GOOD_UP and key not in _BAD_UP or not isinstance(move, dict):
            continue
        now, before, change = _num(move.get("now")), _num(move.get("before")), _num(move.get("change_pct"))
        base = MIN_AMOUNT_BASE if key in _AMOUNT_KEYS else MIN_COUNT_BASE
        if now is None or before is None or change is None or before < base:
            continue
        bad = change <= -CHANGE_WARN_PCT if key in _GOOD_UP else change >= CHANGE_WARN_PCT
        if not bad:
            continue
        label = _GOOD_UP.get(key) or _BAD_UP[key]
        word = "down" if change < 0 else "up"
        sev = "alert" if abs(change) >= CHANGE_ALERT_PCT else "warning"
        out.append(_card(sev, f"{label.capitalize()} {word} {abs(change):g}% against the earlier period",
                         f"{label.capitalize()} went from {before:,.0f} to {now:,.0f}.",
                         {"now": now, "before": before, "change_pct": change}, tool, abs(change)))
    return out


def month_over_month(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    """A monthly split ("by_month") carries two comparable periods: the last two months."""
    months = [m for m in data.get("by_month") or [] if isinstance(m, dict) and m.get("month") != "unknown"]
    if len(months) < 2:
        return []
    prev, last = months[-2], months[-1]
    for key, label in (("net_amount", "Sales"), ("invoiced", "Invoiced amount")):
        a, b = _num(prev.get(key)), _num(last.get(key))
        if a is None or b is None or a < MIN_AMOUNT_BASE:
            continue
        change = round((b - a) * 100 / a, 1)
        if change <= -CHANGE_WARN_PCT:
            sev = "alert" if change <= -CHANGE_ALERT_PCT else "warning"
            return [_card(sev, f"{label} are down {abs(change):g}% against the month before",
                          f"{last['month']} stands at {b:,.0f} against {a:,.0f} in {prev['month']}.",
                          {"month": last["month"], "previous_month": prev["month"], "now": b, "before": a,
                           "change_pct": change}, tool, abs(change))]
    return []


def overdue_orders(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    open_n, late = _num(data.get("open_orders")), _num(data.get("overdue_orders"))
    if open_n is None or late is None or open_n < MIN_OPEN_ORDERS:
        return []
    share = _pct(late, open_n)
    if share < OVERDUE_SHARE_PCT:
        return []
    sev = "alert" if share >= OVERDUE_ALERT_PCT else "warning"
    return [_card(sev, f"{share:g}% of open orders are overdue", f"{late:g} of {open_n:g} open orders are past their "
                  "expected delivery date.", {"overdue_orders": late, "open_orders": open_n, "overdue_pct": share},
                  tool, share)]


def concentration(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    """One buyer accounts for most of the total (orders by value, or invoices by what is outstanding)."""
    by = _dict(data.get("by_dealer"))
    if (by.get("dealers") or 0) < MIN_BUYERS:
        return []
    for ranked, field, total, noun in (
            (by.get("top_by_value"), "net_amount", _num(_dict(data.get("sales")).get("net_amount")), "of the sales value"),
            (by.get("top_by_outstanding"), "outstanding", _num(_dict(data.get("unpaid")).get("outstanding")),
             "of what is outstanding")):
        top = ranked[0] if isinstance(ranked, list) and ranked and isinstance(ranked[0], dict) else None
        amount = _num(top.get(field)) if top else None
        if amount is None or not total or total < MIN_AMOUNT_BASE:
            continue
        share = _pct(amount, total)
        if share >= CONCENTRATION_PCT:
            sev = "alert" if share >= CONCENTRATION_ALERT_PCT else "warning"
            return [_card(sev, f"One buyer accounts for {share:g}% {noun}",
                          f"The largest of {by['dealers']} buyers holds {amount:,.0f} of {total:,.0f}.",
                          {"top_amount": amount, "total": total, "share_pct": share, "buyers": by["dealers"]}, tool, share)]
    return []


def past_due_share(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    pd, unpaid = _dict(data.get("past_due")), _dict(data.get("unpaid"))
    amount, owed = _num(pd.get("amount")), _num(unpaid.get("outstanding"))
    if not amount or not owed or (_num(unpaid.get("count")) or 0) < MIN_UNPAID_INVOICES or owed < MIN_AMOUNT_BASE:
        return []
    share = _pct(amount, owed)
    if share < PAST_DUE_SHARE_PCT:
        return []
    sev = "alert" if share >= PAST_DUE_ALERT_PCT else "warning"
    return [_card(sev, f"{share:g}% of the unpaid amount is past due",
                  f"{amount:,.0f} of {owed:,.0f} outstanding is past its due date ({pd.get('count')} invoices).",
                  {"past_due_amount": amount, "outstanding": owed, "past_due_pct": share,
                   "past_due_invoices": pd.get("count")}, tool, share)]


def cancel_rate(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    s = _dict(data.get("sales"))
    rate, cancelled, orders = _num(s.get("cancel_rate_pct")), _num(s.get("cancelled_orders")), _num(s.get("orders"))
    if rate is None or cancelled is None or orders is None or orders + cancelled < MIN_ORDERS_FOR_RATE:
        return []
    if rate < CANCEL_RATE_PCT:
        return []
    return [_card("warning", f"{rate:g}% of orders were cancelled", f"{cancelled:g} of {orders + cancelled:g} orders.",
                  {"cancelled_orders": cancelled, "orders_total": orders + cancelled, "cancel_rate_pct": rate}, tool, rate)]


def low_stock(tool: str, data: Any, note: dict[str, Any]) -> list[dict[str, Any]]:
    """Critical stock alerts: products at or below their reorder level."""
    rows = [r for r in data if isinstance(r, dict) and r.get("alert_type") in ("Out of Stock", "Low Stock")] \
        if isinstance(data, list) else []
    total = _num(note.get("rows_total")) or len(rows)
    if not rows or total < LOW_STOCK_MIN:
        return []
    out = sum(1 for r in rows if r.get("alert_type") == "Out of Stock")
    sev = "alert" if out else "warning"
    figures: dict[str, Any] = {"alerts": total}
    if len(rows) >= total:
        figures["out_of_stock"] = out
    return [_card(sev, f"{total:g} products are below their reorder level",
                  f"{out} of them are out of stock." if "out_of_stock" in figures and out else
                  "Check the stock list for what to reorder.", figures, tool, total)]


def stuck_orders(tool: str, data: Any, note: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [r for r in data if isinstance(r, dict) and _num(r.get("days_in_current_status")) is not None] \
        if isinstance(data, list) else []
    late = [r for r in rows if _num(r["days_in_current_status"]) >= STUCK_DAYS]
    total = _num(note.get("rows_total")) or len(rows)
    if len(late) < STUCK_MIN:
        return []
    longest = max(_num(r["days_in_current_status"]) for r in late)
    return [_card("warning", f"{total:g} orders have been stuck for {STUCK_DAYS}+ days",
                  f"The longest has stayed in its status for {longest:g} days.",
                  {"orders": total, "longest_days": longest, "min_days": STUCK_DAYS}, tool, longest)]


def returns_waiting(tool: str, data: dict[str, Any], note: dict[str, Any]) -> list[dict[str, Any]]:
    w = _dict(data.get("waiting_for_decision"))
    count, oldest = _num(w.get("count")), _num(w.get("oldest_days"))
    if not count or count < STUCK_MIN or oldest is None or oldest < STUCK_DAYS:
        return []
    return [_card("warning", f"{count:g} returns are waiting for a decision",
                  f"The oldest has waited {oldest:g} days.", {"returns": count, "oldest_days": oldest,
                                                             "value": _num(w.get("value"))}, tool, oldest)]


DETECTORS: tuple[Callable[..., list[dict[str, Any]]], ...] = (
    period_change, month_over_month, overdue_orders, concentration, past_due_share, cancel_rate, low_stock,
    stuck_orders, returns_waiting)


def build_insights(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """At most MAX_CARDS cards from the successful tool results, strongest first, never two with the same title."""
    cards: list[dict[str, Any]] = []
    for item in results or []:
        if not isinstance(item, dict) or not item.get("ok"):
            continue
        tool, data = str(item.get("tool") or ""), item.get("data")
        note = _dict(item.get("note"))
        for detect in DETECTORS:
            if not isinstance(data, dict) and detect not in (low_stock, stuck_orders):
                continue
            try:
                cards.extend(detect(tool, data, note))
            except (TypeError, ValueError, KeyError, AttributeError, IndexError, ZeroDivisionError):
                continue
    cards.sort(key=lambda c: (_RANK[c["severity"]], -c["_score"], c["title"]))
    seen: set[str] = set()
    out = []
    for c in cards:
        if c["title"] in seen:
            continue
        seen.add(c["title"])
        out.append({k: v for k, v in c.items() if k != "_score"})
    return out[:MAX_CARDS]

"""Totals over EVERY row of the influencer dashboard's two paged reports (farmer report and action log), read in the tool.

Both routes page with page and page_size (at most 100 rows a page) and send rows as data.items, so partner/order_scan (skip and limit)
does not fit. This module reads every page (capped at MAX_PAGES pages of PAGE rows; the note says when the cap is hit), then works out
the totals in plain code. Nothing here ever raises on a reply with no rows or of an odd shape: it reads as zero rows.

Farmer report totals: farmers, orders, order value, commission, average order value, repeat and one-order farmers, farmers with no
commission (orders the influencer placed for them directly), farmers quiet for 30, 60 and 90 days, and the top farmers.
Action log totals: actions by source and status; order commission in rupees by status; referral reward points by status; by month.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail, call
from tools.partner.orders import metrics as om
from tools.influencer.dashboard import metrics as dm

PAGE = 100
MAX_PAGES = 20
FARMER_PATH = "/influencer/dashboard/farmer-report"
ACTION_PATH = "/influencer/dashboard/action-log"
TOP_N = 5


@dataclass
class PagedScan:
    rows: list[dict[str, Any]]
    total: int
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self, what: str) -> dict[str, Any]:
        return {"scan": {f"{what}_read": len(self.rows), f"{what}_matching": self.total, "complete": self.complete,
                         **({} if self.complete else {"warning": f"only the first {len(self.rows)} of {self.total} {what} were read, "
                                                               "so the figures are partial"})}}


def _parts(body: Any) -> tuple[list[dict[str, Any]], int | None, int | None]:
    """(rows, total, total_pages) from a tool reply body: data may be the paged object or a plain list."""
    data = body.get("data") if isinstance(body, dict) else None
    inner = data.get("items") if isinstance(data, dict) else data
    rows = dm.rows_of(inner)
    note = body.get("note") if isinstance(body, dict) and isinstance(body.get("note"), dict) else {}
    try:
        total = int(note.get("rows_total")) if note.get("rows_total") is not None else None
    except (TypeError, ValueError):
        total = None
    pages = None
    if isinstance(data, dict):
        try:
            pages = int(data.get("total_pages")) if data.get("total_pages") is not None else None
        except (TypeError, ValueError):
            pages = None
    return rows, total, pages


async def scan_pages(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any], max_pages: int = MAX_PAGES):
    """(PagedScan, None), or (None, failure) where failure is the tool result of the first call that failed."""
    base = {k: v for k, v in args.items() if v is not None and k not in ("page", "page_size")}
    first = await call(config, path, {**base, "page": 1, "page_size": PAGE}, fields=fields)
    try:
        body = json.loads(first[0])
    except (ValueError, TypeError):
        return None, _fail("The backend returned a reply this tool could not read.", {})
    if not isinstance(body, dict) or not body.get("ok"):
        return None, first
    rows, total, pages = _parts(body)
    total = total if total is not None else len(rows)
    wanted = min(pages if pages is not None else math.ceil(total / PAGE), max_pages)
    rest = await asyncio.gather(*(call(config, path, {**base, "page": i, "page_size": PAGE}, fields=fields)
                                  for i in range(2, wanted + 1)))
    for result in rest:
        try:
            page = json.loads(result[0])
        except (ValueError, TypeError):
            return None, _fail("The backend returned a reply this tool could not read.", {})
        if not isinstance(page, dict) or not page.get("ok"):
            return None, result
        rows.extend(_parts(page)[0])
    return PagedScan(rows=rows, total=max(total, len(rows)), source=body.get("source") or {}), None


# ---------------------------------------------------------------- farmer report totals

SCAN_FARMER_FIELDS: list[Any] = ["farmer_name", "order_count", "total_order_value", "total_commission", "last_order_date"]


def _top(rows: list[dict[str, Any]], key: str, n: int = TOP_N) -> list[dict[str, Any]]:
    ranked = sorted(rows, key=lambda r: (-dm.num(r.get(key)), str(r.get("farmer_name"))))[:n]
    return [{"farmer_name": r.get("farmer_name"), "orders": dm.whole(r.get("order_count")),
             "order_value": dm.money(r.get("total_order_value")), "commission": dm.money(r.get("total_commission"))} for r in ranked]


def summarise_farmers(rows: list[dict[str, Any]], today=None) -> dict[str, Any]:
    today = today or om._today()
    orders = sum(dm.whole(r.get("order_count")) for r in rows)
    value = round(sum(dm.money(r.get("total_order_value")) for r in rows), 2)
    comm = round(sum(dm.money(r.get("total_commission")) for r in rows), 2)

    def quiet(days: int) -> int:
        n = 0
        for r in rows:
            last = om._day(r.get("last_order_date"))
            n += bool(last and (today - last).days > days)
        return n

    latest = max((om._day(r.get("last_order_date")) for r in rows if om._day(r.get("last_order_date"))), default=None)
    return {
        "farmers": len(rows), "orders": orders, "order_value": value, "commission": comm,
        "average_order_value": round(value / orders, 2) if orders else None,
        "average_orders_per_farmer": round(orders / len(rows), 1) if rows else None,
        "commission_pct_of_value": dm.pct(comm, value),
        "repeat_farmers": sum(dm.whole(r.get("order_count")) > 1 for r in rows),
        "one_order_farmers": sum(dm.whole(r.get("order_count")) == 1 for r in rows),
        "farmers_with_no_commission": sum(dm.money(r.get("total_commission")) == 0 for r in rows),
        "quiet_farmers": {"over_30_days": quiet(30), "over_60_days": quiet(60), "over_90_days": quiet(90)},
        "last_order_on": latest.isoformat() if latest else None,
        "top_by_order_value": _top(rows, "total_order_value"), "top_by_orders": _top(rows, "order_count"),
        "top_by_commission": _top(rows, "total_commission"),
    }


# ---------------------------------------------------------------- action log totals

SCAN_ACTION_FIELDS: list[Any] = ["date", "source", "type", "related_to", "commission_amount", "status", "reference_type"]


def summarise_actions(rows: list[dict[str, Any]], today=None) -> dict[str, Any]:
    today = today or om._today()
    work = []
    for r in rows:
        probe = dict(r)
        dm.add_action_row_figures(probe, today)
        work.append(probe)
    orders = [r for r in work if r["commission_rs"] is not None or dm._kind(r) == "order"]
    refs = [r for r in work if dm._kind(r) == "referral"]

    def by_status(items: list[dict[str, Any]], key: str, money: bool) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for r in items:
            g = out.setdefault(str(r.get("status")), {"count": 0, key: 0})
            g["count"] += 1
            g[key] = round(g[key] + (r.get(key) or 0), 2) if money else g[key] + (r.get(key) or 0)
        return out

    months: dict[str, dict[str, Any]] = {}
    for r in work:
        day = om._day(r.get("date"))
        g = months.setdefault(day.strftime("%Y-%m") if day else "Unknown", {"actions": 0, "order_commission_rs": 0.0, "referral_points": 0})
        g["actions"] += 1
        g["order_commission_rs"] = round(g["order_commission_rs"] + (r.get("commission_rs") or 0), 2)
        g["referral_points"] += r.get("points") or 0
    dated = [x for x in (om._day(r.get("date")) for r in work) if x]
    comm = by_status(orders, "commission_rs", True)
    return {
        "actions": len(work), "orders": len(orders), "referrals": len(refs),
        "order_commission": {
            "total_rs": round(sum(r.get("commission_rs") or 0 for r in orders), 2), "by_status": comm,
            "approved_rs": comm.get("approved", {}).get("commission_rs", 0), "pending_rs": comm.get("pending", {}).get("commission_rs", 0),
            "rejected_or_cancelled_rs": round(comm.get("rejected", {}).get("commission_rs", 0) + comm.get("cancelled", {}).get("commission_rs", 0), 2)},
        "referral_points": {"total": sum(r.get("points") or 0 for r in refs), "by_status": by_status(refs, "points", False),
                            "released": by_status(refs, "points", False).get("released", {}).get("points", 0),
                            "pending": by_status(refs, "points", False).get("pending", {}).get("points", 0)},
        "by_month": dict(sorted(months.items())),
        "first_action_on": min(dated).isoformat() if dated else None, "latest_action_on": max(dated).isoformat() if dated else None,
        "note": "order commission is in rupees; referral rewards are points (the backend mixes both in one column, so they are never added)",
    }

"""Reading every page of a Super Admin list route, and totals over ALL end users and ALL of one user's orders.

The end-user list and order routes return at most 100 rows a page, so a question such as "how many farmers per state" or "how
much has this farmer ordered" needs every row. scan_all reads the pages inside the tool (up to MAX_PAGES pages of 100, so 3,000
rows) and says when the cap is hit. It never raises on a reply with no rows (partner/order_scan.scan_orders does), and keeps
only the rows that are objects. The influencer totals import it too. Pure functions below; nothing here calls the backend.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _money, _pct
from tools.partner.orders.scan import Scan, scan_orders
from tools.super_admin.end_users import metrics as em

MAX_PAGES = 30
MONTHS_SHOWN = 12


async def scan_all(config, path: str, args: dict[str, Any], fields: list[Any] | None = None, max_pages: int = MAX_PAGES):
    """(Scan, None) or (None, failure). A reply with no rows is an empty scan."""
    try:
        scan, failure = await scan_orders(config, path, args, fields=fields, max_pages=max_pages)
    except (KeyError, TypeError, ValueError, AttributeError):
        return Scan(rows=[], total=0, source={}), None
    if scan is not None:
        scan.rows = [r for r in scan.rows if isinstance(r, dict)]
    return scan, failure


def scan_note(scan: Scan, what: str = "rows") -> dict[str, Any]:
    complete = len(scan.rows) >= scan.total
    return {"scan": {f"{what}_read": len(scan.rows), f"{what}_matching": scan.total, "complete": complete,
                     **({} if complete else {"warning": f"only the first {len(scan.rows)} of {scan.total} {what} were read, so the figures are partial"})}}


def month_of(value: Any) -> str:
    day = om._day(value)
    return day.strftime("%Y-%m") if day else "unknown"


def _last_months(table: dict[str, Any]) -> dict[str, Any]:
    return {k: table[k] for k in sorted(table)[-MONTHS_SHOWN:]}


# ---- end users -----------------------------------------------------------------------------------------

def summarise_end_users(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    slim = [em.user_row(r, today) for r in rows]
    out = em.tally_users(slim, today)
    n = len(slim)
    out["fpo_member_pct"] = _pct(out["fpo_members"], n)
    out["mapped_dealer_pct"] = _pct(out["with_mapped_dealer"], n)
    out["kyc_complete_pct"] = _pct(sum(bool(r["kyc_complete"]) for r in slim), n)
    groups: dict[str, dict[str, int]] = {"by_state": {}, "by_dealer": {}, "by_fpo": {}}
    months: dict[str, int] = {}
    for r in slim:
        for key, value in (("by_state", r["state"]), ("by_dealer", r["mapped_dealer_name"]), ("by_fpo", r["fpo_name"])):
            if value:
                groups[key][value] = groups[key].get(value, 0) + 1
        months[month_of(r["member_since"])] = months.get(month_of(r["member_since"]), 0) + 1
    this_month = today.strftime("%Y-%m")
    out["joined_this_month"] = months.get(this_month, 0)
    out["without_state"] = sum(1 for r in slim if not r["state"])
    out.update(by_state=em._top(groups["by_state"], 15), top_dealers=em._top(groups["by_dealer"]), top_fpos=em._top(groups["by_fpo"]),
               joined_by_month=_last_months(months))
    dates = [r["member_since"] for r in slim if r["member_since"]]
    out.update(first_joined_on=min(dates, default=None), last_joined_on=max(dates, default=None))
    return out


# ---- one end user's orders -------------------------------------------------------------------------------

def summarise_end_user_orders(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    slim = [em.order_row(r, today) for r in rows]
    cancelled = [r for r in slim if str(r["status"] or "").strip().lower() == "cancelled"]
    live = [r for r in slim if r not in cancelled]
    by_status: dict[str, dict[str, Any]] = {}
    months: dict[str, dict[str, Any]] = {}
    for r in slim:
        for table, key in ((by_status, r["status"] or "Unknown"), (months, month_of(r["ordered_on"]))):
            g = table.setdefault(key, {"orders": 0, "value": 0.0})
            g["orders"] += 1
            g["value"] = round(g["value"] + r["order_value"], 2)
    value = round(sum(r["order_value"] for r in live), 2)
    biggest = max(live, key=lambda r: r["order_value"], default=None)
    dates = [r["ordered_on"] for r in slim if r["ordered_on"]]
    return {"orders": len(slim), "orders_excluding_cancelled": len(live), "order_value": value,
            "avg_order_value": round(value / len(live), 2) if live else None, "total_quantity": round(sum(r["quantity"] for r in live), 2),
            "cancelled": {"orders": len(cancelled), "value": round(sum(r["order_value"] for r in cancelled), 2),
                          "cancelled_pct": _pct(len(cancelled), len(slim))},
            "by_status": dict(sorted(by_status.items())), "by_month": _last_months(months),
            "largest_order": {"order_number": biggest["order_number"], "order_value": biggest["order_value"], "ordered_on": biggest["ordered_on"]}
            if biggest else None,
            "first_order_on": min(dates, default=None), "last_order_on": max(dates, default=None),
            "days_since_last_order": em.days_since(max(dates, default=None), today),
            "orders_last_30_days": sum(1 for r in slim if r["days_since_order"] is not None and r["days_since_order"] <= 30)}

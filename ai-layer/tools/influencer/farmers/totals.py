"""Reading every page of the influencer's farmer roster inside a tool, and the totals over all farmers.

The roster route returns at most 100 rows a page and has no totals by village, status, source, month or land. These helpers read
the pages here (up to MAX_PAGES pages of PAGE rows, saying when the cap is hit) and work the figures out in plain code. Rows are
the slim, whitelisted ones of influencer_farmers_metrics.py: no phone number ever reaches a total.
"""
from __future__ import annotations

import json
import math
from datetime import date
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import call
from tools.fpo.members.totals import _BANDS, Scan, _acres, _count, _top
from tools.partner.orders import metrics as om
from tools.influencer.farmers.metrics import ROW_FIELDS, add_roster_figures

PAGE = 100
MAX_PAGES = 20


def _rows_of(body: dict[str, Any]) -> list[dict[str, Any]]:
    data = body.get("data")
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


async def scan_roster(config: RunnableConfig, args: dict[str, Any], max_pages: int = MAX_PAGES):
    """Read every page of /influencer/farmers. Returns (Scan, None) or (None, the failed tool result). A reply with no rows is an
    empty scan."""
    base = {k: v for k, v in args.items() if k not in ("page", "pageSize")}

    async def page(n: int):
        return await call(config, "/influencer/farmers", {**base, "page": n, "pageSize": PAGE}, fields=ROW_FIELDS,
                          enrich=add_roster_figures)

    first = await page(1)
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    rows = _rows_of(body)
    total = (body.get("note") or {}).get("rows_total")
    total = int(total) if isinstance(total, (int, float)) and not isinstance(total, bool) else len(rows)
    for n in range(2, min(math.ceil(total / PAGE), max_pages) + 1):
        result = await page(n)
        nxt = json.loads(result[0])
        if not nxt.get("ok"):
            return None, result
        rows.extend(_rows_of(nxt))
    return Scan(rows=rows, total=total, source=body.get("source") or {}), None


def summarise_roster(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Everything get_influencer_farmer_totals reports. Pure function over slim rows."""
    today = today or om._today()
    days = [d for d in (om._day(r.get("onboarded_on")) for r in rows) if d]
    by_month: dict[str, int] = {}
    for d in days:
        by_month[d.strftime("%Y-%m")] = by_month.get(d.strftime("%Y-%m"), 0) + 1
    with_land = [r for r in rows if r.get("land_area_acres")]
    villages: dict[str, dict[str, Any]] = {}
    for r in rows:
        v = villages.setdefault(r.get("village") or "Not set", {"farmers": 0, "acres": 0.0})
        v["farmers"] += 1
        v["acres"] = round(v["acres"] + (r.get("land_area_acres") or 0), 2)
    by_village = dict(sorted(villages.items(), key=lambda kv: (-kv[1]["farmers"], kv[0])))
    return {
        "farmers": {
            "count": len(rows), "by_status": _count(rows, "status", "Unknown"),
            "active": sum(str(r.get("status") or "").lower() == "active" for r in rows),
            "inactive": sum(str(r.get("status") or "").lower() not in ("active", "") for r in rows),
            "by_source": _count(rows, "source", "Unknown"),
        },
        "onboarding": {
            "new_this_month": sum(d.year == today.year and d.month == today.month for d in days),
            "new_last_7_days": sum((today - d).days <= 7 for d in days), "new_last_30_days": sum((today - d).days <= 30 for d in days),
            "by_month": dict(sorted(by_month.items())[-12:]), "latest_onboarded_on": max(days).isoformat() if days else None,
        },
        "land": {
            "total_acres": _acres(rows), "farmers_with_land": len(with_land), "farmers_without_land": len(rows) - len(with_land),
            "avg_acres_per_farmer_with_land": round(_acres(with_land) / len(with_land), 2) if with_land else None,
            "farmers_by_land_size": {label: sum(lo <= r["land_area_acres"] < (hi if hi is not None else 1e12) for r in with_land)
                                     for label, lo, hi in _BANDS},
            "largest_holders": [{"name": r.get("name"), "display_id": r.get("display_id"), "village": r.get("village"),
                                 "acres": r["land_area_acres"]} for r in sorted(with_land, key=lambda r: -r["land_area_acres"])[:5]],
        },
        "villages": {"count": len([v for v in by_village if v != "Not set"]), "by_village": _top(by_village),
                     "farmers_without_village": by_village.get("Not set", {}).get("farmers", 0)},
        "states": {"by_state": _top(_count(rows, "state"), 10)},
    }

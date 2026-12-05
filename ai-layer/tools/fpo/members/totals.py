"""Reading every page of an FPO list inside a tool, and the totals over all members, groups and join requests.

The FPO routes return at most 100 rows a page and have no totals by village, status, land or month. These helpers read the pages
here (up to MAX_PAGES pages of PAGE rows, saying when the cap is hit) and work the figures out in plain code, so the model gets
finished totals instead of rows to add up. Rows are the slim, whitelisted ones of fpo_members_metrics.py: no phone, email or
other personal detail ever reaches a total. The summaries use names and farmer codes only.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import call
from tools.partner.orders import metrics as om
from tools.fpo.members.metrics import (DETAIL_FIELDS, add_detail_figures, add_group_list_figures, make_rows_enrich, month_key)

PAGE = 100
MAX_PAGES = 20
MAX_DETAIL = 150          # farmers whose crops are read one by one
DETAIL_AT_ONCE = 10
_TOP = 15
_BANDS = (("under 2 acres", 0, 2), ("2 to 5 acres", 2, 5), ("5 to 10 acres", 5, 10), ("10 acres and more", 10, None))


@dataclass
class Scan:
    rows: list[dict[str, Any]]
    total: int
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self, label: str) -> dict[str, Any]:
        return {"scan": {f"{label}_read": len(self.rows), f"{label}_matching": self.total, "complete": self.complete,
                         **({} if self.complete else {"warning": f"only the first {len(self.rows)} of {self.total} {label} were "
                                                               "read, so the figures are partial"})}}


async def scan_pages(config: RunnableConfig, path: str, args: dict[str, Any], key: str, kind: str,
                     groups: dict[str, dict[str, Any]] | None = None, max_pages: int = MAX_PAGES):
    """Read every page of an FPO list route (rows under `key`). Returns (Scan, None) or (None, the failed tool result)."""
    enrich = add_group_list_figures if kind == "group" else make_rows_enrich(key, kind, groups)
    base = {k: v for k, v in args.items() if k not in ("page", "pageSize")}
    first = await call(config, path, {**base, "page": 1, "pageSize": PAGE}, enrich=enrich, record=True)
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    data = body["data"] if isinstance(body.get("data"), dict) else {}
    rows = list(data.get(key) or [])
    total = int(data.get("total") or len(rows))
    pages = min(math.ceil(total / PAGE), max_pages)
    rest = await asyncio.gather(*(call(config, path, {**base, "page": i, "pageSize": PAGE}, enrich=enrich, record=True)
                                  for i in range(2, pages + 1)))
    for result in rest:
        page = json.loads(result[0])
        if not page.get("ok"):
            return None, result
        rows.extend((page["data"] if isinstance(page.get("data"), dict) else {}).get(key) or [])
    return Scan(rows=rows, total=total, source=body["source"]), None


def _count(rows: list[dict[str, Any]], key: str, missing: str = "Not set") -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key) or missing)
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def _top(counts: dict, limit: int = _TOP) -> dict:
    return dict(list(counts.items())[:limit])


def _acres(rows: list[dict[str, Any]]) -> float:
    return round(sum(r["land_area_acres"] or 0 for r in rows), 2)


def summarise_members(farmers: list[dict[str, Any]], groups: list[dict[str, Any]], requests: list[dict[str, Any]],
                      today: date | None = None) -> dict[str, Any]:
    """Everything get_my_fpo_member_totals reports. Pure function over slim rows."""
    today = today or om._today()
    days = [d for d in (om._day(r.get("onboarded_on")) for r in farmers) if d]
    by_month: dict[str, int] = {}
    for d in days:
        by_month[month_key(d)] = by_month.get(month_key(d), 0) + 1
    with_land = [r for r in farmers if r["land_area_acres"]]
    villages: dict[str, dict[str, Any]] = {}
    for r in farmers:
        v = villages.setdefault(r["village"] or "Not set", {"farmers": 0, "acres": 0.0})
        v["farmers"] += 1
        v["acres"] = round(v["acres"] + (r["land_area_acres"] or 0), 2)
    by_village = dict(sorted(villages.items(), key=lambda kv: (-kv[1]["farmers"], kv[0])))
    in_group = [r for r in farmers if r["in_group"]]
    gcount = _count(in_group, "group_name")
    waits = [r["days_waiting"] for r in requests if r["days_waiting"] is not None]
    sized = [g for g in groups if g["member_count"] is not None]
    biggest = sorted(sized, key=lambda g: (-g["member_count"], str(g["name"])))[:5]
    return {
        "members": {
            "count": len(farmers), "by_status": _count(farmers, "status", "Unknown"),
            "active": sum(str(r.get("status") or "").lower() == "active" for r in farmers),
            "inactive": sum(str(r.get("status") or "").lower() not in ("active", "") for r in farmers),
            "in_a_group": len(in_group), "not_in_a_group": len(farmers) - len(in_group),
        },
        "onboarding": {
            "new_this_month": sum(d.year == today.year and d.month == today.month for d in days),
            "new_last_7_days": sum((today - d).days <= 7 for d in days), "new_last_30_days": sum((today - d).days <= 30 for d in days),
            "by_month": dict(sorted(by_month.items())[-12:]), "latest_joined_on": max(days).isoformat() if days else None,
        },
        "land": {
            "total_acres": _acres(farmers), "farmers_with_land": len(with_land), "farmers_without_land": len(farmers) - len(with_land),
            "avg_acres_per_farmer_with_land": round(_acres(with_land) / len(with_land), 2) if with_land else None,
            "farmers_by_land_size": {label: sum(lo <= r["land_area_acres"] < (hi if hi is not None else 1e12) for r in with_land)
                                     for label, lo, hi in _BANDS},
            "largest_holders": [{"name": r["name"], "display_id": r["display_id"], "village": r["village"], "acres": r["land_area_acres"]}
                                for r in sorted(with_land, key=lambda r: -r["land_area_acres"])[:5]],
        },
        "villages": {"count": len([v for v in by_village if v != "Not set"]), "by_village": _top(by_village),
                     "farmers_without_village": by_village.get("Not set", {}).get("farmers", 0)},
        "states": {"by_state": _top(_count(farmers, "state"), 10)},
        "groups": {
            "count": len(groups), "by_status": _count(groups, "status", "Unknown"), "empty_groups": sum(bool(g["is_empty"]) for g in groups),
            "avg_members_per_group": round(sum(g["member_count"] for g in sized) / len(sized), 1) if sized else None,
            "largest_groups": [{"group_code": g["group_code"], "name": g["name"], "leader": g["leader"], "members": g["member_count"],
                                "land_acres": g["land_acres"]} for g in biggest],
            "members_per_group_from_roster": _top(gcount, 10),
            "groups_created_this_month": sum(bool(om._day(g["created_on"]) and om._day(g["created_on"]).year == today.year
                                                  and om._day(g["created_on"]).month == today.month) for g in groups),
        },
        "join_requests": {
            "pending": len(requests), "waiting_over_7_days": sum(bool(r["waiting_over_7_days"]) for r in requests),
            "oldest_waiting_days": max(waits) if waits else None, "by_source": _count(requests, "source", "Unknown"),
            "by_village": _top(_count(requests, "village"), 10),
        },
    }


async def _one_farmer(config: RunnableConfig, farmer_id: str, gate: asyncio.Semaphore) -> dict[str, Any] | None:
    async with gate:
        result = await call(config, "/fpo/farmers/{farmer_id}", {"farmer_id": farmer_id}, fields=DETAIL_FIELDS,
                            enrich=add_detail_figures, record=True)
    body = json.loads(result[0])
    return body["data"] if body.get("ok") and isinstance(body.get("data"), dict) else None


async def crop_totals(config: RunnableConfig, farmers: list[dict[str, Any]], limit: int = MAX_DETAIL) -> dict[str, Any]:
    """Which crops the members grow: farmers per crop and acres per crop, from each farmer's own record (one call each,
    at most `limit` farmers, the ones with the most land first)."""
    ranked = sorted((f for f in farmers if f.get("farmer_id")), key=lambda r: -(r["land_area_acres"] or 0))[:limit]
    gate = asyncio.Semaphore(DETAIL_AT_ONCE)
    records = [r for r in await asyncio.gather(*(_one_farmer(config, f["farmer_id"], gate) for f in ranked)) if r]
    growers: dict[str, set[int]] = {}
    acres: dict[str, float] = {}
    for i, rec in enumerate(records):
        for c in rec.get("crop_details") or []:
            name = c.get("crop") or "Not set"
            growers.setdefault(name, set()).add(i)
            acres[name] = round(acres.get(name, 0.0) + (c.get("acres") or 0), 2)
    by_crop = {name: {"farmers": len(g), "acres": acres[name]} for name, g in
               sorted(growers.items(), key=lambda kv: (-len(kv[1]), kv[0]))}
    return {"farmers_read": len(records), "farmers_total": len(farmers), "complete": len(records) >= len(farmers),
            "farmers_with_crops": len({i for g in growers.values() for i in g}), "by_crop": _top(by_crop, 20),
            **({} if len(records) >= len(farmers) else
               {"warning": f"crops were read for the {len(records)} farmers with the most land, out of {len(farmers)}, "
                           "so the figures are partial"})}


def group_totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Totals over every member of one group (rows already read in full)."""
    with_land = [r for r in rows if r["land_area_acres"]]
    villages = _count(rows, "village")
    return {
        "members": len(rows), "total_land_acres": _acres(rows), "farmers_without_land": len(rows) - len(with_land),
        "avg_acres_per_member": round(_acres(with_land) / len(with_land), 2) if with_land else None,
        "by_status": _count(rows, "status", "Unknown"), "joined_last_30_days": sum(bool(r["is_new"]) for r in rows),
        "by_village": _top(villages, 10),
    }

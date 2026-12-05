"""Worked-out figures for the partner report tools (PRT009): the inventory report, the rewards report and the filter lists.

The backend sends big nested shapes made for a screen (cards with formats and labels, segments with colours, scope with
warehouse ids). These helpers flatten them to named figures a question can be answered from, and add the shares and
ratios the screen leaves to the reader. Warehouse ids, entity ids and display labels are dropped.

Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _pct


def _records(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _share(part: Any, whole: Any) -> float | None:
    p, w = _num(part), _num(whole)
    return round(100 * p / w, 1) if p is not None and w else None


# ---- inventory report -------------------------------------------------------------------------------
_CARD_NAMES = {"totalInventoryValue": "total_inventory_value", "totalActiveSkus": "active_skus", "lowStockItems": "low_stock_items",
               "outOfStockItems": "out_of_stock_items", "stockTurnoverRate": "stock_turnover_rate"}


def add_inventory_figures(records: list[Any]) -> dict[str, Any]:
    """Flatten the composite inventory report in place. Returns nothing for the note."""
    for r in _records(records):
        period = _dict(_dict(r.get("filters")).get("period"))
        r["period"] = {"from_date": period.get("fromDate"), "to_date": period.get("toDate"), "days": period.get("days"),
                       "previous_from_date": period.get("previousFromDate"), "previous_to_date": period.get("previousToDate")}
        scope = _dict(r.get("scope"))
        r["scope_summary"] = {"warehouse_scope": scope.get("warehouseScope"), "warehouses": scope.get("warehouseCount"),
                              "entities": scope.get("entityCount"), "geo_filtered": scope.get("geoFiltered"),
                              "unsupported_filters": scope.get("unsupportedFilters")}
        for card in _records(r.get("kpis")):
            name = _CARD_NAMES.get(str(card.get("key")))
            if not name:
                continue
            delta = _dict(card.get("delta"))
            r[name] = card.get("value")
            r[f"{name}_previous"] = delta.get("previousValue")
            r[f"{name}_change_pct"] = delta.get("changePercent")
        reports = _dict(r.get("reports"))
        avail = {str(s.get("key")): s for s in _records(_dict(reports.get("stockAvailability")).get("segments"))}
        total = _dict(reports.get("stockAvailability")).get("total")
        r["stock_positions"] = total
        for key, name in (("IN_STOCK", "in_stock"), ("LOW_STOCK", "low_stock"), ("OUT_OF_STOCK", "out_of_stock")):
            r[f"{name}_count"] = _dict(avail.get(key)).get("count")
        r["low_or_out_of_stock_pct"] = _share((_num(r.get("low_stock_count")) or 0) + (_num(r.get("out_of_stock_count")) or 0), total)
        cats = _records(_dict(reports.get("inventoryValueByCategory")).get("items"))
        value = sum(_num(c.get("inventoryValue")) or 0 for c in cats)
        r["value_by_category"] = [{"category": c.get("name"), "inventory_value": c.get("inventoryValue"), "share_pct": _share(c.get("inventoryValue"), value)}
                                  for c in cats]
        r["top_category_share_pct"] = r["value_by_category"][0]["share_pct"] if cats else None
        r["fast_moving"] = [{"name": i.get("name"), "units_sold": i.get("unitsSold")} for i in _records(_dict(reports.get("fastMovingProducts")).get("items"))]
        slow_block = _dict(reports.get("slowMovingProducts"))
        slow = _records(slow_block.get("items"))
        r["slow_moving"] = [{"name": i.get("name"), "units_sold": i.get("unitsSold"), "stock_on_hand": i.get("stockOnHand"), "age_days": i.get("ageDays")}
                            for i in slow]
        r["slow_moving_criteria"] = slow_block.get("agingCriteria")
        dead = [i for i in slow if not i.get("unitsSold")]
        r["no_sales_items"] = len(dead)
        r["no_sales_units"] = sum(_num(i.get("stockOnHand")) or 0 for i in dead)
        aging = _dict(reports.get("stockAging"))
        totals = _dict(aging.get("bucketTotals"))
        whole = sum(_num(v) or 0 for v in totals.values())
        r["aging_metric"] = aging.get("metric")
        r["aging_buckets"] = {k: {"amount": v, "share_pct": _share(v, whole), "batches": _dict(aging.get("bucketCounts")).get(k)} for k, v in totals.items()}
        r["aged_over_90_share_pct"] = _share(totals.get("90+"), whole)
        r["aging_by_warehouse"] = [{"warehouse": w.get("name"), "buckets": w.get("buckets")} for w in _records(aging.get("warehouses"))]
        r["insights"] = [{"title": i.get("title"), "message": i.get("message"), "severity": i.get("severity")} for i in _records(r.get("insights"))]
    return {}


PARTNER_INVENTORY_FIELDS: list[Any] = [
    "valuationBasis", "period", "scope_summary", "total_inventory_value", "total_inventory_value_previous", "total_inventory_value_change_pct",
    "active_skus", "low_stock_items", "out_of_stock_items", "stock_turnover_rate", "stock_turnover_rate_previous", "stock_turnover_rate_change_pct",
    "stock_positions", "in_stock_count", "low_stock_count", "out_of_stock_count", "low_or_out_of_stock_pct", "value_by_category",
    "top_category_share_pct", "fast_moving", "slow_moving", "slow_moving_criteria", "no_sales_items", "no_sales_units", "aging_metric",
    "aging_buckets", "aged_over_90_share_pct", "aging_by_warehouse", "insights",
]


# ---- rewards report ---------------------------------------------------------------------------------
def add_reward_figures(records: list[Any]) -> dict[str, Any]:
    for r in _records(records):
        s = _dict(r.get("summary"))
        issued, redeemed = _num(s.get("total_points_issued")), _num(s.get("total_points_redeemed"))
        r["summary_figures"] = {
            "points_issued": s.get("total_points_issued"), "points_issued_change_pct": s.get("total_points_issued_change_pct"),
            "points_redeemed": s.get("total_points_redeemed"), "points_redeemed_change_pct": s.get("total_points_redeemed_change_pct"),
            "active_members": s.get("active_members"), "active_members_change_pct": s.get("active_members_change_pct"),
            "redemption_rate_pct": s.get("redemption_rate"), "redemption_rate_change": s.get("redemption_rate_change"),
            "points_expiring_soon": s.get("points_expiring_soon"), "points_expiring_soon_days": s.get("points_expiring_soon_days"),
            "net_points": (issued or 0) - (redeemed or 0) if issued is not None and redeemed is not None else None,
            "points_issued_per_member": round(issued / s["active_members"], 1) if issued is not None and s.get("active_members") else None,
        }
        trend = _records(r.get("points_trend"))
        r["trend"] = [{"label": t.get("label"), "date_from": t.get("date_from"), "date_to": t.get("date_to"), "issued": t.get("issued"), "redeemed": t.get("redeemed")}
                      for t in trend]
        r["peak_issued"] = max(trend, key=lambda t: t.get("issued") or 0).get("label") if trend and any(t.get("issued") for t in trend) else None
        rewards = _records(r.get("top_redeemed_rewards"))
        count = sum(_num(x.get("redemptions")) or 0 for x in rewards)
        r["top_rewards"] = [{"reward": x.get("label"), "redemptions": x.get("redemptions"), "points": x.get("points"), "share_pct": _share(x.get("redemptions"), count)}
                            for x in rewards]
        tiers = _dict(r.get("tier_distribution"))
        r["tier_members"] = tiers.get("total")
        r["tiers"] = [{"tier": t.get("label"), "members": t.get("members"), "pct": t.get("pct")} for t in _records(tiers.get("tiers"))]
        programs = _records(r.get("program_performance"))
        r["programs"] = [{"program": p.get("program_name"), "issued": p.get("issued"), "redeemed": p.get("redeemed"),
                          "redemption_rate_pct": _share(p.get("redeemed"), p.get("issued"))} for p in programs]
    return {}


PARTNER_REWARD_FIELDS: list[Any] = ["period", "summary_figures", "trend", "peak_issued", "top_rewards", "tier_members", "tiers", "programs"]


# ---- report filters ---------------------------------------------------------------------------------
def add_filter_figures(records: list[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for r in _records(records):
        counts = {k: len(v) for k, v in r.items() if isinstance(v, list) and k in
                  ("states", "territories", "divisions", "zones", "customZones", "categories", "agingCriteria")}
        out["counts"] = counts
    return out


PARTNER_FILTER_FIELDS: list[Any] = ["source", "states", "territories", "divisions", "zones", "customZones", "categories", "agingCriteria",
                                    "agingMetrics", "valuationBases", "defaults"]

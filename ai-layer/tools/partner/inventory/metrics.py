"""What the partner inventory and warehouse tools return, and the figures worked out for them (PRT005, stock).

Same method as order_metrics.py and indent_metrics.py: keep the fields a question needs, add ready-made figures, and list
every field left out in tasks/2026-12-01/partner-indent-stock-prt005/.

Words used here:
  line          one product in one warehouse (the stock report has one row per line)
  available     quantity that can be sold: on hand less reserved, damaged and expired
  out of stock  available is 0.   low stock   available is at most 25 (the backend's own report threshold)
  today         the India calendar day

Two routes cannot be read through the shared `call` helper: stock aging has no paging and returns every batch, so
`read_all` reads it without the 100-row cap (it uses the request helpers of tools/_base.py; a public raw-read helper there
would be cleaner, see the module file).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import httpx
from langchain_core.runnables import RunnableConfig

from app.core.config import settings

from tools.partner.orders import metrics as om
from tools._base import _fail, _prepare, _response_failure
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

LOW_STOCK_UNITS = 25          # the backend's stock-report threshold for "Low Stock"
_TOP = 15


# ---- reading a route that has no paging -------------------------------------------------------------

async def read_all(config: RunnableConfig, path: str, args: dict[str, Any] | None = None):
    """GET `path` and return ((payload, source), None), or (None, failure) with a ready-made failure for the model.

    Unlike `call` it does not cut the rows to 100: for the routes that have no paging, so the tool can filter and page
    them itself."""
    req, failure = _prepare(config, path, args)
    if failure:
        return None, failure
    req.source.update(endpoint=f"GET {req.path}", fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        resp = await req.http.request("GET", f"{settings.base_url}{req.path}", headers={"Authorization": f"Bearer {req.ctx.token}"},
                                      timeout=settings.REQUEST_TIMEOUT_SECONDS, params=req.args)
    except httpx.HTTPError:
        return None, _fail("The backend could not be reached.", req.source)
    if failure := _response_failure(resp, req.source, "You don't have access to this data.", "The backend returned an error"):
        return None, failure
    try:
        return (resp.json(), req.source), None
    except ValueError:
        return None, _fail("The backend returned a non-JSON response.", req.source)


def rows_of(payload: Any) -> list[dict[str, Any]]:
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def page(rows: list[Any], skip: int | None, limit: int | None, default: int = 25) -> list[Any]:
    first = skip or 0
    return rows[first:first + (limit or default)]


def has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


def in_range(row: dict[str, Any], start: str | None, end: str | None, key: str = "created_at") -> bool:
    """The row's day (India date) is on or between the two dates. A row with no date is left out when a date is given."""
    if not (start or end):
        return True
    day = _day(row.get(key))
    return bool(day) and (not start or day.isoformat() >= start[:10]) and (not end or day.isoformat() <= end[:10])


# ---- dashboard -------------------------------------------------------------------------------------

def add_dashboard_figures(records: list[Any]) -> dict[str, Any]:
    """Shares the backend's four counts leave to the reader.

    in_stock_pct / low_out_of_stock_pct   as a share of total_skus
    skus_per_warehouse                    total_skus over active_warehouses
    The counts are per product across all warehouses; the alerts block (get_inventory_dashboard) counts per warehouse."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    total, warehouses = _money(record.get("total_skus")), _money(record.get("active_warehouses"))
    record.update(in_stock_pct=_pct(_money(record.get("in_stock")), total), low_out_of_stock_pct=_pct(_money(record.get("low_out_of_stock")), total),
                  skus_per_warehouse=round(total / warehouses, 1) if warehouses else None)
    return {}


# ---- critical alerts -------------------------------------------------------------------------------

ALERT_SCAN_FIELDS: list[Any] = ["sku_id", "product_name", "category_name", "warehouse_id", "warehouse_name", "quantity", "reserved_qty",
                                "damaged_qty", "expired_qty", "available_qty", "reorder_level", "batch_number", "alert_type", "status"]

ALERT_FIELDS: list[Any] = ["product_name", "category_name", "warehouse_id", "warehouse_name", "quantity", "reserved_qty", "damaged_qty",
                           "expired_qty", "available_qty", "reorder_level", "alert_type", "status", "shortfall", "batch_count", "batch_numbers"]


def collapse_alerts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One alert per product per warehouse. The backend sends one row per batch, so a product with three batches in a
    warehouse is three rows and counts three times in its total.

    shortfall      units needed to reach the reorder level (the whole level when it is out of stock)
    batch_count    how many batch rows the backend sent for it, batch_numbers which batches"""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = (str(row.get("sku_id") or row.get("product_name") or ""), str(row.get("warehouse_id") or ""))
        g = groups.get(key)
        if g is None:
            g = groups[key] = dict(row)
            g["batch_numbers"] = []
        batch = row.get("batch_number")
        if batch and batch not in g["batch_numbers"]:
            g["batch_numbers"].append(batch)
    out = []
    for g in groups.values():
        g["batch_count"] = len(g["batch_numbers"])
        g["shortfall"] = round(max(_money(g.get("reorder_level")) - max(_money(g.get("available_qty")), 0), 0), 3)
        out.append(g)
    order = {"Out of Stock": 0, "Low Stock": 1}
    return sorted(out, key=lambda a: (order.get(str(a.get("alert_type")), 2), str(a.get("product_name") or "")))


def add_alert_page_figures(rows: list[Any]) -> dict[str, Any]:
    alerts = [r for r in rows if isinstance(r, dict)]
    return {"page_totals": {
        "scope": "only the alerts on this page, not every match; use rows_total for the full count",
        "alerts": len(alerts), "out_of_stock": sum(1 for a in alerts if a.get("alert_type") == "Out of Stock"),
        "low_stock": sum(1 for a in alerts if a.get("alert_type") == "Low Stock"),
        "products": len({a.get("product_name") for a in alerts}), "warehouses": len({a.get("warehouse_name") for a in alerts}),
        "total_shortfall": round(sum(_money(a.get("shortfall")) for a in alerts), 3),
    }}


def summarise_alerts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What the alert rows add to the dashboard: the out-of-stock and low-stock split the dashboard does not give."""
    alerts = collapse_alerts(rows)
    return {
        "lines": len(alerts), "out_of_stock_lines": sum(1 for a in alerts if a.get("alert_type") == "Out of Stock"),
        "low_stock_lines": sum(1 for a in alerts if a.get("alert_type") == "Low Stock"),
        "products": len({a.get("product_name") for a in alerts}), "warehouses_affected": len({a.get("warehouse_name") for a in alerts}),
        "counted": "a line is one product in one warehouse; total_skus, in_stock and low_out_of_stock count products across all warehouses",
    }


# ---- stock aging -----------------------------------------------------------------------------------

AGING_FIELDS: list[Any] = ["product_name", "batch_number", "category", "warehouse_name", "available_qty", "expired_qty", "stock_value",
                           "expiry_date", "days_to_expiry", "stock_status", "needs_action", "value_at_risk"]
_AGING_ACTION = ("EXPIRED", "EXPIRING SOON")


def add_aging_flags(batch: dict[str, Any]) -> None:
    """needs_action   expired or expiring within 30 days (the backend's EXPIRING SOON)
    value_at_risk     the stock value of such a batch, otherwise 0"""
    act = str(batch.get("stock_status") or "") in _AGING_ACTION
    batch["needs_action"] = act
    batch["value_at_risk"] = round(_money(batch.get("stock_value")), 2) if act else 0.0


def summarise_aging(batches: list[dict[str, Any]]) -> dict[str, Any]:
    """Totals over every batch (not only the page): counts and value by status, what expires in 30, 60 and 90 days, and
    where the value at risk sits."""
    by_status: dict[str, dict[str, Any]] = {}
    by_warehouse: dict[str, dict[str, Any]] = {}
    windows = {"within_30_days": [0, 0.0], "within_60_days": [0, 0.0], "within_90_days": [0, 0.0]}
    for b in batches:
        s = by_status.setdefault(str(b.get("stock_status") or "Unknown"), {"batches": 0, "value": 0.0})
        s["batches"] += 1
        s["value"] = round(s["value"] + _money(b.get("stock_value")), 2)
        days = b.get("days_to_expiry")
        if days is not None and str(b.get("stock_status")) != "EXPIRED":
            for name, limit in (("within_30_days", 30), ("within_60_days", 60), ("within_90_days", 90)):
                if _money(days) <= limit:
                    windows[name][0] += 1
                    windows[name][1] = round(windows[name][1] + _money(b.get("stock_value")), 2)
        if b.get("needs_action"):
            w = by_warehouse.setdefault(str(b.get("warehouse_name") or "Unknown"), {"warehouse": str(b.get("warehouse_name") or "Unknown"),
                                                                                    "batches": 0, "value_at_risk": 0.0})
            w["batches"] += 1
            w["value_at_risk"] = round(w["value_at_risk"] + _money(b.get("value_at_risk")), 2)
    return {
        "batches": len(batches), "stock_value": round(sum(_money(b.get("stock_value")) for b in batches), 2),
        "value_at_risk": round(sum(_money(b.get("value_at_risk")) for b in batches), 2), "by_status": by_status,
        "expiring": {k: {"batches": v[0], "value": v[1]} for k, v in windows.items()},
        "value_at_risk_by_warehouse": sorted(by_warehouse.values(), key=lambda w: -w["value_at_risk"]),
    }


# ---- warehouses (inventory view) ---------------------------------------------------------------------

WAREHOUSE_STOCK_FIELDS: list[Any] = ["warehouse_id", "warehouse_name", "has_stock"]


def add_warehouse_stock_figures(rows: list[Any]) -> dict[str, Any]:
    items = [r for r in rows if isinstance(r, dict)]
    holding = sum(1 for r in items if r.get("has_stock"))
    return {"totals": {"warehouses": len(items), "holding_stock": holding, "empty": len(items) - holding}}


# ---- stock report ----------------------------------------------------------------------------------

STOCK_REPORT_FIELDS: list[Any] = [
    "product_name", "category_name", "brand_name", "warehouse_id", "warehouse_name", "quantity", "reserved_qty", "damaged_qty",
    "expired_qty", "available_qty", "inventory_status", "uom", "sales_uom", "available_sales_uom_quantity", "batch_count",
    "worst_batch_status", "reserved_pct", "unavailable_qty",
]
STOCK_SCAN_FIELDS: list[Any] = ["sku_id", *[f for f in STOCK_REPORT_FIELDS if f not in ("reserved_pct", "unavailable_qty")]]
STOCK_STATUSES = ("Out of Stock", "Low Stock", "Moderate Stock", "Healthy", "In Stock")


def add_stock_line_flags(row: dict[str, Any]) -> None:
    """reserved_pct      reserved as a share of the quantity on hand
    unavailable_qty      damaged + expired: on hand but not sellable"""
    row["reserved_pct"] = _pct(_money(row.get("reserved_qty")), _money(row.get("quantity")))
    row["unavailable_qty"] = round(_money(row.get("damaged_qty")) + _money(row.get("expired_qty")), 3)


def add_stock_report_figures(rows: list[Any]) -> dict[str, Any]:
    lines = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    for row in lines:
        add_stock_line_flags(row)
        by_status[str(row.get("inventory_status") or "Unknown")] = by_status.get(str(row.get("inventory_status") or "Unknown"), 0) + 1
    return {"page_totals": {
        "scope": "only the lines on this page, not every match; use rows_total for the full count. Quantities of different "
                 "products are not added: they are in different units",
        "lines": len(lines), "products": len({r.get("product_name") for r in lines}),
        "warehouses": len({r.get("warehouse_name") for r in lines}), "by_status": by_status,
    }}


def summarise_stock(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """Totals over every stock line: per product across warehouses, per warehouse, per category and the status counts.
    Units of different products are never added together."""
    products: dict[str, dict[str, Any]] = {}
    warehouses: dict[str, dict[str, Any]] = {}
    categories: dict[str, dict[str, Any]] = {}
    by_status: dict[str, int] = {}
    for r in rows:
        name = str(r.get("product_name") or "Unknown")
        p = products.setdefault(name, {"product": name, "category": r.get("category_name"), "uom": r.get("uom"), "quantity": 0.0, "available_qty": 0.0,
                                       "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "warehouses": 0, "lines_out_of_stock": 0})
        for k in ("quantity", "available_qty", "reserved_qty", "damaged_qty", "expired_qty"):
            p[k] = round(p[k] + _money(r.get(k)), 3)
        p["warehouses"] += 1
        p["lines_out_of_stock"] += _money(r.get("available_qty")) <= 0
        status = str(r.get("inventory_status") or "Unknown")
        by_status[status] = by_status.get(status, 0) + 1
        wname = str(r.get("warehouse_name") or "Unknown")
        w = warehouses.setdefault(wname, {"warehouse": wname, "product_lines": 0, "out_of_stock_lines": 0, "low_stock_lines": 0})
        w["product_lines"] += 1
        w["out_of_stock_lines"] += status == "Out of Stock"
        w["low_stock_lines"] += status == "Low Stock"
        cname = str(r.get("category_name") or "Uncategorised")
        c = categories.setdefault(cname, {"category": cname, "products": set(), "lines": 0})
        c["products"].add(name)
        c["lines"] += 1

    everywhere = sorted(p["product"] for p in products.values() if p["available_qty"] <= 0)
    somewhere = sorted(p["product"] for p in products.values() if p["lines_out_of_stock"] and p["available_qty"] > 0)
    ranked = sorted(products.values(), key=lambda p: (-p["available_qty"], p["product"]))
    out: dict[str, Any] = {
        "lines": len(rows), "products": len(products), "warehouses": len(warehouses), "by_status": by_status,
        "out_of_stock_everywhere": {"count": len(everywhere), "products": everywhere[:20]},
        "out_of_stock_in_some_warehouses": {"count": len(somewhere), "products": somewhere[:20]},
        "by_warehouse": sorted(warehouses.values(), key=lambda w: w["warehouse"]),
        "by_category": sorted(({"category": c["category"], "products": len(c["products"]), "lines": c["lines"]} for c in categories.values()),
                              key=lambda c: -c["products"]),
        "by_product": {"top_by_available": ranked[:_TOP], "lowest_available": sorted(products.values(), key=lambda p: (p["available_qty"], p["product"]))[:_TOP]},
        "units": "quantities are in each product's own unit and are only added for one product across its warehouses",
    }
    if product:
        needle = product.strip().lower()
        out["by_product"]["matching"] = [p for p in ranked if needle in p["product"].lower()]
        out["lines_of_matching"] = [{k: r.get(k) for k in ("product_name", "warehouse_name", "available_qty", "reserved_qty", "damaged_qty", "expired_qty",
                                                          "inventory_status", "uom")} for r in rows if needle in str(r.get("product_name") or "").lower()][:40]
    return out


# ---- stock adjustments -----------------------------------------------------------------------------

REASON_LABELS = {"MT-OUT-DAMAGE": "Damaged", "MT-OUT-EXPIRED": "Expired", "MT-IN-ADJUSTMENT": "Manual increase"}
ADJUSTMENT_FIELDS: list[Any] = ["product_name", "warehouse_name", "batch_number", "adjustment", "reason", "performed_by", "remarks", "created_at",
                                "reason_label", "direction", "units", "created_on", "days_ago"]
ADJUSTMENT_SCAN_FIELDS: list[Any] = ["sku_id", *[f for f in ADJUSTMENT_FIELDS if f not in ("reason_label", "direction", "units", "created_on", "days_ago")]]


def add_adjustment_flags(row: dict[str, Any], today: date) -> None:
    """reason_label   Damaged, Expired or Manual increase (the backend sends the movement code, MT-OUT-DAMAGE and so on)
    direction         increase or decrease, units the size of the change, created_on and days_ago the date"""
    change = _money(row.get("adjustment"))
    day = _day(row.get("created_at"))
    row["performed_by"] = _person(row.get("performed_by")) or "-"
    row.update(reason_label=REASON_LABELS.get(str(row.get("reason")), row.get("reason")), direction="increase" if change > 0 else "decrease" if change < 0 else "none",
               units=abs(change), created_on=day.isoformat() if day else None, days_ago=(today - day).days if day else None)


def add_adjustment_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    items = [r for r in rows if isinstance(r, dict)]
    added = removed = 0.0
    by_reason: dict[str, int] = {}
    by_person: dict[str, int] = {}
    for row in items:
        add_adjustment_flags(row, today)
        added += row["units"] if row["direction"] == "increase" else 0
        removed += row["units"] if row["direction"] == "decrease" else 0
        by_reason[str(row["reason_label"])] = by_reason.get(str(row["reason_label"]), 0) + 1
        if row["performed_by"] != "-":
            by_person[row["performed_by"]] = by_person.get(row["performed_by"], 0) + 1
    return {"page_totals": {
        "scope": "only the adjustments on this page, not every match; use rows_total for the full count. Units of different products are added here only to show size",
        "adjustments": len(items), "units_added": round(added, 3), "units_removed": round(removed, 3), "by_reason": by_reason, "by_person": _top(by_person)}}


# ---- stock transfers -------------------------------------------------------------------------------

TRANSFER_FIELDS: list[Any] = ["product_name", "from_warehouse", "to_warehouse", "quantity", "performed_by", "batch_number", "available_before",
                              "available_after", "created_at", "route", "created_on", "days_ago"]
TRANSFER_SCAN_FIELDS: list[Any] = ["sku_id", *[f for f in TRANSFER_FIELDS if f not in ("route", "created_on", "days_ago")]]


def add_transfer_flags(row: dict[str, Any], today: date) -> None:
    day = _day(row.get("created_at"))
    row["performed_by"] = _person(row.get("performed_by")) or "-"
    row.update(route=f"{row.get('from_warehouse')} to {row.get('to_warehouse')}", created_on=day.isoformat() if day else None,
               days_ago=(today - day).days if day else None)


def add_transfer_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    items = [r for r in rows if isinstance(r, dict)]
    by_route: dict[str, int] = {}
    by_product: dict[str, float] = {}
    by_person: dict[str, int] = {}
    for row in items:
        add_transfer_flags(row, today)
        by_route[row["route"]] = by_route.get(row["route"], 0) + 1
        by_product[str(row.get("product_name"))] = round(by_product.get(str(row.get("product_name")), 0) + _money(row.get("quantity")), 3)
        if row["performed_by"] != "-":
            by_person[row["performed_by"]] = by_person.get(row["performed_by"], 0) + 1
    return {"page_totals": {
        "scope": "only the transfers on this page, not every match; use rows_total for the full count",
        "transfers": len(items), "by_route": _top(by_route), "units_by_product": dict(sorted(by_product.items(), key=lambda kv: -kv[1])[:10]),
        "by_person": _top(by_person)}}


# ---- inventory audit log ---------------------------------------------------------------------------

INVENTORY_AUDIT_FIELDS: list[Any] = ["action_type", "product_name", "from_warehouse_name", "to_warehouse_name", "quantity", "batch_number",
                                     "performed_by", "remark", "created_at", "created_on", "days_ago"]
INVENTORY_AUDIT_SCAN_FIELDS: list[Any] = ["audit_id", "sku_id", "action_type", "from_warehouse_name", "to_warehouse_name", "product_name", "quantity",
                                          "batch_number", "performed_by_name", "remark", "created_at"]


def add_inventory_audit_flags(row: dict[str, Any], today: date) -> None:
    """performed_by is the person's name (the backend's performed_by_name); created_on and days_ago are the date."""
    day = _day(row.get("created_at"))
    row["performed_by"] = _person(row.get("performed_by_name") or row.get("performed_by")) or "-"
    row.update(created_on=day.isoformat() if day else None, days_ago=(today - day).days if day else None)


def add_inventory_audit_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    items = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    for row in items:
        add_inventory_audit_flags(row, today)
        by_action[str(row.get("action_type") or "Unknown")] = by_action.get(str(row.get("action_type") or "Unknown"), 0) + 1
        if row["performed_by"] != "-":
            by_person[row["performed_by"]] = by_person.get(row["performed_by"], 0) + 1
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(items), "by_action": _top(by_action), "by_person": _top(by_person)}}


# ---- inventory analytics ---------------------------------------------------------------------------

_TREND_DAYS = 30
SUMMARY_FIELDS = ["total_inventory_value", "total_inventory_value_change_pct", "total_skus", "total_skus_change_pct", "low_stock_items",
                  "low_stock_change_pct", "out_of_stock_items", "out_of_stock_change_pct", "stock_turnover_rate", "stock_turnover_change",
                  "stock_turnover_days"]
INVENTORY_ANALYTICS_FIELDS: list[Any] = [
    "period",
    ("summary", SUMMARY_FIELDS),
    ("fast_moving_products", ["rank", "product_name", "category_name", "qty_moved"]),
    ("slow_moving_products", ["rank", "product_name", "category_name", "qty_moved"]),
    ("stock_availability", ["total", "available", "low_stock", "out_of_stock"]),
    ("inventory_value_by_category", ["category_name", "value", "share_pct"]),
    "inventory_value_summary",
    ("stock_aging", ["stock_status", "batch_count", "value", "share_pct"]),
]
INVENTORY_DEFINITIONS = {
    "scope": "a partner's analytics cover its own warehouses AND every warehouse of its dealers, sub-dealers and retailers, "
             "not only the partner's own stock; use get_stock_totals for the partner's own stock",
    "period": "the stock figures (value, SKUs, low and out of stock, availability, aging) are a snapshot of today, or as of date_to; "
              "turnover, fast and slow movers use the dates (the last 30 days when none are given)",
    "stock_turnover_rate": "cost of stock moved out, per year, over stock value (cost is estimated from the standard price)",
    "low_stock": "available is below the reorder level (25 units when none is set)",
}


def add_inventory_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    """The dates, ranks, shares and the turnover in days, in place."""
    from datetime import timedelta
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    end = _day(date_to) or om._today()
    start = _day(date_from) or end - timedelta(days=_TREND_DAYS - 1)
    snapshot = bool(date_from or date_to)
    record["period"] = {"movement_from": start.isoformat(), "movement_to": end.isoformat(), "days": (end - start).days + 1,
                        "stock_as_of": end.isoformat() if snapshot else om._today().isoformat(),
                        "basis": "as asked" if snapshot else f"live stock today; movement over the last {_TREND_DAYS} days"}
    summary = record.get("summary")
    if isinstance(summary, dict):
        rate = _money(summary.get("stock_turnover_rate"))
        summary["stock_turnover_days"] = round(365 / rate, 1) if rate > 0 else None
    for key in ("fast_moving_products", "slow_moving_products"):
        for i, row in enumerate((r for r in (record.get(key) or []) if isinstance(r, dict)), start=1):
            row["rank"] = i
    cats = [c for c in (record.get("inventory_value_by_category") or []) if isinstance(c, dict)]
    total_value = sum(_money(c.get("value")) for c in cats)
    for c in cats:
        c["share_pct"] = _pct(_money(c.get("value")), total_value)
    if cats:
        top = max(cats, key=lambda c: _money(c.get("value")))
        record["inventory_value_summary"] = {"categories": len(cats), "total_value": round(total_value, 2),
                                             "largest_category": {"category_name": top.get("category_name"), "value": _money(top.get("value"))}}
    aging = [a for a in (record.get("stock_aging") or []) if isinstance(a, dict)]
    aging_value = sum(_money(a.get("value")) for a in aging)
    for a in aging:
        a["share_pct"] = _pct(_money(a.get("value")), aging_value)
    return {"definitions": INVENTORY_DEFINITIONS}


# ---- warehouse details and managers ----------------------------------------------------------------

WAREHOUSE_FIELDS: list[Any] = ["warehouse_id", "name", "location_id", "address", "city", "state", "postal_code", "manager_name", "capacity",
                               "is_active", "has_stock", "has_manager", "status_label"]


def add_warehouse_figures(rows: list[Any]) -> dict[str, Any]:
    """has_manager    a manager is assigned; status_label Active or Inactive (inactive warehouses are listed here but not in stock views)"""
    items = [r for r in rows if isinstance(r, dict)]
    for w in items:
        w["has_manager"] = bool(w.get("manager_id") or w.get("manager_name"))
        w["status_label"] = "Active" if w.get("is_active") else "Inactive"
    return {"page_totals": {
        "warehouses": len(items), "active": sum(1 for w in items if w.get("is_active")), "inactive": sum(1 for w in items if not w.get("is_active")),
        "without_manager": sum(1 for w in items if not w["has_manager"]),
        "holding_stock": sum(1 for w in items if w.get("has_stock")),
        "total_capacity": round(sum(_money(w.get("capacity")) for w in items), 2)}}


MANAGER_FIELDS: list[Any] = ["name", "email", "mobile", "status", "is_active", "assigned", "availability"]


def add_manager_figures(rows: list[Any]) -> dict[str, Any]:
    """availability   'Running a warehouse', 'Free' or 'Inactive' (an inactive manager cannot be given a warehouse)"""
    items = [r for r in rows if isinstance(r, dict)]
    for m in items:
        m["availability"] = "Inactive" if m.get("is_active") is False else "Running a warehouse" if m.get("assigned") else "Free"
    return {"page_totals": {"managers": len(items), "assigned": sum(1 for m in items if m.get("assigned")),
                            "free": sum(1 for m in items if m["availability"] == "Free"), "active": sum(1 for m in items if m.get("is_active"))}}


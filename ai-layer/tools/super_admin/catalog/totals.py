"""Totals over every row of a Super Admin catalogue route: what the routes cannot return on their own.

Pure functions over rows already read (the tools read every page with sub_dealer_scan.scan_dicts, up to the shared page cap). Nothing here
calls the backend. Rules are in super_admin_catalog_metrics.py and partner/catalog_metrics.py.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.catalog.metrics import add_offer_flags
from tools.partner.catalog.totals import summarise_catalog
from tools.partner.orders.metrics import _day, _top
from tools.super_admin.catalog import metrics as cm

_EXAMPLES = 5


def summarise_partner_catalog(rows: list[dict[str, Any]], names: dict[str, str] | None = None, today: date | None = None) -> dict[str, Any]:
    """The partner catalogue totals: products, pricing, data quality, by category, brand and type, recent changes, and what needs attention.
    The admin product row has no stock, so the stock block of the partner summary is left out."""
    out = summarise_catalog([r for r in rows if isinstance(r, dict)], names, today)
    out.pop("stock", None)
    for key in ("out of stock", "low stock"):
        out.get("attention", {}).pop(key, None)
    for group in ("by_category", "by_brand", "by_product_type"):
        for g in out.get(group, []):
            g.pop("out_of_stock", None)
    return out


def summarise_offers(rows: list[dict[str, Any]], names: dict[str, str] | None = None, today: date | None = None) -> dict[str, Any]:
    """Counts of seasonal offers (price windows) by status today, owner, festival and category, the average seasonal discount, and the
    offers ending soon. One product can have several windows, so `products_with_offers` is counted by name."""
    today = today or om._today()
    offers = []
    for r in rows:
        if isinstance(r, dict):
            probe = dict(r)
            add_offer_flags(probe, today, names)
            offers.append(probe)

    def counts(key) -> dict[str, int]:
        out: dict[str, int] = {}
        for o in offers:
            label = str(key(o) or "Not set")
            out[label] = out.get(label, 0) + 1
        return out

    discounts = [o["seasonal_discount_pct"] for o in offers if o["seasonal_discount_pct"] is not None]
    states: dict[str, int] = {}
    for o in offers:
        for s in (o.get("states") or []) if isinstance(o.get("states"), list) else []:
            states[str(s)] = states.get(str(s), 0) + 1
    ending = sorted((o for o in offers if o["status_today"] == "active" and o["days_left"] is not None and o["days_left"] <= 7),
                    key=lambda o: o["days_left"])
    return {
        "offers": len(offers), "by_status": counts(lambda o: o["status_today"]),
        "products_with_offers": len({str(o.get("name")) for o in offers if o.get("name")}),
        "owners_with_offers": len({str(o.get("parent_id")) for o in offers if o.get("parent_id")}),
        "avg_seasonal_discount_pct": round(sum(discounts) / len(discounts), 1) if discounts else None,
        "biggest_discount_pct": max(discounts) if discounts else None,
        "by_owner": _top(counts(lambda o: o.get("parent_id")), 10), "by_festival": _top(counts(lambda o: o.get("festival")), 10),
        "by_category": _top(counts(lambda o: o.get("category") or o.get("category_id")), 10), "by_state": _top(states, 10),
        "ending_within_7_days": {"count": len(ending), "examples": [{"name": o.get("name"), "days_left": o["days_left"]} for o in ending[:_EXAMPLES]]},
    }


def summarise_audit(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Counts of catalogue changes by record type, action, person and day, the busiest day, and the newest and oldest entry."""
    today = today or om._today()
    entries = []
    for r in rows:
        if isinstance(r, dict):
            probe = dict(r)
            cm.add_audit_row_figures(probe, today)
            entries.append(probe)

    def counts(key) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in entries:
            label = key(e)
            if label and label != "-":
                out[str(label)] = out.get(str(label), 0) + 1
        return out

    by_day = counts(lambda e: e["created_on"])
    last_30 = [e for e in entries if e["days_ago"] is not None and e["days_ago"] <= 30]
    last_7 = [e for e in entries if e["days_ago"] is not None and e["days_ago"] <= 7]
    busiest = max(by_day.items(), key=lambda kv: (kv[1], kv[0])) if by_day else None
    products = counts(lambda e: e.get("product_name") if e.get("entity_type") == "PRODUCT" else None)
    return {
        "entries": len(entries), "last_7_days": len(last_7), "last_30_days": len(last_30),
        "by_record_type": _top(counts(lambda e: e.get("entity_type")), 10), "by_action": _top(counts(lambda e: e.get("action_type")), 10),
        "by_person": _top(counts(lambda e: e.get("performed_by_name")), 10), "most_changed_products": _top(products, 10),
        "busiest_day": {"day": busiest[0], "entries": busiest[1]} if busiest else None,
        "newest_on": max(by_day) if by_day else None, "oldest_on": min(by_day) if by_day else None,
    }

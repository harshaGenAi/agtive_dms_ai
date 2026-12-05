"""What the influencer campaign tools return, and the figures worked out for them.

Backend: campaign_service/router.py /campaigns/my/... (all through _influencer_svc: the influencer is resolved from the caller's own
user_id, never from the request) and /campaigns/referral-links/by-product/{sku_id}. Rules used here:
  commission status   CS001 pending, CS002 approved (credited to the wallet), CS003 rejected
  live campaign       the backend's `is_live`: status Active and today inside the start and end dates
  today               the India calendar day
The joined, joined-partners and referral-links routes send every row in one reply with no paging, so the tools read them whole and
filter, sort and page here. Privacy: the partners route sends each partner's email and mobile (dropped by the field list), referral
rows carry internal ids (dropped), and farmer names on orders are reduced to a name. Free text (description, objective) is masked.
The fields left out, and why, are in tasks/2026-12-04/influencer-campaigns-infcampaigns/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.campaigns.metrics import (ATTRIBUTION_FLAG_FIELDS, CAMPAIGN_FLAG_FIELDS, COMMISSION_STATUS_LABEL, add_attribution_list_figures,
                                        add_campaign_flags)
from tools.partner.orders.metrics import _day, _money, _pct, _person
from tools.partner.support.metrics import clean_text

PRODUCT_NAMES_SHOWN = 8
TOP = 10

JOINED_FIELDS: list[Any] = [
    "campaign_id", "name", "status_id", "effective_status_name", "is_live", "partner_name", "tier", "start_date", "end_date", "joined_at",
    "orders", "commission", "avg_commission_per_order", "product_count", "product_names", *CAMPAIGN_FLAG_FIELDS]
NEW_FIELDS: list[Any] = [
    "campaign_id", "name", "campaign_type_name", "effective_status_name", "is_live", "is_open", "partner_id", "objective", "start_date",
    "end_date", "promocode", "qr_applicable", "product_count", "published_at", *CAMPAIGN_FLAG_FIELDS]
PARTNER_FIELDS: list[Any] = ["partner_id", "partner_code", "name", "website", "city", "state",
                             "campaigns_joined", "live_campaigns", "orders", "commission"]
DETAIL_FIELDS: list[Any] = [
    "campaign_id", "name", "campaign_type_name", "effective_status_name", "is_live", "is_open", "joined", "partner_name", "description",
    "objective", "start_date", "end_date", "promocode", "qr_applicable", "published_at", "product_count", "tier", "has_document",
    ("performance_overview", ["total_orders", "revenue_generated", "commission_earned", "commission_rate", "avg_commission_per_order"]),
    ("products", ["product_name", "sku_id", "allocated", "referral_url"]), "products_allocated", "products_not_allocated", *CAMPAIGN_FLAG_FIELDS]
LINK_FIELDS: list[Any] = ["campaign_id", "campaign_name", "sku_id", "product_name", "referral_code", "referral_url", "click_count",
                          "click_share_pct", "created_at"]
PRODUCT_LINK_FIELDS: list[Any] = [
    "skuId", "productName", "campaignCount", "joined_count", "promotable_count", "total_clicks", "referralUrl",
    ("campaigns", ["campaignId", "campaignName", "effectiveStatus", "isLive", "isOpen", "startDate", "endDate", "promocode", "referralCode",
                   "referralUrl", "clickCount", "joined", "canPromote", "productUnmapped"])]
ORDER_FIELDS: list[Any] = [
    "order_number", "order_status", "farmer_name", "campaign_id", "campaign_name", "product_name", "order_value", "commission_amount",
    "commission_status_id", "commission_status", "created_at", *ATTRIBUTION_FLAG_FIELDS]
ORDER_SCAN_FIELDS: list[Any] = [
    "order_number", "order_status", "farmer_name", "campaign_id", "campaign_name", "product_name", "order_value", "commission_amount",
    "commission_status_id", "commission_status", "created_at"]


def dicts(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _mask(row: dict[str, Any], key: str, size: int) -> None:
    if isinstance(row.get(key), str):
        row[key] = clean_text(row[key], size)[0]


def _count(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        label = str(r.get(key) or "Unknown")
        out[label] = out.get(label, 0) + 1
    return out


# ---- joined campaigns --------------------------------------------------------------------------------

def add_joined_row(row: dict[str, Any], today) -> None:
    """Dates, product names and the commission per order of one joined campaign, set in place."""
    add_campaign_flags(row, today)
    products = [p for p in (row.get("products") or []) if isinstance(p, dict)]
    names = [str(p["product_name"]) for p in products if p.get("product_name")]
    row["product_names"] = names[:PRODUCT_NAMES_SHOWN]
    row["product_count"] = len(products)
    orders = row.get("orders")
    row["avg_commission_per_order"] = round(_money(row.get("commission")) / orders, 2) if isinstance(orders, (int, float)) and orders else None
    _mask(row, "partner_name", 100)


def prepare_joined(rows: list[dict[str, Any]]) -> None:
    today = om._today()
    for r in rows:
        add_joined_row(r, today)


def _by_partner(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        name = str(r.get("partner_name") or "Unknown")
        g = groups.setdefault(name, {"partner": name, "campaigns": 0, "live": 0, "orders": 0, "commission": 0.0})
        g["campaigns"] += 1
        g["live"] += bool(r.get("is_live"))
        g["orders"] += int(r.get("orders") or 0) if isinstance(r.get("orders"), (int, float)) else 0
        g["commission"] = round(g["commission"] + _money(r.get("commission")), 2)
    return sorted(groups.values(), key=lambda g: (-g["commission"], g["partner"]))


def _orders_of(row: dict[str, Any]) -> int:
    return int(row["orders"]) if isinstance(row.get("orders"), (int, float)) and not isinstance(row.get("orders"), bool) else 0


def joined_totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts and money over every joined campaign in `rows` (flags already added by prepare_joined)."""
    orders = sum(_orders_of(r) for r in rows)
    commission = round(sum(_money(r.get("commission")) for r in rows), 2)
    ranked = sorted(rows, key=lambda r: (-_money(r.get("commission")), str(r.get("name"))))
    return {
        "campaigns": len(rows), "live": sum(bool(r.get("is_live")) for r in rows),
        "ending_soon": sum(bool(r.get("is_ending_soon")) for r in rows),
        "by_status": _count(rows, "effective_status_name"),
        "orders": orders, "commission": commission, "avg_commission_per_order": round(commission / orders, 2) if orders else None,
        "campaigns_with_no_orders": sum(not _orders_of(r) for r in rows),
        "top_by_commission": [{"campaign_id": r.get("campaign_id"), "name": r.get("name"), "orders": r.get("orders"),
                               "commission": r.get("commission")} for r in ranked[:3] if _money(r.get("commission"))],
        "by_partner": _by_partner(rows)[:TOP], "by_tier": _count([r for r in rows if r.get("tier")], "tier"),
    }


# ---- joined partners ---------------------------------------------------------------------------------

def add_partner_figures(partners: list[dict[str, Any]], joined: list[dict[str, Any]] | None) -> None:
    """Campaigns joined, live, orders and commission per partner, matched on the partner name (the joined-campaigns route has no id).
    All four are None when the joined campaigns could not be read."""
    by = {g["partner"]: g for g in _by_partner(joined)} if joined is not None else None
    for p in partners:
        _mask(p, "name", 100)
        g = by.get(str(p.get("name"))) if by is not None else None
        if by is None:
            p.update(campaigns_joined=None, live_campaigns=None, orders=None, commission=None)
        else:
            p.update(campaigns_joined=g["campaigns"] if g else 0, live_campaigns=g["live"] if g else 0,
                     orders=g["orders"] if g else 0, commission=g["commission"] if g else 0.0)


# ---- campaigns not joined yet ------------------------------------------------------------------------

def add_new_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    items = dicts(rows)
    for c in items:
        add_campaign_flags(c, today)
        _mask(c, "objective", 300)
        _mask(c, "name", 150)
    return {"page_totals": {
        "scope": "only the campaigns on this page, not every match; use rows_total for the full count",
        "campaigns": len(items), "live": sum(bool(c.get("is_live")) for c in items), "open": sum(bool(c.get("is_open")) for c in items),
        "ending_soon": sum(bool(c.get("is_ending_soon")) for c in items), "by_status": _count(items, "effective_status_name")}}


# ---- one campaign ------------------------------------------------------------------------------------

def add_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Dates, link counts and the performance ratios of one campaign. `joined` was set by the tool from the joined list (None if unknown)."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_campaign_flags(record, om._today())
    record["has_document"] = bool(record.get("campaign_document"))
    for key, size in (("description", 400), ("objective", 300), ("partner_name", 100), ("name", 150)):
        _mask(record, key, size)
    products = [p for p in (record.get("products") or []) if isinstance(p, dict)]
    record["products_allocated"] = sum(bool(p.get("allocated")) for p in products)
    record["products_not_allocated"] = len(products) - record["products_allocated"]
    perf = record.get("performance_overview")
    if isinstance(perf, dict):
        orders = perf.get("total_orders")
        perf["avg_commission_per_order"] = round(_money(perf.get("commission_earned")) / orders, 2) if isinstance(orders, (int, float)) and orders else None
    return {}


# ---- referral links ----------------------------------------------------------------------------------

def _clicks(link: dict[str, Any]) -> int:
    value = link.get("click_count")
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def prepare_links(links: list[dict[str, Any]]) -> None:
    clicks = sum(_clicks(l) for l in links)
    for l in links:
        l["click_share_pct"] = _pct(_clicks(l), clicks)


def link_totals(links: list[dict[str, Any]]) -> dict[str, Any]:
    clicks = [_clicks(l) for l in links]
    by: dict[str, dict[str, Any]] = {}
    for l, c in zip(links, clicks):
        name = str(l.get("campaign_name") or "Unknown")
        g = by.setdefault(name, {"campaign": name, "links": 0, "clicks": 0})
        g["links"] += 1
        g["clicks"] += c
    top = max(links, key=_clicks, default=None)
    return {"links": len(links), "total_clicks": sum(clicks), "links_with_clicks": sum(c > 0 for c in clicks),
            "links_with_no_clicks": sum(c == 0 for c in clicks), "campaigns": len(by),
            "avg_clicks_per_link": round(sum(clicks) / len(links), 1) if links else None,
            "top_link": {"campaign_name": top.get("campaign_name"), "product_name": top.get("product_name"), "clicks": _clicks(top)}
            if top and _clicks(top) else None,
            "by_campaign": sorted(by.values(), key=lambda g: (-g["clicks"], g["campaign"]))[:TOP]}


def add_product_link_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    camps = [c for c in (record.get("campaigns") or []) if isinstance(c, dict)]
    record["joined_count"] = sum(bool(c.get("joined")) for c in camps)
    record["promotable_count"] = sum(bool(c.get("canPromote")) for c in camps)
    record["total_clicks"] = sum(_clicks({"click_count": c.get("clickCount")}) for c in camps)
    for c in camps:
        _mask(c, "campaignName", 150)
    return {}


# ---- campaign orders (the commission entries) --------------------------------------------------------

def _names(rows: list[dict[str, Any]]) -> None:
    for r in rows:
        r["farmer_name"] = _person(r.get("farmer_name"))


def add_order_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Farmer reduced to a name, commission_pct, is_pending and days_pending per row; this page's totals for the note."""
    _names(dicts(rows))
    note = add_attribution_list_figures(rows)
    page = note.get("page_totals")
    if isinstance(page, dict):
        page["scope"] = "only the orders on this page, not every match; use rows_total for the count and get_influencer_commission_totals for every order"
    return note


def _label(row: dict[str, Any]) -> str:
    return COMMISSION_STATUS_LABEL.get(str(row.get("commission_status_id")), str(row.get("commission_status") or "Unknown"))


def _group(rows: list[dict[str, Any]], key: str, id_key: str | None = None) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        name = str(r.get(key) or "Unknown")
        g = groups.setdefault(name, {"name": name, **({"id": r.get(id_key)} if id_key else {}), "orders": 0, "order_value": 0.0,
                                     "commission": 0.0, "pending_commission": 0.0})
        g["orders"] += 1
        g["order_value"] = round(g["order_value"] + _money(r.get("order_value")), 2)
        g["commission"] = round(g["commission"] + _money(r.get("commission_amount")), 2)
        if _label(r) == "Pending":
            g["pending_commission"] = round(g["pending_commission"] + _money(r.get("commission_amount")), 2)
    return sorted(groups.values(), key=lambda g: (-g["commission"], -g["order_value"], g["name"]))


def summarise_orders(rows: list[Any], today=None) -> dict[str, Any]:
    """Everything the commission totals tool reports for one set of attributed orders (every page already read)."""
    today = today or om._today()
    rows = dicts(rows)
    _names(rows)
    value = round(sum(_money(r.get("order_value")) for r in rows), 2)
    commission = round(sum(_money(r.get("commission_amount")) for r in rows), 2)
    by_status: dict[str, dict[str, Any]] = {}
    by_order_status: dict[str, dict[str, Any]] = {}
    months: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = by_status.setdefault(_label(r), {"orders": 0, "commission": 0.0})
        g["orders"] += 1
        g["commission"] = round(g["commission"] + _money(r.get("commission_amount")), 2)
        o = by_order_status.setdefault(str(r.get("order_status") or "Unknown"), {"orders": 0, "order_value": 0.0})
        o["orders"] += 1
        o["order_value"] = round(o["order_value"] + _money(r.get("order_value")), 2)
        day = _day(r.get("created_at"))
        m = months.setdefault(day.strftime("%Y-%m") if day else "unknown", {"orders": 0, "order_value": 0.0, "commission": 0.0})
        m["orders"] += 1
        m["order_value"] = round(m["order_value"] + _money(r.get("order_value")), 2)
        m["commission"] = round(m["commission"] + _money(r.get("commission_amount")), 2)
    pending = [r for r in rows if str(r.get("commission_status_id")) == "CS001"]
    ages = [(today - d).days for d in (_day(r.get("created_at")) for r in pending) if d]
    farmers = _group([r for r in rows if r.get("farmer_name")], "farmer_name")
    campaigns, products = _group(rows, "campaign_name", "campaign_id"), _group(rows, "product_name")
    pend = by_status.get("Pending", {})
    return {
        "orders": len(rows), "order_value": value, "avg_order_value": round(value / len(rows), 2) if rows else None,
        "commission": commission, "avg_commission_per_order": round(commission / len(rows), 2) if rows else None,
        "commission_pct_of_value": _pct(commission, value),
        "pending_commission": pend.get("commission", 0.0), "approved_commission": by_status.get("Approved", {}).get("commission", 0.0),
        "rejected_commission": by_status.get("Rejected", {}).get("commission", 0.0),
        "by_commission_status": by_status, "by_order_status": by_order_status,
        "pending": {"orders": pend.get("orders", 0), "oldest_days": max(ages, default=None),
                    "avg_days_waiting": round(sum(ages) / len(ages), 1) if ages else None},
        "by_month": [{"month": k, **months[k]} for k in sorted(months)],
        "by_campaign": {"campaigns": len(campaigns), "top": campaigns[:TOP]},
        "by_product": {"products": len(products), "top": products[:TOP]},
        "by_farmer": {"farmers": len(farmers), "top": farmers[:TOP]},
    }

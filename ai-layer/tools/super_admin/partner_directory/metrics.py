"""What the Super Admin partner directory tools return, and the figures worked out for them (module `partner_directory`).

A directory entry records where one partner's own database lives and where it is in onboarding. The routes send the database login name
(`db_user`), port, secret provider and the ids of the staff who created and changed the entry (`created_by`, `updated_by`); none of
that is returned. The password reference (`secret_ref`) is never sent by the backend. The host and database name are kept: they are
what an operator asks about, they are not a credential, and the role is Super Admin only. Nothing here calls the backend.

Rules used here:
  usable      status is active AND the schema is provisioned (partner_synced APPROVAL_PENDING or ACTIVE)
  free        status active, partner_synced NEW: a database no partner has been given yet
  today       the India calendar day
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.catalog.metrics import PRODUCT_LIST_KEPT
from tools.partner.catalog.totals import summarise_catalog
from tools.partner.orders.metrics import _day, _money, _pct

# ---- directory entries -------------------------------------------------------------------------------

ENTRY_FLAG_FIELDS = ("stage", "is_assigned", "is_usable", "is_free", "days_since_created", "days_since_updated")
ENTRY_FIELDS: list[Any] = ["partner_directory_id", "partner_id", "name", "db_host", "db_name", "status", "partner_synced",
                           "total_schemas", "created_at", "updated_at", *ENTRY_FLAG_FIELDS]

STAGE_MEANING = {
    "free database, not given to a partner yet": "status active, partner_synced NEW",
    "given to a partner, waiting for approval": "partner_synced APPROVAL_PENDING",
    "live": "partner_synced ACTIVE",
}


def _stage(status: str, synced: str) -> str:
    if status == "failed":
        return "connection or provisioning failed"
    if status == "inactive":
        return "switched off"
    return {"NEW": "free database, not given to a partner yet", "APPROVAL_PENDING": "given to a partner, waiting for approval",
            "ACTIVE": "live"}.get(synced, f"active, {synced or 'unknown state'}")


def add_entry_flags(row: dict[str, Any], today: date | None = None) -> None:
    """stage              one plain-words state from status and partner_synced
    is_assigned           a partner is linked (partner_id set)
    is_usable             active and the schema is provisioned
    is_free               active, NEW and not linked to a partner
    days_since_created / days_since_updated   in days"""
    today = today or om._today()
    status, synced = str(row.get("status") or "").lower(), str(row.get("partner_synced") or "").upper()
    created, updated = _day(row.get("created_at")), _day(row.get("updated_at"))
    row.update(stage=_stage(status, synced), is_assigned=bool(row.get("partner_id")),
               is_usable=status == "active" and synced in ("APPROVAL_PENDING", "ACTIVE"),
               is_free=status == "active" and synced == "NEW" and not row.get("partner_id"),
               days_since_created=(today - created).days if created else None,
               days_since_updated=(today - updated).days if updated else None)


def _counts(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        label = str(r.get(key) or "Unknown")
        out[label] = out.get(label, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def add_entry_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    for e in entries:
        add_entry_flags(e, today)
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count or admin_get_partner_directory_totals",
        "entries": len(entries), "by_status": _counts(entries, "status"), "by_partner_synced": _counts(entries, "partner_synced"),
        "usable": sum(e["is_usable"] for e in entries), "free": sum(e["is_free"] for e in entries),
    }}


def add_entry_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_entry_flags(record)
    return {}


AVAILABLE_FIELDS: list[Any] = ["partner_directory_id", "partner_id", "name", "db_host", "db_name", "status", "partner_synced",
                               "total_schemas", "created_at", *ENTRY_FLAG_FIELDS]


def add_available_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    for e in entries:
        add_entry_flags(e, today)
    return {"totals": {"available_databases": len(entries), "already_linked_to_a_partner": sum(e["is_assigned"] for e in entries),
                       "meaning": "databases that are active and NEW; the backend does not filter out ones already linked to a partner"}}


def summarise_directory(entries: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Counts over the whole directory."""
    today = today or om._today()
    rows = [dict(e) for e in entries]
    for r in rows:
        add_entry_flags(r, today)
    cross: dict[str, dict[str, int]] = {}
    for r in rows:
        group = cross.setdefault(str(r.get("status") or "Unknown"), {})
        key = str(r.get("partner_synced") or "Unknown")
        group[key] = group.get(key, 0) + 1
    recent = [r for r in rows if r["days_since_created"] is not None and r["days_since_created"] <= 30]
    named = lambda hit: [str(r.get("name")) for r in hit[:10]]
    return {
        "entries": len(rows), "by_status": _counts(rows, "status"), "by_partner_synced": _counts(rows, "partner_synced"),
        "status_by_partner_synced": cross,
        "usable": sum(r["is_usable"] for r in rows), "live": sum(r["stage"] == "live" for r in rows),
        "waiting_for_approval": sum(r["stage"].startswith("given to a partner") for r in rows),
        "free_databases": sum(r["is_free"] for r in rows), "linked_to_a_partner": sum(r["is_assigned"] for r in rows),
        "failed": {"count": sum(str(r.get("status")) == "failed" for r in rows),
                   "names": named([r for r in rows if str(r.get("status")) == "failed"])},
        "inactive": {"count": sum(str(r.get("status")) == "inactive" for r in rows),
                     "names": named([r for r in rows if str(r.get("status")) == "inactive"])},
        "active_but_not_provisioned": sum(str(r.get("status")) == "active" and str(r.get("partner_synced")) == "NEW" and bool(r.get("partner_id"))
                                          for r in rows),
        "total_schemas": int(sum(_money(r.get("total_schemas")) for r in rows)),
        "created_last_30_days": len(recent), "newest": sorted(({"name": r.get("name"), "created_on": (_day(r.get("created_at")) or today).isoformat()}
                                                              for r in rows if r.get("created_at")), key=lambda x: x["created_on"], reverse=True)[:5],
        "stage_meaning": STAGE_MEANING,
    }


# ---- reachability ------------------------------------------------------------------------------------

REACH_FIELDS: list[Any] = ["partner_directory_id", "partner_id", "name", "db_host", "db_name", "status", "partner_synced",
                           "is_reachable", "reason", "reason_label", "response_time_ms", "checked_at"]
REASON_LABELS = {
    "connected": "connected", "timeout": "the server did not answer in time", "host_not_found": "the host name could not be found",
    "connection_refused": "the server refused the connection", "invalid_credentials": "the database rejected the saved login",
    "access_denied": "the database refused the login", "database_not_found": "the server is up but the database does not exist",
    "server_busy": "the server is busy or has no free connections", "ssl_error": "a secure connection could not be set up",
    "unsupported_secret_provider": "the secret provider is not supported",
}


def add_reach_figures(rows: list[Any]) -> dict[str, Any]:
    entries = [r for r in rows if isinstance(r, dict)]
    for e in entries:
        reason = str(e.get("reason") or "")
        e["reason_label"] = REASON_LABELS.get(reason, "an unclassified connection problem" if reason else None)
    times = [_money(e.get("response_time_ms")) for e in entries if e.get("is_reachable")]
    down = [e for e in entries if e.get("is_reachable") is False]
    slow = sorted((e for e in entries if e.get("is_reachable")), key=lambda e: -_money(e.get("response_time_ms")))[:3]
    return {"totals": {
        "scope": "every active, provisioned partner database, each probed once just now (5 second limit)",
        "partners_checked": len(entries), "reachable": sum(1 for e in entries if e.get("is_reachable")), "unreachable": len(down),
        "unreachable_pct": _pct(len(down), len(entries)), "unreachable_partners": [str(e.get("name")) for e in down[:15]],
        "by_reason": _counts([e for e in down], "reason"),
        "avg_response_ms": round(sum(times) / len(times), 1) if times else None, "max_response_ms": int(max(times)) if times else None,
        "slowest_reachable": [{"name": e.get("name"), "response_time_ms": int(_money(e.get("response_time_ms")))} for e in slow],
    }}


# ---- a partner's own products ------------------------------------------------------------------------

_FLAGS = ("mrp_discount_pct", "has_image", "has_price", "is_on_offer", "selling_above_mrp", "attention", "days_since_added")
# The backend's isolated product row has no stock quantity or status, so those catalog fields are never present here.
PRODUCT_FIELDS: list[Any] = [*[f for f in PRODUCT_LIST_KEPT if f not in ("stock_quantity", "stock_status")], "brand_id", "status_id", *_FLAGS]
PRODUCT_SCAN_FIELDS: list[Any] = [*[f for f in PRODUCT_LIST_KEPT if f not in ("stock_quantity", "stock_status")], "brand_id", "status_id", "image_url"]


def add_product_page_figures(rows: list[Any]) -> dict[str, Any]:
    from tools.partner.catalog.metrics import add_product_flags
    today = om._today()
    products = [r for r in rows if isinstance(r, dict)]
    for p in products:
        add_product_flags(p, today, None)
        p.pop("category", None)
        p.pop("subcategory", None)
        p.pop("child_category", None)
    return {"page_totals": {
        "scope": "only the products on this page, not every match; use rows_total for the full count or admin_get_partner_isolated_product_totals",
        "products": len(products), "published": sum(bool(p.get("is_published")) for p in products),
        "active": sum(bool(p.get("is_active")) for p in products), "no_price": sum(not p["has_price"] for p in products),
        "no_image": sum(not p["has_image"] for p in products), "on_offer": sum(p["is_on_offer"] for p in products),
        "needing_attention": sum(bool(p["attention"]) for p in products),
    }}


def summarise_products(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The partner catalog summary over every product read, without the parts this route cannot fill (category names, stock)."""
    out = summarise_catalog(rows, None)
    out.pop("by_category", None)
    out.pop("stock", None)
    out["attention"] = {k: v for k, v in out.get("attention", {}).items() if k not in ("out of stock", "low stock")}
    return out

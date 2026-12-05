"""What the Super Admin promocode tools return, and the figures worked out for them (Promocode Management).

Routes (promotion_service/router.py, Super Admin only): list, stats, one promocode, and the redemptions of one promocode. The backend sends
19 fields per promocode, including the ids of the people a private code is for (eligible_user_ids), the ids of the staff who created and
last changed it, and a status that is only ever stored (nothing flips a code to expired when its end date passes: AD-R2). Each tool keeps
what a question needs and adds ready-made figures. Every field left out is listed in tasks/2026-12-04/super_admin-promotions-admpromotions/.

Nothing here calls the backend. Helpers tolerate a missing or odd shape and leave the row alone. Rules used here:
  effective_status  what the code is today by the India date: `expired` when stored as expired or the end date has passed, `scheduled`
                    when active but not started yet, `exhausted` when the total usage limit is reached, else the stored status
  is_live           stored active, inside its dates and not exhausted: a customer can use it now
  usage_pct         current_usage as a share of total_usage_limit (empty without a limit)
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.audit.metrics import clean_text
from tools.partner.orders.metrics import _day, _pct, _person, _top

NEAR_LIMIT_PCT = 80
EXPIRING_DAYS = 7

PROMO_KEPT = ["promocode_id", "code", "description", "discount_type", "discount_value", "max_discount_cap", "min_order_value", "valid_from",
              "valid_to", "usage_limit_per_user", "total_usage_limit", "visibility", "status", "current_usage", "created_at"]
PROMO_FLAG_FIELDS = ("discount_label", "effective_status", "is_live", "days_left", "days_to_start", "uses_left", "usage_pct", "is_exhausted",
                     "lapsed_but_active", "eligible_user_count")
PROMO_FIELDS: list[Any] = [*PROMO_KEPT, *PROMO_FLAG_FIELDS]
# What a scan reads: the kept fields, plus the audience list (only to count it).
PROMO_SCAN_FIELDS: list[Any] = [*PROMO_KEPT, "eligible_user_ids"]


def _num(value: Any) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


def _amount(value: Any) -> str:
    n = _num(value)
    return "?" if n is None else (str(int(n)) if n == int(n) else f"{n:.2f}")


def add_promo_flags(row: dict[str, Any], today: date | None = None) -> None:
    """The PROMO_FLAG_FIELDS of one promocode, set in place; description is masked, the audience list becomes a count.

    discount_label     '10% off, up to 200' or '100 off' (rupees)
    effective_status   see the module note
    is_live            can be used today
    days_left          days until it ends (live or scheduled codes); days_to_start  days until it starts (scheduled codes)
    uses_left          total_usage_limit minus current_usage (empty without a total limit)
    usage_pct          share of the total limit used
    is_exhausted       the total limit is reached
    lapsed_but_active  stored active although the end date has passed (the backend never flips it)
    eligible_user_count  how many people a private code is for (their ids are not shown)
    """
    today = today or om._today()
    stored = str(row.get("status") or "").lower()
    start, end = _day(row.get("valid_from")), _day(row.get("valid_to"))
    used, limit = _num(row.get("current_usage")) or 0, _num(row.get("total_usage_limit"))
    exhausted = bool(limit is not None and limit > 0 and used >= limit)
    past, future = bool(end and today > end), bool(start and today < start)
    if stored == "expired" or past:
        effective = "expired"
    elif stored == "active" and future:
        effective = "scheduled"
    elif stored == "active" and exhausted:
        effective = "exhausted"
    else:
        effective = stored or "unknown"
    pct, value, cap = row.get("discount_type") == "percentage", _amount(row.get("discount_value")), row.get("max_discount_cap")
    label = f"{value}% off" + (f", up to {_amount(cap)}" if pct and _num(cap) else "") if pct else f"{value} off"
    eligible = row.get("eligible_user_ids")
    row.update(
        description=clean_text(row["description"]) if row.get("description") else None, discount_label=label, effective_status=effective,
        is_live=effective == "active", days_left=(end - today).days if end and effective in ("active", "scheduled", "exhausted") else None,
        days_to_start=(start - today).days if effective == "scheduled" and start else None,
        uses_left=max(int(limit - used), 0) if limit is not None else None, usage_pct=_pct(used, limit) if limit else None,
        is_exhausted=exhausted, lapsed_but_active=bool(stored == "active" and past),
        eligible_user_count=len(eligible) if isinstance(eligible, list) else 0,
    )


def add_promo_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    promos = [r for r in rows if isinstance(r, dict)]
    by_effective: dict[str, int] = {}
    for p in promos:
        add_promo_flags(p, today)
        by_effective[p["effective_status"]] = by_effective.get(p["effective_status"], 0) + 1
    return {"page_totals": {
        "scope": "only the promocodes on this page, not every match; use rows_total, or admin_get_promocode_totals for every promocode",
        "promocodes": len(promos), "by_effective_status": by_effective, "live_now": sum(p["is_live"] for p in promos),
        "lapsed_but_active": sum(p["lapsed_but_active"] for p in promos), "redemptions": int(sum(_num(p.get("current_usage")) or 0 for p in promos)),
    }}


def add_promo_detail_figures(records: list[Any]) -> dict[str, Any]:
    for r in records:
        if isinstance(r, dict):
            add_promo_flags(r)
    return {}


# ---- redemptions ------------------------------------------------------------------------------------

USAGE_KEPT = ["user_name", "order_id", "discount_amount_applied", "used_at"]
USAGE_FIELDS: list[Any] = [*USAGE_KEPT, "used_on", "days_ago"]
# The scan keeps the person id, only to count distinct people; it never reaches the model.
USAGE_SCAN_FIELDS: list[Any] = [*USAGE_KEPT, "user_id"]


def add_usage_row_figures(row: dict[str, Any], today: date) -> None:
    """used_on / days_ago (India date); the person is a name only."""
    used = _day(row.get("used_at"))
    name = _person(row.get("user_name"))
    row.update(user_name=clean_text(name) if name else "-", used_on=used.isoformat() if used else None,
               days_ago=(today - used).days if used else None)


def _total(rows: list[dict[str, Any]]) -> float:
    return round(sum(_num(r.get("discount_amount_applied")) or 0 for r in rows), 2)


def add_usage_page_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    uses = [r for r in rows if isinstance(r, dict)]
    people = {str(r.get("user_id")) for r in uses if r.get("user_id")}
    for r in uses:
        add_usage_row_figures(r, today)
    return {"page_totals": {
        "scope": "only the redemptions on this page, not every one; use rows_total, or admin_get_promocode_usage_totals for the whole code",
        "redemptions": len(uses), "discount_applied": _total(uses), "people": len(people) or len({r["user_name"] for r in uses}),
    }}


def summarise_usage(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Totals over every redemption of one promocode: how many, the discount given in all and on average, how many different people and
    orders, the people who used it most (names only), and the first, last and busiest day."""
    today = today or om._today()
    uses = []
    for r in rows:
        if isinstance(r, dict):
            probe = dict(r)
            add_usage_row_figures(probe, today)
            uses.append(probe)
    amounts = [_num(u.get("discount_amount_applied")) or 0 for u in uses]
    people = {str(u.get("user_id")) for u in uses if u.get("user_id")}
    by_name: dict[str, int] = {}
    by_day: dict[str, int] = {}
    for u in uses:
        if u["user_name"] != "-":
            by_name[u["user_name"]] = by_name.get(u["user_name"], 0) + 1
        if u["used_on"]:
            by_day[u["used_on"]] = by_day.get(u["used_on"], 0) + 1
    busiest = max(by_day.items(), key=lambda kv: (kv[1], kv[0])) if by_day else None
    return {
        "redemptions": len(uses), "discount_applied_total": round(sum(amounts), 2),
        "discount_applied_avg": round(sum(amounts) / len(amounts), 2) if amounts else None,
        "biggest_discount": max(amounts) if amounts else None, "people": len(people) or len(by_name),
        "orders": len({str(u.get("order_id")) for u in uses if u.get("order_id")}),
        "last_7_days": sum(u["days_ago"] is not None and u["days_ago"] <= 7 for u in uses),
        "last_30_days": sum(u["days_ago"] is not None and u["days_ago"] <= 30 for u in uses),
        "top_people": _top(by_name, 10), "first_used_on": min(by_day) if by_day else None, "last_used_on": max(by_day) if by_day else None,
        "busiest_day": {"day": busiest[0], "redemptions": busiest[1]} if busiest else None,
    }


# ---- stat cards and totals --------------------------------------------------------------------------

STATS_FIELDS: list[Any] = ["total", "active", "expired", "inactive", "draft", "active_pct", "expired_pct", "inactive_pct", "draft_pct", "scope"]
STATS_SCOPE = ("the stored status of every code, deleted codes included (the route does not leave them out) and with no check of the end "
               "date, so a code past its end date still counts as active; admin_get_promocode_totals works the real figures")


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def add_stats_figures(records: list[Any]) -> dict[str, Any]:
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    total = _int(row.get("total"))
    row.update(active_pct=_pct(_int(row.get("active")), total), expired_pct=_pct(_int(row.get("expired")), total),
               inactive_pct=_pct(_int(row.get("inactive")), total), draft_pct=_pct(_int(row.get("draft")), total), scope=STATS_SCOPE)
    return {}


def summarise_promos(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Totals over every promocode read: counts by stored and by effective status, how many are live now, expiring within 7 days, lapsed but
    still stored active, exhausted or near their limit, by visibility and discount type, redemptions, the most used, and unused live codes."""
    today = today or om._today()
    promos = []
    for r in rows:
        if isinstance(r, dict):
            probe = dict(r)
            add_promo_flags(probe, today)
            promos.append(probe)

    def counts(key) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in promos:
            label = str(key(p) or "Not set")
            out[label] = out.get(label, 0) + 1
        return out

    live = [p for p in promos if p["is_live"]]
    expiring = sorted((p for p in live if p["days_left"] is not None and p["days_left"] <= EXPIRING_DAYS), key=lambda p: p["days_left"])
    near = [p for p in live if p["usage_pct"] is not None and p["usage_pct"] >= NEAR_LIMIT_PCT]
    used = sorted((p for p in promos if (_num(p.get("current_usage")) or 0) > 0), key=lambda p: -(_num(p.get("current_usage")) or 0))
    pct_values = [_num(p.get("discount_value")) for p in promos if p.get("discount_type") == "percentage" and _num(p.get("discount_value"))]
    flat_values = [_num(p.get("discount_value")) for p in promos if p.get("discount_type") == "flat_amount" and _num(p.get("discount_value"))]
    return {
        "promocodes": len(promos), "live_now": len(live), "by_stored_status": counts(lambda p: p.get("status")),
        "by_effective_status": counts(lambda p: p["effective_status"]), "by_visibility": counts(lambda p: p.get("visibility")),
        "by_discount_type": counts(lambda p: p.get("discount_type")),
        "lapsed_but_active": {"count": sum(p["lapsed_but_active"] for p in promos),
                              "codes": [p.get("code") for p in promos if p["lapsed_but_active"]][:10]},
        "expiring_within_7_days": {"count": len(expiring), "codes": [{"code": p.get("code"), "days_left": p["days_left"]} for p in expiring[:10]]},
        "near_usage_limit": {"count": len(near), "codes": [{"code": p.get("code"), "usage_pct": p["usage_pct"]} for p in near[:10]]},
        "exhausted": sum(p["is_exhausted"] for p in promos),
        "live_never_used": {"count": sum((_num(p.get("current_usage")) or 0) == 0 for p in live),
                            "codes": [p.get("code") for p in live if (_num(p.get("current_usage")) or 0) == 0][:10]},
        "redemptions_total": int(sum(_num(p.get("current_usage")) or 0 for p in promos)),
        "most_used": [{"code": p.get("code"), "redemptions": int(_num(p.get("current_usage")) or 0)} for p in used[:5]],
        "private_codes": sum(p.get("visibility") == "private" for p in promos),
        "avg_percentage_discount": round(sum(pct_values) / len(pct_values), 1) if pct_values else None,
        "avg_flat_discount": round(sum(flat_values) / len(flat_values), 2) if flat_values else None,
    }

"""What the influencer dashboard tools return, and the figures worked out for them (influencer Dashboard, /influencer/dashboard/...).

Every route is the caller's own (the service is built from the caller's influencer profile). The backend sends small, tidy
objects, so the work here is not trimming but getting the meaning right and adding what a question needs:

  window            the dates the figures cover, worked out from the period or dates the model gave (no filter at all = all time;
                    the backend then sends no growth percentages). The trend tool is the exception: with no dates its range follows
                    its granularity (daily = today, weekly = this week, monthly = this month)
  meaning           the dashboard's labels are not what they sound like: "referrals" is campaigns joined, "visits" is events attended
  previous / change worked back from each growth percent (previous = now / (1 + growth / 100))
  per-row shares, averages, totals and the best row, so the model does not add up rows itself

Units: money is rupees. In the action log the commission column holds rupees for an order and reward POINTS for a referral; the rows
here split it into commission_rs and points so the two are never added together.
Left out of every tool: ids that only join rows (farmer_user_id, attribution_id), the farmer's mobile, the currency code (always INR)
and the duplicate `conversions` on a campaign row (it always equals orders). The fields left out, and why, are in
tasks/2026-12-04/influencer-dashboard-infdashboard/. Every helper tolerates a missing or odd shape: it leaves the record alone.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.support.metrics import clean_text

DEFAULT_ROWS = 25
KPI_NAMES = ("registrations", "referrals", "visits", "demos", "conversions", "orders")

KPI_MEANING = {
    "registrations": "farmers the influencer onboarded (active) in the window",
    "referrals": "campaigns the influencer joined in the window (not people referred)",
    "visits": "activities / events the influencer attended in the window",
    "demos": "product-demo activities the influencer enrolled in",
    "conversions": "orders placed through the influencer's referral links",
    "orders": "conversions plus orders the influencer placed for farmers directly (no referral link)",
    "total_earnings": "commission credited to the influencer's wallet in the window, in rupees",
}
FUNNEL_MEANING = ("visits, referrals and conversions are three separate counts, not one group of people followed through, so a "
                  "rate can pass 100 percent. visits = events attended, referrals = campaigns joined, conversions = orders from "
                  "referral links")

KPI_FIELDS: list[Any] = [
    "window", "compare_available", *[(n, ["count", "growth_pct", "previous_count", "change"]) for n in KPI_NAMES],
    ("total_earnings", ["amount", "growth_pct", "previous_amount", "change"]), "average_earning_per_order",
    "average_earning_per_conversion", "direct_orders", "meaning"]
FUNNEL_FIELDS: list[Any] = [
    "window", ("funnel", ["visits", "referrals", "conversions"]), "overall_conversion_rate", "visit_to_referral_rate",
    "referral_to_conversion_rate", "has_data", "weakest_step", "rates_note", "meaning"]
TREND_FIELDS: list[Any] = [
    "window", "granularity", ("data_points", ["period_start", "period_end", "orders", "conversions", "earnings", "direct_orders"]),
    "totals", "periods", "active_periods", "best_period", "average_orders_per_period", "average_earnings_per_period"]
CAMPAIGN_FIELDS: list[Any] = [
    "window", ("campaigns", ["campaign_id", "campaign_name", "orders", "earnings", "earnings_per_order", "orders_share_pct",
                             "earnings_share_pct"]),
    "total_count", "campaigns_shown", "shown_totals", "top_campaign", "all_campaigns_shown", "earnings_note"]
TERRITORY_FIELDS: list[Any] = [
    "window", ("territories", ["territory", "orders", "share_of_shown_pct"]), "territories_shown", "shown_orders", "top_territory",
    "unknown_orders", "note"]
FARMER_ROW_FIELDS = ["farmer_name", "order_count", "total_order_value", "total_commission", "last_order_date", "average_order_value",
                     "commission_pct_of_value", "days_since_last_order"]
ACTION_ROW_FIELDS = ["date", "source", "type", "related_to", "commission_rs", "points", "status", "reference_id", "reference_type",
                     "days_ago"]
ORDER_DETAIL_FIELDS: list[Any] = [
    "reference_type", "order_id", "order_number", "campaign_name", "order_value", "commission_amount", "commission_rate",
    "commission_status", "commission_pct_of_value", "commission_matches_rate", "attribution_source", "referral_code", "order_date",
    "days_since_order", "territory"]
REFERRAL_DETAIL_FIELDS: list[Any] = [
    "reference_type", "farmer_name", "referral_code", "referral_status", "reward_status", "reward_points", "is_rewarded",
    "validated_at", "days_since_validated"]
ACTION_DETAIL_FIELDS: list[Any] = sorted({*ORDER_DETAIL_FIELDS, *REFERRAL_DETAIL_FIELDS}, key=lambda f: str(f))


# ---------------------------------------------------------------- shared

def d(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def rows_of(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def num(value: Any) -> float:
    try:
        return float(value) if value not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def money(value: Any) -> float:
    return round(num(value), 2)


def whole(value: Any) -> int:
    return int(num(value))


def pct(part: float, total: float) -> float | None:
    return round(part * 100 / total, 1) if total else None


def resolve_window(period: str | None, date_from: str | None, date_to: str | None, today: date | None = None) -> dict[str, Any]:
    """The dates the backend will use (dashboard_service._resolve_period): a quick period overrides the dates; nothing given is all
    time; dates without an end run to today."""
    today = today or om._today()
    if period:
        start = {"today": today, "this_week": today - timedelta(days=today.weekday()),
                 "this_month": today.replace(day=1)}.get(str(period).strip().lower(), today.replace(day=1))
        return {"period": period, "date_from": start.isoformat(), "date_to": today.isoformat()}
    if not date_from and not date_to:
        return {"period": "all time", "date_from": None, "date_to": None}
    return {"period": "custom", "date_from": date_from, "date_to": date_to or today.isoformat()}


def with_campaign(window: dict[str, Any], campaign_id: str | None) -> dict[str, Any]:
    return {**window, **({"campaign_id": campaign_id} if campaign_id else {})}


def _put_window(rec: dict[str, Any], window: dict[str, Any] | None) -> None:
    if window:
        rec["window"] = window


def _previous(current: float, growth: Any) -> float | None:
    """The earlier window's value, worked back from the growth percent; None when there was no comparison."""
    if growth is None or num(growth) <= -100:
        return None
    return round(current / (1 + num(growth) / 100), 2)


# ---------------------------------------------------------------- the eight tools

def make_kpi_figures(window: dict[str, Any] | None):
    """Per KPI: previous_count and change (from the growth percent). Overall: average_earning_per_order and per conversion,
    direct_orders (orders placed for farmers with no referral link = orders - conversions), compare_available, window, meaning."""
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        compare = bool(window and window.get("date_from"))
        for name in KPI_NAMES:
            item = rec.get(name)
            if isinstance(item, dict):
                count = whole(item.get("count"))
                prev = _previous(count, item.get("growth_pct"))
                item["previous_count"] = None if prev is None else round(prev)
                item["change"] = None if prev is None else count - round(prev)
        earn = rec.get("total_earnings")
        amount = 0.0
        if isinstance(earn, dict):
            amount = money(earn.get("amount"))
            prev = _previous(amount, earn.get("growth_pct"))
            earn["previous_amount"], earn["change"] = prev, None if prev is None else round(amount - prev, 2)
        orders, conv = whole(d(rec.get("orders")).get("count")), whole(d(rec.get("conversions")).get("count"))
        rec["average_earning_per_order"] = round(amount / orders, 2) if orders else None
        rec["average_earning_per_conversion"] = round(amount / conv, 2) if conv else None
        rec["direct_orders"] = max(orders - conv, 0)
        rec["compare_available"] = compare
        rec["meaning"] = KPI_MEANING
        _put_window(rec, window)
        return {}
    return enrich


def make_funnel_figures(window: dict[str, Any] | None):
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        f = d(rec.get("funnel"))
        visits, refs, conv = whole(f.get("visits")), whole(f.get("referrals")), whole(f.get("conversions"))
        rec["has_data"] = bool(visits or refs or conv)
        steps = {"visit_to_referral": rec.get("visit_to_referral_rate"), "referral_to_conversion": rec.get("referral_to_conversion_rate")}
        known = {k: num(v) for k, v in steps.items() if v is not None}
        rec["weakest_step"] = min(known, key=known.get) if known else None
        rec["rates_note"] = ("rates are empty where the earlier count is zero (nothing to divide by); "
                             + ("some rates are over 100 percent because the counts are not one group of people"
                                if any(v > 100 for v in known.values()) or num(rec.get("overall_conversion_rate")) > 100 else
                                "a rate over 100 percent is possible because the counts are not one group of people"))
        rec["meaning"] = FUNNEL_MEANING
        _put_window(rec, window)
        return {}
    return enrich


def make_trend_figures(window: dict[str, Any] | None):
    """Per point direct_orders (orders - conversions); overall totals, the best period (most earnings, then orders), the number
    of periods and of active ones, and the averages per period."""
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        points = rows_of(rec.get("data_points"))
        for p in points:
            p["direct_orders"] = max(whole(p.get("orders")) - whole(p.get("conversions")), 0)
        active = [p for p in points if whole(p.get("orders")) or whole(p.get("conversions")) or money(p.get("earnings"))]
        orders, conv = sum(whole(p.get("orders")) for p in points), sum(whole(p.get("conversions")) for p in points)
        earn = round(sum(money(p.get("earnings")) for p in points), 2)
        best = max(active, key=lambda p: (money(p.get("earnings")), whole(p.get("orders"))), default=None)
        rec["totals"] = {"orders": orders, "conversions": conv, "direct_orders": max(orders - conv, 0), "earnings": earn}
        rec["periods"], rec["active_periods"] = len(points), len(active)
        rec["best_period"] = {k: best.get(k) for k in ("period_start", "period_end", "orders", "conversions", "earnings")} if best else None
        rec["average_orders_per_period"] = round(orders / len(points), 1) if points else None
        rec["average_earnings_per_period"] = round(earn / len(points), 2) if points else None
        _put_window(rec, window)
        return {}
    return enrich


def make_campaign_figures(window: dict[str, Any] | None):
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        rows = rows_of(rec.get("campaigns"))
        orders, earn = sum(whole(r.get("orders")) for r in rows), round(sum(money(r.get("earnings")) for r in rows), 2)
        for r in rows:
            r["earnings_per_order"] = round(money(r.get("earnings")) / whole(r.get("orders")), 2) if whole(r.get("orders")) else None
            r["orders_share_pct"], r["earnings_share_pct"] = pct(whole(r.get("orders")), orders), pct(money(r.get("earnings")), earn)
        total = whole(rec.get("total_count")) or len(rows)
        rec["campaigns_shown"] = len(rows)
        rec["shown_totals"] = {"orders": orders, "earnings": earn}
        rec["top_campaign"] = rows[0].get("campaign_name") if rows else None
        rec["all_campaigns_shown"] = len(rows) >= total
        rec["earnings_note"] = ("earnings here count all commission on the campaign's orders, including pending, so they can be "
                                "higher than the wallet earnings in get_influencer_kpi_summary, which counts only credited commission")
        _put_window(rec, window)
        return {}
    return enrich


def make_territory_figures(window: dict[str, Any] | None):
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        rows = rows_of(rec.get("territories"))
        orders = sum(whole(r.get("orders")) for r in rows)
        for r in rows:
            r["share_of_shown_pct"] = pct(whole(r.get("orders")), orders)
        rec["territories_shown"], rec["shown_orders"] = len(rows), orders
        rec["top_territory"] = rows[0].get("territory") if rows else None
        rec["unknown_orders"] = sum(whole(r.get("orders")) for r in rows if str(r.get("territory")).lower() == "unknown")
        rec["note"] = ("counts every order the influencer is responsible for, referral and direct; shares are of the territories "
                       "listed, which are the top ones only when more exist")
        _put_window(rec, window)
        return {}
    return enrich


def add_farmer_row_figures(row: dict[str, Any], today: date) -> None:
    value, orders = money(row.get("total_order_value")), whole(row.get("order_count"))
    last = om._day(row.get("last_order_date"))
    row["average_order_value"] = round(value / orders, 2) if orders else None
    row["commission_pct_of_value"] = pct(money(row.get("total_commission")), value)
    row["days_since_last_order"] = (today - last).days if last and last <= today else None
    if last:
        row["last_order_date"] = last.isoformat()


def make_farmer_report_figures(window: dict[str, Any] | None):
    """The rows of one page (the route sends data.items, which the tool layer passes in as the row list): per farmer
    average_order_value, commission_pct_of_value and days_since_last_order. The note has the window and page_totals for THIS page only."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today, items = om._today(), rows_of(rows)
        for r in items:
            add_farmer_row_figures(r, today)
        return {**({"window": window} if window else {}), "page_totals": {
            "farmers": len(items), "orders": sum(whole(r.get("order_count")) for r in items),
            "order_value": round(sum(money(r.get("total_order_value")) for r in items), 2),
            "commission": round(sum(money(r.get("total_commission")) for r in items), 2),
            "note": "this page only; use get_influencer_farmer_report_totals for every farmer"}}
    return enrich


def _kind(row: dict[str, Any]) -> str:
    return "referral" if str(row.get("source") or row.get("reference_type") or "").lower().startswith("referral") else "order"


def add_action_row_figures(row: dict[str, Any], today: date) -> None:
    """commission_rs for an order, points for a referral (the backend puts both in commission_amount), days_ago, and a masked
    related_to (an order number or a person's name; masked in case a name field holds a contact)."""
    amount = row.get("commission_amount")
    isref = _kind(row) == "referral"
    row["commission_rs"] = None if isref or amount is None else money(amount)
    row["points"] = whole(amount) if isref and amount is not None else None
    day = om._day(row.get("date"))
    row["days_ago"] = (today - day).days if day and day <= today else None
    row["related_to"] = clean_text(row.get("related_to"), 80)[0]


def summarise_page(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"actions": len(rows), "by_source": {}, "order_commission_rs_by_status": {}, "referral_points_by_status": {}}
    for r in rows:
        out["by_source"][str(r.get("source"))] = out["by_source"].get(str(r.get("source")), 0) + 1
        status = str(r.get("status"))
        if r.get("commission_rs") is not None:
            out["order_commission_rs_by_status"][status] = round(out["order_commission_rs_by_status"].get(status, 0) + r["commission_rs"], 2)
        if r.get("points") is not None:
            out["referral_points_by_status"][status] = out["referral_points_by_status"].get(status, 0) + r["points"]
    return out


def make_action_log_figures(window: dict[str, Any] | None):
    """The rows of one page: commission_rs, points and days_ago per action; the note has the window and page_totals for THIS page only."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today, items = om._today(), rows_of(rows)
        for r in items:
            add_action_row_figures(r, today)
        return {**({"window": window} if window else {}),
                "page_totals": {**summarise_page(items), "note": "this page only; use get_influencer_action_totals for every action"}}
    return enrich


def add_action_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Rebuild one action as its answer, in place (an attributed order or a referral)."""
    rec = next((r for r in records if isinstance(r, dict)), None)
    if rec is None:
        return {}
    today = om._today()
    if str(rec.get("reference_type")) == "referral_tracking" or "referral_status" in rec:
        validated = om._day(rec.get("validated_at"))
        rec["is_rewarded"] = str(rec.get("reward_status") or "").upper() == "AWARDED"
        rec["days_since_validated"] = (today - validated).days if validated and validated <= today else None
        rec["farmer_name"] = clean_text(rec.get("farmer_name"), 80)[0]
        return {}
    value, comm, rate = money(rec.get("order_value")), rec.get("commission_amount"), rec.get("commission_rate")
    rec["commission_pct_of_value"] = pct(money(comm), value) if comm is not None else None
    rec["commission_matches_rate"] = (abs(value * num(rate) / 100 - money(comm)) <= 0.51
                                      if comm is not None and rate is not None and value else None)
    day = om._day(rec.get("order_date"))
    rec["days_since_order"] = (today - day).days if day and day <= today else None
    if day:
        rec["order_date"] = day.isoformat()
    return {}

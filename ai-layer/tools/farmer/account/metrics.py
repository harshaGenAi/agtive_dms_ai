"""What the farmer account tools return, and the figures worked out for them (cart, wishlist, coupons, notifications,
reward points, QR scans).

Same idea as the partner and dealer metrics files: the backend sends many fields per row (a cart line 24, a wishlist row 31,
a coupon 17, a QR scan 20 plus the product), so each tool keeps what a question needs and adds ready-made figures. The
fields left out are listed, with the reason, in tasks/2026-12-04/farmer-account-frmaccount/.

Every function tolerates a list, None or an unexpected shape: nothing here raises on a odd reply.
Privacy: no phone, email, PAN, GST or bank detail is kept. Free text from a notification goes through clean_text.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct
from tools.partner.support.metrics import clean_text

_NOTE_TEXT_LIMIT = 300
USABLE_COUPON_STATUSES = frozenset({"ISSUED", "CLAIMED"})
EXPIRING_SOON_DAYS = 7


def _dicts(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _pick(row: dict[str, Any], *names: str) -> Any:
    """First value present under any of the names (the backend is camelCase in some routes and snake_case in others)."""
    for n in names:
        if row.get(n) not in (None, ""):
            return row[n]
    return None


def _round(value: float) -> float:
    return round(value + 0.0, 2)


# ---- cart ----------------------------------------------------------------------------------------

CART_ITEM_FIELDS = ["name", "brand_name", "uom_name", "quantity", "unit_price", "final_price", "discount_percent", "line_total",
                    "line_saving", "gst_percentage", "points_applied", "wishlisted"]
CART_BILL_FIELDS = ["total_price", "product_discount", "subtotal", "gst", "coupon_discount", "points_discount",
                    "referral_discount", "net_price", "total_savings"]
CART_FIELDS: list[Any] = [("items", CART_ITEM_FIELDS), "bill", "coupon", ("price_changes", ["name", "old_price", "new_price", "change"]),
                          "summary"]
_COUPON_KEEP = ("couponCode", "campaignName", "title", "couponType", "discountType", "couponValue", "discountValue",
                "minOrderValue", "minCartValue", "validUntil", "endAt", "source")


def add_cart_figures(records: list[Any]) -> dict[str, Any]:
    """Flatten the cart and add its totals, in place.

    items[].name / brand_name / uom_name   out of the product snapshot (the row only carries them nested)
    items[].line_total                     final price x quantity (the price actually charged)
    items[].line_saving                    (list price - final price) x quantity
    bill                                   the backend's bill block, renamed (net_price is what the farmer pays)
    coupon                                 the applied coupon (code, name, type, value) with `you_saved`
    price_changes                          lines repriced on this read, with the change (new - old)
    summary                                lines, total_quantity, net_payable, you_save, coupon_code, is_empty, lines_repriced
    """
    d = next((r for r in records if isinstance(r, dict)), None)
    if d is None:
        return {}
    items = []
    for raw in _dicts(d.get("items")):
        snap = raw.get("productSnapshot") if isinstance(raw.get("productSnapshot"), dict) else {}
        qty, unit, final = _money(raw.get("quantity")), _money(raw.get("unitPrice")), _money(raw.get("finalPrice"))
        line = raw.get("lineTotal")
        items.append({
            "name": snap.get("name") or raw.get("name"), "brand_name": snap.get("brand_name"),
            "uom_name": raw.get("uomName") or snap.get("uom_name"), "quantity": qty,
            "unit_price": raw.get("unitPrice"), "final_price": raw.get("finalPrice"),
            "discount_percent": raw.get("discountPercent"),
            "line_total": _round(_money(line)) if line is not None else _round(final * qty),
            "line_saving": _round(max(unit - final, 0) * qty) if raw.get("unitPrice") is not None else 0.0,
            "gst_percentage": raw.get("gstPercentage"), "points_applied": raw.get("pointsApplied"),
            "wishlisted": bool(raw.get("wishlisted")),
        })
    d["items"] = items
    bill_raw = d.get("billDetails") if isinstance(d.get("billDetails"), dict) else {}
    d["bill"] = {"total_price": bill_raw.get("totalPrice"), "product_discount": bill_raw.get("productDiscount"),
                 "subtotal": bill_raw.get("subtotalAmount"), "gst": bill_raw.get("gstAmount"),
                 "coupon_discount": bill_raw.get("couponDiscountAmount"), "points_discount": bill_raw.get("pointsDiscountAmount"),
                 "referral_discount": bill_raw.get("referralDiscountAmount"), "net_price": bill_raw.get("netPrice"),
                 "total_savings": bill_raw.get("totalSavings")} if bill_raw else None
    applied = d.get("appliedCoupon") if isinstance(d.get("appliedCoupon"), dict) else None
    d["coupon"] = ({"code": applied.get("couponCode"), "name": applied.get("campaignName") or applied.get("title"),
                    "type": applied.get("couponType") or applied.get("discountType"),
                    "value": _pick(applied, "couponValue", "discountValue"), "you_saved": applied.get("youSaved")}
                   if applied else None)
    changes = []
    for c in _dicts(d.get("priceChanges")):
        old, new = c.get("oldPrice"), c.get("newPrice")
        changes.append({"name": c.get("name"), "old_price": old, "new_price": new,
                        "change": _round(_money(new) - _money(old)) if old is not None and new is not None else None})
    d["price_changes"] = changes
    payable = _money(d.get("total"))
    d["summary"] = {
        "lines": len(items), "total_quantity": _round(sum(i["quantity"] for i in items)),
        "net_payable": _round(payable), "you_save": (bill_raw or {}).get("totalSavings"),
        "coupon_code": (applied or {}).get("couponCode"), "is_empty": not items, "lines_repriced": len(changes),
    }
    return {}


# ---- wishlist ------------------------------------------------------------------------------------

WISHLIST_FIELDS = ["name", "brandName", "packSizeLabel", "uomName", "unitPrice", "finalPrice", "retailerName", "inStock",
                   "isCart", "cartQuantity", "addedAt", "added_on", "days_on_wishlist", "discount_percent"]


def add_wishlist_figures(rows: list[Any]) -> dict[str, Any]:
    """Per row: added_on, days_on_wishlist, discount_percent. Note: counts over EVERY row the backend sent (the wishlist
    route is not paged)."""
    today = om._today()
    items = _dicts(rows)
    for r in items:
        day = _day(r.get("addedAt"))
        r["added_on"] = day.isoformat() if day else None
        r["days_on_wishlist"] = (today - day).days if day else None
        unit, final = _money(r.get("unitPrice")), _money(r.get("finalPrice"))
        r["discount_percent"] = round((unit - final) * 100 / unit, 1) if unit and final and unit > final else 0.0
    priced = [r for r in items if r.get("finalPrice") is not None]
    return {"wishlist_totals": {
        "products": len(items), "in_stock": sum(bool(r.get("inStock")) for r in items),
        "out_of_stock": sum(not r.get("inStock") for r in items), "already_in_cart": sum(bool(r.get("isCart")) for r in items),
        "total_price": _round(sum(_money(r.get("finalPrice")) for r in priced)),
        "on_discount": sum(r["discount_percent"] > 0 for r in items),
        "total_price_note": "one unit of every saved product at its current price",
    }}


# ---- coupons -------------------------------------------------------------------------------------

COUPON_FIELDS = ["couponCode", "campaignName", "couponType", "couponValue", "minOrderValue", "status", "validFrom", "validUntil",
                 "redeemedAt", "redemptionValue", "partnerName", "value_label", "is_usable_now", "is_expired",
                 "days_to_expiry", "expires_soon"]


def add_coupon_flags(row: dict[str, Any], today: date) -> None:
    """is_usable_now (issued or claimed, started and not past its end date), is_expired, days_to_expiry (usable ones),
    expires_soon (within 7 days), value_label ("10% off" or "Rs 100 off" from the type and value)."""
    status = str(row.get("status") or "").upper()
    start, end = _day(row.get("validFrom")), _day(row.get("validUntil"))
    expired = status == "EXPIRED" or (end is not None and end < today and status not in ("REDEEMED",))
    usable = status in USABLE_COUPON_STATUSES and not expired and not (start and start > today)
    ctype, value = str(row.get("couponType") or "").upper(), _money(row.get("couponValue"))
    if "PERCENT" in ctype:
        label = f"{value:g}% off"
    elif "DISCOUNT" in ctype or "FLAT" in ctype or "AMOUNT" in ctype:
        label = f"Rs {value:g} off"
    else:
        label = f"{ctype.replace('_', ' ').title()} {value:g}".strip() if ctype else None
    row.update(is_usable_now=usable, is_expired=expired, value_label=label,
               days_to_expiry=(end - today).days if usable and end else None,
               expires_soon=bool(usable and end and (end - today).days <= EXPIRING_SOON_DAYS))


def coupon_totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts over all the coupons (flags must be set). value_flat_usable adds only flat (rupee) coupons; percent coupons
    have no rupee value until used on an order."""
    usable = [r for r in rows if r.get("is_usable_now")]
    by_partner: dict[str, int] = {}
    for r in usable:
        key = str(r.get("partnerName") or "Unknown")
        by_partner[key] = by_partner.get(key, 0) + 1
    flat = [r for r in usable if "PERCENT" not in str(r.get("couponType") or "").upper()
            and "DISCOUNT" in str(r.get("couponType") or "").upper()]
    soonest = min((r for r in usable if r.get("days_to_expiry") is not None), key=lambda r: r["days_to_expiry"], default=None)
    return {"coupon_totals": {
        "coupons": len(rows), "usable_now": len(usable), "expiring_within_7_days": sum(bool(r.get("expires_soon")) for r in rows),
        "used": sum(str(r.get("status") or "").upper() == "REDEEMED" for r in rows),
        "expired": sum(bool(r.get("is_expired")) for r in rows),
        "value_flat_usable": _round(sum(_money(r.get("couponValue")) for r in flat)),
        "usable_by_partner": dict(sorted(by_partner.items(), key=lambda kv: (-kv[1], kv[0]))),
        "next_to_expire": {"coupon": soonest.get("couponCode"), "days": soonest["days_to_expiry"]} if soonest else None,
        "saved_with_used_coupons": _round(sum(_money(r.get("redemptionValue")) for r in rows if str(r.get("status") or "").upper() == "REDEEMED")),
    }}


def coupon_status_filter(text: str | None):
    """A predicate for the status the farmer asked for, or None for all. Accepts the backend words (ISSUED, REDEEMED,
    EXPIRED, LOCKED, CLAIMED) and the everyday ones (active, usable, used, expired)."""
    word = (text or "").strip().upper()
    if not word or word == "ALL":
        return None
    if word in ("ACTIVE", "USABLE", "VALID", "ISSUED", "AVAILABLE"):
        return lambda r: bool(r.get("is_usable_now"))
    if word in ("USED", "REDEEMED"):
        return lambda r: str(r.get("status") or "").upper() == "REDEEMED"
    if word == "EXPIRED":
        return lambda r: bool(r.get("is_expired"))
    return lambda r: str(r.get("status") or "").upper() == word


# ---- notifications -------------------------------------------------------------------------------

NOTIFICATION_FIELDS = ["source", "type", "title", "message", "is_read", "created_at", "created_on", "age_days"]
NOTIFICATION_SCAN_FIELDS = ["source", "type", "title", "is_read", "created_at"]


def add_notification_figures(rows: list[Any]) -> dict[str, Any]:
    """Per row: created_on, age_days, the message masked and cut. The note counts this page only."""
    today = om._today()
    items = _dicts(rows)
    by_source: dict[str, dict[str, int]] = {}
    for r in items:
        day = _day(r.get("created_at"))
        r["created_on"] = day.isoformat() if day else None
        r["age_days"] = (today - day).days if day else None
        r["message"], _ = clean_text(r.get("message"), _NOTE_TEXT_LIMIT)
        g = by_source.setdefault(str(r.get("source") or "Unknown"), {"shown": 0, "unread": 0})
        g["shown"] += 1
        g["unread"] += not r.get("is_read")
    return {"page_totals": {"scope": "only the notifications on this page; use rows_total for every match, or "
                                     "get_my_farmer_notification_totals for unread counts by source",
                            "shown": len(items), "unread": sum(not r.get("is_read") for r in items), "by_source": by_source}}


def summarise_notifications(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    by_source: dict[str, dict[str, int]] = {}
    by_type: dict[str, int] = {}
    days = []
    unread_days = []
    for r in rows:
        g = by_source.setdefault(str(r.get("source") or "Unknown"), {"total": 0, "unread": 0})
        g["total"] += 1
        read = bool(r.get("is_read"))
        g["unread"] += not read
        t = str(r.get("type") or "Unknown")
        by_type[t] = by_type.get(t, 0) + 1
        day = _day(r.get("created_at"))
        if day:
            days.append((today - day).days)
            if not read:
                unread_days.append((today - day).days)
    unread = sum(g["unread"] for g in by_source.values())
    return {"notifications": len(rows), "unread": unread, "read": len(rows) - unread, "unread_pct": _pct(unread, len(rows)),
            "by_source": dict(sorted(by_source.items())),
            "unread_by_source": {k: v["unread"] for k, v in sorted(by_source.items()) if v["unread"]},
            "by_type": dict(sorted(by_type.items(), key=lambda kv: (-kv[1], kv[0]))[:10]),
            "received_last_7_days": sum(d <= 7 for d in days), "received_today": sum(d == 0 for d in days),
            "newest_days_ago": min(days, default=None), "oldest_unread_days": max(unread_days, default=None)}


# ---- referral and reward points ------------------------------------------------------------------

REFERRAL_CODE_FIELDS = ["referral_code", "share_message", "total_earned_points", "total_used_points", "available_points",
                        "has_code", "points_check"]
REFERRAL_SUMMARY_FIELDS = ["referral_code", "total_earned_points", "total_used_points", "available_points", "member_count",
                           "pending_referrals", "awarded_referrals", "not_yet_awarded", "awarded_pct", "points_check"]
WALLET_FIELDS: list[Any] = [
    ("loyalty", ["available_points", "total_points_earned", "total_points_redeemed", "locked_points"]),
    ("loyalty_members", ["partner_name", "program_name", "program_status", "member_status", "member_type", "available_points",
                         "total_points_earned", "total_points_redeemed", "locked_points"]),
    ("referral", ["referral_code", "available_points", "total_earned_points", "total_used_points", "member_count",
                  "pending_referrals", "awarded_referrals"]),
    "total_reward_points", "summary"]


def _ref_flags(d: dict[str, Any]) -> None:
    earned, used, avail = (int(_money(d.get(k))) for k in ("total_earned_points", "total_used_points", "available_points"))
    d["points_check"] = earned - used == avail       # false: the wallet does not add up (earned - used != available)
    d["has_code"] = bool(d.get("referral_code"))


def add_referral_code_figures(records: list[Any]) -> dict[str, Any]:
    d = next((r for r in records if isinstance(r, dict)), None)
    if d is not None:
        _ref_flags(d)
    return {}


def add_referral_summary_figures(records: list[Any]) -> dict[str, Any]:
    """not_yet_awarded = members - awarded, awarded_pct = awarded as a share of members."""
    d = next((r for r in records if isinstance(r, dict)), None)
    if d is not None:
        _ref_flags(d)
        members, awarded = int(_money(d.get("member_count"))), int(_money(d.get("awarded_referrals")))
        d["not_yet_awarded"] = max(members - awarded, 0)
        d["awarded_pct"] = _pct(awarded, members)
    return {}


def add_wallet_figures(records: list[Any]) -> dict[str, Any]:
    """summary: the answer to "how many points do I have", worked out from the parts.

    loyalty_available, referral_available, total_available   points that can be used now (locked points are separate)
    total_earned_ever, total_used_ever                       loyalty + referral
    partners                                                 loyalty programmes the farmer is in
    total_matches                                            false when the backend total differs from loyalty + referral available
    """
    d = next((r for r in records if isinstance(r, dict)), None)
    if d is None:
        return {}
    loyalty = d.get("loyalty") if isinstance(d.get("loyalty"), dict) else {}
    referral = d.get("referral") if isinstance(d.get("referral"), dict) else {}
    members = _dicts(d.get("loyalty_members"))
    la, ra = int(_money(loyalty.get("available_points"))), int(_money(referral.get("available_points")))
    d["summary"] = {
        "loyalty_available": la, "referral_available": ra, "total_available": la + ra,
        "loyalty_locked": int(_money(loyalty.get("locked_points"))),
        "total_earned_ever": int(_money(loyalty.get("total_points_earned")) + _money(referral.get("total_earned_points"))),
        "total_used_ever": int(_money(loyalty.get("total_points_redeemed")) + _money(referral.get("total_used_points"))),
        "partners": len(members), "total_matches": int(_money(d.get("total_reward_points"))) == la + ra,
    }
    return {}


# ---- QR scans ------------------------------------------------------------------------------------

RESULT_NAMES = {"VERIFIED_GENUINE": "Genuine", "VERIFIED_DUPLICATE": "Duplicate", "BLACKLISTED": "Blacklisted",
                "VERIFIED_EXPIRED": "Expired"}
SCAN_STATUSES = ("VERIFIED_GENUINE", "VERIFIED_DUPLICATE", "BLACKLISTED")
_STATUS_WORDS = {"GENUINE": "VERIFIED_GENUINE", "AUTHENTIC": "VERIFIED_GENUINE", "DUPLICATE": "VERIFIED_DUPLICATE",
                 "BLACKLISTED": "BLACKLISTED", "FAKE": "BLACKLISTED"}
QR_SCAN_FIELDS = ["scan_result", "verification_status", "message", "product_name", "product_code", "batch", "serial_number",
                  "scanned_at", "scanned_on", "days_ago", "city", "state", "is_suspicious", "alert_triggered", "expiry_date",
                  "product_expired", "qr_code"]


def qr_status_arg(text: str | None) -> str | None:
    """The backend status filter from what the farmer said: genuine, duplicate, blacklisted or the BACKEND words, comma
    separated. Unknown words are passed on so the backend can refuse them with its own message."""
    if not text or not str(text).strip():
        return None
    parts = [p.strip().upper().replace(" ", "_") for p in str(text).split(",") if p.strip()]
    return ",".join(_STATUS_WORDS.get(p, p) for p in parts) or None


def flatten_qr_scan(item: Any, today: date | None = None) -> dict[str, Any] | None:
    """One scan as a flat row. The product (catalogue row, plus what the label itself says) is cut to a name and code."""
    if not isinstance(item, dict):
        return None
    today = today or om._today()
    product = item.get("product") if isinstance(item.get("product"), dict) else {}
    status = str(_pick(item, "verificationStatus", "verification_status") or "")
    scanned = _pick(item, "scannedAt", "scanned_at")
    day = _day(scanned)
    expiry = _pick(item, "expiryDate", "expiry_date") or _pick(product, "expiryDate", "expiry_date")
    exp_day = _day(expiry)
    code = _pick(item, "qrCodeValue", "qr_code_value")
    return {
        "scan_result": RESULT_NAMES.get(status, status or None), "verification_status": status or None,
        "message": clean_text(_pick(item, "verificationMessage", "verification_message"), 200)[0],
        "product_name": _pick(product, "productName", "product_name", "name"),
        "product_code": _pick(product, "productCode", "product_code"),
        "batch": _pick(item, "batchId", "batch_id") or _pick(product, "batchNumber", "batch_number", "batchNo", "batch_no"),
        "serial_number": _pick(item, "serialNumber", "serial_number"),
        "scanned_at": scanned, "scanned_on": day.isoformat() if day else None, "days_ago": (today - day).days if day else None,
        "city": _pick(item, "scanCity", "scan_city"), "state": _pick(item, "scanState", "scan_state"),
        "is_suspicious": bool(_pick(item, "isSuspicious", "is_suspicious")),
        "alert_triggered": bool(_pick(item, "alertTriggered", "alert_triggered")),
        "expiry_date": exp_day.isoformat() if exp_day else None,
        "product_expired": bool(exp_day and exp_day < today) if exp_day else None,
        "qr_code": (str(code)[:80] if code else None),
    }


def qr_items_of(body: Any) -> tuple[list[dict[str, Any]], int | None, int | None]:
    """(flat scans, total matching, total pages) from the parsed answer body of the scans route; tolerates a list."""
    data = body.get("data") if isinstance(body, dict) else body
    items = data.get("items") if isinstance(data, dict) else data
    total = data.get("total") if isinstance(data, dict) else None
    pages = data.get("totalPages", data.get("total_pages")) if isinstance(data, dict) else None
    flat = [f for f in (flatten_qr_scan(i) for i in (items if isinstance(items, list) else [])) if f]
    return flat, (int(total) if isinstance(total, (int, float)) else None), (int(pages) if isinstance(pages, (int, float)) else None)


def add_qr_page_figures(rows: list[Any]) -> dict[str, Any]:
    items = _dicts(rows)
    by_result: dict[str, int] = {}
    for r in items:
        by_result[str(r.get("scan_result") or "Unknown")] = by_result.get(str(r.get("scan_result") or "Unknown"), 0) + 1
    return {"page_totals": {"scope": "only the scans on this page; use get_my_farmer_qr_scan_totals for every scan",
                            "scans": len(items), "by_result": by_result}}


def summarise_qr_scans(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_result: dict[str, int] = {}
    products: dict[str, dict[str, int]] = {}
    months: dict[str, int] = {}
    codes: dict[str, int] = {}
    for r in rows:
        res = str(r.get("scan_result") or "Unknown")
        by_result[res] = by_result.get(res, 0) + 1
        p = products.setdefault(str(r.get("product_name") or "Unknown product"), {"scans": 0, "genuine": 0, "duplicate": 0, "blacklisted": 0})
        p["scans"] += 1
        key = {"Genuine": "genuine", "Duplicate": "duplicate", "Blacklisted": "blacklisted"}.get(res)
        if key:
            p[key] += 1
        month = str(r.get("scanned_on") or "unknown")[:7]
        months[month] = months.get(month, 0) + 1
        if r.get("qr_code"):
            codes[r["qr_code"]] = codes.get(r["qr_code"], 0) + 1
    days = [r["days_ago"] for r in rows if r.get("days_ago") is not None]
    total = len(rows)
    top = sorted(products.items(), key=lambda kv: (-kv[1]["scans"], kv[0]))[:10]
    return {
        "scans": total, "by_result": dict(sorted(by_result.items())),
        "genuine_pct": _pct(by_result.get("Genuine", 0), total),
        "problem_scans": by_result.get("Duplicate", 0) + by_result.get("Blacklisted", 0),
        "suspicious": sum(bool(r.get("is_suspicious")) for r in rows), "alerts_triggered": sum(bool(r.get("alert_triggered")) for r in rows),
        "expired_product_scans": sum(r.get("product_expired") is True for r in rows),
        "distinct_products": len(products), "distinct_codes": len(codes),
        "codes_scanned_more_than_once": sum(c > 1 for c in codes.values()),
        "by_product": [{"product": k, **v} for k, v in top],
        "by_month": [{"month": k, "scans": months[k]} for k in sorted(months)],
        "scans_last_30_days": sum(d <= 30 for d in days),
        "last_scan_days_ago": min(days, default=None), "first_scan_days_ago": max(days, default=None),
    }

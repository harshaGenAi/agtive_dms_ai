"""A small, made-up farmer account (cart, wishlist, coupons, notifications, points, tickets, QR scans) and a fake backend.

Rows have every field the real routes send (cart_service/serializer.py, wishlist_service/service.py, unified_notification_service,
referral_service, support_service/router.py `_fmt`, the QR contract's scans_by_scanner), including personal data in the free text
and ids that must not reach the model. "Today" is Friday 2026-12-04 (India).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import httpx

TODAY = date(2026, 12, 4)
NOW = datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)
PHONE = "9876543210"
EMAIL = "ravi.kumar@example.com"


def day(offset: int) -> str:
    return (TODAY - timedelta(days=offset)).isoformat()


# ---- cart ----------------------------------------------------------------------------------------
def cart_line(i, name, qty, unit, final):
    return {"cartItemId": f"ci-{i}", "cartId": "cart-1", "skuId": f"sku-{i}", "packSizeId": "ps1", "quantity": qty, "unitPrice": unit,
            "discountPercent": 10, "discountAmount": unit - final, "pointsApplied": 0, "redemptionRequestId": None, "finalPrice": final,
            "totalAmount": unit * qty, "lineTotal": round(final * qty, 2), "adjustedLineTotal": round(final * qty, 2), "parentId": "p1",
            "retailerId": "ret-9", "retailerPriceMappingId": "m1", "dealerId": None, "dealerPriceMappingId": None,
            "imageUrl": "http://img/x.png", "uomId": "u1", "uomName": "KG", "gstPercentage": 5.0,
            "productSnapshot": {"name": name, "brand_name": "Agri Co", "uom_name": "KG", "retailer_id": "ret-9"}, "wishlisted": i == 1}


CART_LINES = [cart_line(1, "Urea 50kg", 2, 300.0, 270.0), cart_line(2, "DAP 50kg", 1, 1350.0, 1200.0), cart_line(3, "Neem Oil 1L", 3, 450.0, 450.0)]
CART = {"cart": {"cartId": "cart-1", "userId": "user-1", "orgId": "farmer-org", "status": "ACTIVE", "couponCode": "SAVE50"},
        "items": CART_LINES, "total": 3400.5,
        "priceChanges": [{"cartItemId": "ci-2", "skuId": "sku-2", "name": "DAP 50kg", "oldPrice": 1250.0, "newPrice": 1200.0}],
        "appliedCoupon": {"couponCode": "SAVE50", "campaignName": "Festival offer", "couponType": "DISCOUNT_FLAT", "couponValue": 50.0,
                          "partnerCode": "P1", "youSaved": 50.0},
        "billDetails": {"totalPrice": 3300.0, "productDiscount": 210.0, "subtotalAmount": 3090.0, "gstAmount": 360.5, "couponDiscountAmount": 50.0,
                        "pointsDiscountAmount": 0.0, "referralDiscountAmount": 0.0, "netPrice": 3400.5, "totalSavings": 260.0}}

# ---- wishlist ------------------------------------------------------------------------------------
def wish(i, name, unit, final, stock, in_cart, added):
    return {"wishlistId": f"w{i}", "addedAt": f"{day(added)}T08:00:00+00:00", "skuId": f"sku-{i}", "name": name, "brandName": "Agri Co",
            "imageUrl": "http://img", "packSizeId": "ps", "packSizeLabel": "1 KG", "unitPrice": unit, "finalPrice": final, "retailerId": "r",
            "retailerName": "Sri Agro Store", "retailerPriceMappingId": "m", "savedRetailerId": "r", "dealerId": None, "dealerName": None,
            "dealerPriceMappingId": None, "savedDealerId": None, "uomId": "u", "uomName": "KG", "pricePer": 1, "priceUomId": "u",
            "priceUomName": "KG", "salesUomId": "u", "unitPackPrice": final, "unitPackUomId": "u", "rating": None, "wishlisted": True,
            "cartQuantity": 1 if in_cart else 0, "isCart": in_cart, "inStock": stock}


WISHLIST = [wish(1, "Urea", 300.0, 270.0, True, True, 1), wish(2, "Zinc Sulphate", 200.0, 200.0, False, False, 10),
            wish(3, "Seed Paddy", 500.0, 450.0, True, False, 30), wish(4, "Sprayer", 1500.0, 1500.0, True, False, 3)]

# ---- coupons -------------------------------------------------------------------------------------
def coupon(code, status, ctype, value, minv, start, end, partner="Geetha Agro", redeemed=None, redemption=None):
    return {"couponCode": code, "campaignId": f"camp-{code}", "campaignName": f"Offer {code}", "couponType": ctype, "couponValue": value,
            "minOrderValue": minv, "status": status, "issuedSource": "CAMPAIGN", "issuedAt": f"{day(40)}T00:00:00", "validFrom": day(start),
            "validUntil": day(end), "redeemedAt": redeemed, "redemptionValue": redemption,
            "orderId": "ord-1" if redeemed else None, "partnerCode": "P1", "partnerName": partner, "source": "LOYALTY"}


COUPONS = [coupon("A1", "ISSUED", "DISCOUNT_FLAT", 100.0, 500.0, 10, -20),              # usable, ends in 20 days
           coupon("A2", "ISSUED", "DISCOUNT_PERCENT", 10.0, 0.0, 5, -3),                # usable, expires in 3 days
           coupon("A3", "REDEEMED", "DISCOUNT_FLAT", 75.0, 300.0, 30, -10, redeemed=f"{day(5)}T10:00:00", redemption=75.0),
           coupon("A4", "EXPIRED", "DISCOUNT_FLAT", 60.0, 100.0, 60, 10),               # ended 10 days ago
           coupon("A5", "ISSUED", "DISCOUNT_FLAT", 40.0, 0.0, 60, 2, partner="Sai Seeds"),   # status still ISSUED but date has passed
           coupon("A6", "CLAIMED", "CASHBACK", 25.0, 0.0, 1, -60, partner="Sai Seeds")]

# ---- notifications -------------------------------------------------------------------------------
SOURCES = ["ORDER", "ACTIVITY", "CAMPAIGN", "INDENT"]
NOTIFICATIONS = [{"notification_id": f"n{i}", "source": SOURCES[i % 4], "type": "INFO" if i % 3 else "ALERT", "title": f"Title {i}",
                  "message": f"Call {PHONE} or mail {EMAIL} for update {i}" if i == 0 else f"Message {i}", "is_read": i % 5 == 0,
                  "created_at": f"{day(i % 40)}T06:00:00+00:00"} for i in range(130)]

# ---- wallet and referral -------------------------------------------------------------------------
WALLET = {"dealer_id": "user-1", "referral_user_id": "user-1",
          "loyalty_members": [{"available_points": 120, "total_points_earned": 300, "total_points_redeemed": 150, "locked_points": 30,
                               "member_id": "m1", "program_id": "pg1", "program_name": "Kisan Rewards", "program_status": "ACTIVE",
                               "partner_code": "P1", "partner_name": "Geetha Agro", "member_type": "FARMER", "current_tier_id": "t1",
                               "member_status": "ACTIVE"},
                              {"available_points": 80, "total_points_earned": 100, "total_points_redeemed": 20, "locked_points": 0,
                               "member_id": "m2", "program_id": "pg2", "program_name": "Seed Club", "program_status": "ACTIVE",
                               "partner_code": "P2", "partner_name": "Sai Seeds", "member_type": "FARMER", "current_tier_id": "t2",
                               "member_status": "ACTIVE"}],
          "loyalty": {"available_points": 200, "total_points_earned": 400, "total_points_redeemed": 170, "locked_points": 30},
          "referral": {"referral_code": "FRM-RAVI", "available_points": 50, "total_earned_points": 100, "total_used_points": 50,
                       "member_count": 5, "pending_referrals": 2, "awarded_referrals": 3},
          "total_reward_points": 250}
REFERRAL_ME = {"user_id": "user-1", "referral_code": "FRM-RAVI", "share_message": "Share your referral code FRM-RAVI with other farmers.",
               "total_earned_points": 100, "total_used_points": 50, "available_points": 50}
REFERRAL_SUMMARY = {"user_id": "user-1", "referral_code": "FRM-RAVI", "total_earned_points": 100, "total_used_points": 50,
                    "available_points": 50, "member_count": 5, "pending_referrals": 2, "awarded_referrals": 3}

# ---- support -------------------------------------------------------------------------------------
STATUSES = [{"id": f"IS0{i}", "name": n} for i, n in
            enumerate(["Open", "Assigned", "In Progress", "Pending Customer", "Resolved", "Closed", "Reopened"], 1)]
LOOKUPS = {"categories": [{"id": "CAT01", "name": "Orders"}, {"id": "CAT02", "name": "Payments"}],
           "priorities": [{"id": "PR01", "name": "High"}, {"id": "PR02", "name": "Low"}], "statuses": STATUSES,
           "resolution_types": [{"id": "RT1", "name": "Fixed"}], "help_topics": [{"id": "HT1", "name": "Orders help"}]}
LABEL = {s["id"]: s["name"] for s in STATUSES}
CONTACT = {"customerCare": {"phone": "1800-120-4567", "displayHours": "Mon-Sat, 9 AM - 6 PM"},
           "email": {"address": "support@agripurchase.in", "responseTimeNote": "Replies within 24 hours"},
           "businessHours": [{"days": "Mon - Sat", "hours": "9:00 AM - 6:00 PM"}, {"days": "Sun", "hours": "Closed"}]}


def ticket(n, status, created, cat, pri, assigned=True, comments=(), resolved=None, escalations=0):
    return {"ticket_id": f"t-{n}", "ticket_number": f"SUP-{n:04d}", "subject": f"Problem {n}",
            "description": f"Please call me on {PHONE}, email {EMAIL}. PAN ABCDE1234F", "raised_by_org_type": "FARMER",
            "raised_by_org_id": "user-1", "raised_by_name": "Ravi Kumar", "raised_by_code": "FRM001", "raised_by_user_name": "Ravi Kumar",
            "attachment_url": None, "category_id": cat, "priority_id": pri, "status_id": status, "status_label": LABEL[status],
            "resolution_type_id": None, "resolution_type_name": None, "resolution_notes": None, "help_topic_id": None,
            "assigned_role": "RETAILER" if assigned else None, "assigned_org_id": "ret-9" if assigned else None,
            "assigned_name": "Sri Agro Store" if assigned else None, "assigned_code": "R1",
            "assigned_user_name": {"name": "Shop Owner", "email": EMAIL} if assigned else None, "freescout_conversation_id": None,
            "created_at": f"{day(created)}T08:00:00+00:00", "updated_at": f"{day(max(created - 1, 0))}T08:00:00+00:00",
            "resolved_at": f"{day(resolved)}T08:00:00+00:00" if resolved is not None else None, "closed_at": None,
            "comments": list(comments),
            "escalations": [{"escalation_id": "e", "from_role": "RETAILER", "to_role": "DEALER", "reason": "slow",
                             "escalated_at": f"{day(created)}T09:00:00+00:00"}] * escalations}


def comment(offset, org, message):
    return {"comment_id": "c", "message": message, "is_internal_note": False, "commented_by_user_id": "u2", "commented_by_user_name": "Shop Owner",
            "commented_by_org_type": org, "can_edit": False, "created_at": f"{day(offset)}T11:00:00+00:00"}


TICKETS = [ticket(1, "IS01", 12, "CAT02", "PR01", assigned=False),
           ticket(2, "IS03", 6, "CAT01", "PR01", comments=[comment(5, "RETAILER", f"We will ring {PHONE} tomorrow")], escalations=1),
           ticket(3, "IS05", 20, "CAT01", "PR02", resolved=17, comments=[comment(19, "RETAILER", "Fixed")]),
           ticket(4, "IS02", 1, "CAT02", "PR02"), ticket(5, "IS06", 40, "CAT01", "PR02", resolved=38)]
TICKETS.sort(key=lambda t: t["created_at"], reverse=True)

# ---- QR scans ------------------------------------------------------------------------------------
def make_scans(total=230):
    verdicts = ["VERIFIED_GENUINE"] * 3 + ["VERIFIED_DUPLICATE", "BLACKLISTED"] + ["VERIFIED_GENUINE"] * 2
    products = ["Urea", "DAP", "Neem Oil"]
    rows = []
    for i in range(total):
        v = verdicts[i % len(verdicts)]
        rows.append({"scanId": f"s{i}", "qrCodeValue": f"https://qr.example/{i % 150}", "verificationStatus": v,
                     "verificationMessage": "Genuine product" if v == "VERIFIED_GENUINE" else f"Check with {PHONE}",
                     "scannedAt": f"{day(i // 3)}T07:00:00+00:00", "scannedByType": "FARMER", "scannedById": "user-1", "scanCity": "Guntur",
                     "scanState": "AP", "scanDistrict": "Guntur", "scanAddress": "12 Main Road", "isSuspicious": v == "BLACKLISTED",
                     "alertTriggered": v == "BLACKLISTED", "alertType": None, "qrId": f"q{i}", "productId": f"prd{i % 3}", "batchId": f"B{i % 4}",
                     "serialNumber": f"SN{i}", "qrStatus": "ACTIVE", "expiryDate": day(-300) if i % 7 else day(100),
                     "product": {"productName": products[i % 3], "productCode": f"PC{i % 3}", "composition": "x"}})
    return rows


SCANS = make_scans()


def scans_response(q):
    wanted = [s.strip() for s in q["status"].split(",")] if q.get("status") else ["VERIFIED_GENUINE", "VERIFIED_DUPLICATE", "BLACKLISTED"]
    rows = [s for s in SCANS if s["verificationStatus"] in wanted]
    page, size = int(q.get("page", 1)), int(q.get("page_size", 20))
    return {"data": {"scannerId": "user-1", "statuses": wanted, "page": page, "pageSize": size, "total": len(rows),
                     "totalPages": (len(rows) + size - 1) // size, "items": rows[(page - 1) * size: page * size], "partnerCode": "P1"}}


def paged(rows, q, default=10):
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", default))
    return {"data": rows[skip:skip + limit], "total": len(rows)}


class Backend:
    """The fake backend. `calls` keeps every request path and query so tests can see what was asked."""

    def __init__(self):
        self.calls = []

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/cart/coupons"):
            rows = [c for c in COUPONS if not q.get("status") or c["status"] == q["status"]]
            return httpx.Response(200, json={"data": rows})
        if path.endswith("/cart/"):
            return httpx.Response(200, json={"data": CART})
        if path.endswith("/wishlist/"):
            rows = [w for w in WISHLIST if q.get("stock") != "in_stock" or w["inStock"]]
            return httpx.Response(200, json={"data": rows})
        if path.endswith("/notifications/unread-count"):
            return httpx.Response(200, json={"data": {"unread_count": sum(not n["is_read"] for n in NOTIFICATIONS)}})
        if path.endswith("/notifications/"):
            rows = [n for n in NOTIFICATIONS if (q.get("source") in (None, n["source"]))
                    and (q.get("is_read") is None or (q["is_read"] == "true") == n["is_read"])]
            return httpx.Response(200, json=paged(rows, q))
        if path.endswith("/referral/wallet-summary"):
            return httpx.Response(200, json={"data": WALLET})
        if path.endswith("/referral/me"):
            return httpx.Response(200, json={"data": REFERRAL_ME})
        if path.endswith("/referral/summary/me"):
            return httpx.Response(200, json={"data": REFERRAL_SUMMARY})
        if path.endswith("/support/contact"):
            return httpx.Response(200, json={"data": CONTACT})
        if path.endswith("/tickets/lookups"):
            return httpx.Response(200, json={"data": LOOKUPS})
        if path.endswith("/support/tickets/"):
            rows = [t for t in TICKETS if all(not q.get(k) or t[f] == q[k] for k, f in
                                              (("status_id", "status_id"), ("priority_id", "priority_id"), ("category_id", "category_id")))]
            return httpx.Response(200, json=paged(rows, q))
        if "/support/tickets/" in path:
            ticket_id = path.rsplit("/", 1)[1]
            found = next((t for t in TICKETS if t["ticket_id"] == ticket_id), None)
            return httpx.Response(200, json={"data": found}) if found else httpx.Response(404, json={})
        if path.endswith("/products/qr/my-scans"):
            return httpx.Response(200, json=scans_response(q))
        return httpx.Response(404, json={})

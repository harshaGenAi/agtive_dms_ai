"""Made-up user_service /users/end-users/* routes for tests/test_super_admin_end_users.py. Today is 2026-12-04."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx

TODAY = date(2026, 12, 4)
SECRETS = ("hash-secret", "9876543210", "f1@example.com", "ABCDE1234F", "123412341234", "HDFC0001234", "98765 43210", "upi-secret",
           "12.9716", "Plot 7 Main Road", "560001", "http://docs/", "sig-secret", "participant-secret")
STATES = ["Karnataka", "Telangana", "Maharashtra"]
DEALERS = ["Green Dealer", "Blue Dealer", None]
KYC = ["verified", "pending", "pending", "verified"]


def make_user(i: int) -> dict[str, Any]:
    deactivated, suspended = i % 10 == 3, i % 10 == 7
    return {
        "user_id": f"u-{i}", "name": f"Farmer {i}", "email": f"f{i}@example.com", "mobile": f"98765{i:05d}", "password_hash": "hash-secret",
        "first_name": "F", "is_2fa_enabled": False, "role_id": "R1", "org_id": "ORG-secret", "org_type": "FARMER",
        "is_active": not (deactivated or suspended), "is_deleted": deactivated, "status": "inactive" if deactivated else "active",
        "deactivation_reason": "Fraud, call 9876543210" if suspended else None,
        "created_at": (TODAY - timedelta(days=i)).isoformat() + "T08:00:00",
        "village": f"Village {i % 4}", "state": STATES[i % 3], "pincode": "560001", "kyc_status": KYC[i % 4], "territory_id": 5 + i % 2,
        "is_fpo_member": i % 5 == 0, "fpo_id": "fpo-1" if i % 5 == 0 else None, "fpo_name": "Kisan FPO" if i % 5 == 0 else None,
        "mapped_dealer_id": f"d-{i % 2}" if DEALERS[i % 3] else None, "mapped_dealer_name": DEALERS[i % 3],
        "account_status": "deactivated" if deactivated else ("suspended" if suspended else "active"), "user_type": "Farmer"}


USERS = [make_user(i) for i in range(230)]

DETAIL = {
    "user_id": "u-1", "name": "Farmer 1", "first_name": "F", "last_name": "1", "email": "f1@example.com", "mobile": "9876543210",
    "is_active": True, "account_status": "active", "deactivation_reason": None, "created_at": "2026-06-04T08:00:00",
    "registration_date": "2026-06-04T08:00:00", "gender": "Male", "pan_number": "ABCDE1234F", "aadhar_number": "123412341234",
    "pincode": "560001", "address": "Plot 7 Main Road", "city": "Hosur", "state": "Karnataka", "latitude": 12.9716, "longitude": 77.5,
    "kyc_status": "verified", "is_fpo_member": True, "fpo_name": "Kisan FPO", "fpo_id": "fpo-1", "land_data": {"x": {"area": 1}},
    "bank_facilities_data": {"account_number": "HDFC0001234"}, "documents": {"aadhaar": {"number": "123412341234", "file_url": "http://docs/a"}},
    "profile_photo_url": "http://docs/p", "display_user_id": "FRM00001", "date_of_birth": "1990-05-01", "onboarding_completed": True,
    "onboarding_step": "done", "referral_code": "REF1", "subscription_plan": "Gold", "subscription_payment_status": "paid",
    "language_preferred": "Kannada", "signup_source": "app", "mapped_dealer_name": "Green Dealer", "alternate_mobile": "98765 43210",
    "landholding": [{"area": 2.5, "unit": "Acre", "crop": "Paddy"}, {"area": 1.5, "unit": "Acre", "crop": "Maize"}],
    "land_holdings": [{"area": 2.5, "area_unit": "Acre", "land_address": "Plot 7 Main Road"}, {"area": 1.5, "area_unit": "Acre"}],
    "crop_details": [{"crop": "Paddy"}, {"crop": "Maize"}, {"crop": "Paddy"}],
    "bank_detail": {"account_number": "HDFC0001234", "upi_id": "upi-secret", "ifsc_code": "HDFC0001234"}}

ACTIVITIES = [
    {"activity_id": "ACT3", "name": "Soil health demo", "location": "Hosur", "date": "2026-12-20T09:00:00", "rating": None},
    {"activity_id": "ACT2", "name": "Drip training", "location": "Hosur", "date": "2026-10-10T09:00:00", "rating": None},
    {"activity_id": "ACT1", "name": "Seed day", "location": "Kolar", "date": "2025-11-01T09:00:00", "rating": None}]

ACTIVITY = {
    "activity_id": "ACT2", "partner_id": "P1", "name": "Drip training", "type_id": "T1", "type_name": "Training", "category_name": "Field",
    "zone": "South", "state": "Karnataka", "division": "D1", "territory": "Hosur", "cluster": "C1", "crop": "Paddy",
    "geo_address": "Plot 7 Main Road", "geo_lat": 12.9716, "geo_lng": 77.5, "pincode": "560001", "start_datetime": "2026-10-10T09:00:00",
    "end_datetime": "2026-10-10T13:30:00", "objective": "Show drip. Call organiser 9876543210", "budget": 15000,
    "employee_name": "Asha Rao", "employee_email": "asha@example.com", "employee_mobile": "9876543210", "employee_designation": "TSM",
    "collateral_requirements": ["banner", "leaflets"], "participants": [{"name": "A", "mobile": "participant-secret"}, {"name": "B", "mobile": "9876543211"}],
    "media_attachments": ["http://docs/1"], "target_network_types": ["DEALER"], "target_dealers": [{"dealer_id": "d1", "name": "Green Dealer", "dealer_code": "D1"}],
    "status_name": "Approved", "display_status_name": "Completed", "completion_requested": False, "approved_at": "2026-10-01T09:00:00",
    "history": [{"history_id": "h1", "action": "APPROVED", "actor_id": "a1", "actor_name": "Admin One", "actor_role": "Super Admin",
                 "remarks": "ok, mail boss@example.com", "acted_at": "2026-10-01T09:00:00"}],
    "sections": {"demo_plots": [{"x": 1}, {"x": 2}], "feedback": []}, "details": {"summary": {"a": 1}}}

FEEDBACK = {"overall_rating": 3.5, "rating_distribution": {"5": 2, "4": 1, "3": 0, "2": 1, "1": 0}, "total_reviews": 4, "reviews": [
    {"review_id": "r1", "product": "Urea", "review": "Great, call 9876543210", "rating": 5, "sales_order_number": "SO1", "submitted_date": "2026-11-01T10:00:00"},
    {"review_id": "r2", "product": "DAP", "review": "Late", "rating": 2, "sales_order_number": "SO2", "submitted_date": "2026-11-05T10:00:00"},
    {"review_id": "r3", "product": "Seed", "review": "Good", "rating": 5, "sales_order_number": "SO3", "submitted_date": "2026-11-09T10:00:00"},
    {"review_id": "r4", "product": "Seed", "review": "OK", "rating": 4, "sales_order_number": "SO4", "submitted_date": "2026-11-10T10:00:00"}]}

GROUPS = [{"group_id": "fpo-1", "group_name": "Kisan FPO", "leader": "Ramesh", "members_count": 3, "created_date": "2026-01-15T10:00:00"}]
MEMBERS = [
    {"user_id": "m1", "name": "Member One", "mobile": "9876543210", "village": "Hosur", "is_active": True, "joined_at": "2026-12-01T10:00:00"},
    {"user_id": "m2", "name": "Member Two", "mobile": "9876543211", "village": "Hosur", "is_active": False, "joined_at": "2026-06-01T10:00:00"},
    {"user_id": "m3", "name": "Member Three", "mobile": "9876543212", "village": "Kolar", "is_active": True, "joined_at": "2026-11-20T10:00:00"}]
STATUSES = ["Delivered", "Delivered", "Cancelled", "Processing"]
ORDERS = [{"order_id": f"o-{i}", "sales_order_number": f"SO{i:03d}", "indent_id": "ind-secret", "num_products": 1 + i % 3, "quantity": 10 + i,
           "order_value": 100.0 * (i + 1), "order_date": (TODAY - timedelta(days=3 * i)).isoformat() + "T10:00:00", "status": STATUSES[i % 4]}
          for i in range(130)]
METRICS = {"user_level": {"total_farmers": 230, "pending_verification": 80, "suspended_users": 23, "deactivated_users": 23, "inactive_users": 46,
                          "platform_growth_rate": 12.5, "total_orders": None, "new_users_this_month": 4},
           "engagement": {"daily_active_users": None, "monthly_active_users": None, "average_orders_per_user": None, "average_rating": None,
                          "activity_participation_percent": 18.3, "loyalty_points_redeemed": None, "organic_ratio": None,
                          "repeat_purchase_rate": None, "content_consumption": None}}


def make_backend(users=None, fake_total=None):
    rows = USERS if users is None else users
    seen: list[dict[str, str]] = []

    def backend(request):
        path = request.url.path.split("/users/end-users/")[-1]
        p = dict(request.url.params)
        seen.append({"path": path, **p})
        parts = path.split("/")
        if len(parts) == 1:
            out = list(rows)
            status = p.get("account_status")
            if status in (None, ""):
                out = [r for r in out if not r["is_deleted"]]
            elif status != "all":
                out = [r for r in out if r["account_status"] == status]
            if p.get("kyc_status"):
                out = [r for r in out if r["kyc_status"] == p["kyc_status"]]
            skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 100)), 100)
            return httpx.Response(200, json={"data": out[skip:skip + limit], "total": fake_total or len(out)})
        if parts[1] == "metrics":
            return httpx.Response(200, json={"data": METRICS})
        if len(parts) == 2:
            return httpx.Response(200, json={"data": DETAIL})
        tail = parts[2:]
        if tail == ["activities"]:
            return httpx.Response(200, json={"data": ACTIVITIES})
        if tail[0] == "activities":
            return httpx.Response(200, json={"data": ACTIVITY})
        if tail == ["feedback"]:
            return httpx.Response(200, json={"data": FEEDBACK})
        if tail == ["groups"]:
            return httpx.Response(200, json={"data": GROUPS})
        if tail == ["members"]:
            return httpx.Response(200, json={"data": MEMBERS})
        if tail == ["orders"]:
            skip, limit = int(p.get("skip", 0)), min(int(p.get("limit", 100)), 100)
            return httpx.Response(200, json={"data": ORDERS[skip:skip + limit], "total": len(ORDERS)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend

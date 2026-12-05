"""Made-up FPO roster (fpo_service /fpo/farmers, /fpo/farmer-groups, join requests) for tests/test_fpo_members.py.
Today is 2026-12-04 (India). 230 members (three pages of 100), 4 groups, 12 join requests."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

TODAY = date(2026, 12, 4)
VILLAGES = ["Khed", "Sinnar", "Niphad", "Khed", None]
STATES = "Maharashtra"
GROUP_IDS = ["g-uuid-1", "g-uuid-2", "g-uuid-3", "g-uuid-4"]


def _farmer(i: int) -> dict[str, Any]:
    village = VILLAGES[i % 5]
    area = None if i % 7 == 0 else round((i % 7) * 1.5, 2)
    joined = TODAY - timedelta(days=(i * 3) % 400)
    return {"farmerId": f"f-uuid-{i:03d}", "name": f"Farmer {i:03d}", "displayId": f"FRM{i:04d}", "fpoCode": f"FRM{i:04d}",
            "mobile": f"98{i:08d}", "phone": f"+91 98{i:03d} {i:05d}", "village": village,
            "location": f"{village}, {STATES}" if village else STATES, "landAreaAcres": area,
            "groupId": None if i % 3 == 0 else GROUP_IDS[i % 4], "status": "inactive" if i % 10 == 0 else "active",
            "onboardedOn": f"{joined.isoformat()}T09:00:00+00:00", "onboardedAt": f"{joined.isoformat()}T09:00:00+00:00"}


FARMERS = sorted((_farmer(i) for i in range(230)), key=lambda f: f["name"])


def _group(n: int) -> dict[str, Any]:
    members = [f for f in FARMERS if f["groupId"] == GROUP_IDS[n]]
    created = TODAY - timedelta(days=[3, 40, 200, 10][n])
    return {"groupId": GROUP_IDS[n], "displayGroupId": f"FG-{n + 1:03d}", "name": f"Group {n + 1}", "status": "ACTIVE",
            "leader": {"farmerId": members[0]["farmerId"], "name": members[0]["name"], "phone": "+91 99999 11111"},
            "memberCount": len(members), "totalLandAreaAcres": round(sum(f["landAreaAcres"] or 0 for f in members), 2),
            "createdAt": f"{created.isoformat()}T00:00:00+00:00"}


GROUPS = [_group(n) for n in range(4)]


def _request(i: int) -> dict[str, Any]:
    asked = TODAY - timedelta(days=i * 2)
    return {"farmerId": f"r-uuid-{i}", "name": f"Applicant {i:02d}", "displayId": f"FRM9{i:03d}", "mobile": f"97{i:08d}",
            "phone": "+91 97000 00000", "email": f"applicant{i}@example.com", "village": ["Khed", "Sinnar"][i % 2],
            "location": "x", "state": "Maharashtra", "landAreaAcres": 2.0, "groupId": None, "status": "pending",
            "onboardedOn": f"{asked.isoformat()}T09:00:00+00:00", "requestedAt": f"{asked.isoformat()}T09:00:00+00:00",
            "memberStatus": "pending", "source": "self_signup" if i % 3 else "invite"}


REQUESTS = [_request(i) for i in range(12)]

DETAIL = {
    "user_id": "f-uuid-001", "name": "Farmer 001", "first_name": "Farmer", "last_name": "001", "email": "secret.farmer@example.com",
    "mobile": "9800000001", "alternate_mobile": "9811111111", "account_status": "active", "created_at": "2026-03-14T10:00:00+00:00",
    "gender": "Male", "pan_number": "ABCDE1234F", "aadhar_number": "123412341234", "pincode": "422001", "address": "Khed",
    "city": "Nashik", "state": "Maharashtra", "latitude": 19.9, "longitude": 73.7, "kyc_status": "VERIFIED",
    "display_user_id": "FRM0001", "date_of_birth": "1990-12-05", "language_preferred": "Marathi", "onboarding_completed": True,
    "services_interested": ["Soil testing"], "mapped_dealer_name": "Green Agro", "documents": ["https://store/secret-doc.pdf"],
    "land_holdings": [{"land_holding_id": "lh-1", "user_id": "u", "land_address": "Plot 4 Khed road", "city_district": "Nashik",
                       "state": "Maharashtra", "pincode": "422001", "ownership_type": "Own", "area": 4, "area_unit": "Acre",
                       "irrigation_type": "Drip", "geo_fence_lat": 1.0, "documents": ["https://store/land-secret.pdf"]},
                      {"land_holding_id": "lh-2", "city_district": "Sinnar", "state": "Maharashtra", "ownership_type": "Leased",
                       "area": 2, "area_unit": "Hectare", "irrigation_type": "Canal", "lease_expiry_date": "2027-01-10"}],
    "crop_details": [{"crop_detail_id": "cd-1", "crop": "Onion", "area": 3, "area_unit": "Acre", "season": "Rabi"},
                     {"crop_detail_id": "cd-2", "crop": "Paddy", "area": 1, "area_unit": "Acre", "season": "Kharif"}],
    "bank_detail": {"account_number": "000111222333", "ifsc_code": "BANK0001234", "bank_name": "Secret Bank", "account_verified": True,
                    "upi_id": "farmer@upi", "passbook_url": "https://store/passbook-secret.pdf"},
    "statusHistory": {"currentStage": "verified", "kycStatus": "VERIFIED", "documentsSubmitted": 3, "documentsVerified": 3,
                      "documentsRejected": 0, "stages": [{"stage": "registered", "completed": True, "at": "2026-03-14T10:00:00+00:00"},
                                                          {"stage": "verified", "completed": True, "at": "2026-03-20T10:00:00+00:00"}],
                      "documents": [{"documentUrl": "https://store/kyc-secret.pdf", "reviewedBy": "Admin Person"}]},
}

SECRETS = ("secret.farmer@example.com", "9800000001", "9811111111", "ABCDE1234F", "123412341234", "000111222333", "BANK0001234",
           "Secret Bank", "farmer@upi", "secret-doc", "land-secret", "passbook-secret", "kyc-secret", "Plot 4", "lh-1", "cd-1",
           "applicant1@example.com", "+91 99999 11111", "+91 97000", "+91 98", "geo_fence", "Admin Person")

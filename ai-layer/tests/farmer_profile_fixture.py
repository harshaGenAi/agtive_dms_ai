"""A made-up farmer account payload (GET /users/me/details) for tests/test_farmer_profile.py. Today is 2026-12-04 (India)."""
from __future__ import annotations

from typing import Any


def land(area, unit="Acre", own="Own", irrigation="Drip", city="Nashik", lease=None, **extra):
    return {"land_holding_id": "11111111-aaaa", "user_id": "u-secret", "land_address": "Plot 4, Khed road", "pincode": "422001",
            "city_district": city, "state": "Maharashtra", "geo_fence_lat": 19.9, "geo_fence_lng": 73.7, "geo_fence_address": "x",
            "ownership_type": own, "area": area, "area_unit": unit, "lease_expiry_date": lease, "water_sources": ["Borewell"],
            "irrigation_type": irrigation, "borewell_count": 1, "borewell_size": "6 inch", "river_name": None, "survey_number": "S-12",
            "document_type": "7/12", "document_number": "DOC-99", "documents": ["https://store/doc.pdf"],
            "created_at": "2026-01-01T00:00:00", "updated_at": "2026-01-02T00:00:00", **extra}


def crop(name, area, season, unit="Acre", irrigation="Drip", soil="Black"):
    return {"crop_detail_id": "22222222-bbbb", "user_id": "u-secret", "crop": name, "area": area, "area_unit": unit,
            "season": season, "soil_type": soil, "irrigation_type": irrigation, "created_at": "2026-01-01T00:00:00"}


LAND = [
    land(4.0),
    land(2.0, "Hectare", own="Leased", irrigation="Canal", city="Sinnar", lease="2027-01-10"),
    land(40, "Guntha", own="Leased", irrigation="Drip", city="Sinnar", lease="2026-11-01"),
    land(None, own="Own", irrigation=None),
]
CROPS = [crop("Paddy", 3, "Kharif"), crop("Wheat", 2, "Rabi", irrigation="Canal"), crop("Paddy", 1.5, "Rabi"),
         crop("Onion", 1, "Rabi", unit="Hectare")]

ACCOUNT: dict[str, Any] = {
    "userId": "u-secret", "entityId": "FRM0001", "displayUserId": "FRM0001", "name": "Ramesh Patil", "firstName": "Ramesh",
    "lastName": "Patil", "email": "ramesh@example.com", "mobile": "9876543210", "alternateMobile": "9123456780",
    "gender": "Male", "dateOfBirth": "1990-12-05", "status": "ACTIVE", "orgType": "FARMER", "address": "Khed",
    "city": "Nashik", "state": "Maharashtra", "pincode": "422001", "country": "India", "createdAt": "2026-03-14T10:00:00+00:00",
    "kycStatus": "VERIFIED", "onboardingCompleted": True, "languagePreferred": "Marathi", "isFpoMember": True,
    "fpoName": "Nashik Growers FPO", "servicesInterested": ["Soil testing"], "selectedDealer": {"dealerId": "d-1", "name": "Green Agro"},
    "panNumber": "ABCDE1234F", "aadharNumber": "123412341234", "role": {"roleId": "r1", "name": "Farmer"},
    "team": {"teamId": "t1"}, "reportingManager": {"reportingManagerId": "m1", "managerName": "Boss"},
    "user": {"email": "ramesh@example.com", "mobile": "9876543210"}, "geoLocation": {"lat": 1, "lng": 2},
    "land_holdings": LAND, "crop_details": CROPS,
    "bank_detail": {"account_number": "000111222", "ifsc": "BANK0001", "holder": "Ramesh"},
}

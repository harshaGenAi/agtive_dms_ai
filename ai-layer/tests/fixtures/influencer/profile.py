"""Made-up influencer profile, onboarding and referral data for tests/test_influencer_profile.py, behind a fake backend.

The profile and onboarding replies carry every sensitive value the real routes send (phones, email, Aadhaar, PAN, bank account, IFSC,
UPI id, address, GPS, document links), so a test can prove none reaches the output. "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 4)
PHONE, ALT_PHONE, WHATSAPP = "9876543210", "9123456780", "9000011111"
EMAIL = "ravi.influencer@example.com"
AADHAAR, PAN = "123412341234", "ABCDE1234F"
ACCOUNT, IFSC, UPI = "50100234567890", "HDFC0001234", "ravi@okhdfc"
ADDRESS = "12-3-45 Gandhi Road"
FILE = "https://blob.example.net/influencer-documents/u1/aadhaar.pdf"
SECRETS = (PHONE, ALT_PHONE, WHATSAPP, EMAIL, AADHAAR, PAN, ACCOUNT, IFSC, UPI, ADDRESS, "blob.example.net", "17.385", "Ramesh Father",
           "sig-image", "9988776655")

PROFILE = {
    "initiated_by": "self", "father_spouse_name": "Ramesh Father", "alternate_contact_number": ALT_PHONE, "whatsapp_number": WHATSAPP,
    "address_line1": ADDRESS, "address_line2": "Near temple", "village_town_city": "Nalgonda", "mandal_taluka": "Nalgonda",
    "district": "Nalgonda", "state": "Telangana", "postal_code": "508001", "country": "India", "photo_url": FILE,
    "additional_id_documents": [{"file_url": FILE}], "linked_sub_dealer": "Kisan Sub Dealers", "linked_dealer": "Agri Dealer Co",
    "assigned_employee": "Employee Name 9988776655", "working_area": "Nalgonda villages", "farmers_supported_count": 40,
    "crops_dealt": ["Paddy", "Cotton"], "languages_spoken": ["Telugu", {"name": "Hindi"}], "area_allocated": ["Nalgonda", "Suryapet"],
    "learned_about_opportunity": "friend", "worked_with_dealer_before": "no", "prior_dealer_name": None, "prior_duration": None,
    "prior_products_booked": None, "primary_content_focus": ["Crop advice"], "platforms_used": ["YouTube", "WhatsApp"],
    "declaration_accepted": True, "signature_text": "Ravi", "signature_image": "sig-image", "declaration_date": "2026-09-01",
    "influencer_id": "inf-1", "user_id": "u1", "name": "Ravi Kumar", "email": EMAIL, "mobile": PHONE, "status": "active",
    "onboarding_status": "APPROVED", "onboarding_source": "SELF", "created_at": "2026-09-01T08:00:00", "gender": "male",
    "date_of_birth": "1990-12-05", "address": ADDRESS, "city": "Nalgonda", "pincode": "508001", "latitude": 17.385, "longitude": 78.48,
    "kyc_status": "pending", "aadhar_number": AADHAAR, "pan_number": PAN,
    "documents": {"aadhaar": {"number": AADHAAR, "file_url": FILE, "file_urls": [FILE]}, "pan": {"number": PAN}},
    "bank_facilities_data": [{"account_holder_name": "Ravi Kumar", "account_number": ACCOUNT, "ifsc": IFSC, "bank_name": "HDFC",
                              "upi_id": UPI, "payment_mode": "UPI"}],
}

ONBOARDING = {
    "initiatedBy": "self", "fullName": "Ravi Kumar", "fatherSpouseName": "Ramesh Father", "dateOfBirth": "1990-12-05", "gender": "male",
    "primaryContactNumber": PHONE, "alternateContactNumber": ALT_PHONE, "whatsappNumber": WHATSAPP, "email": EMAIL,
    "addressLine1": ADDRESS, "district": "Nalgonda", "state": "Telangana", "postalCode": "508001", "aadharNumber": AADHAAR,
    "aadhaarDocuments": [{"file_url": FILE}], "panNumber": PAN, "panDocuments": [], "photoUrl": FILE, "additionalIdDocuments": [],
    "linkedSubDealer": "Kisan Sub Dealers", "paymentMode": "UPI", "upiId": UPI, "bankAccountNumber": ACCOUNT, "ifscCode": IFSC,
    "bankName": "HDFC", "accountHolderName": "Ravi Kumar", "declarationAccepted": False, "signatureImage": "sig-image",
    "onboardingStep": "declaration_consent", "onboardingCompleted": False, "userId": "u1", "displayUserId": "INF-0001",
    "accountStatus": "active", "influencerCode": "INF0042", "verificationStatus": "SUBMITTED",
    "registration": {"verificationStatus": "SUBMITTED", "verificationStatusLabel": "Submitted", "influencerCode": "INF0042",
                     "onboardingSource": "SELF", "approvalStatus": "PENDING", "kycStatus": "pending", "statusId": "AS003",
                     "status": "Pending", "submittedAt": "2026-11-20T10:00:00", "reviewedAt": None, "reviewedBy": "u-admin",
                     "remarks": f"Please resend the PAN card. Call {PHONE} or write {EMAIL}."},
    "onboarding": {"currentStep": "declaration_consent", "nextIncompleteStep": "declaration_consent", "completed": False,
                   "completedSteps": 5, "totalSteps": 6, "completionPercent": 83,
                   "steps": [{"step": "personal_details", "label": "Personal Details", "completed": True, "missingFields": []},
                             {"step": "declaration_consent", "label": "Declaration & Consent", "completed": False,
                              "missingFields": ["declarationAccepted", "declarationDate"]}],
                   "missingMandatoryFields": ["declarationDate"]},
}

REFERRAL_ME = {"user_id": "u1", "referral_code": "RAVI123", "share_message": "Share your referral code RAVI123 with other farmers.",
               "total_earned_points": 300, "total_used_points": 100, "available_points": 200}
REFERRAL_SUMMARY = {"user_id": "u1", "referral_code": "RAVI123", "total_earned_points": 300, "total_used_points": 100,
                    "available_points": 200, "member_count": 4, "pending_referrals": 1, "awarded_referrals": 2}


def member(i, name, status, reward, points, when, org="FARMER"):
    return {"user_id": f"m{i}", "name": name, "first_name": name.split()[0], "last_name": "X", "email": f"m{i}@example.com",
            "mobile": f"98000000{i:02d}", "display_user_id": f"FRM-{i}", "org_type": org, "referral_time": when,
            "referral_status": status, "reward_status": reward, "reward_points": points, "avatar": f"https://blob.example.net/a{i}.png"}


MEMBERS = [member(1, "Anil Farmer", "SIGNED_UP", "AWARDED", 100, "2026-11-01T09:00:00"),
           member(2, "Bala Farmer", "SIGNED_UP", "AWARDED", 100, "2026-11-10T09:00:00"),
           member(3, "Chitra Farmer", "PENDING", "PENDING", 0, "2026-11-20T09:00:00"),
           member(4, "Dev Shop", "SIGNED_UP", "PENDING", 0, "2026-12-01T09:00:00", org="RETAILER")]
MEMBER_STATS = {"user_id": "u1", "total_members": 4, "pending_members": 1, "signed_up_members": 3, "awarded_members": 2,
                "members": list(reversed(MEMBERS))}
HISTORY = [{"referral_tracking_id": f"rt{m['user_id']}", "referrer_user_id": "u1", "new_user_id": m["user_id"],
            "entered_referral_code": "RAVI123", "referral_status": m["referral_status"], "reward_status": m["reward_status"],
            "reward_points": m["reward_points"], "validated_at": m["referral_time"],
            "rewarded_at": "2026-11-12T09:00:00" if m["reward_status"] == "AWARDED" else None} for m in reversed(MEMBERS)]


class Backend:
    def __init__(self, profile=None, members=None):
        self.calls = []
        self.profile = PROFILE if profile is None else profile
        self.members = MEMBER_STATS if members is None else members

    def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        if "/admin/influencers/" in path:
            return httpx.Response(200, json={"data": self.profile})
        if path.endswith("/influencer/onboarding"):
            return httpx.Response(200, json={"data": ONBOARDING})
        if path.endswith("/referral/me"):
            return httpx.Response(200, json={"data": REFERRAL_ME})
        if path.endswith("/referral/summary/me"):
            return httpx.Response(200, json={"data": REFERRAL_SUMMARY})
        if path.endswith("/referral/members/me"):
            return httpx.Response(200, json={"data": self.members})
        if path.endswith("/referral/history/me"):
            return httpx.Response(200, json={"data": HISTORY})
        return httpx.Response(404, json={})

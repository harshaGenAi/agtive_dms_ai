"""Made-up FPO profile payloads (fpo_service /fpo/organization/... routes) for tests/test_fpo_profile.py. Today is 2026-12-04 (India)."""
from __future__ import annotations

BASIC = {"fpoName": "Nashik Growers FPO", "createdAt": "2026-11-20T08:30:00+00:00", "registrationNumber": "REG-2019-0042",
         "registrationDate": "2019-12-04", "firmType": "Producer Company", "profileDisplayName": "Nashik Growers",
         "logoUrl": "https://store/logo-secret.png", "verificationStatus": "Verified", "remarks": "All documents checked"}
CONTACTS = {
    "authorizedPerson": {"firstName": "Suresh", "lastName": "Jadhav", "designation": "Chairman", "contactNumber": "9811122233"},
    "contactPerson": {"sameAsAuthorized": False, "firstName": "Meena", "lastName": "Kale", "designation": "Manager",
                      "contactNumber": "9822233344", "email": "meena@fpo.example"},
}
ADDRESSES = {
    "registeredAddress": {"addressLine1": "12 Market Road", "landmark": "Near bus stand", "pincode": "422001", "city": "Nashik",
                          "district": "Nashik", "state": "Maharashtra", "country": "India", "latitude": 19.99, "longitude": 73.78},
    "correspondenceAddress": {"addressLine1": "12 Market Road", "landmark": "Near bus stand", "pincode": "422001", "city": "Nashik",
                              "district": "Nashik", "state": "Maharashtra", "country": "India", "latitude": 19.99, "longitude": 73.78},
}
OPERATIONAL = {
    "farmersAndLand": {"totalFarmers": 520, "totalLandAreaAcres": 1000, "contactNumber": "9822233344"},
    "crops": [{"cropId": "c-1", "name": "Onion", "landAreaAcres": 300, "unit": "Acre"},
              {"cropId": "c-2", "name": "Grapes", "landAreaAcres": 50, "unit": "Hectare"},
              {"cropId": "c-3", "name": "Tomato", "landAreaAcres": None, "unit": "Acre"}],
}
TAX = {"verifiedOn": "2026-11-25T10:00:00+00:00", "panNumber": "ABCDE1234F", "panCardUrl": "https://store/pan-secret.pdf",
       "gstRegistrationNumber": "27ABCDE1234F1Z5", "gstJurisdiction": "Nashik Range", "gstRegistrationDate": "2020-02-01",
       "gstCertificate": {"documentUrl": "https://store/gst-secret.pdf", "uploadedAt": "2026-11-21T09:00:00+00:00", "status": "VERIFIED"}}
SUMMARY = {"totalFarmers": 500, "totalFarmerGroups": 4, "totalFarmersInGroups": 300, "groupsCreatedThisMonth": 1, "recentOnboards": []}

SECRETS = ("9811122233", "9822233344", "meena@fpo.example", "ABCDE1234F", "27ABCDE1234F1Z5", "logo-secret", "pan-secret", "gst-secret",
           "c-1", "latitude", "19.99")

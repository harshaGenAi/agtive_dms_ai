"""A small, made-up sub-dealer onboarding picture and a fake backend that serves it (SDL007).

Three routes: retailer applications waiting under the sub-dealer, the sub-dealer's own workflow detail (which, like the real
reply, carries PAN, Aadhaar, GST, bank facilities, a mobile, an email, an address and file links) and the parent-mapping requests
(with a parent email). "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 4)
SECRETS = ["ABCDE1234F", "123412341234", "29ABCDE1234F1Z5", "9876543210", "owner@example.com", "12 Market Road", "HDFC",
           "https://blob/", "parent@example.com", "98765 43210"]


def _req(i, name, status, submitted, due, step=1, role="Partner Admin", breached=False, last=None):
    return {"request_id": f"req{i}", "dealer_id": f"did{i}", "dealer_name": name, "dealer_code": f"RT{i:03d}", "application_id": f"APP-{i}",
            "partner_id": "PRT1", "current_step": step, "current_role": role, "status": status, "sla_due_at": f"{due}T10:00:00",
            "sla_breached": breached, "submitted_at": f"{submitted}T09:00:00", "last_action": "SUBMITTED" if not last else "RESUBMITTED",
            "last_action_at": f"{last or submitted}T09:00:00"}


REQUESTS = [
    _req(1, "Green Retail", "UNDER_REVIEW", "2026-11-14", "2026-11-21", breached=True),
    _req(2, "Kisan Mart", "UNDER_REVIEW", "2026-11-30", "2026-12-07", step=2, role="Sub-Dealer Admin"),
    _req(3, "Sunrise Agro", "RESUBMITTED", "2026-11-20", "2026-12-02", last="2026-12-01"),
    _req(4, "Hill Retail", "UNDER_REVIEW", "2026-12-03", "2026-12-10"),
]

WORKFLOW = {
    "onboarding_id": "ob1", "requested_org_type": "SUB_DEALER", "network_type": "Sub-Dealer",
    "dealer": {"dealer_id": "did-self", "network_type": "Sub-Dealer", "name": "Self Sub Dealer", "primary_contact_name": "Ravi",
               "primary_contact_email": "owner@example.com", "primary_contact_mobile": "9876543210", "dealership_reg_number": "REG1",
               "address_line1": "12 Market Road", "city": "Pune", "district": "Pune", "state": "MH", "postal_code": "411001",
               "constitution": "Proprietorship", "year_of_establishment": "2015", "gst_number": "29ABCDE1234F1Z5",
               "aadhar_number": "123412341234", "pan_number": "ABCDE1234F", "lines_of_business": "Fertilizer",
               "branches_data": [], "servicing_godowns_data": [], "bank_facilities_data": [{"bank": "HDFC", "sanctioned_limit": 5}],
               "recommended_credit_limit": 100000, "approved_credit_limit": 80000, "credit_period": 30},
    "dealer_information": {"gst_number": "29ABCDE1234F1Z5", "pan_number": "ABCDE1234F"},
    "organization_details": {"location": "12 Market Road", "pincode": "411001"},
    "documents": [{"id": "x", "url": "https://blob/pan.pdf", "type": "PAN", "doc_type": "PAN", "filename": "ABCDE1234F.pdf",
                   "uploaded_at": "2026-11-01T10:00:00"},
                  {"id": "Fertilizer License (L-9988)", "url": "https://blob/lic.pdf", "type": "Fertilizer License (L-9988)",
                   "doc_type": "Fertilizer License (L-9988)", "filename": "lic.pdf", "uploaded_at": "2026-11-01T10:05:00"}],
    "has_documents": True,
    "multi_level_approval": [
        {"key": "tsm", "label": "TSM review", "description": "x", "status": "approved", "date": "10 Nov", "date_iso": "2026-11-10T09:00:00+00:00",
         "remark": "Verified, call 9876543210", "approvedBy": {"name": "Asha", "role": "TSM", "email": "owner@example.com"}, "roles": ["TSM"]},
        {"key": "zm", "label": "ZM review", "description": "x", "status": "approved", "date": "20 Nov",
         "date_iso": "2026-11-20T09:00:00+00:00", "remark": None, "approvedBy": {"name": "Bala", "role": "ZM"}, "roles": ["ZM"]},
        {"key": "pa", "label": "Partner Admin review", "description": "x", "status": "in_progress", "date": "In Progress (Current)",
         "date_iso": None, "remark": None, "approvedBy": None, "roles": ["Partner Admin"]},
        {"key": "sa", "label": "Final approval", "description": "x", "status": "pending", "date": "Not Initiated", "date_iso": None,
         "remark": None, "approvedBy": None, "roles": ["Super Admin"]},
    ],
    "application_summary": {"registered_on": "01 Nov 2026", "dealer_id": "SD001", "business_type": "Sub-Dealer", "risk_level": "Low",
                            "credit_limit_requested": 80000, "credit_score": 710, "registration_address": "12 Market Road",
                            "pincode": "411001"},
}

MAPPINGS = [
    {"mapping_request_id": "m1", "child_id": "c", "child_org_type": "SUB_DEALER", "parent_id": "p1", "parent_name": "North Dealer",
     "parent_email": "parent@example.com", "status": "PENDING", "requested_by": "u", "reviewed_by": None, "reviewed_by_name": None,
     "remarks": None, "created_at": "2026-11-24T08:00:00+00:00", "updated_at": "2026-11-24T08:00:00+00:00"},
    {"mapping_request_id": "m2", "child_id": "c", "child_org_type": "SUB_DEALER", "parent_id": "p2", "parent_name": "South Dealer",
     "parent_email": "parent@example.com", "status": "APPROVED", "requested_by": "u", "reviewed_by": "r", "reviewed_by_name": "Geetha",
     "remarks": "ok, ring 98765 43210", "created_at": "2026-11-01T08:00:00+00:00", "updated_at": "2026-11-05T08:00:00+00:00"},
    {"mapping_request_id": "m3", "child_id": "c", "child_org_type": "SUB_DEALER", "parent_id": "p3", "parent_name": "East Dealer",
     "parent_email": "parent@example.com", "status": "REJECTED", "requested_by": "u", "reviewed_by": "r", "reviewed_by_name": "Geetha",
     "remarks": "not in region", "created_at": "2026-10-01T08:00:00+00:00", "updated_at": "2026-10-03T08:00:00+00:00"},
]


class Backend:
    def __init__(self, requests=None, workflow=None, mappings=None):
        self.requests_data = list(REQUESTS if requests is None else requests)
        self.workflow = WORKFLOW if workflow is None else workflow
        self.mappings = list(MAPPINGS if mappings is None else mappings)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        q, path = dict(request.url.params), request.url.path
        skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", 20)), 100)
        if path.endswith("/dealer/approvals/parent-pending"):
            rows = sorted(self.requests_data, key=lambda r: r["sla_due_at"])
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        if "/workflow-detail" in path:
            return httpx.Response(200, json={"data": self.workflow})
        if path.endswith("/parent-mapping-requests/me"):
            rows = sorted(self.mappings, key=lambda r: r["created_at"], reverse=True)
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        return httpx.Response(404, json={"detail": "no such route"})

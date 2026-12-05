"""Made-up influencer farmer roster (GET /influencer/farmers and /influencer/farmer-management/summary). Today is 2026-12-04."""
from __future__ import annotations

from typing import Any

import httpx

SECRETS = ("9876543210", "+91 98765 43210", "9000000001", "ramesh@example.com", "u-secret", "onboardedAt")


def farmer(n: int, name: str, village: str | None, state: str | None, acres, status: str, source: str, on: str, mobile="9876543210") -> dict[str, Any]:
    location = ", ".join(p for p in (village, state) if p) or None
    return {"farmerId": f"f-{n}", "name": name, "displayId": f"FRM{n:04d}", "mobile": mobile, "phone": f"+91 {mobile[:5]} {mobile[5:]}",
            "village": village, "location": location, "landAreaAcres": acres, "status": status, "source": source,
            "onboardedOn": f"{on}T08:00:00+00:00", "onboardedAt": f"{on}T08:00:00+00:00"}


FARMERS = [
    farmer(1, "Ramesh Patil", "Khed", "Maharashtra", 4.0, "ACTIVE", "influencer_onboarded", "2026-12-03"),
    farmer(2, "Sita Devi", "Khed", "Maharashtra", 2.5, "ACTIVE", "influencer_onboarded", "2026-12-01"),
    farmer(3, "Mohan Rao", "Sinnar", "Maharashtra", 12.0, "ACTIVE", "referral", "2026-11-10"),
    farmer(4, "Anita Joshi", None, "Gujarat", None, "INACTIVE", "referral", "2026-10-02"),
    farmer(5, "Dev Kumar", "Sinnar", "Maharashtra", 0.5, "ACTIVE", "influencer_onboarded", "2026-10-20"),
]


def make_backend(farmers=None, summary=None):
    source = FARMERS if farmers is None else farmers
    seen: list[dict[str, str]] = []

    def backend(request):
        seen.append(dict(request.url.params))
        path = request.url.path
        if path.endswith("/influencer/farmer-management/summary"):
            return httpx.Response(200, json={"data": summary or {
                "totalFarmers": 5, "farmersOnboardedThisMonth": 2,
                "recentOnboards": [{"userId": "f-1", "name": "Ramesh Patil", "displayUserId": "FRM0001",
                                    "onboardedOn": "2026-12-03T08:00:00+00:00", "mobile": "9876543210"}]}})
        if path.endswith("/influencer/farmers"):
            p = request.url.params
            rows = list(source)
            if p.get("search"):
                q = p["search"].lower()
                rows = [r for r in rows if q in r["name"].lower() or q in r["displayId"].lower() or q in r["mobile"]]
            if p.get("filter") == "recently_onboarded":
                rows = [r for r in rows if r["onboardedOn"].startswith("2026-12-03")]
            page, size = int(p.get("page", 1)), min(int(p.get("pageSize", 20)), 100)
            return httpx.Response(200, json={"data": rows[(page - 1) * size:page * size], "total": len(rows)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend

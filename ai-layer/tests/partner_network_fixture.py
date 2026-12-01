"""A small, made-up partner dealer network and a fake backend that serves it (PRT007).

Dealer rows have every field the real list route sends (the 90 keys of dealer_service `_to_dict`, plus the parent fields),
including PAN, Aadhaar, GST, bank and signature data, so what a tool keeps and drops is tested against the full shape.
"Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

ALL_KEYS = (
    "dealer_id dealer_code name address_line1 address_line2 city district state postal_code country constitution "
    "dealership_reg_number retail_account_number fms_id_r pan_number wholesale_account_number fms_id_w aadhar_number gst_number "
    "any_other_info persons_data year_of_establishment lines_of_business urea_mt dap_mt complex_fertilizer_mt mop_mt wsf_mt mn_mt "
    "scp_mt fertilizer_others_name fertilizer_others_qty pesticides_value seeds_value implements_value agri_others_name "
    "agri_others_value branches_data godowns_data servicing_godowns_data investment_fertilizers investment_others value_of_assets "
    "bank_facilities_data credit_limits_data recommended_credit_limit approved_credit_limit credit_period credit_score risk_level "
    "income_tax_last_year declaration_mandal declaration_district declaration_state declaration_date office_seal_url signature_data "
    "deposit_mode deposit_date deposit_amount deposit_bank tsm_name tsm_date tsm_territory tsm_cluster territory_id zm_endorsement "
    "dsh_endorsement mho_endorsement sd_receipt_number location_code processed_date dealer_type network_type parent_dealer_id "
    "primary_contact_name primary_contact_email primary_contact_mobile geo_latitude geo_longitude partner_id documents_data "
    "is_active status deactivation_reason is_deleted deleted_at onboarded_by created_at updated_at"
).split()
assert len(ALL_KEYS) == 90

# code, name, tier, status, state, city, territory (or None), territory_id, approved limit, recommended, risk, credit period, parent, created, reason
SPECS = [
    ("DC001", "Green Agro", "Dealer", "active", "Gujarat", "Surat", "North", 1, 100000.0, 120000.0, "Low", "30", None, "2026-01-10", None),
    ("DC002", "Sunrise Traders", "Dealer", "active", "Maharashtra", "Pune", "West", 2, 50000.0, 60000.0, "Medium", "45", None, "2026-03-05", None),
    ("DC003", "Kisan Mart", "Dealer", "active", "Gujarat", "Rajkot", "North", 1, 0.0, 40000.0, None, "30", None, "2026-05-20", None),
    ("DC004", "Hill Agro", "Dealer", "inactive", "Karnataka", "Mysuru", "South", 3, 20000.0, 20000.0, "High", "15", None, "2025-11-01", "Credit default"),
    ("DC005", "Delta Inputs", "Dealer", "active", "Telangana", "Warangal", None, None, 75000.0, 80000.0, "Low", "30", None, "2026-11-10", None),
    ("DC006", "Ridge Mart", "Dealer", "active", "Gujarat", "Vadodara", "North", 1, 30000.0, 30000.0, "Medium", "30", None, "2026-11-20", None),
    ("DC007", "Pending Co", "Dealer", "pending", "Maharashtra", "Nagpur", None, None, 0.0, 25000.0, None, None, None, "2026-11-28", None),
    ("SD001", "Sub One", "Sub-Dealer", "active", "Gujarat", "Surat", "North", 1, 10000.0, 10000.0, "Low", "15", "Green Agro", "2026-04-01", None),
    ("SD002", "Sub Two", "Sub-Dealer", "inactive", "Maharashtra", "Pune", "West", 2, 0.0, 5000.0, None, None, "Sunrise Traders", "2026-02-14", "Closed shop"),
    ("RT001", "Retail One", "Retailer", "active", "Gujarat", "Surat", "North", 1, 5000.0, 5000.0, "Low", "7", "Sub One", "2026-06-09", None),
    ("RT002", "Retail Two", "Retailer", "active", "Karnataka", "Mysuru", "South", 3, 0.0, 3000.0, None, None, "Hill Agro", "2026-07-12", None),
    ("RT003", "Retail Three", "Retailer", "active", "Maharashtra", "Pune", "West", 2, 2000.0, 2000.0, "Medium", "7", "Sub Two", "2026-08-30", None),
]
PREFIX = {"Dealer": "dealer", "Sub-Dealer": "sub_dealer", "Retailer": "retailer"}


def build_dealers() -> list[dict]:
    rows = []
    for i, (code, name, tier, status, state, city, terr, tid, appr, rec, risk, period, parent, created, reason) in enumerate(SPECS, 1):
        row = {k: None for k in ALL_KEYS}
        row.update({
            "dealer_id": f"dddddddd-0000-0000-0000-{i:012d}", "dealer_code": code, "name": name, "address_line1": "12 Mill Road",
            "address_line2": "Near the market", "city": city, "district": city, "state": state, "postal_code": "395001", "country": "India",
            "constitution": "Proprietorship", "dealership_reg_number": f"REG-{i:04d}", "retail_account_number": f"RA{i:06d}",
            "pan_number": f"ABCDE{i:04d}F", "wholesale_account_number": f"WA{i:06d}", "aadhar_number": f"1234 5678 {i:04d}",
            "gst_number": f"24ABCDE{i:04d}F1Z5", "persons_data": [{"name": "Owner", "aadhaar": "999988887777", "phone": "9000000000"}],
            "lines_of_business": ["Fertiliser"], "urea_mt": 120.5, "dap_mt": 80.0, "branches_data": [{"city": city}], "godowns_data": [{"size": 500}],
            "bank_facilities_data": [{"bank": "HDFC", "account_number": "50100123456789", "ifsc": "HDFC0001234"}],
            "credit_limits_data": {"limit": appr}, "recommended_credit_limit": rec, "approved_credit_limit": appr, "credit_period": period,
            "credit_score": 710 if risk else None, "risk_level": risk, "income_tax_last_year": 250000.0, "office_seal_url": "https://files/seal.png",
            "signature_data": "data:image/png;base64,AAAA", "deposit_mode": "Cheque", "deposit_amount": 50000.0, "deposit_bank": "HDFC",
            "tsm_name": "TSM One", "tsm_territory": terr, "tsm_cluster": "C1", "territory_id": tid, "zm_endorsement": "ok", "dsh_endorsement": "ok",
            "dealer_type": "Retail" if tier == "Dealer" else "Sub", "network_type": tier, "primary_contact_name": f"{name.split()[0]} Owner",
            "primary_contact_email": f"{code.lower()}@example.com", "primary_contact_mobile": f"98{i:08d}", "geo_latitude": 21.17, "geo_longitude": 72.83,
            "partner_id": "PRT00001", "documents_data": [{"filename": "licence.pdf"}], "is_active": status == "active", "status": status,
            "deactivation_reason": reason, "is_deleted": False, "onboarded_by": "user-1", "created_at": f"{created}T08:00:00+00:00",
            "updated_at": f"{created}T09:00:00+00:00",
            "parent_dealer_id": None, "parent_type": {"Dealer": "Partner", "Sub-Dealer": "Dealer", "Retailer": "Sub-Dealer"}[tier],
            "parent_name": parent or "Geetha Partner",
        })
        if tier != "Dealer":
            row[f"{PREFIX[tier]}_id"], row[f"{PREFIX[tier]}_code"] = row["dealer_id"], code
        rows.append(row)
    return rows


DEALERS = build_dealers()
BY_NAME = {d["name"]: d for d in DEALERS}
NETWORK_TIERS = ("Dealer", "Sub-Dealer", "Retailer")

# ---- orders (the partner's own: only Dealers buy from the partner) ----------------------------------
def order(dealer: str, day: str, status: str = "Delivered") -> dict:
    return {"order_id": f"o-{dealer}-{day}", "order_number": f"SO-{day}", "dealer_id": BY_NAME[dealer]["dealer_id"], "dealer_name": dealer,
            "created_at": f"{day}T08:00:00+00:00", "order_status": status, "net_amount": 1000.0}


ORDERS = [order("Green Agro", "2026-11-25"), order("Green Agro", "2026-10-01"), order("Sunrise Traders", "2026-09-15"),
          order("Kisan Mart", "2026-11-30", "CANCELLED"), order("Delta Inputs", "2026-11-29")]

# ---- map and users ---------------------------------------------------------------------------------
STATES = [("STA-001", "Gujarat"), ("STA-002", "Maharashtra"), ("STA-003", "Karnataka"), ("STA-004", "Telangana"), ("STA-005", "Kerala"), ("STA-006", "Goa")]
ONBOARDING = {"active": "approved", "inactive": "inactive", "pending": "pending"}


def _state_id(name: str) -> str:
    return next(i for i, n in STATES if n == name)


def map_rows(q: dict) -> list[dict]:
    status = q.get("onboarding_status", "approved")
    out = []
    for d in DEALERS:
        if q.get("network_type") and d["network_type"] != q["network_type"]:
            continue
        if status != "all" and ONBOARDING[d["status"]] != status:
            continue
        if q.get("date_from") and d["created_at"][:10] < q["date_from"]:
            continue
        if q.get("date_to") and d["created_at"][:10] > q["date_to"]:
            continue
        out.append(d)
    return out


def state_distribution(q: dict) -> dict:
    rows = map_rows(q)
    count_key = {"Dealer": "dealer_count", "Sub-Dealer": "sub_dealer_count", "Retailer": "retailer_count"}
    states = []
    for sid, name in STATES:
        bucket = {"state_id": sid, "state_name": name, "dealer_count": 0, "sub_dealer_count": 0, "retailer_count": 0, "fpo_count": 0}
        for d in rows:
            if d["state"] == name:
                bucket[count_key[d["network_type"]]] += 1
        bucket["total_count"] = sum(bucket[k] for k in count_key.values())
        bucket["color"] = "#34b96f"
        states.append(bucket)
    total = sum(s["total_count"] for s in states)
    return {"filters": {"partner_id": "PRT00001", "network_type": q.get("network_type"), "onboarding_status": q.get("onboarding_status", "approved")},
            "filter_options": {"network_types": ["Dealer", "Sub-Dealer", "Retailer", "FPO"]}, "legend": [{"label": "0", "min": 0, "max": 0, "color": "#e2e8f0"}],
            "summary": {"total_network_count": total, "states_with_network": sum(s["total_count"] > 0 for s in states),
                        "max_state_count": max(s["total_count"] for s in states), "unmatched_count": 0}, "states": states}


def state_entities(q: dict) -> dict:
    state = next((n for i, n in STATES if i == q["state_id"]), None)
    rows = [d for d in map_rows(q) if d["state"] == state and (not q.get("search") or q["search"].lower() in (d["name"] + d["dealer_code"]).lower())]
    out = [{"id": d["dealer_id"], "name": d["name"], "network_type": d["network_type"], "status": ONBOARDING[d["status"]], "city": d["city"],
            "territory": d["tsm_territory"], "code": d["dealer_code"], "contact_name": d["primary_contact_name"],
            "contact_mobile": d["primary_contact_mobile"], "contact_email": d["primary_contact_email"], "onboarded_at": d["created_at"]} for d in rows]
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 20))
    return {"state_id": q["state_id"], "state_name": state, "rows": out[skip:skip + limit], "total": len(out)}


USERS = [
    {"user_id": "u1", "name": "Asha Rao", "email": "asha.rao@greenagro.example", "mobile": "9811112222", "role": "Dealer Admin", "is_active": True, "status": "active",
     "org_id": BY_NAME["Green Agro"]["dealer_id"], "network_type": "Dealer", "dealer_name": "Green Agro", "dealer_code": "DC001"},
    {"user_id": "u2", "name": "Ravi Patil", "email": "ravi@greenagro.example", "mobile": "9822223333", "role": "Accountant", "is_active": True, "status": "active",
     "org_id": BY_NAME["Green Agro"]["dealer_id"], "network_type": "Dealer", "dealer_name": "Green Agro", "dealer_code": "DC001"},
    {"user_id": "u3", "name": "Meena Kale", "email": "meena@sunrise.example", "mobile": "9833334444", "role": "Dealer Admin", "is_active": False, "status": "inactive",
     "org_id": BY_NAME["Sunrise Traders"]["dealer_id"], "network_type": "Dealer", "dealer_name": "Sunrise Traders", "dealer_code": "DC002"},
    {"user_id": "u4", "name": "Sunil Joshi", "email": "sunil@subone.example", "mobile": "9844445555", "role": "Sub-Dealer Admin", "is_active": True, "status": "active",
     "org_id": BY_NAME["Sub One"]["dealer_id"], "network_type": "Sub-Dealer", "dealer_name": "Sub One", "dealer_code": "SD001"},
    {"user_id": "u5", "name": "Lata More", "email": "lata@retailone.example", "mobile": "9855556666", "role": "Retailer Admin", "is_active": True, "status": "active",
     "org_id": BY_NAME["Retail One"]["dealer_id"], "network_type": "Retailer", "dealer_name": "Retail One", "dealer_code": "RT001"},
]
FARMER = {"user_id": "f1", "name": "Some Farmer", "email": "farmer@example.com", "mobile": "9000011111", "role": "FARMER", "is_active": True, "status": "active",
          "org_id": "f1", "network_type": "FARMER", "dealer_name": "Some Farmer", "dealer_code": "FRM001", "territory": "Satara"}


def person(name: str) -> dict:
    return {"name": name, "email": f"{name.split()[0].lower()}@example.com", "avatar_url": "https://img.example.com/a.png"}


AUDIT = [
    {"log_id": "l1", "entity_id": "x1", "dealer_code": "DC006", "dealer_name": "Ridge Mart", "action": "APPROVE", "action_label": "Approved",
     "description": "Approved dealer Ridge Mart", "performed_by": person("Asha Rao"), "performed_by_role": "Partner Admin", "created_at": "2026-11-20 09:00:00+00:00"},
    {"log_id": "l2", "entity_id": "x2", "dealer_code": "DC006", "dealer_name": "Ridge Mart", "action": "SUBMIT", "action_label": "Submitted",
     "description": "Submitted onboarding for Ridge Mart", "performed_by": person("Ravi Patil"), "performed_by_role": "TSM", "created_at": "2026-11-15 09:00:00+00:00"},
    {"log_id": "l3", "entity_id": "x3", "dealer_code": "DC004", "dealer_name": "Hill Agro", "action": "DEACTIVATE", "action_label": "Deactivated",
     "description": "Deactivated dealer Hill Agro", "performed_by": person("Asha Rao"), "performed_by_role": "Partner Admin", "created_at": "2026-11-25 09:00:00+00:00"},
    {"log_id": "l4", "entity_id": "x4", "dealer_code": "DC005", "dealer_name": "Delta Inputs", "action": "UPDATE", "action_label": "Updated",
     "description": "Updated dealer Delta Inputs", "performed_by": person("Asha Rao"), "performed_by_role": "Partner Admin", "created_at": "2026-12-01 09:00:00+00:00"},
]

APPROVALS = {
    "under_review": [
        {"onboarding_id": "REQ-3", "dealer_name": "Pending Co", "dealer_code": "DC007", "dealer_email": "pending@example.com", "partner_type": "Dealer",
         "requested_date": "28 Nov 2026", "territory": None, "steps": ["done", "current", "pending", "pending"]},
        {"onboarding_id": "REQ-2", "dealer_name": "Nila Sub", "dealer_code": "SD003", "dealer_email": "nila@example.com", "partner_type": "Sub-Dealer",
         "requested_date": "10 Nov 2026", "territory": "North", "steps": ["done", "done", "done", "current"]},
        {"onboarding_id": "REQ-1", "dealer_name": "Old Retail", "dealer_code": "RT009", "dealer_email": "old@example.com", "partner_type": "Retailer",
         "requested_date": "01 Oct 2026", "territory": "West", "steps": ["current", "pending", "pending"]},
    ],
    "rejected": [
        {"onboarding_id": "REQ-9", "dealer_name": "Bad Co", "dealer_code": "DC099", "dealer_email": "bad@example.com", "partner_type": "Dealer",
         "onboard_type": "Self Onboard", "requested_date": "01 Nov 2026", "territory": "South", "rejected_date": "20 Nov 2026"},
        {"onboarding_id": "REQ-8", "dealer_name": "Worse Co", "dealer_code": "DC098", "dealer_email": "worse@example.com", "partner_type": "Retailer",
         "onboard_type": "Partner", "requested_date": "05 Oct 2026", "territory": "North", "rejected_date": "28 Nov 2026"},
    ],
}


def _norm(t: str | None) -> str:
    return (t or "").replace("-", " ").replace("_", " ").upper()


def list_dealers(q: dict) -> dict:
    rows = list(DEALERS)
    if q.get("search"):
        s = q["search"].lower()
        rows = [d for d in rows if s in (d["name"] + d["dealer_code"] + d["primary_contact_mobile"] + d["primary_contact_email"]).lower()]
    if q.get("network_type"):
        rows = [d for d in rows if _norm(d["network_type"]) == _norm(q["network_type"])]
    if q.get("territory"):
        rows = [d for d in rows if d["tsm_territory"] == q["territory"]]            # an exact match, like the backend
    if q.get("date_from"):
        rows = [d for d in rows if d["created_at"][:10] >= q["date_from"]]
    if q.get("date_to"):
        rows = [d for d in rows if d["created_at"][:10] <= q["date_to"]]
    if q.get("status"):
        rows = [d for d in rows if d["status"] == q["status"]]
    elif q.get("unassigned") != "false":
        rows = [d for d in rows if d["status"] in ("active", "inactive")]
    if q.get("unassigned") == "true":
        rows = [d for d in rows if d["territory_id"] is None]
    key = q.get("sort_by", "created_at")
    key = key if key in ("name", "dealer_type", "network_type", "status", "primary_contact_name", "created_at") else "created_at"
    rows = sorted(rows, key=lambda d: d[key] or "", reverse=q.get("sort_dir", "desc") == "desc")
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return {"data": rows[skip:skip + limit], "total": len(rows), "active_total": sum(d["is_active"] for d in rows)}


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)
    ok = lambda data, total=None: httpx.Response(200, json={"data": data, **({"total": total} if total is not None else {})})

    if path.endswith("/dealer/approvals/list"):
        rows = APPROVALS[q["tab"]]
        if q.get("search"):
            rows = [r for r in rows if q["search"].lower() in r["dealer_name"].lower()]
        if q.get("partner_type"):
            rows = [r for r in rows if r["partner_type"] == q["partner_type"]]
        return ok(rows[int(q.get("skip", 0)):int(q.get("skip", 0)) + int(q.get("limit", 10))], len(rows))
    if "/dealers/partner/" in path and path.endswith("/summary"):
        counts = {t: len([d for d in DEALERS if d["network_type"] == t]) for t in NETWORK_TIERS}
        return ok({"dealers": counts["Dealer"], "sub_dealers": counts["Sub-Dealer"], "retailers": counts["Retailer"], "influencers": 4,
                   "top_dealers": [{"dealer_id": BY_NAME["Green Agro"]["dealer_id"], "name": "Green Agro", "sales_volume": 60000.0, "growth_pct": 25.0},
                                   {"dealer_id": BY_NAME["Sunrise Traders"]["dealer_id"], "name": "Sunrise Traders", "sales_volume": 30000.0, "growth_pct": 0.0},
                                   {"dealer_id": BY_NAME["Delta Inputs"]["dealer_id"], "name": "Delta Inputs", "sales_volume": 10000.0, "growth_pct": -10.0}]})
    if path.endswith("/dealers/network-map/state-distribution"):
        return ok(state_distribution(q))
    if path.endswith("/dealers/network-map/entities"):
        return ok(state_entities(q))
    if path.endswith("/dealers/network-users"):
        tier = q.get("network_type")
        users = [u for u in USERS if not tier or u["network_type"] == tier]
        if not tier:
            users = users + [FARMER]                                                # the backend adds platform-wide farmers
        if q.get("search"):
            users = [u for u in users if q["search"].lower() in (u["name"] + u["dealer_name"] + u["dealer_code"]).lower()]
        return ok(users)
    if path.endswith("/dealers/audit-logs"):
        rows = [a for a in AUDIT if (not q.get("action") or a["action"] == q["action"])]
        return ok(rows[int(q.get("skip", 0)):int(q.get("skip", 0)) + int(q.get("limit", 20))], len(rows))
    if path.endswith("/orders/list-orders"):
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return ok(ORDERS[skip:skip + limit], len(ORDERS))
    if path.endswith("/dealers/") or path.endswith("/dealers"):
        r = list_dealers(q)
        return httpx.Response(200, json=r)
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

"""A small, made-up partner staff list (employees, roles, teams, login sessions, audit trail) and a fake backend serving it.

Rows have every field the real routes send (user_service/router.py, repository.py, partner_employee_service.py,
auth_service.get_login_history and audit_log_repository were read). The employee list comes in the backend's TWO shapes,
chosen by `use_shape`: "shared" (camelCase dicts from the shared database) and "isolated" (raw rows from a partner's own
database: snake_case, with `password_hash` and the other columns). "Today" is Tuesday 2026-12-01 (India).

The fake backend filters, sorts and pages as the real route does, including its quirks: the isolated list compares `status`
exactly (case-sensitive) and searches the mobile too, the shared list does neither; the isolated list cannot sort by last login;
the audit route's `role` filter takes a role id, not a name.
"""
from __future__ import annotations

import contextlib
import uuid
from datetime import date

import httpx

TODAY = date(2026, 12, 1)
ORG_ID = "PRT00001"
CALLER_ID = str(uuid.UUID(int=900))
_SHAPE = {"mode": "shared"}


@contextlib.contextmanager
def use_shape(mode: str):
    old = _SHAPE["mode"]
    _SHAPE["mode"] = mode
    try:
        yield
    finally:
        _SHAPE["mode"] = old


def uid(n: int) -> str:
    return str(uuid.UUID(int=n))


ROLES = [  # role_id, name, status_id, org_type, org_id
    ("R001", "Super Admin", "AS001", "PLATFORM", None), ("R002", "Partner Admin", "AS001", "PARTNER", None),
    ("R010", "Warehouse Manager", "AS001", "PARTNER", ORG_ID), ("R011", "Accountant", "AS001", "PARTNER", ORG_ID),
    ("R012", "Sales Executive", "AS001", "PARTNER", None), ("R013", "Operations Lead", "AS001", "PARTNER", ORG_ID),
    ("R020", "Field Auditor", "AS001", "PARTNER", "PRT00099"), ("R099", "Old Cashier", "AS002", "PARTNER", ORG_ID),
]
TEAMS = [("T1", "Sales"), ("T2", "Operations"), ("T3", "Finance"), ("T4", "Marketing")]
STATUSES = [("AS001", "Active"), ("AS002", "Inactive"), ("AS003", "Pending")]

# n, name, email, mobile, role, team, status, active, manager?, reports to (n), last login, created, 2fa, must reset
SPECS = [
    (1, "Asha Rao", "asha.rao@example.com", "9876500001", "R002", "T1", "active", True, True, None, "2026-12-01T03:00:00+00:00", "2025-01-10", True, False),
    (2, "Ravi Patil", "ravi.patil@example.com", "9876500002", "R010", "T2", "active", True, False, 1, "2026-11-28T09:00:00+00:00", "2025-06-15", True, False),
    (3, "Meena Kale", "meena.kale@example.com", "9876500003", "R011", "T3", "active", True, False, 1, "2026-11-10T09:00:00+00:00", "2025-08-01", False, False),
    (4, "Suresh Nair", "suresh.nair@example.com", "9876500004", "R012", "T1", "inactive", False, False, 1, "2026-09-01T09:00:00+00:00", "2025-03-20", True, False),
    (5, "Divya Shah", "divya.shah@example.com", "9876500005", "R012", "T1", "pending", True, False, 1, None, "2026-11-25", False, True),
    (6, "Karan Mehta", "karan.mehta@example.com", "9876500006", "R011", "T3", "active", False, False, 1, "2026-08-15T09:00:00+00:00", "2025-11-11", True, False),
    (7, "Pooja Iyer", "pooja.iyer@example.com", "9876500007", "R013", "T2", "active", True, True, None, "2026-11-30T09:00:00+00:00", "2025-02-02", True, True),
    (8, "Anil Kumar", "anil.kumar@example.com", "9876500008", "R010", "T2", "active", True, False, 7, None, "2026-10-01", True, False),
    (9, "Neha Joshi", "neha.joshi@example.com", "9876500009", "R012", None, "active", True, False, None, "2026-11-20T09:00:00+00:00", "2026-04-04", True, False),
]


def build_people() -> list[dict]:
    out = []
    for n, name, email, mobile, role, team, status, active, manager, boss, login, created, tfa, reset in SPECS:
        out.append({"n": n, "user_id": uid(n), "name": name, "email": email, "mobile": mobile, "role_id": role, "team_id": team,
                    "status": status, "is_active": active, "is_manager": manager, "manager_user_id": uid(boss) if boss else None,
                    "last_login": login, "created_at": f"{created}T08:00:00", "is_2fa_enabled": tfa, "must_reset_on_login": reset})
    return out


PEOPLE = build_people()
ROLE_NAME = {r[0]: r[1] for r in ROLES}
TEAM_NAME = dict(TEAMS)


def shared_row(p: dict) -> dict:
    first, _, last = p["name"].partition(" ")
    return {
        "userId": p["user_id"], "name": p["name"], "email": p["email"], "mobile": p["mobile"], "firstName": first, "lastName": last,
        "roleId": p["role_id"], "teamId": p["team_id"], "reportingManagerId": "RM1" if p["manager_user_id"] else None,
        "reportingManagerUserId": p["manager_user_id"], "isManager": p["is_manager"], "userTypeId": "DU001", "status": p["status"],
        "orgType": "PARTNER", "orgId": ORG_ID, "isActive": p["is_active"], "isDeleted": False, "is2FaEnabled": p["is_2fa_enabled"],
        "isEmailNotificationsEnabled": True, "mustResetOnLogin": p["must_reset_on_login"], "passwordExpiryMinutes": 43200,
        "preferences": {"notifications": {"email": True}}, "createdAt": p["created_at"], "updatedAt": p["created_at"],
        "lastLogin": p["last_login"], "partnerName": "Geetha Partner",
    }


def isolated_row(p: dict) -> dict:
    first, _, last = p["name"].partition(" ")
    return {
        "user_id": p["user_id"], "name": p["name"], "email": p["email"], "mobile": p["mobile"],
        "password_hash": "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ0123456", "first_name": first, "last_name": last,
        "password_expiry_minutes": 43200, "must_reset_on_login": p["must_reset_on_login"], "is_2fa_enabled": p["is_2fa_enabled"],
        "mfa_method": "EMAIL_OTP", "is_email_notifications_enabled": True, "is_email_verified": True, "role_id": p["role_id"],
        "team_id": p["team_id"], "reporting_manager_id": "RM1" if p["manager_user_id"] else None, "is_manager": p["is_manager"],
        "reporting_manager_user_id": p["manager_user_id"], "user_type_id": "DU001", "status": p["status"], "org_type": "PARTNER",
        "org_id": ORG_ID, "is_active": p["is_active"], "is_deleted": False, "deactivation_reason": "Left the company" if not p["is_active"] else None,
        "is_self_onboarding": False, "created_by": uid(900), "preferences": {"notifications": {"email": True}},
        "created_at": p["created_at"], "updated_at": p["created_at"], "role": None, "team": None, "reporting_manager": None,
        "last_login": p["last_login"],
    }


def row(p: dict) -> dict:
    return shared_row(p) if _SHAPE["mode"] == "shared" else isolated_row(p)


# ---- the signed-in user's own profile (jsonable_encoder of the User, plus what /me adds) ----------------------------
def me() -> dict:
    return {
        "user_id": CALLER_ID, "name": "Geetha Partner", "email": "geetha.partner@example.com", "mobile": "9000011111",
        "password_hash": "$2b$12$HASHHASHHASHHASHHASHHAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "first_name": "Geetha", "last_name": "Partner",
        "password_expiry_minutes": 43200, "must_reset_on_login": False, "is_2fa_enabled": True, "mfa_method": "EMAIL_OTP",
        "is_email_notifications_enabled": True, "is_email_verified": True, "role_id": "R002", "team_id": "T1",
        "reporting_manager_id": "RM9", "is_manager": True, "reporting_manager_user_id": None, "user_type_id": "DU001",
        "status": "active", "org_type": "PARTNER", "org_id": ORG_ID, "is_active": True, "is_deleted": False,
        "deactivation_reason": None, "is_self_onboarding": False, "created_by": uid(1), "preferences": {"theme": "dark"},
        "created_at": "2025-01-01T08:00:00", "updated_at": "2026-11-01T08:00:00",
        "role": {"role_id": "R002", "name": "Partner Admin", "description": "Runs the partner", "status_id": "AS001", "org_type": "PARTNER"},
        "team": {"team_id": "T1", "team_name": "Sales", "team_code": "SAL", "status": True},
        "reporting_manager": {"reporting_manager_id": "RM9", "manager_name": "Head Office", "status": True},
        "fpo_details": None, "personalization": ["orders", "invoices"], "partner_code": ORG_ID,
    }


# ---- login sessions ----------------------------------------------------------------------------------
def session(n: int, who: dict, login: str, seen: str, out: str | None, status: str, device="Chrome on Windows", place="Pune") -> dict:
    return {"session_id": uid(5000 + n), "user_id": who["user_id"], "employee_name": who["name"], "employee_email": who["email"],
            "device": device, "ip_address": f"10.0.0.{n}", "location": place, "login_at": login, "last_seen_at": seen,
            "logged_out_at": out, "status": status, "is_current": n == 1}


P = {p["n"]: p for p in PEOPLE}
SESSIONS = [
    session(1, P[1], "2026-12-01T03:00:00+00:00", "2026-12-01T05:30:00+00:00", None, "Active"),
    session(2, P[7], "2026-11-30T09:00:00+00:00", "2026-11-30T11:00:00+00:00", None, "Expired", "Safari on iPhone", "Mumbai"),
    session(3, P[2], "2026-11-28T09:00:00+00:00", "2026-11-28T10:00:00+00:00", "2026-11-28T10:00:00+00:00", "Revoked"),
    session(4, P[1], "2026-11-27T04:00:00+00:00", "2026-11-27T08:00:00+00:00", None, "Expired"),
    session(5, P[3], "2026-11-10T09:00:00+00:00", "2026-11-10T09:45:00+00:00", "2026-11-10T09:45:00+00:00", "Revoked", "Chrome on Mac", "Nashik"),
    session(6, P[9], "2026-11-20T09:00:00+00:00", "2026-11-20T09:10:00+00:00", None, "Expired", "Edge on Windows", "Pune"),
    session(7, P[4], "2026-09-01T09:00:00+00:00", "2026-09-01T09:20:00+00:00", "2026-09-01T09:20:00+00:00", "Revoked"),
]

# ---- audit trail ------------------------------------------------------------------------------------
def audit(n: int, code: str, target: str, details: str, day: str, status: str, who: str, role: str, role_id: str) -> dict:
    return {"audit_id": uid(7000 + n), "action_type": code, "target_label": target, "details": details, "created_at": f"{day}T10:00:00+00:00",
            "status": status, "performed_by_name": who, "performed_by_email": f"{who.split()[0].lower()}@example.com",
            "performed_by_avatar_url": "https://img.example.com/a.png", "performed_by_role": role, "_role_id": role_id}


AUDIT = [
    audit(1, "USER_CREATED", "Divya Shah", "Created account for Divya Shah (divya.shah@example.com, 9876500005)", "2026-11-25", "SUCCESS", "Asha Rao", "Partner Admin", "R002"),
    audit(2, "USER_DEACTIVATED", "Karan Mehta", "Deactivated account for Karan Mehta", "2026-11-20", "SUCCESS", "Asha Rao", "Partner Admin", "R002"),
    audit(3, "USER_UPDATED", "meena.kale@example.com", "Updated profile for meena.kale@example.com", "2026-11-12", "SUCCESS", "Pooja Iyer", "Operations Lead", "R013"),
    audit(4, "LOGIN_FAILED", "Suresh Nair", "Failed login for Suresh Nair", "2026-11-18", "FAILED", "Suresh Nair", "Sales Executive", "R012"),
    audit(5, "ROLE_CREATED", "Field Auditor", "Created role Field Auditor", "2026-10-05", "SUCCESS", "Asha Rao", "Partner Admin", "R002"),
    audit(6, "USER_ACTIVATED", "Anil Kumar", "Activated Anil Kumar; PAN ABCDE1234F recorded", "2026-10-02", "SUCCESS", "Asha Rao", "Partner Admin", "R002"),
    audit(7, "LOGIN_FAILED", "Suresh Nair", "Failed login for Suresh Nair", "2026-11-29", "FAILED", "Suresh Nair", "Sales Executive", "R012"),
]


# ---- the fake backend ------------------------------------------------------------------------------------
def _listed(q: dict) -> list[dict]:
    rows = list(PEOPLE)
    isolated = _SHAPE["mode"] == "isolated"
    if q.get("search"):
        s = q["search"].lower()
        fields = ("name", "email", "mobile") if isolated else ("name", "email")        # the isolated list searches the mobile too
        rows = [p for p in rows if any(s in str(p[f]).lower() for f in fields)]
    if q.get("role_id"):
        rows = [p for p in rows if p["role_id"] == q["role_id"]]
    if q.get("team_id"):
        rows = [p for p in rows if p["team_id"] == q["team_id"]]
    if q.get("status"):
        rows = [p for p in rows if p["status"] == q["status"]] if isolated else [p for p in rows if p["status"].lower() == q["status"].lower()]
    key = (q.get("sort_by") or "created_at").lower()
    keyfn = {"name": lambda p: p["name"].lower(), "email": lambda p: p["email"], "status": lambda p: p["status"],
             "role": lambda p: ROLE_NAME.get(p["role_id"], ""), "team": lambda p: TEAM_NAME.get(p["team_id"], ""),
             "created_at": lambda p: p["created_at"], "last_login": lambda p: p["last_login"] or ""}.get(key)
    if isolated and key in ("last_login",):
        keyfn = lambda p: p["created_at"]                                               # the isolated list cannot sort by login
    keyfn = keyfn or (lambda p: p["created_at"])
    return sorted(rows, key=keyfn, reverse=q.get("sort_order", "asc") == "desc")


def _summary() -> dict:
    s = lambda p: p["status"].lower()
    return {"total": len(PEOPLE), "active": sum(s(p) == "active" for p in PEOPLE), "inactive": sum(s(p) == "inactive" for p in PEOPLE),
            "pending": sum(s(p) == "pending" for p in PEOPLE), "deactivated": sum((not p["is_active"]) and s(p) != "inactive" for p in PEOPLE)}


def _page(rows: list, q: dict, default: int, cap: int | None = None) -> list:
    limit = int(q.get("limit", default))
    if cap and limit > cap:
        raise ValueError("limit too big")
    return rows[int(q.get("skip", 0)):int(q.get("skip", 0)) + limit]


def backend(request: httpx.Request) -> httpx.Response:
    route = request.url.path.split("/users", 1)[1] if "/users" in request.url.path else ""
    q = dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if route in ("", "/"):
        rows = _listed(q)
        return ok([row(p) for p in _page(rows, q, 100)], len(rows))
    if route == "/summary":
        return ok(_summary())
    if route == "/teams/dropdown":
        return ok([{"team_id": t, "team_name": n} for t, n in TEAMS])
    if route == "/status-dropdown":
        return ok([{"status_id": i, "name": n} for i, n in STATUSES])
    if route == "/reporting-managers/dropdown":
        return ok([{"user_id": p["user_id"], "manager_name": p["name"], "email": p["email"]} for p in PEOPLE if p["is_manager"] and p["is_active"]])
    if route == "/roles":
        wanted = (q.get("status_id") or "AS001").upper()
        return ok([{"role_id": r, "name": n, "description": f"{n} role", "status_id": s, "tenant_id": None, "org_type": t, "org_id": o,
                    "created_date": "2025-01-01T00:00:00", "is_deleted": False} for r, n, s, t, o in ROLES if wanted == "ALL" or s == wanted])
    if route == "/me":
        return ok(me())
    if route == "/login-history":
        rows = [s for s in SESSIONS if not q.get("user_id") or s["user_id"] == q["user_id"]]
        return ok(_page(rows, q, 20, cap=100), len(rows))
    if route == "/audit-logs":
        rows = [dict(a) for a in AUDIT if (not q.get("action_type") or a["action_type"] == q["action_type"])
                and (not q.get("status") or a["status"] == q["status"].upper()) and (not q.get("role") or a["_role_id"] == q["role"])
                and (not q.get("search") or any(q["search"].lower() in str(a[k]).lower() for k in ("target_label", "details", "performed_by_name", "performed_by_email")))
                and (not q.get("date_from") or a["created_at"][:10] >= q["date_from"][:10])
                and (not q.get("date_to") or a["created_at"][:10] <= q["date_to"][:10])]
        rows.sort(key=lambda a: a["created_at"], reverse=True)
        for a in rows:
            a.pop("_role_id")
        return ok(_page(rows, q, 20, cap=100), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {route}"})

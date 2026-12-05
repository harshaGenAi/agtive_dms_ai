"""Totals and groupings over all of a partner's employees: what the employee routes cannot return on their own.

Pure functions over rows already read (see order_scan.py, which reads every page of a list route). Nothing here calls the
backend. The groupings use roles, teams and statuses by name, and list people by name only: no email, no mobile.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.employees.metrics import build_employee
from tools.partner.orders.metrics import _pct

# The scan reads only what the totals need, in both shapes the backend sends (the shared database's camelCase rows and a
# partner's isolated-database rows). No email, mobile, password or preferences are asked for.
EMPLOYEE_SCAN_FIELDS: list[Any] = [
    "userId", "user_id", "name", "roleId", "role_id", "teamId", "team_id", "status", "isActive", "is_active", "isManager",
    "is_manager", "reportingManagerUserId", "reporting_manager_user_id", "lastLogin", "last_login", "createdAt", "created_at",
    "is2FaEnabled", "is_2fa_enabled", "mustResetOnLogin", "must_reset_on_login",
]
_NAMES = 15                  # how many people a list of names shows


def _count(values: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def _names(people: list[dict[str, Any]]) -> dict[str, Any]:
    names = sorted(str(p["name"]) for p in people)
    return {"count": len(people), "names": names[:_NAMES], "more": max(len(names) - _NAMES, 0)}


def summarise_employees(raw_rows: list[dict[str, Any]], roles: dict[str, str] | None = None, teams: dict[str, str] | None = None,
                        managers: dict[str, str] | None = None, today: date | None = None) -> dict[str, Any]:
    """Everything the totals tool reports for the employees read."""
    today = today or om._today()
    people = [build_employee(r, today, roles, teams, managers) for r in raw_rows]
    n = len(people)
    active = [p for p in people if p["status_label"] == "Active"]
    return {
        "employees": n,
        "by_status": _count([p["status_label"] for p in people]),
        "active_pct": _pct(len(active), n),
        "by_role": _count([p["role_name"] or ("No role" if not p["role_id"] else f"Unknown role {p['role_id']}") for p in people]),
        "by_team": _count([p["team_name"] or ("No team" if not p["team_id"] else f"Unknown team {p['team_id']}") for p in people]),
        "without_team": _names([p for p in people if not p["team_id"]]),
        "without_role": _names([p for p in people if not p["role_id"]]),
        "managers": _names([p for p in people if p["is_manager"]]),
        "without_reporting_manager": _names([p for p in people if not p["manager_name"] and not p["is_manager"]]),
        "login": {
            "by_recency": _count([p["login_recency"] for p in active]),
            "active_employees": len(active),
            "never_logged_in": _names([p for p in people if p["never_logged_in"]]),
            "not_logged_in_for_30_days": _names([p for p in active if not p["never_logged_in"] and (p["days_since_login"] or 0) > 30]),
            "logged_in_last_7_days_pct": _pct(len([p for p in active if p["days_since_login"] is not None and p["days_since_login"] <= 7]),
                                              len(active)),
        },
        "security": {
            "two_factor_off": _names([p for p in people if p["is_2fa_enabled"] is False]),
            "must_reset_on_next_login": _names([p for p in people if p["must_reset_on_login"]]),
        },
        "joined": {"last_30_days": len([p for p in people if p["days_since_created"] is not None and p["days_since_created"] <= 30]),
                   "last_90_days": len([p for p in people if p["days_since_created"] is not None and p["days_since_created"] <= 90])},
    }

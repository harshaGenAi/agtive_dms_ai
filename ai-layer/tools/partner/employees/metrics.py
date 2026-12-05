"""What the partner employee-management tools return, and the figures worked out for them (PRT002).

Privacy comes first in this module. An employee row can hold an email, a mobile number, a password hash, an OTP setting,
login history and an address. The rules here:

  * A tool keeps only what a question about staff needs: name, role, team, status, manager, last login, 2FA on or off.
  * Email and mobile never leave as they are. A masked form (`email_masked`, `mobile_masked`) is added so two people with the
    same name can be told apart; a question for someone's full contact is declined. The trimmer masks only keys named exactly
    `email` or `mobile`, so nothing here relies on it.
  * Password hashes, tokens, OTP data, IP addresses, preferences and ids that mean nothing to a person are never kept.
  * Free text (an audit entry's target and details) is scrubbed of emails, phone numbers and PAN/GST numbers.
  * Counts and groupings use names or labels, never emails or phone numbers.

The deployed backend can differ from the repo, and this one does: the employee list arrives camelCase from the shared
database (`roleId`, `lastLogin`) and as raw snake_case rows from a partner's isolated database (`role_id`, `password_hash`
among them). `normalise` reads both. Every field left out is listed in
tasks/2026-12-01/partner-employees-prt002/, so it can be added back when it is really needed.

Rules: "never logged in" is no last-login time at all. "Today" is the India calendar day.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct, _person, _top

DEFAULT_PAGE = 25

# ---- privacy helpers -------------------------------------------------------------------------------

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?\d{10}(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_GST = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")


def mask_email(value: Any) -> str | None:
    """'asha.rao@example.com' -> 'a***@example.com'. Already-masked values come back unchanged."""
    text = str(value or "").strip()
    if not text or "@" not in text:
        return None
    name, _, domain = text.partition("@")
    return f"{name[:1]}***@{domain}"


def mask_mobile(value: Any) -> str | None:
    """'9876543210' -> '******3210'. Already-masked values come back unchanged."""
    text = str(value or "").strip()
    if not text:
        return None
    if "*" in text:
        return text
    digits = re.sub(r"\D", "", text)
    return ("*" * max(len(digits) - 4, 4) + digits[-4:]) if digits else None


def scrub_text(value: Any) -> str | None:
    """Free text with every email, phone number, PAN and GST number masked."""
    if value is None:
        return None
    text = str(value)
    text = _GST.sub("***", text)
    text = _PAN.sub("***", text)
    text = _EMAIL.sub(lambda m: mask_email(m.group(0)) or "***", text)
    return _PHONE.sub(lambda m: mask_mobile(m.group(0)) or "***", text)


# ---- reading either shape of an employee row ----------------------------------------------------------

_ALIASES = {
    "user_id": ("userId", "user_id"), "name": ("name",), "email": ("email",), "mobile": ("mobile",),
    "role_id": ("roleId", "role_id"), "team_id": ("teamId", "team_id"), "status": ("status",),
    "is_active": ("isActive", "is_active"), "is_manager": ("isManager", "is_manager"),
    "manager_user_id": ("reportingManagerUserId", "reporting_manager_user_id"),
    "last_login": ("lastLogin", "last_login"), "created_at": ("createdAt", "created_at"),
    "is_2fa_enabled": ("is2FaEnabled", "is_2fa_enabled"), "must_reset_on_login": ("mustResetOnLogin", "must_reset_on_login"),
}


def _first(row: dict[str, Any], names: tuple[str, ...]) -> Any:
    return next((row[n] for n in names if row.get(n) is not None), None)


def normalise(row: dict[str, Any]) -> dict[str, Any]:
    """One employee, in one shape, whichever the backend sent. Only the fields the tools can use are carried over, so a
    password hash or an OTP setting is gone the moment the row is read."""
    return {k: _first(row, names) for k, names in _ALIASES.items()}


def status_label(row: dict[str, Any]) -> str:
    """Active, Inactive, Pending or Deactivated, counted the way the backend summary does: inactive is a status of its own,
    deactivated is a switched-off account whose status is not inactive."""
    status = str(row.get("status") or "").strip().lower()
    if status == "inactive":
        return "Inactive"
    if row.get("is_active") is False:
        return "Deactivated"
    return status.capitalize() if status else "Unknown"


# ---- the employee list --------------------------------------------------------------------------------

EMPLOYEE_FLAG_FIELDS = ("days_since_login", "never_logged_in", "login_recency", "days_since_created")

EMPLOYEE_LIST_FIELDS: list[Any] = [
    "user_id", "name", "email_masked", "mobile_masked", "role_id", "role_name", "team_id", "team_name", "status", "status_label",
    "is_active", "is_manager", "manager_name", "last_login", "created_at", "is_2fa_enabled", "must_reset_on_login",
    *EMPLOYEE_FLAG_FIELDS,
]


def login_recency(days: int | None) -> str:
    if days is None:
        return "never"
    if days <= 0:
        return "today"
    if days <= 7:
        return "within 7 days"
    if days <= 30:
        return "within 30 days"
    return "over 30 days ago"


def build_employee(raw: dict[str, Any], today: date, roles: dict[str, str] | None = None, teams: dict[str, str] | None = None,
                   managers: dict[str, str] | None = None) -> dict[str, Any]:
    """The employee as the list tools return it: names for the ids, masked contacts, and the login figures."""
    e = normalise(raw)
    login, created = _day(e["last_login"]), _day(e["created_at"])
    days = (today - login).days if login else None
    return {
        "user_id": e["user_id"], "name": e["name"], "email_masked": mask_email(e["email"]), "mobile_masked": mask_mobile(e["mobile"]),
        "role_id": e["role_id"], "role_name": (roles or {}).get(str(e["role_id"])) if e["role_id"] else None,
        "team_id": e["team_id"], "team_name": (teams or {}).get(str(e["team_id"])) if e["team_id"] else None,
        "status": e["status"], "status_label": status_label(e), "is_active": e["is_active"], "is_manager": bool(e["is_manager"]),
        "manager_name": (managers or {}).get(str(e["manager_user_id"])) if e["manager_user_id"] else None,
        "last_login": e["last_login"], "created_at": e["created_at"], "is_2fa_enabled": e["is_2fa_enabled"],
        "must_reset_on_login": e["must_reset_on_login"],
        "days_since_login": days, "never_logged_in": login is None, "login_recency": login_recency(days),
        "days_since_created": (today - created).days if created else None,
    }


def add_employee_figures(rows: list[Any], roles=None, teams=None, managers=None) -> dict[str, Any]:
    """Replace each employee row (either backend shape) by the tool's row, in place, and count this page for the note.

    role_name, team_name, manager_name  the backend sends only ids; the names come from the role, team and manager lists
    status_label                        Active, Inactive, Pending or Deactivated
    days_since_login, never_logged_in, login_recency   from the last login (India day)
    days_since_created                  days since the account was created
    email_masked, mobile_masked         the only form of contact the tool returns
    """
    today = om._today()
    people = [r for r in rows if isinstance(r, dict)]
    built = [build_employee(r, today, roles, teams, managers) for r in people]
    for raw, new in zip(people, built):
        raw.clear()
        raw.update(new)
    by_state: dict[str, int] = {}
    for e in built:
        by_state[e["status_label"]] = by_state.get(e["status_label"], 0) + 1
    return {"page_totals": {
        "scope": "only the employees on this page, not every match; use rows_total for the full count",
        "employees": len(built), "by_status": by_state, "never_logged_in": sum(e["never_logged_in"] for e in built),
        "managers": sum(e["is_manager"] for e in built),
    }, "contact": "email and mobile are masked; the full contact details are not given out"}


def matches_login(e: dict[str, Any], never_logged_in: bool | None, inactive_for_days: int | None) -> bool:
    """The login filters, on a built employee. inactive_for_days counts a person who never logged in."""
    if never_logged_in and not e["never_logged_in"]:
        return False
    if inactive_for_days is not None and not (e["never_logged_in"] or (e["days_since_login"] or 0) >= inactive_for_days):
        return False
    return True


# ---- the summary --------------------------------------------------------------------------------------

def add_employee_summary_figures(records: list[Any]) -> dict[str, Any]:
    """Checks the backend summary adds up, because its buckets overlap.

    The summary counts `active` by status, and `deactivated` as a switched-off account whose status is not inactive. A person who
    was deactivated while their status still said active is therefore in BOTH, so the four buckets can add to more than the total.

    buckets_total    active + inactive + pending + deactivated as the backend counts them
    buckets_overlap  how much more than `total` that is: people counted twice
    status_share_pct each bucket as a share of the total (they can add to more than 100)
    get_employee_totals counts every person once.
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    count = lambda k: int(om._money(record.get(k)))
    total = count("total")
    record["buckets_total"] = sum(count(k) for k in ("active", "inactive", "pending", "deactivated"))
    record["buckets_overlap"] = max(record["buckets_total"] - total, 0)
    record["status_share_pct"] = {k: _pct(count(k), total) for k in ("active", "inactive", "pending", "deactivated")}
    return {"scope": "counts leave out the signed-in user and system accounts, so they are the other people on the team",
            "overlap": "a deactivated person whose status is still active is counted in both active and deactivated, so the buckets "
                       "can add to more than total; get_employee_totals counts each person once",
            "definitions": {"inactive": "status inactive", "pending": "status pending, not yet activated",
                            "deactivated": "account switched off while its status is not inactive"}}


# ---- teams, statuses, managers, roles ------------------------------------------------------------------

def add_status_figures(rows: list[Any]) -> dict[str, Any]:
    """filter_value: the word list_employees takes for this status (the backend filters on the lower-case status text, not on
    status_id)."""
    for r in rows:
        if isinstance(r, dict):
            r["filter_value"] = str(r.get("name") or "").strip().lower() or None
    return {}


TEAM_FIELDS: list[Any] = ["team_id", "team_name"]
STATUS_FIELDS: list[Any] = ["status_id", "name", "filter_value"]
MANAGER_FIELDS: list[Any] = ["user_id", "manager_name", "email_masked"]


def add_manager_figures(rows: list[Any]) -> dict[str, Any]:
    for r in rows:
        if isinstance(r, dict):
            r["email_masked"] = mask_email(r.get("email"))
    return {"managers": len([r for r in rows if isinstance(r, dict)])}


ROLE_FIELDS: list[Any] = ["role_id", "name", "description", "status", "is_partner_role"]
_ROLE_STATUS = {"AS001": "Active", "AS002": "Inactive"}


def add_role_figures(rows: list[Any], org_id: str | None) -> dict[str, Any]:
    """Keep only the partner's roles, in place: roles of the PARTNER kind that belong to nobody in particular (the standard
    ones) or to this organisation. The backend lists every organisation's roles."""
    mine = []
    for r in rows:
        if not isinstance(r, dict) or r.get("is_deleted"):
            continue
        if str(r.get("org_type") or "").upper() != "PARTNER" or (r.get("org_id") and org_id and str(r["org_id"]) != str(org_id)):
            continue
        mine.append({"role_id": r.get("role_id"), "name": r.get("name"), "description": r.get("description"),
                     "status": _ROLE_STATUS.get(str(r.get("status_id")), r.get("status_id")), "is_partner_role": bool(r.get("org_id"))})
    rows[:] = mine
    return {"scope": "only the partner's own roles (the backend lists every organisation's), standard and custom",
            "roles": len(mine), "active": sum(r["status"] == "Active" for r in mine)}


# ---- my profile ---------------------------------------------------------------------------------------

PROFILE_FIELDS: list[Any] = [
    "user_id", "name", "first_name", "last_name", "email_masked", "mobile_masked", "partner_code", "role_name", "team_name",
    "manager_name", "status", "status_label", "is_active", "is_manager", "is_2fa_enabled", "is_email_verified",
    "must_reset_on_login", "created_at", "account_age_days",
]


def _name_of(value: Any, *keys: str) -> str | None:
    if isinstance(value, dict):
        return next((str(value[k]) for k in keys if value.get(k)), None)
    return str(value) if value else None


def add_profile_figures(records: list[Any]) -> dict[str, Any]:
    """The signed-in user's profile as a short record: the names inside the role, team and manager objects, the masked
    contacts, and how old the account is. Everything else (the password hash, preferences, internal ids) is dropped."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    raw = dict(record)
    e = normalise(raw)
    created = _day(e["created_at"])
    record.clear()
    record.update(
        user_id=e["user_id"], name=raw.get("name"), first_name=raw.get("first_name"), last_name=raw.get("last_name"),
        email_masked=mask_email(raw.get("email")), mobile_masked=mask_mobile(raw.get("mobile")),
        partner_code=raw.get("partner_code"), role_name=_name_of(raw.get("role"), "name"),
        team_name=_name_of(raw.get("team"), "team_name"), manager_name=_name_of(raw.get("reporting_manager"), "manager_name"),
        status=raw.get("status"), status_label=status_label(e), is_active=e["is_active"], is_manager=bool(e["is_manager"]),
        is_2fa_enabled=raw.get("is_2fa_enabled"), is_email_verified=raw.get("is_email_verified"),
        must_reset_on_login=raw.get("must_reset_on_login"), created_at=e["created_at"],
        account_age_days=(om._today() - created).days if created else None,
    )
    return {"contact": "email and mobile are masked; the full contact details are not given out"}


# ---- login history ------------------------------------------------------------------------------------

LOGIN_FIELDS: list[Any] = [
    "user_id", "employee_name", "device", "location", "login_at", "last_seen_at", "logged_out_at", "status", "is_current",
    "login_on", "days_ago", "minutes_active", "is_active_now",
]
LOGIN_FLAG_FIELDS = ("login_on", "days_ago", "minutes_active", "is_active_now")


def _minutes(start: Any, end: Any) -> int | None:
    a, b = om._stamp(start), om._stamp(end)
    return max(round((b - a).total_seconds() / 60), 0) if a and b else None


def add_login_flags(row: dict[str, Any], today: date) -> None:
    """login_on / days_ago   the India day of the login and how long ago
    minutes_active          from login to the last time the session was seen (or to logout)
    is_active_now           the backend still counts the session as active"""
    when = _day(row.get("login_at"))
    row["employee_name"] = _person(row.get("employee_name")) or "-"
    row.update(login_on=when.isoformat() if when else None, days_ago=(today - when).days if when else None,
               minutes_active=_minutes(row.get("login_at"), row.get("logged_out_at") or row.get("last_seen_at")),
               is_active_now=str(row.get("status")) == "Active")


def add_login_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    sessions = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_device: dict[str, int] = {}
    by_place: dict[str, int] = {}
    days: list[date] = []
    for s in sessions:
        add_login_flags(s, today)
        for counts, key in ((by_status, s.get("status")), (by_person, None if s["employee_name"] == "-" else s["employee_name"]),
                            (by_device, s.get("device")), (by_place, s.get("location"))):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
        if s["login_on"]:
            days.append(date.fromisoformat(s["login_on"]))
    return {"page_totals": {
        "scope": "only the sessions on this page, not every match; use rows_total for the full count",
        "sessions": len(sessions), "active_now": sum(s["is_active_now"] for s in sessions), "by_status": by_status,
        "employees": len(by_person), "by_employee": _top(by_person), "by_device": _top(by_device, 5), "by_location": _top(by_place, 5),
        "newest_login": max(days).isoformat() if days else None, "oldest_login": min(days).isoformat() if days else None,
    }}


# ---- audit logs ---------------------------------------------------------------------------------------

AUDIT_FIELDS: list[Any] = [
    "action_type", "action_label", "target_label", "details", "status", "performed_by", "performed_by_role", "created_at",
    "created_on", "days_ago", "is_failed",
]
_ACTION_LABELS = {
    "USER_CREATED": "User created", "USER_UPDATED": "Profile updated", "USER_ACTIVATED": "User activated",
    "USER_DEACTIVATED": "User deactivated", "USER_DELETED": "User deleted", "ROLE_CREATED": "Role created",
    "ROLE_UPDATED": "Role updated", "ROLE_DELETED": "Role deleted", "LOGIN": "Login", "LOGIN_FAILED": "Failed login",
    "LOGOUT": "Logout",
}


def add_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """The acting person's name (never their email), scrubbed free text, a readable action, the day, and this page's counts.

    action_label   the action in words;  created_on, days_ago  when it happened (India day);  is_failed  the action failed
    """
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_role: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for r in entries:
        happened = _day(r.get("created_at"))
        code = str(r.get("action_type") or "")
        who = _person(r.get("performed_by_name")) or "-"
        r.update(
            performed_by=who, action_label=_ACTION_LABELS.get(code) or code.replace("_", " ").capitalize(),
            target_label=scrub_text(r.get("target_label")), details=scrub_text(r.get("details")),
            created_on=happened.isoformat() if happened else None, days_ago=(today - happened).days if happened else None,
            is_failed=str(r.get("status") or "").upper() == "FAILED",
        )
        for counts, key in ((by_action, r["action_label"]), (by_person, None if who == "-" else who),
                            (by_role, r.get("performed_by_role")), (by_status, r.get("status"))):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "failed": sum(r["is_failed"] for r in entries), "by_action": _top(by_action),
        "by_person": _top(by_person), "by_role": _top(by_role), "by_status": by_status,
    }}

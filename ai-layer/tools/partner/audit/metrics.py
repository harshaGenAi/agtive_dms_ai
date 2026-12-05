"""What the partner audit-log tools return, and the figures worked out for them (PRT021).

The generic audit route (common/audit_log) shows a non-Super-Admin caller ONLY HER OWN actions (service.py get_visible_logs:
`visible_user_ids = [current_user.user_id]`; the line that would add the partner's dealers is commented out). So the log answers
"what did I do", not "what did my team or dealers do". The fields left out are listed in
tasks/2026-12-01/partner-audit-prt021/.

Audit rows carry personal data: the actor's email and picture, and old/new values of whatever changed. None of that is passed on as
it is. The description and the changed values are scrubbed (emails, phone numbers, PAN, GST and Aadhaar numbers are masked), values of
secret-looking fields are dropped, and the actor is a name only.
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _person, _top

AUDIT_FLAG_FIELDS = ("created_on", "days_ago", "is_failed", "changed_fields", "changes")

PARTNER_AUDIT_FIELDS: list[Any] = [
    "created_at", "user_name", "user_role", "action", "status", "entity_type", "entity_id", "entity_name", "target_user_name",
    "description", *AUDIT_FLAG_FIELDS,
]

_MAX_CHANGES = 6
_MAX_NAMES = 12
_VALUE_CHARS = 60
# A field whose name looks like a secret or a personal identifier never has its value shown; its name is still listed as changed.
_PRIVATE_KEY = re.compile(r"(password|passwd|hash|token|secret|otp|pin\b|aadhaar|aadhar|pan|account_?number|ifsc|email|mobile|phone|contact|"
                          r"address|signature|ip_address|api_?key)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PAN = re.compile(r"\b[a-zA-Z]{5}\d{4}[a-zA-Z]\b")
_LONG_NUMBER = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){10,}(?!\d)")


def clean_text(value: Any) -> str:
    """Text with personal data masked: the project's own scrubber (GST, PAN, emails, Aadhaar, mobiles) first, then emails and
    runs of 10 or more digits of any spacing, and a PAN in any case."""
    text = "" if value is None else str(value)
    text = _LONG_NUMBER.sub("***", _PAN.sub("***", _EMAIL.sub("***", text)))
    try:
        from app.files.bulk import scrub          # imported here: app.bulk imports the tools package
        text = scrub(text)
    except Exception:                       # noqa: BLE001 - the extra masks below still apply
        pass
    return _LONG_NUMBER.sub("***", _PAN.sub("***", _EMAIL.sub("***", text)))


def _changed(old: Any, new: Any) -> tuple[list[str], list[dict[str, Any]]]:
    """The names of the fields that changed, and from-to for up to six of them. Ids and the name-siblings the backend adds are
    left out; the values of private-looking fields are never shown."""
    if not isinstance(new, dict):
        return [], []
    old = old if isinstance(old, dict) else {}
    names, shown = [], []
    for key, value in new.items():
        key = str(key)
        if key.endswith("_id") or key.endswith("_name") or key in old and old[key] == value:
            continue
        names.append(key)
        if old and len(shown) < _MAX_CHANGES:
            private = bool(_PRIVATE_KEY.search(key))
            show = lambda v: "(changed)" if isinstance(v, (dict, list)) else clean_text(v)[:_VALUE_CHARS]
            shown.append({"field": key, "from": None if private else show(old.get(key)), "to": None if private else show(value),
                          **({"hidden": True} if private else {})})
    return names[:_MAX_NAMES], shown


def add_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """created_on / days_ago   the day it happened (India date) and how long ago
    is_failed                 the action did not succeed
    changed_fields            names of the fields an update changed (or a create set), up to 12
    changes                   from-to for up to six changed fields of an update; private fields are named but their values hidden
    The note counts this page by action, record type, outcome and person (names only)."""
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_person: dict[str, int] = {}
    days: list = []
    failed = 0
    for row in entries:
        happened = _day(row.get("created_at"))
        names, shown = _changed(row.get("old_value"), row.get("new_value"))
        row["user_name"] = _person(row.get("user_name")) or "-"
        row["target_user_name"] = _person(row.get("target_user_name"))
        row["description"] = clean_text(row.get("description")) if row.get("description") else None
        row["status"] = row.get("status") or "SUCCESS"
        row.update(created_on=happened.isoformat() if happened else None, days_ago=(today - happened).days if happened else None,
                   is_failed=str(row["status"]).upper() == "FAILED", changed_fields=names, changes=shown)
        failed += row["is_failed"]
        if happened:
            days.append(happened)
        for counts, key in ((by_action, row.get("action")), (by_type, row.get("entity_type")), (by_status, row["status"]),
                            (by_person, None if row["user_name"] == "-" else row["user_name"])):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "failed": failed, "by_action": _top(by_action), "by_record_type": _top(by_type),
        "by_status": by_status, "by_person": _top(by_person),
        "newest_on": max(days).isoformat() if days else None, "oldest_on": min(days).isoformat() if days else None,
    }}


# ---- totals over every entry ------------------------------------------------------------------------

AUDIT_SCAN_FIELDS: list[Any] = ["created_at", "user_name", "user_role", "action", "status", "entity_type", "entity_name"]
_RECENT_DAYS = 14


def summarise_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything the audit totals tool reports over the entries it read (names only, never an email)."""
    today = om._today()
    by_action: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_role: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_day: dict[str, int] = {}
    failures: list[dict[str, Any]] = []
    for r in rows:
        status = str(r.get("status") or "SUCCESS")
        who = _person(r.get("user_name")) or "-"
        happened = _day(r.get("created_at"))
        for counts, key in ((by_action, r.get("action")), (by_type, r.get("entity_type")), (by_role, r.get("user_role")), (by_status, status),
                            (by_person, None if who == "-" else who)):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
        if happened:
            by_day[happened.isoformat()] = by_day.get(happened.isoformat(), 0) + 1
        if status.upper() == "FAILED":
            failures.append({"action": r.get("action"), "record_type": r.get("entity_type"), "record": clean_text(r.get("entity_name")) or None,
                             "on": happened.isoformat() if happened else None, "by": who})
    busiest = max(by_day.items(), key=lambda kv: (kv[1], kv[0]), default=None)
    recent = {d: n for d, n in by_day.items() if (today - _day(d)).days < _RECENT_DAYS}
    return {
        "entries": len(rows), "failed": {"count": len(failures), "pct": round(len(failures) * 100 / len(rows), 1) if rows else None,
                                         "latest": sorted(failures, key=lambda f: f["on"] or "", reverse=True)[:5]},
        "by_action": _top(by_action, 15), "by_record_type": _top(by_type, 15), "by_status": by_status, "by_person": _top(by_person, 10),
        "by_role": _top(by_role, 10),
        "days": {"active_days": len(by_day), "first": min(by_day, default=None), "last": max(by_day, default=None),
                 "busiest": {"day": busiest[0], "entries": busiest[1]} if busiest else None,
                 "last_14_days": {d: recent[d] for d in sorted(recent)}},
    }

"""What the sub-dealer onboarding tools return, and the figures worked out for them (SDL007).

Three sources, all scoped to the caller (dealer_service/approval_router.py, parent_mapping_router.py):

  /dealer/approvals/parent-pending       retailer applications under this sub-dealer that are UNDER_REVIEW or RESUBMITTED.
                                         14 fields a row; 3 are internal ids (request_id, dealer_id, partner_id), so 11 are kept and 5 added.
  /dealer/approvals/by-dealer/{id}/workflow-detail   the sub-dealer's OWN onboarding (the id is the login's own org id).
                                         The reply holds the dealer's PAN, Aadhaar, GST, bank facilities, mobile, email and
                                         addresses (dealer, dealer_information, organization_details, documents with file
                                         links); none of those is kept (see tasks/2026-12-04/sub_dealer-onboarding-sdl007).
  /dealer/parent-mapping-requests/me     requests this sub-dealer made to be mapped to another parent; parent_email is dropped.

Nothing here calls the backend.
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.network.metrics import _display_date
from tools.partner.support.metrics import clean_text

PENDING_STATUSES = ("UNDER_REVIEW", "RESUBMITTED")

# ---- retailer applications waiting under this sub-dealer ----------------------------------------------------

RETAILER_REQUEST_FIELDS: list[Any] = [
    "dealer_name", "dealer_code", "application_id", "current_step", "current_role", "status", "sla_due_at", "sla_breached",
    "submitted_at", "last_action", "last_action_at",
    "is_resubmitted", "days_waiting", "days_to_sla_due", "is_sla_overdue", "days_since_last_action",
]


def _pct(part: int, whole: int) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def _rows(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def add_request_flags(row: dict[str, Any], today) -> None:
    """is_resubmitted, days_waiting, days_to_sla_due (negative once past), is_sla_overdue, days_since_last_action."""
    submitted, due, last = (om._day(row.get(k)) for k in ("submitted_at", "sla_due_at", "last_action_at"))
    row["is_resubmitted"] = str(row.get("status") or "").upper() == "RESUBMITTED"
    row["days_waiting"] = (today - submitted).days if submitted else None
    row["days_to_sla_due"] = (due - today).days if due else None
    row["is_sla_overdue"] = bool(row.get("sla_breached")) or bool(due and due < today)
    row["days_since_last_action"] = (today - last).days if last else None


def add_request_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    requests = _rows(rows)
    for r in requests:
        add_request_flags(r, today)
    waits = [r["days_waiting"] for r in requests if r["days_waiting"] is not None]
    return {"page_totals": {
        "scope": "only the requests on this page, not every request; use rows_total for the full count",
        "requests": len(requests), "resubmitted": sum(r["is_resubmitted"] for r in requests),
        "sla_overdue": sum(r["is_sla_overdue"] for r in requests), "longest_wait_days": max(waits, default=None),
        "average_wait_days": round(sum(waits) / len(waits), 1) if waits else None}}


def summarise_requests(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Totals over every waiting retailer application."""
    today = om._today()
    probes = []
    for r in rows:
        p = dict(r)
        add_request_flags(p, today)
        probes.append(p)
    waits = [p["days_waiting"] for p in probes if p["days_waiting"] is not None]
    by_role: dict[str, int] = {}
    by_step: dict[str, int] = {}
    by_month: dict[str, int] = {}
    for p in probes:
        by_role[str(p.get("current_role") or "Unknown")] = by_role.get(str(p.get("current_role") or "Unknown"), 0) + 1
        by_step[str(p.get("current_step"))] = by_step.get(str(p.get("current_step")), 0) + 1
        day = om._day(p.get("submitted_at"))
        key = day.strftime("%Y-%m") if day else "unknown"
        by_month[key] = by_month.get(key, 0) + 1
    oldest = max(probes, key=lambda p: p["days_waiting"] if p["days_waiting"] is not None else -1, default=None)
    n = len(probes)
    return {
        "waiting": n,
        "resubmitted": sum(p["is_resubmitted"] for p in probes),
        "sla_overdue": sum(p["is_sla_overdue"] for p in probes), "sla_overdue_pct": _pct(sum(p["is_sla_overdue"] for p in probes), n),
        "waiting_over_7_days": sum(1 for w in waits if w > 7), "waiting_over_14_days": sum(1 for w in waits if w > 14),
        "average_wait_days": round(sum(waits) / len(waits), 1) if waits else None, "longest_wait_days": max(waits, default=None),
        "oldest": ({"dealer_name": oldest.get("dealer_name"), "dealer_code": oldest.get("dealer_code"),
                    "days_waiting": oldest["days_waiting"], "current_role": oldest.get("current_role")}
                   if oldest and oldest["days_waiting"] is not None else None),
        "by_current_role": by_role, "by_step": by_step, "by_month_submitted": dict(sorted(by_month.items())),
    }


# ---- the sub-dealer's own onboarding ----------------------------------------------------------------------------

_DEALER_KEPT = ["name", "network_type", "constitution", "year_of_establishment", "city", "district", "state", "credit_period",
                "recommended_credit_limit", "approved_credit_limit", "lines_of_business"]
OWN_ONBOARDING_FIELDS: list[Any] = [
    "onboarding_id", "requested_org_type", "network_type",
    ("dealer", _DEALER_KEPT),
    ("multi_level_approval", ["label", "status", "date_iso", "remark", "approvedBy"]),
    ("documents", ["doc_type", "type", "uploaded_at"]),
    ("application_summary", ["registered_on", "dealer_code", "business_type", "risk_level", "credit_limit_requested", "credit_score"]),
    "steps_total", "steps_approved", "steps_pending", "progress_pct", "current_step_label", "current_step_number",
    "is_fully_approved", "last_approved_on", "last_approved_by", "days_since_registered", "days_in_current_step",
    "documents_count", "document_types",
]

_LABEL_SUFFIX = re.compile(r"\s*\(.*\)\s*$")


def _approver(value: Any) -> dict[str, Any] | None:
    """Only the approver's name and role; anything else in the object (an email) is dropped."""
    if isinstance(value, dict):
        return {"name": om._person(value.get("name")), "role": value.get("role")}
    name = om._person(value)
    return {"name": name, "role": None} if name else None


def add_own_onboarding_figures(records: Any) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None) if isinstance(records, list) else None
    if record is None:
        return {}
    today = om._today()
    steps = [s for s in (record.get("multi_level_approval") or []) if isinstance(s, dict)]
    for s in steps:
        s["remark"] = clean_text(s.get("remark"))[0]
        s["approvedBy"] = _approver(s.get("approvedBy"))
    docs = [d for d in (record.get("documents") or []) if isinstance(d, dict)]
    for d in docs:
        label = str(d.get("doc_type") or d.get("type") or "").strip()
        d["doc_type"] = _LABEL_SUFFIX.sub("", label) or None
        d.pop("type", None)
    approved = [s for s in steps if s.get("status") == "approved"]
    current = next((s for s in steps if s.get("status") == "in_progress"), None)
    last = max(approved, key=lambda s: str(s.get("date_iso") or ""), default=None)
    last_day = om._day(last.get("date_iso")) if last else None
    summary = record.get("application_summary") if isinstance(record.get("application_summary"), dict) else {}
    registered = _display_date(summary.get("registered_on"))
    summary["dealer_code"] = summary.get("dealer_id")      # the backend calls the dealer code "dealer_id" here
    since = last_day or registered
    record.update(
        steps_total=len(steps), steps_approved=len(approved),
        steps_pending=sum(1 for s in steps if s.get("status") != "approved"),
        progress_pct=_pct(len(approved), len(steps)),
        current_step_label=current.get("label") if current else None,
        current_step_number=(steps.index(current) + 1) if current else None,
        is_fully_approved=bool(steps) and len(approved) == len(steps),
        last_approved_on=last_day.isoformat() if last_day else None,
        last_approved_by=(last.get("approvedBy") or {}).get("name") if last else None,
        days_since_registered=(today - registered).days if registered else None,
        days_in_current_step=(today - since).days if current and since else None,
        documents_count=len(docs), document_types=[d["doc_type"] for d in docs if d.get("doc_type")])
    return {"onboarding": "the approval chain only: no contact, tax, bank or address details and no file links are shown; "
                          "the backend does not say if the request was rejected, so a chain with no step in progress and "
                          "steps still pending may have been turned down"}


# ---- parent mapping requests ------------------------------------------------------------------------------------

MAPPING_FIELDS: list[Any] = [
    "parent_name", "status", "reviewed_by_name", "remarks", "created_at", "updated_at",
    "is_pending", "days_pending", "decided_on", "days_to_decide",
]


def add_mapping_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    requests = _rows(rows)
    for r in requests:
        status = str(r.get("status") or "").upper()
        asked, updated = om._day(r.get("created_at")), om._day(r.get("updated_at"))
        r["is_pending"] = status == "PENDING"
        r["days_pending"] = (today - asked).days if r["is_pending"] and asked else None
        r["decided_on"] = updated.isoformat() if status in ("APPROVED", "REJECTED") and updated else None
        r["days_to_decide"] = (updated - asked).days if r["decided_on"] and asked else None
        r["reviewed_by_name"] = om._person(r.get("reviewed_by_name"))
        r["remarks"] = clean_text(r.get("remarks"))[0]
        r["parent_name"] = om._person(r.get("parent_name"))
    by_status: dict[str, int] = {}
    for r in requests:
        by_status[str(r.get("status"))] = by_status.get(str(r.get("status")), 0) + 1
    waits = [r["days_pending"] for r in requests if r["days_pending"] is not None]
    return {"page_totals": {
        "scope": "only the requests on this page, not every request; use rows_total for the full count",
        "requests": len(requests), "pending": sum(r["is_pending"] for r in requests), "by_status": by_status,
        "longest_pending_days": max(waits, default=None)}}

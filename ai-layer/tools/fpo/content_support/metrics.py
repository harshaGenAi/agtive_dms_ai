"""Field lists and small helpers for the FPO content and support tools.

The FPO reads the same routes as the farmer (support_service/router.py scopes an FPO to its own user id, like a farmer;
the content routes are shared), so the heavy work is reused from the farmer and partner helpers. This file holds only what
is FPO specific: the ticket field lists (the FPO's own tickets, so who raised them is left out), the scan note and the day
filter. Nothing here changes a farmer or partner file.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.support.metrics import DETAIL_FLAG_FIELDS, TICKET_FLAG_FIELDS

FPO_TICKET_LIST_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "status_id", "status_label", "resolution_type_name", "assigned_role", "assigned_name",
    "created_at", "updated_at", "resolved_at", "closed_at", *TICKET_FLAG_FIELDS]
FPO_TICKET_DETAIL_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "description", "status_id", "status_label", "resolution_type_name", "resolution_notes",
    "assigned_role", "assigned_name", "created_at", "updated_at", "resolved_at", "closed_at",
    ("comments", ["message", "commented_by_org_type", "created_at"]),
    ("escalations", ["from_role", "to_role", "reason", "escalated_at"]),
    *DETAIL_FLAG_FIELDS]


def dicts(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def scan_note(scan: Any, what: str) -> dict[str, Any]:
    """The tool note for a scan of every page of a paged list."""
    return {"scan": {f"{what}_read": len(scan.rows), f"{what}_matching": scan.total, "complete": scan.complete,
                     **({} if scan.complete else {"warning": f"only the newest {len(scan.rows)} of {scan.total} {what} were read, "
                                                           "so the figures are partial"})}}


def within(rows: Any, key: str, start: str | None, end: str | None) -> list[dict[str, Any]]:
    """Rows whose `key` day lies in start..end (either may be empty)."""
    out = []
    for r in dicts(rows):
        day = om._day(r.get(key))
        if (not start or (day and day.isoformat() >= start)) and (not end or (day and day.isoformat() <= end)):
            out.append(r)
    return out

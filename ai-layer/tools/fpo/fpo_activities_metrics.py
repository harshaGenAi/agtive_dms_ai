"""What the FPO activity and notification tools return, and the figures worked out for them.

An FPO reads the same routes as a farmer (/activities/dealer/... through _require_dealer / _dealer_svc, keyed on the login's own
user_id, and the unified /notifications feed), so the field lists and arithmetic come from the dealer activity helper and the
farmer helpers. This file adds only what is FPO specific:
  * free text on an event (name, objective, address, organiser) is masked for phone numbers, emails and ID numbers before it
    reaches the model, because an organiser may type a contact into the objective;
  * the participant_* block of an activity detail (the FPO's own mobile and email) is removed, the products shown are named;
  * the notification figures name the FPO tools in their hints (the farmer helper names its own tools), and the title is masked
    like the message.
The fields left out, and why, are in tasks/2026-12-04/fpo-activities-fpoactivities/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from ..dealer import dealer_activity_metrics as dam
from ..farmer import farmer_account_metrics as fm
from ..farmer import farmer_learn_metrics as flm
from ..partner.support_metrics import clean_text

FPO_EVENT_FIELDS = dam.DEALER_EVENT_FIELDS
FPO_EVENT_DETAIL_FIELDS = dam.DEALER_EVENT_DETAIL_FIELDS
FPO_ACTIVITY_LIST_FIELDS = dam.DEALER_ACTIVITY_LIST_FIELDS
FPO_ACTIVITY_DETAIL_FIELDS = flm.FARMER_ACTIVITY_DETAIL_FIELDS
ACTIVITY_SCAN_FIELDS = dam.ACTIVITY_SCAN_FIELDS
NOTIFICATION_FIELDS = fm.NOTIFICATION_FIELDS
NOTIFICATION_SCAN_FIELDS = fm.NOTIFICATION_SCAN_FIELDS
TEXT_KEYS = (("name", 150), ("objective", 400), ("geo_address", 200), ("organized_by", 100), ("territory", 100))


def _mask_text(rows: Any) -> None:
    """Phone numbers, emails and ID numbers out of the free-text event fields, in place."""
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            for key, size in TEXT_KEYS:
                if isinstance(row.get(key), str):
                    row[key] = clean_text(row[key], size)[0]


def add_activity_list_figures(rows: list[Any]) -> dict[str, Any]:
    _mask_text(rows)
    return dam.add_activity_list_figures(rows)


def add_event_list_figures(rows: list[Any]) -> dict[str, Any]:
    _mask_text(rows)
    return dam.add_event_list_figures(rows)


def add_event_detail_figures(records: list[Any]) -> dict[str, Any]:
    _mask_text(records)
    return dam.add_event_detail_figures(records)


def add_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The dealer detail figures, then the participant_* contact fields removed and the products named (farmer helper)."""
    _mask_text(records)
    return flm.add_farmer_activity_detail_figures(records)


def add_notification_figures(rows: list[Any]) -> dict[str, Any]:
    """created_on, age_days, title and message masked; the note counts this page only and points to the FPO totals tool."""
    note = fm.add_notification_figures(rows)
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            row["title"] = clean_text(row.get("title"), 200)[0]
    page = note.get("page_totals")
    if isinstance(page, dict):
        page["scope"] = ("only the notifications on this page; use rows_total for every match, or "
                         "get_my_fpo_notification_totals for unread counts by source")
    return note

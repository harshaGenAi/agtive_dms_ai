"""What the influencer activity tools return, and the figures worked out for them.

An influencer reads the same /activities/dealer/... routes as a farmer and an FPO (_dealer_svc keys the service on the login's own
user_id), so the field lists and arithmetic come from the dealer activity helper and the farmer helpers. What is different for an
influencer (activity_service/service.py, DealerActivityService._my_calendar_pairs):
  * the calendar is EVERY approved activity of every type, not only what the influencer joined, because an influencer needs no
    enrolment step (attendance creates the row). So "missed" means every finished approved activity with no attendance, and the
    attendance percentage is attended of all finished approved activities. The summary definitions below say so;
  * the open-events list is the farmer-facing types only (not over, enrolled ones stay in it with is_enrolled).
This file adds only that: the summary definitions, free-text masking (an organiser may type a phone number into the objective),
and the removal of the influencer's own contact block from a detail. Nothing here changes another portal's file.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.dealer.activities import metrics as dam
from tools.farmer.learn import metrics as flm
from tools.partner.support.metrics import clean_text

INFLUENCER_EVENT_FIELDS = [*dam.DEALER_EVENT_FIELDS, "is_enrolled"]   # the events list flags the ones already joined
INFLUENCER_EVENT_DETAIL_FIELDS = dam.DEALER_EVENT_DETAIL_FIELDS
INFLUENCER_ACTIVITY_LIST_FIELDS = dam.DEALER_ACTIVITY_LIST_FIELDS
INFLUENCER_ACTIVITY_DETAIL_FIELDS = flm.FARMER_ACTIVITY_DETAIL_FIELDS
ACTIVITY_SCAN_FIELDS = dam.ACTIVITY_SCAN_FIELDS
EVENT_SCAN_FIELDS = [*dam.ACTIVITY_SCAN_FIELDS, "is_enrolled", "registrationClosed"]
TEXT_KEYS = (("name", 150), ("objective", 400), ("geo_address", 200), ("organized_by", 100), ("territory", 100))
CALENDAR_SCOPE = ("an influencer's calendar is every approved activity, not only the ones joined, so missed counts every finished "
                  "approved activity with no attendance")


def _mask_text(rows: Any) -> None:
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
    """Event flags and is_enrolled; your_details (the influencer's own phone and email) is not in the field list."""
    _mask_text(records)
    return dam.add_event_detail_figures(records)


def add_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The dealer detail figures, then participant_* removed and the products named (farmer helper)."""
    _mask_text(records)
    return flm.add_farmer_activity_detail_figures(records)


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    note = dam.add_activity_summary_figures(records)
    if note:
        note = {"definitions": {**note.get("definitions", {}), "scope": CALENDAR_SCOPE}}
    return note

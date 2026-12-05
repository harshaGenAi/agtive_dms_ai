"""What the influencer notification tools return, and the figures worked out for them.

Two feeds, both keyed on the caller's own user_id:
  own   /influencer/notifications/   campaign broadcasts plus personal payout, commission, onboarding and order alerts. Rows carry
        `body` (the text) and `reference_type`, which equals `source`; there is no `type`. reference_id is an internal id.
  all   /notifications/              the unified feed (campaign, order, indent, activity). Rows carry `message` and `type`.
The text of a notification can hold a farmer's phone number (orders placed on a farmer's behalf), so title and message are masked and cut
by clean_text before they reach the model. Built on the farmer notification helper (farmer_account_metrics), which does the per-row
created_on / age_days and the totals. The fields left out, and why, are in tasks/2026-12-04/influencer-notifications-infnotifications/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.farmer.account import metrics as fm
from tools.partner.support.metrics import clean_text

OWN_FIELDS = ["source", "title", "message", "is_read", "created_at", "created_on", "age_days"]
ALL_FIELDS = fm.NOTIFICATION_FIELDS
OWN_SCAN_FIELDS = ["source", "is_read", "created_at"]
ALL_SCAN_FIELDS = fm.NOTIFICATION_SCAN_FIELDS
FEEDS = {"own": "/influencer/notifications/", "all": "/notifications/"}


def _rename_body(rows: Any) -> None:
    """The influencer feed calls the text `body`; the figures and the field list say `message`."""
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and "message" not in row and "body" in row:
            row["message"] = row.pop("body")


def _figures(rows: list[Any], tools_hint: str) -> dict[str, Any]:
    _rename_body(rows)
    note = fm.add_notification_figures(rows)
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            row["title"] = clean_text(row.get("title"), 200)[0]
    page = note.get("page_totals")
    if isinstance(page, dict):
        page["scope"] = f"only the notifications on this page; use rows_total for every match, or {tools_hint} for unread counts by source"
    return note


def add_own_figures(rows: list[Any]) -> dict[str, Any]:
    return _figures(rows, "get_influencer_notification_totals")


def add_all_figures(rows: list[Any]) -> dict[str, Any]:
    return _figures(rows, "get_influencer_notification_totals with feed=all")


def summarise(rows: list[dict[str, Any]], feed: str) -> dict[str, Any]:
    """Counts over every notification read. The own feed has no `type`, so the by-type grouping is left out of it."""
    figures = fm.summarise_notifications([r for r in rows if isinstance(r, dict)])
    if feed == "own":
        figures.pop("by_type", None)
    return figures

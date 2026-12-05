"""Totals over every activity of the influencer's calendar (read page by page by the tool).

summarise_activities (dealer helper) does the counting; this adds the scope line, because for an influencer the calendar is every
approved activity (see influencer_activities_metrics).
"""
from __future__ import annotations

from typing import Any

from tools.dealer.activities import metrics as dam
from tools.influencer.activities.metrics import CALENDAR_SCOPE


def summarise(rows: list[Any], date_from: str | None = None, date_to: str | None = None) -> dict[str, Any]:
    figures = dam.summarise_activities([r for r in rows if isinstance(r, dict)], date_from, date_to)
    figures["period"] = {"date_from": date_from, "date_to": date_to, "by": "the day the activity starts"}
    figures["scope"] = CALENDAR_SCOPE
    return figures

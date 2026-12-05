"""Worked-out figures for the dealer's returns (DLR007), built on the partner return helpers.

A dealer sees two kinds of return (returns_service/repository.py): the ones it RAISED to its partner
(requester_type DEALER) and the ones its sub-dealers RAISED TO it (the dealer approves those). `direction` says
which: raised or received. `awaiting_my_decision` is a received return still waiting for the dealer's decision.
Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.returns.metrics import PARTNER_RETURN_DETAIL_FIELDS, PARTNER_RETURN_LIST_FIELDS, add_return_detail_figures, add_return_list_figures
from tools.partner.returns.totals import summarise_returns

RAISED = "raised"
RECEIVED = "received"
DIRECTION_FIELDS = ("direction", "awaiting_my_decision")

DEALER_RETURN_LIST_FIELDS: list[Any] = [*PARTNER_RETURN_LIST_FIELDS, *DIRECTION_FIELDS]
DEALER_RETURN_DETAIL_FIELDS: list[Any] = [*PARTNER_RETURN_DETAIL_FIELDS, *DIRECTION_FIELDS]


def direction_of(row: dict[str, Any]) -> str:
    return RAISED if str(row.get("requester_type") or "").upper() == "DEALER" else RECEIVED


def _tag(rows: list[Any]) -> list[dict[str, Any]]:
    good = [r for r in rows if isinstance(r, dict)]
    for r in good:
        r["direction"] = direction_of(r)
    return good


def _after_flags(good: list[dict[str, Any]], note: dict[str, Any]) -> dict[str, Any]:
    for r in good:
        r["awaiting_my_decision"] = bool(r["direction"] == RECEIVED and r.get("is_waiting_for_decision"))
    waiting = [r for r in good if r["awaiting_my_decision"]]
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["by_direction"] = {d: sum(1 for r in good if r["direction"] == d) for d in (RAISED, RECEIVED)}
        totals["awaiting_my_decision"] = len(waiting)
    return note


def add_dealer_return_list_figures(rows: list[Any]) -> dict[str, Any]:
    good = _tag(rows)
    return _after_flags(good, add_return_list_figures(rows))


def add_dealer_return_detail_figures(records: list[Any]) -> dict[str, Any]:
    good = _tag(records)
    return _after_flags(good, add_return_detail_figures(records) or {})


def split_returns(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """summarise_returns() for the returns the dealer raised and, apart, the ones it received."""
    return {d: summarise_returns([r for r in rows if direction_of(r) == d], product=product) for d in (RAISED, RECEIVED)}

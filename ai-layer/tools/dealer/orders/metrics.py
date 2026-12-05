"""Worked-out figures for the dealer's orders (DLR006), built on the partner order helpers.

A dealer sees two kinds of order in one list (order_service/repository.py, org_type == "DEALER"): the ones it
BOUGHT from its partner (requester_type DEALER, dealer_id is the dealer itself) and the ones it SOLD to its
sub-dealers, retailers and farmers (parent_type DEALER, partner_id is the dealer). `direction` says which.
Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import (PARTNER_ORDER_HISTORY_FIELDS, PARTNER_ORDER_LIST_FIELDS, add_history_figures,
                                      add_order_figures)
from tools.partner.orders.totals import summarise

BOUGHT = "bought"
SOLD = "sold"

DEALER_ORDER_LIST_FIELDS: list[Any] = [*PARTNER_ORDER_LIST_FIELDS, "direction"]
DEALER_ORDER_HISTORY_FIELDS: list[Any] = [*PARTNER_ORDER_HISTORY_FIELDS, "direction"]


def direction_of(row: dict[str, Any]) -> str:
    """bought when the dealer itself placed the order, otherwise sold."""
    return BOUGHT if str(row.get("requester_type") or "").upper() == "DEALER" else SOLD


def _tag(rows: list[Any]) -> None:
    for row in rows:
        if isinstance(row, dict):
            row["direction"] = direction_of(row)


def add_dealer_order_figures(rows: list[Any]) -> dict[str, Any]:
    _tag(rows)
    note = add_order_figures(rows) or {}
    good = [r for r in rows if isinstance(r, dict)]
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["by_direction"] = {d: sum(1 for r in good if r["direction"] == d) for d in (BOUGHT, SOLD)}
    return note


def add_dealer_history_figures(rows: list[Any]) -> dict[str, Any]:
    _tag(rows)
    return add_history_figures(rows)


def split_by_direction(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """summarise() for the orders the dealer bought and, apart, the orders it sold."""
    return {d: summarise([r for r in rows if direction_of(r) == d], product) for d in (BOUGHT, SOLD)}

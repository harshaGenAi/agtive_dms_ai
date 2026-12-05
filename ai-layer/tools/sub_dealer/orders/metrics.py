"""Worked-out figures for the sub-dealer's orders (SDL003), built on the partner order helpers.

A sub-dealer sees two kinds of order in one list (order_service/repository.py, org_type == "SUB_DEALER"): the ones it
BOUGHT from its dealer or partner (requester_type SUB_DEALER, dealer_id is the sub-dealer itself) and the ones it SOLD to its
retailers (parent_type SUB_DEALER, partner_id is the sub-dealer). `direction` says which. Nothing here calls the backend.

Privacy: the order detail and tracking carry `dealer_info` (the BUYER's record: mobile, email, GST number, company
address, contact person). Only its code, name, type, territory and credit period are kept here. The delivered address, the
farmer's mobile and the FPO contact person and mobile never reach the model either.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import (PARTNER_ORDER_DETAIL_FIELDS, PARTNER_ORDER_HISTORY_FIELDS,
                                      PARTNER_ORDER_LIST_FIELDS, PARTNER_ORDER_TRACKING_FIELDS, add_history_figures,
                                      add_order_detail_figures, add_order_figures, add_tracking_figures)
from tools.partner.orders.totals import summarise

BOUGHT = "bought"
SOLD = "sold"
OWN_TYPE = "SUB_DEALER"

SUB_DEALER_ORDER_LIST_FIELDS: list[Any] = [*PARTNER_ORDER_LIST_FIELDS, "direction"]
SUB_DEALER_ORDER_HISTORY_FIELDS: list[Any] = [*PARTNER_ORDER_HISTORY_FIELDS, "direction"]

_DETAIL_BUYER = ["dealer_code", "name", "dealer_type", "credit_period", "territory"]
_DROP_DETAIL = {"fpo_contact_person", "dealer_info"}
SUB_DEALER_ORDER_DETAIL_FIELDS: list[Any] = [
    *[f for f in PARTNER_ORDER_DETAIL_FIELDS if (f if isinstance(f, str) else f[0]) not in _DROP_DETAIL],
    ("dealer_info", _DETAIL_BUYER), "direction", "buyer_name",
]
# delivered_address is a street address; it is not kept.
SUB_DEALER_ORDER_DETAIL_FIELDS = [
    ("delivery_details", [k for k in f[1] if k != "delivered_address"]) if not isinstance(f, str) and f[0] == "delivery_details" else f
    for f in SUB_DEALER_ORDER_DETAIL_FIELDS]

_TRACK_BUYER = ["dealer_code", "name", "dealer_type", "territory"]
SUB_DEALER_ORDER_TRACKING_FIELDS: list[Any] = [
    *[f for f in PARTNER_ORDER_TRACKING_FIELDS if (f if isinstance(f, str) else f[0]) != "dealer_info"],
    ("dealer_info", _TRACK_BUYER), "direction",
]


def direction_of(row: dict[str, Any]) -> str:
    """bought when the sub-dealer itself placed the order, otherwise sold."""
    return BOUGHT if str(row.get("requester_type") or "").upper() == OWN_TYPE else SOLD


def _rows(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _tag(rows: Any) -> None:
    for row in _rows(rows):
        row["direction"] = direction_of(row)


def add_sub_dealer_order_figures(rows: list[Any]) -> dict[str, Any]:
    _tag(rows)
    note = add_order_figures(rows) or {}
    totals = note.get("page_totals")
    if isinstance(totals, dict):
        totals["by_direction"] = {d: sum(1 for r in _rows(rows) if r["direction"] == d) for d in (BOUGHT, SOLD)}
    return note


def add_sub_dealer_history_figures(rows: list[Any]) -> dict[str, Any]:
    _tag(rows)
    return add_history_figures(rows)


def add_sub_dealer_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Partner detail figures, plus direction (requester_type) and buyer_name (the retailer on a sold order)."""
    _tag(records)
    note = add_order_detail_figures(records) or {}
    for record in _rows(records):
        info = record.get("dealer_info") if isinstance(record.get("dealer_info"), dict) else {}
        record["buyer_name"] = None if record["direction"] == BOUGHT else (info.get("name") or record.get("dealer_name"))
    return note


def add_sub_dealer_tracking_figures(records: list[Any]) -> dict[str, Any]:
    """Partner tracking figures, plus direction. The tracking reply has no requester_type: dealer_info is the BUYER's own
    record, so a dealer_type of SUB_DEALER means the sub-dealer placed the order (bought), anything else is a sale."""
    note = add_tracking_figures(records) or {}
    for record in _rows(records):
        info = record.get("dealer_info") if isinstance(record.get("dealer_info"), dict) else {}
        record["direction"] = BOUGHT if str(info.get("dealer_type") or "").upper().replace("-", "_").replace(" ", "_") == OWN_TYPE else SOLD
    return note


def split_by_direction(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """summarise() for the orders the sub-dealer bought and, apart, the orders it sold."""
    return {d: summarise([r for r in rows if direction_of(r) == d], product) for d in (BOUGHT, SOLD)}

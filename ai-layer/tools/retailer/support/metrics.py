"""Retailer support tickets (RET009): what a retailer's ticket rows add on top of the partner helpers.

A retailer sees two kinds of ticket (support_service/repository.py: a retailer has no descendants, so the visibility
filter is raised-by-me OR assigned-to-me): the tickets it raised to its parent, and the tickets farmers (and influencers)
raised to it as their retailer (B2C_TARGET_ROLE: FARMER -> RETAILER). The row's `raised_by_org_type` tells them apart.

Added here (direction):
  direction      raised_by_me (the retailer raised it) | from_customer (a farmer or influencer raised it to the retailer)
                 | other (anything else)
  with_me        the ticket is currently assigned to the retailer (assigned_role RETAILER); false once escalated up
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.scan import Scan, scan_orders
from tools.partner.support.metrics import (PARTNER_TICKET_DETAIL_FIELDS, PARTNER_TICKET_LIST_FIELDS, TICKET_SCAN_FIELDS,
                                        add_ticket_list_figures, make_ticket_detail_figures, summarise_tickets)

CUSTOMER_TYPES = frozenset({"FARMER", "FPO", "INFLUENCER"})
DIRECTION_FIELDS = ("direction", "with_me")

RETAILER_TICKET_LIST_FIELDS: list[Any] = [*PARTNER_TICKET_LIST_FIELDS, *DIRECTION_FIELDS]
RETAILER_TICKET_DETAIL_FIELDS: list[Any] = [*PARTNER_TICKET_DETAIL_FIELDS, *DIRECTION_FIELDS]
RETAILER_TICKET_SCAN_FIELDS: list[Any] = [*TICKET_SCAN_FIELDS]


def direction_of(ticket: dict[str, Any]) -> str:
    kind = str(ticket.get("raised_by_org_type") or "").upper()
    if kind == "RETAILER":
        return "raised_by_me"
    return "from_customer" if kind in CUSTOMER_TYPES else "other"


def add_direction(ticket: dict[str, Any]) -> None:
    ticket["direction"] = direction_of(ticket)
    ticket["with_me"] = str(ticket.get("assigned_role") or "").upper() == "RETAILER"


def retailer_list_figures(lookups: dict[str, Any] | None):
    """Enrich for the ticket list: the partner figures, the direction, and the page's split by direction."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        note = add_ticket_list_figures(rows, lookups)
        tickets = [r for r in rows if isinstance(r, dict)]
        for t in tickets:
            add_direction(t)
        totals = note.get("page_totals", {})
        totals["by_direction"] = _count(tickets, "direction")
        totals["open_with_me"] = len([t for t in tickets if t.get("is_open") and t["with_me"]])
        return note
    return enrich


def retailer_detail_figures(lookups: dict[str, Any] | None):
    base = make_ticket_detail_figures(lookups)

    def enrich(records: list[Any]) -> dict[str, Any]:
        for r in records:
            if isinstance(r, dict):
                add_direction(r)
        return base(records)
    return enrich


def _count(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in items:
        out[str(t.get(key))] = out.get(str(t.get(key)), 0) + 1
    return out


def summarise_retailer_tickets(rows: list[dict[str, Any]], lookups: dict[str, Any] | None = None) -> dict[str, Any]:
    """The partner totals, plus the split by direction (what I raised against what customers raised to me)."""
    out = summarise_tickets(rows, lookups)
    split: dict[str, dict[str, int]] = {}
    for r in rows:
        probe = dict(r)
        d = direction_of(probe)
        g = split.setdefault(d, {"tickets": 0, "open": 0})
        g["tickets"] += 1
        g["open"] += str(probe.get("status_id") or "") not in ("IS05", "IS06")
    out["by_direction"] = split
    out["open_with_me"] = len([r for r in rows if str(r.get("assigned_role") or "").upper() == "RETAILER"
                               and str(r.get("status_id") or "") not in ("IS05", "IS06")])
    return out


async def safe_scan(config, path: str, args: dict[str, Any], fields: list[Any] | None = None):
    """scan_orders, but a reply with no rows (or an odd shape) is an empty scan, not an exception."""
    try:
        return await scan_orders(config, path, args, fields=fields)
    except (KeyError, TypeError, ValueError, AttributeError):
        return Scan(rows=[], total=0, source={}), None

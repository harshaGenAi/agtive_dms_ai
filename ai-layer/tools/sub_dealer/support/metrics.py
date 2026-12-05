"""Sub-dealer support tickets (SDL012): what a sub-dealer's ticket rows add on top of the partner helpers.

A sub-dealer sees two kinds of ticket (support_service/repository.py get_descendant_org_ids: its own org plus its retailers; a
ticket is visible when raised by OR assigned to one of those orgs): the tickets it raised to its dealer, and the tickets its
retailers raised (which start with the retailer's parent, the sub-dealer, or were escalated to it). The row's
`raised_by_org_type` tells them apart.

Added here (direction):
  direction      raised_by_me (the sub-dealer raised it) | from_retailer (a retailer raised it) | other (anything else,
                 for example a ticket escalated up from a retailer's own farmer customer, or assigned to the sub-dealer)
  with_me        the ticket is currently assigned to the sub-dealer (assigned_role SUB_DEALER); false once escalated up
"""
from __future__ import annotations

from typing import Any

from tools.partner.support.metrics import (PARTNER_TICKET_DETAIL_FIELDS, PARTNER_TICKET_LIST_FIELDS, TICKET_SCAN_FIELDS,
                                        add_ticket_list_figures, make_ticket_detail_figures, summarise_tickets)

OWN_TYPE = "SUB_DEALER"
DIRECTION_FIELDS = ("direction", "with_me")

SUB_DEALER_TICKET_LIST_FIELDS: list[Any] = [*PARTNER_TICKET_LIST_FIELDS, *DIRECTION_FIELDS]
SUB_DEALER_TICKET_DETAIL_FIELDS: list[Any] = [*PARTNER_TICKET_DETAIL_FIELDS, *DIRECTION_FIELDS]


def _kind(ticket: dict[str, Any]) -> str:
    return str(ticket.get("raised_by_org_type") or "").upper().replace("-", "_").replace(" ", "_")


def direction_of(ticket: dict[str, Any]) -> str:
    kind = _kind(ticket)
    if kind == OWN_TYPE:
        return "raised_by_me"
    return "from_retailer" if kind == "RETAILER" else "other"


def add_direction(ticket: dict[str, Any]) -> None:
    ticket["direction"] = direction_of(ticket)
    ticket["with_me"] = str(ticket.get("assigned_role") or "").upper().replace("-", "_") == OWN_TYPE


def sub_dealer_list_figures(lookups: dict[str, Any] | None):
    """Enrich for the ticket list: the partner figures, the direction, and the page's split by direction."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        note = add_ticket_list_figures(rows, lookups)
        tickets = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
        for t in tickets:
            add_direction(t)
        totals = note.get("page_totals", {})
        totals["by_direction"] = _count(tickets, "direction")
        totals["open_with_me"] = len([t for t in tickets if t.get("is_open") and t["with_me"]])
        return note
    return enrich


def sub_dealer_detail_figures(lookups: dict[str, Any] | None):
    base = make_ticket_detail_figures(lookups)

    def enrich(records: list[Any]) -> dict[str, Any]:
        for r in records if isinstance(records, list) else []:
            if isinstance(r, dict):
                add_direction(r)
        return base(records)
    return enrich


def _count(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in items:
        out[str(t.get(key))] = out.get(str(t.get(key)), 0) + 1
    return out


def summarise_sub_dealer_tickets(rows: list[dict[str, Any]], lookups: dict[str, Any] | None = None) -> dict[str, Any]:
    """The partner totals, plus the split by direction (what I raised against what retailers raised)."""
    out = summarise_tickets(rows, lookups)
    split: dict[str, dict[str, int]] = {}
    for r in rows:
        d = direction_of(r)
        g = split.setdefault(d, {"tickets": 0, "open": 0})
        g["tickets"] += 1
        g["open"] += str(r.get("status_id") or "") not in ("IS05", "IS06")
    out["by_direction"] = split
    out["open_with_me"] = len([r for r in rows if str(r.get("assigned_role") or "").upper().replace("-", "_") == OWN_TYPE
                               and str(r.get("status_id") or "") not in ("IS05", "IS06")])
    return out

"""What the last answers were about, so "last month?" and "and for him?" can be answered.

`derive_focus` reads only the arguments the model passed to successful tool calls (the `args` of each
citation): the last period asked for and the things looked up by name or business id. It never reads
tool results, so no contact details can end up in it. The result is plain JSON, small, and kept in the
session (see app/session/store.py).

    {"period": {"from": "2026-10-01", "to": "2026-10-31"},        # or {"range": "last_month"}
     "entities": [{"kind": "dealer", "value": "Ravi Agro"}, ...]}  # newest first

`focus_note` turns it into the short system note the engine adds to the prompt.
"""
from __future__ import annotations

import calendar
import re
from typing import Any

MAX_ENTITIES = 6
MAX_VALUE = 80

# argument name -> kind of thing looked up. First the free text, then plain business ids.
_NAME_ARGS = {"search": "search", "product": "product", "partner_name": "partner", "territory": "territory",
              "territory_name": "territory", "zone_name": "zone", "supplier": "supplier", "warehouse": "warehouse",
              "state": "state", "dealer_name": "dealer", "retailer_name": "retailer", "farmer_name": "farmer"}
_ID_ARGS = {"dealer_id": "dealer", "retailer_id": "retailer", "farmer_id": "farmer", "partner_id": "partner",
            "order_id": "order", "invoice_id": "invoice", "campaign_id": "campaign", "sku_id": "sku",
            "warehouse_id": "warehouse", "territory_id": "territory"}
_FROM_ARGS = ("date_from", "from_date", "start_from")
_TO_ARGS = ("date_to", "to_date", "start_to")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# a number or address typed into a search box is contact data: never keep it
_CONTACT = re.compile(r"(@|\d{7,})")


def _period(args: dict[str, Any]) -> dict[str, str] | None:
    start = next((str(args[k]) for k in _FROM_ARGS if _DAY.match(str(args.get(k) or ""))), None)
    end = next((str(args[k]) for k in _TO_ARGS if _DAY.match(str(args.get(k) or ""))), None)
    if start or end:
        return {k: v for k, v in (("from", start), ("to", end)) if v}
    month, year = args.get("month"), args.get("year")
    if isinstance(month, int) and isinstance(year, int) and 1 <= month <= 12 and 2000 <= year <= 2100:
        return {"from": f"{year:04d}-{month:02d}-01", "to": f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"}
    if isinstance(args.get("range"), str) and args["range"]:
        return {"range": args["range"][:30]}
    return None


def _entities(args: dict[str, Any]) -> list[dict[str, str]]:
    found = []
    for table in (_NAME_ARGS, _ID_ARGS):
        for key, kind in table.items():
            value = args.get(key)
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                text = str(value).strip()[:MAX_VALUE]
                if text and not _CONTACT.search(text):
                    found.append({"kind": kind, "value": text})
    return found


def derive_focus(previous: dict[str, Any] | None, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """The focus after this turn: the new period and entities from successful calls, older ones kept
    when this turn did not set them. A newer entity replaces an older one of the same kind."""
    focus: dict[str, Any] = {}
    prev = previous if isinstance(previous, dict) else {}
    period = prev.get("period") if isinstance(prev.get("period"), dict) else None
    entities = [e for e in prev.get("entities") or [] if isinstance(e, dict) and e.get("kind") and e.get("value")]
    for source in sources:
        args = source.get("args")
        if not source.get("ok") or not isinstance(args, dict):
            continue
        period = _period(args) or period
        for entity in _entities(args):
            entities = [e for e in entities if e["kind"] != entity["kind"]]
            entities.insert(0, entity)
    if period:
        focus["period"] = period
    if entities:
        focus["entities"] = [{"kind": str(e["kind"]), "value": str(e["value"])[:MAX_VALUE]} for e in entities[:MAX_ENTITIES]]
    return focus


def focus_note(focus: dict[str, Any] | None) -> str:
    """The system note for the prompt, or "" when there is nothing to remember."""
    if not isinstance(focus, dict) or not focus:
        return ""
    parts = []
    period = focus.get("period") or {}
    if period.get("from") and period.get("to"):
        parts.append(f"period {period['from']} to {period['to']}")
    elif period.get("from"):
        parts.append(f"period from {period['from']}")
    elif period.get("to"):
        parts.append(f"period up to {period['to']}")
    elif period.get("range"):
        parts.append(f"period {str(period['range']).replace('_', ' ')}")
    parts += [f"{e['kind']} '{e['value']}'" for e in focus.get("entities") or [] if e.get("kind") and e.get("value")]
    if not parts:
        return ""
    return ("Current focus from the last answers: " + "; ".join(parts) + ". If the user says 'that', 'him', "
            "'last month' or 'the same', use it. Do not repeat it unless relevant.")

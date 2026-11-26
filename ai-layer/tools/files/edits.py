"""propose_edits: the model may STAGE cell edits on a working copy; it can never apply them.

Only the user's Approve button (POST /chat/files/{file_id}/edits/approve) changes the working copy's
bytes and confirms it for re-upload. There is no tool that applies, approves or confirms anything.

What may be proposed is decided in code by app.edits.validate_edits (lookup names, fixed choices,
whitespace/case on an allow-list of plain text columns). The only backend requests are GETs for the
lookups the edits touch, with the user's own token. Nothing from the sheet is logged.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict
from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

import app.bulk as bulk
import app.edits as policy
from app.files import FileNotFound
from app.sheets import SheetError, mask_cell, parse_sheet

from .._base import Required, _fail
from . import DEALER_UPLOAD_PORTALS, DEALER_UPLOAD_ROLES, file_tool
from .uploads import file_context

logger = logging.getLogger(__name__)

_SOURCE = {"endpoint": "local"}
LOOKUP_LIMIT = 200  # validating a proposal needs the full list of names, not the short sample
_MAX_ARGS = 200      # input bound; past settings.MAX_EDITS_PER_PROPOSAL the policy rejects each extra edit


class EditArg(BaseModel):
    row: int = Field(description="Sheet row number IN THE WORKING COPY (header is row 1, data starts at 2), "
                                 "not the original row number from the upload errors")
    column: str = Field(description="Column header exactly as in the sheet")
    new: str = Field(description="The new cell value")
    reason: str = Field(description="Short reason for the change. It is not shown to the user: the proposal "
                                    "card shows the reason checked in code (for example 'Matched an existing UOM')")


def _masked(column: str, value: str) -> str:
    """Defence in depth: sensitive columns are already blocked by the policy, but never echo them."""
    return mask_cell(column, value)


def _as_dict(e: Any) -> dict:
    return e.model_dump() if isinstance(e, BaseModel) else dict(e) if isinstance(e, dict) else {}


@file_tool(DEALER_UPLOAD_PORTALS, None, roles=DEALER_UPLOAD_ROLES)
async def propose_edits(config: RunnableConfig,
                        file_id: Required("The working_file_id from the upload result (the failed-rows working copy)"),
                        edits: Annotated[list[EditArg], Field(description="The cell changes to propose",
                                                              min_length=1, max_length=_MAX_ARGS)]):
    """Propose cell fixes on the failed-rows WORKING COPY after a partial upload. Nothing is changed:
    the user sees the proposal as a card and only their Approve button applies it. `row` is the row
    number in the working copy (use working_row_map from the upload result, which maps working-copy
    row -> original row, or read_rows/find_rows on the working copy). Propose only exact lookup names
    (category, brand, UOM and the like) or whitespace/case fixes; prices, MRP, GST, dates, identity or
    licence numbers, names and descriptions must come from the user. Calling it again replaces the
    previous proposal. Never say an edit is applied until the user has approved it."""
    ctx, http, store = file_context(config)
    if ctx is None or http is None or store is None or not ctx.user_id:
        return _fail("This tool was called without a signed-in user.", _SOURCE)
    try:
        f = store.get(ctx.user_id, file_id)
    except FileNotFound:
        return _fail("That file was not found. Ask the user to attach the sheet again.", _SOURCE)
    if f.kind != "working":
        return _fail("Edits can only be proposed on the failed-rows working copy from an upload result "
                     "(its working_file_id), never on the user's own file.", _SOURCE)
    if f.consumed:
        return _fail("This working copy was already uploaded; edits can no longer be proposed on it.", _SOURCE)
    kind = (f.inspection or {}).get("kind")
    if kind not in ("products", "dealers"):
        return _fail("This file has not been inspected as a dealer or product sheet.", _SOURCE)
    if kind == "products" and "PRT003" not in (ctx.allowed_modules or set()):
        return _fail("You don't have access to product sheets.", _SOURCE)
    parsed_content, parsed_sha = f.content, f.sha256
    try:
        sheet = parse_sheet(parsed_content, f.name)
    except SheetError as e:
        return _fail(str(e), _SOURCE)

    items = [_as_dict(e) for e in edits]
    lookups = {key for item in items
               if isinstance(item.get("column"), str)
               and (key := policy.match_column(policy.LOOKUP_COLUMNS.get(kind, {}), item["column"])) is not None}
    if lookups:
        valid = await bulk.valid_values(ctx, http, lookups, limit=LOOKUP_LIMIT)
        # The await lets other requests run: an approve may have replaced the bytes, an upload may have
        # consumed the file, or it may have expired. Never stage edits against what is no longer there.
        try:
            still = store.get(ctx.user_id, file_id)
        except FileNotFound:
            still = None
        if (still is not f or f.consumed or f.sha256 != parsed_sha or f.content is not parsed_content):
            return _fail("The file changed while the fixes were being checked (it was updated or uploaded). "
                         "Nothing was proposed; check the latest file and propose again.", _SOURCE)
    else:
        valid = {}
    accepted, rejected = policy.validate_edits(kind, sheet, items, valid)

    # A new proposal always replaces the previous one, under a NEW id: a card from an earlier proposal can
    # no longer approve or reject it. A pending proposal also withdraws any earlier approval for upload.
    f.staged = [asdict(e) for e in accepted]
    f.proposal_id = uuid.uuid4().hex if accepted else None
    if accepted:
        f.confirmed = False
    logger.info("edits_proposed", extra={"user_id": ctx.user_id, "file_id": f.file_id,
                                         "accepted": len(accepted), "rejected": len(rejected)})

    def original(row: Any) -> Any:
        return f.row_map.get(row, row) if isinstance(row, int) else row

    needs_user = list(dict.fromkeys(r["column"] for r in rejected
                                    if r.get("reason") in policy.USER_ONLY_REASONS
                                    and isinstance(r.get("column"), str)))
    out = {
        "ok": True,
        "accepted": len(accepted),
        "rejected": [{**r, "original_row": original(r.get("row"))} for r in rejected],
        "needs_user": needs_user,
        "staged": [{"row": e.row, "original_row": original(e.row), "column": e.column,
                    "old": _masked(e.column, e.old), "new": _masked(e.column, e.new)} for e in accepted],
        "note": ("Shown to the user as a card with Approve and Reject. Nothing is applied until the user "
                 "presses Approve." if accepted else "Nothing was staged."),
    }
    cards = []
    if accepted:
        rows = len(sheet.rows)  # the re-upload sends EVERY working-copy row, edited or not
        cards.append({"type": "edit_proposal", "file_id": f.file_id, "proposal_id": f.proposal_id,
                      "edits": [{"row": original(e.row), "column": e.column, "old": e.old, "new": e.new,
                                 "reason": e.reason} for e in accepted],
                      "rows": rows,
                      "label": f"Apply fixes and re-upload {rows} {'row' if rows == 1 else 'rows'}"})
    return json.dumps(out, default=str), {"ok": True, **_SOURCE, "cards": cards}

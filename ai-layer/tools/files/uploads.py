"""Template download and bulk upload tools (products, dealers).

The model only ever passes file ids. Paths are fixed here, the token is the user's own, and
partner_id / org_id are never sent: the backend scopes the upload to the caller.

An upload is refused, with NO backend request, unless every gate passes, in this order:
  1. the file (and any companion ZIP) exists and belongs to the caller
  2. the file was inspected, the inspection allows it, and its kind matches the tool
  3. the user confirmed this file (sending it uses the confirmation up: a re-upload needs a new click)
  4. it was not uploaded before (by id or content), unless override_duplicate
  5. a companion ZIP is attached when the sheet names image/document files (always, for dealer brand
     products), and so are the PDF slots that upload requires (the brand documents)
A bulk upload is never retried. Nothing from file contents, rows or backend reasons is logged.
"""
from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass
from typing import Annotated, Any, Sequence

import httpx
from langchain_core.runnables import RunnableConfig
from pydantic import Field

import app.files.bulk as bulk
import app.files.templates as templates
from app.files.store import FileNotFound, FileStore, FileStoreFull, StoredFile
from app.session.context import UserContext
from app.files.sheets import SheetError, build_rows_file, parse_sheet

from tools._base import BackendError, Flag, Required, Text, _fail, fetch_bytes, post_multipart
from tools.files import (DEALER_UPLOAD_PORTALS, DEALER_UPLOAD_ROLES, NON_PARTNER_UPLOAD_PORTALS, NON_PARTNER_UPLOAD_ROLES,
               PARTNER_UPLOAD_PORTALS, PARTNER_UPLOAD_ROLES, PRODUCT_UPLOAD_MODULE, PRODUCT_UPLOAD_PORTALS, file_tool)

logger = logging.getLogger(__name__)

PRODUCTS_UPLOAD_PATH = "/partner/products/bulk-upload"
DEALERS_UPLOAD_PATH = "/dealers/bulk-upload"
PARTNERS_UPLOAD_PATH = "/partners/bulk-upload"
NON_PARTNER_UPLOAD_PATH = "/non-partner-products/bulk-upload"
MAX_DOCS_PER_SLOT = 5
MAX_BRAND_NAME = 100
MAX_ERRORS_SHOWN = 20
MAX_ROW_MAP_SHOWN = 100  # past this, the model finds working-copy rows with read_rows / find_rows

_MIME = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".zip": "application/zip",
    ".pdf": "application/pdf",
}

_FileId = Required("The file_id of the sheet the user attached and confirmed for upload")
_Override = Flag("Set true ONLY when the user explicitly asked to upload this same file again "
                 "(for example 'upload it anyway'). Never set it on your own.")


def file_context(config: RunnableConfig) -> tuple[UserContext | None, httpx.AsyncClient | None, FileStore | None]:
    conf = (config or {}).get("configurable", {})
    return conf.get("user_ctx"), conf.get("http"), conf.get("files")


def _mime(name: str) -> str:
    lower = name.lower()
    for ext, mime in _MIME.items():
        if lower.endswith(ext):
            return mime
    return "application/octet-stream"


def _file_ref(f: StoredFile) -> dict[str, Any]:
    return {"file_id": f.file_id, "name": f.name, "size": len(f.content), "kind": f.kind}


# --- templates -------------------------------------------------------------------------------------
async def _template(config: RunnableConfig, kind: str) -> tuple[str, dict]:
    path = templates.TEMPLATE_PATHS[kind]
    source = {"endpoint": f"GET {path}"}
    ctx, http, store = file_context(config)
    if ctx is None or http is None or store is None or not ctx.user_id:
        return _fail("This tool was called without a signed-in user.", source)
    try:
        content, name, ctype = await fetch_bytes(ctx, http, path)
    except BackendError as e:
        return _fail(e.message, source)
    try:
        f = store.put(ctx.user_id, templates._with_extension(name, ctype), content, kind="template")
    except FileStoreFull:
        return _fail("You already hold the maximum number of chat files; wait for older ones to expire "
                     "and ask again.", source)
    ref = _file_ref(f)
    return json.dumps({"ok": True, "file": ref}), {"ok": True, **source, "files": [ref]}


@file_tool(PRODUCT_UPLOAD_PORTALS, PRODUCT_UPLOAD_MODULE)
async def get_product_template(config: RunnableConfig):
    """Get the product bulk-upload template (a spreadsheet) for the user to fill in. The file is
    delivered to the user as a download in the chat; do not write a link yourself."""
    return await _template(config, "products")


@file_tool(DEALER_UPLOAD_PORTALS, None, roles=DEALER_UPLOAD_ROLES)
async def get_dealer_template(config: RunnableConfig):
    """Get the dealer/network bulk-upload template (a spreadsheet) for the user to fill in. The file
    is delivered to the user as a download in the chat; do not write a link yourself."""
    return await _template(config, "dealers")


# --- upload ----------------------------------------------------------------------------------------
_NO_WORKING = "could not build the failed-rows file: "


def _working_copy(store: FileStore, owner: str, f: StoredFile,
                  outcome_rows: list[int]) -> tuple[StoredFile | None, str | None]:
    """(header + only the failed rows of `f` as a new working file, None) or (None, a short note for the
    model saying why there is none). `outcome_rows` are rows of `f` itself. Never raises: the rows were
    already sent, so a failure here must not turn the upload result into a tool failure."""
    try:
        return _build_working_copy(store, owner, f, outcome_rows)
    except FileStoreFull:
        return None, _NO_WORKING + "the chat file limit is reached; older files expire after a while."
    except SheetError:
        return None, _NO_WORKING + "the sheet could not be read again."
    except Exception as e:  # e.g. openpyxl IllegalCharacterError: its message holds cell text, never log it
        logger.warning("working_copy_failed", extra={"error": type(e).__name__})
        return None, _NO_WORKING + "an unexpected error occurred."


def _build_working_copy(store: FileStore, owner: str, f: StoredFile,
                        outcome_rows: list[int]) -> tuple[StoredFile | None, str | None]:
    sheet = parse_sheet(f.content, f.name)
    wanted = set(outcome_rows)
    kept = [r.number for r in sheet.rows if r.number in wanted]
    if not kept:
        return None, _NO_WORKING + "the result did not name any failed row of this sheet."
    content = build_rows_file(sheet, kept, sheet.fmt)
    stem = f.name.rsplit(".", 1)[0].removesuffix("-failed-rows")
    w = store.put(owner, f"{stem}-failed-rows.{sheet.fmt}", content, kind="working", source_id=f.file_id)
    # working row i (header is row 1) -> the row in the user's ORIGINAL file
    w.row_map = {i: f.row_map.get(n, n) for i, n in enumerate(kept, start=2)}
    w.inspection = copy.deepcopy(f.inspection)
    if w.inspection:  # the same checks, but it holds only the failed rows (the card shows this count)
        w.inspection.update(rows=len(kept), empty_rows=0)
    w.confirmed = False
    return w, None


_RESULT_KEYS = ("success", "failed", "errors", "created")


def _recognised(body: Any) -> bool:
    """True only for a body that really is a bulk result: an envelope `code`, if present, is 2xx,
    and the result dict (bare or under `data`) carries at least one of the result keys."""
    if not isinstance(body, dict):
        return False
    code = body.get("code")
    if code is not None:
        try:
            if not 200 <= int(code) < 300:
                return False
        except (TypeError, ValueError):
            return False
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    return any(k in data for k in _RESULT_KEYS)


def _unknown(f: StoredFile, kind: str, status: int, message: str, source: dict) -> tuple[str, dict]:
    """The request may have reached the backend and saved rows: keep the file consumed, never retry."""
    f.consumed, f.outcome_unknown = True, True
    logger.warning("bulk_upload_outcome_unknown", extra={"kind": kind, "status": status})
    return _fail(f"{message} The result of the upload is unknown: some or all rows may have been saved. "
                 "Do not retry; ask the user to check their list first. They may ask to upload anyway.", source)


def _duplicate_message(dup: StoredFile) -> str:
    if dup.outcome_unknown:
        return ("This file was sent before and the last attempt's result is unknown; check your "
                "list first, or ask me to upload anyway.")
    return ("This file was already uploaded. Uploading it again would duplicate or fail every "
            "row; ask me to upload anyway only if you really mean to.")


@dataclass(frozen=True)
class DocSlot:
    """A multipart field that takes PDF files (the brand documents of a dealer's product upload)."""
    field: str            # the backend's multipart field name
    label: str            # what the model and the user call it
    ids: Sequence[str]    # file_ids the model chose; each must be the caller's own attached .pdf
    required: bool = True


async def _upload_now(config: RunnableConfig, kind: str, path: str, file_field: str, file_id: str,
                  companion_field: str, companion_id: str | None,
                  override_duplicate: bool = False, *, docs: Sequence[DocSlot] = (),
                  form: dict[str, str] | None = None, echo: dict[str, Any] | None = None) -> tuple[str, dict]:
    source = {"endpoint": f"POST {path}"}
    ctx, http, store = file_context(config)
    if ctx is None or http is None or store is None or not ctx.user_id:
        return _fail("This tool was called without a signed-in user.", source)
    owner = ctx.user_id

    # 1. ownership (the store only returns the caller's own live files)
    try:
        f = store.get(owner, file_id)
    except FileNotFound:
        return _fail("That file was not found. Ask the user to attach the sheet again.", source)
    companion: StoredFile | None = None
    if companion_id:
        try:
            companion = store.get(owner, companion_id)
        except FileNotFound:
            return _fail("The ZIP file was not found. Ask the user to attach it again.", source)
        if not companion.name.lower().endswith(".zip"):
            return _fail("The companion file must be a .zip file.", source)
    doc_files: list[tuple[DocSlot, StoredFile]] = []
    for slot in docs:
        ids = list(dict.fromkeys(slot.ids or []))
        if len(ids) > MAX_DOCS_PER_SLOT:
            return _fail(f"At most {MAX_DOCS_PER_SLOT} {slot.label} files can be sent.", source)
        for doc_id in ids:
            try:
                doc = store.get(owner, doc_id)
            except FileNotFound:
                return _fail(f"A {slot.label} file was not found. Ask the user to attach it again.", source)
            if doc.kind != "companion" or not doc.name.lower().endswith(".pdf"):
                return _fail(f"The {slot.label} must be a .pdf file the user attached.", source)
            doc_files.append((slot, doc))

    # 2. inspection: exists, allowed, same kind as this tool
    insp = f.inspection
    if not insp:
        return _fail("This file has not been checked yet, so it cannot be uploaded.", source)
    if not insp.get("allowed"):
        return _fail(f"This file cannot be uploaded ({insp.get('problem') or 'not allowed'}).", source)
    if insp.get("kind") != kind:
        return _fail(f"This file looks like a {insp.get('kind')} sheet, not a {kind} sheet. "
                     "Use the matching upload tool.", source)

    # 3. confirmation (a sent file lost its confirmation: say why, and that only a new click helps)
    if f.confirmed is not True:
        if f.consumed:
            return _fail(_duplicate_message(f) + " Uploading it again needs the user's confirmation with the "
                         "button on the upload-again card.", source)
        return _fail("This upload needs the user's confirmation first. Show what will be uploaded and "
                     "wait for the user to confirm.", source)

    # 4. duplicates (by id or by content); override_duplicate skips only this check
    if not override_duplicate:
        dup = f if f.consumed else store.find_consumed_duplicate(owner, f.sha256)
        if dup is not None:
            return _fail(_duplicate_message(dup), source)

    # 5. companion ZIP when the sheet names image/document files
    if insp.get("needs_companion") and companion is None:
        what = ("The product images ZIP" if kind == "non_partner_products"
                else "The sheet names image or document files, so the matching ZIP")
        return _fail(f"{what} must be attached before uploading.", source)
    for slot in docs:
        if slot.required and not any(s is slot for s, _ in doc_files):
            return _fail(f"At least one {slot.label} PDF must be attached before uploading.", source)

    files: Any = {file_field: (f.name, f.content, _mime(f.name))}
    if companion is not None:
        files[companion_field] = (companion.name, companion.content, _mime(companion.name))
    if doc_files:  # a field that takes several files needs the (field, file) pair form
        files = list(files.items()) + [(s.field, (d.name, d.content, _mime(d.name))) for s, d in doc_files]

    # Consumed BEFORE the request goes out: a second call cannot slip in while this one is in flight.
    # Sending also uses up the user's confirmation: any further upload of this file needs a new click
    # (the duplicate card), whatever override_duplicate says.
    prev_consumed, prev_unknown, prev_confirmed = f.consumed, f.outcome_unknown, f.confirmed
    f.consumed, f.outcome_unknown, f.confirmed = True, False, False
    f.sends += 1
    logger.info("bulk_upload_sent", extra={"kind": kind, "size": len(f.content)})
    try:
        body = await post_multipart(ctx, http, path, files, data=form)
    except BackendError as e:
        if 400 <= e.status < 500:
            # the backend rejected the request outright: nothing was saved, the user may try again
            f.consumed, f.outcome_unknown, f.confirmed = prev_consumed, prev_unknown, prev_confirmed
            f.sends -= 1
            msg = e.message + (f" The system said: {e.detail}" if e.detail else "")
            return _fail(msg, source)
        # timeout / lost connection (0), 5xx after the request reached a server, unreadable 2xx
        return _unknown(f, kind, e.status, e.message, source)

    if not _recognised(body):
        return _unknown(f, kind, 200, "The backend's answer could not be understood.", source)

    # Rows as the backend numbered them in THIS file (for the working copy) and as the user's original rows.
    raw = bulk.parse_outcome(kind, body, None)
    outcome = bulk.parse_outcome(kind, body, f.row_map)
    logger.info("bulk_upload_result", extra={"kind": kind, "saved": outcome.saved, "failed": outcome.failed,
                                             "total": outcome.total})

    lookups = {e.lookup for e in outcome.errors if e.lookup}
    values = await bulk.valid_values(ctx, http, lookups) if lookups else {}

    working, working_note = None, None
    if outcome.failed > 0:
        working, working_note = _working_copy(store, owner, f, [e.row for e in raw.errors if e.row])

    errors = [{"row": e.row, "name": e.name, "reason": e.reason, "explanation": e.explanation,
               "fix_hint": e.fix_hint, "valid_values_sample": values.get(e.lookup, []) if e.lookup else []}
              for e in outcome.errors[:MAX_ERRORS_SHOWN]]
    out = {"ok": True, "saved": outcome.saved, "failed": outcome.failed, "total": outcome.total,
           "partial": outcome.partial, "errors": errors,
           "errors_truncated": len(outcome.errors) > MAX_ERRORS_SHOWN, "warnings": outcome.warnings,
           "working_file_id": working.file_id if working else None,
           "working_file_note": working_note,  # why working_file_id is null although rows failed
           # working-copy row -> the user's original row, for propose_edits (which takes working-copy rows)
           "working_row_map": ({str(k): v for k, v in list(working.row_map.items())[:MAX_ROW_MAP_SHOWN]}
                               if working else {}),
           "working_row_map_truncated": bool(working) and len(working.row_map) > MAX_ROW_MAP_SHOWN}
    out.update(echo or {})  # what was sent besides the sheet, so the answer can state it exactly
    artifact = {"ok": True, **source, "files": [_file_ref(working)] if working else []}
    return json.dumps(out), artifact


async def _upload(config: RunnableConfig, *args: Any, **kwargs: Any) -> tuple[str, dict]:
    """Run the upload, then drop the user's cached reads: the upload may have changed what the read tools return
    (cleared even when the upload failed, since a part of it may have gone through)."""
    try:
        return await _upload_now(config, *args, **kwargs)
    finally:
        cache = ((config or {}).get("configurable") or {}).get("cache")
        ctx = ((config or {}).get("configurable") or {}).get("user_ctx")
        if cache is not None and ctx is not None and ctx.user_id:
            await cache.clear_user(ctx.user_id)


@file_tool(PRODUCT_UPLOAD_PORTALS, PRODUCT_UPLOAD_MODULE)
async def bulk_upload_products(config: RunnableConfig, file_id: _FileId,
                               media_zip_file_id: Text("file_id of the attached images/documents ZIP, "
                                                       "only if the user attached one") = None,
                               override_duplicate: _Override = None):
    """CHANGES DATA. Upload a product sheet the user attached, after the user confirmed this upload.
    Only upload a file the user attached and confirmed; never upload on your own initiative. Never
    retry an upload, even after an error or an unknown result. The result lists saved and failed
    rows; report both exactly as given and never say rows were saved unless the result says so."""
    return await _upload(config, "products", PRODUCTS_UPLOAD_PATH, "file", file_id, "media_zip",
                         media_zip_file_id, bool(override_duplicate))


@file_tool(DEALER_UPLOAD_PORTALS, None, roles=DEALER_UPLOAD_ROLES)
async def bulk_upload_dealers(config: RunnableConfig, file_id: _FileId,
                              documents_zip_file_id: Text("file_id of the attached documents ZIP, "
                                                          "only if the user attached one") = None,
                              override_duplicate: _Override = None):
    """CHANGES DATA. Upload a dealer/network sheet the user attached, after the user confirmed this
    upload. Only upload a file the user attached and confirmed; never upload on your own initiative.
    Never retry an upload, even after an error or an unknown result. The result lists saved and
    failed rows; report both exactly as given and never say rows were saved unless the result says so."""
    return await _upload(config, "dealers", DEALERS_UPLOAD_PATH, "file", file_id, "documents_zip",
                         documents_zip_file_id, bool(override_duplicate))


# --- partners (platform admins) --------------------------------------------------------------------
@file_tool(PARTNER_UPLOAD_PORTALS, None, roles=PARTNER_UPLOAD_ROLES)
async def get_partner_template(config: RunnableConfig):
    """Get the partner bulk-upload template (a spreadsheet) for the user to fill in. The file is
    delivered to the user as a download in the chat; do not write a link yourself."""
    return await _template(config, "partners")


@file_tool(PARTNER_UPLOAD_PORTALS, None, roles=PARTNER_UPLOAD_ROLES)
async def bulk_upload_partners(config: RunnableConfig, file_id: _FileId,
                               documents_zip_file_id: Text("file_id of the attached documents ZIP, "
                                                           "only if the user attached one") = None,
                               override_duplicate: _Override = None):
    """CHANGES DATA. Upload a partner sheet the user attached, after the user confirmed this upload.
    Only upload a file the user attached and confirmed; never upload on your own initiative.
    Never retry an upload, even after an error or an unknown result. The result lists saved and
    failed rows; report both exactly as given and never say rows were saved unless the result says so."""
    return await _upload(config, "partners", PARTNERS_UPLOAD_PATH, "file", file_id, "documents_zip",
                         documents_zip_file_id, bool(override_duplicate))


# --- dealer brand products (non-partner products) --------------------------------------------------
_PdfIds = Annotated[list[str], Field(min_length=1, max_length=MAX_DOCS_PER_SLOT)]


@file_tool(NON_PARTNER_UPLOAD_PORTALS, None, roles=NON_PARTNER_UPLOAD_ROLES)
async def get_non_partner_product_template(config: RunnableConfig):
    """Get the template (a spreadsheet) for uploading a dealer's own brand products, for the user to
    fill in. The file is delivered to the user as a download in the chat; do not write a link yourself."""
    return await _template(config, "non_partner_products")


def _clean_brand(name: str) -> str | None:
    brand = " ".join(str(name or "").split())
    if not brand or len(brand) > MAX_BRAND_NAME or any(ord(c) < 32 or ord(c) == 127 for c in brand):
        return None
    return brand


def _owned_names(store: FileStore | None, owner: str | None, ids: Sequence[str]) -> list[str]:
    """Names of the caller's own live files among `ids` (what was sent, for the answer)."""
    out: list[str] = []
    for i in dict.fromkeys(ids or []):
        try:
            if store is not None and owner:
                out.append(store.get(owner, i).name[:80])
        except FileNotFound:
            pass
    return out


@file_tool(NON_PARTNER_UPLOAD_PORTALS, None, roles=NON_PARTNER_UPLOAD_ROLES)
async def bulk_upload_non_partner_products(
        config: RunnableConfig, file_id: _FileId,
        brand_name: Required("The brand every product in this sheet belongs to, exactly as the user said it"),
        brand_authorization_file_ids: Annotated[_PdfIds, Field(description="file_ids of the attached "
                                                                "Brand Authorization Certificate PDF(s)")],
        agency_credentials_file_ids: Annotated[_PdfIds, Field(description="file_ids of the attached Agency "
                                                               "Credentials / Distribution Agreement PDF(s)")],
        images_zip_file_id: Required("file_id of the attached product images ZIP"),
        license_file_ids: Annotated[list[str] | None, Field(description="file_ids of the attached licence "
                                    "PDF(s), only if the user attached some", max_length=MAX_DOCS_PER_SLOT)] = None,
        override_duplicate: _Override = None):
    """CHANGES DATA. Upload a dealer's brand-product sheet the user attached, after the user confirmed
    this upload. Needs the brand name, the brand authorization PDF(s), the agency credentials PDF(s)
    and the images ZIP; ask the user for anything missing and for which attached PDF is which, and use
    only the brand name the user gave. Each product becomes a request that is reviewed before it goes
    live. Never upload on your own initiative. Never retry an upload, even after an error or an unknown
    result. The result lists saved and failed rows; report both exactly as given."""
    brand = _clean_brand(brand_name)
    if brand is None:
        return _fail("The brand name is empty or not valid. Ask the user for the brand name.",
                     {"endpoint": f"POST {NON_PARTNER_UPLOAD_PATH}"})
    docs = [DocSlot("brand_auth_documents", "brand authorization", brand_authorization_file_ids),
            DocSlot("agency_credentials_documents", "agency credentials", agency_credentials_file_ids),
            DocSlot("license_documents", "licence", license_file_ids or [], required=False)]
    ctx, _http, store = file_context(config)
    owner = ctx.user_id if ctx is not None else None
    echo: dict[str, Any] = {"brand_name": brand}
    for slot in docs:
        echo[f"{slot.field}_sent"] = _owned_names(store, owner, slot.ids)
    return await _upload(config, "non_partner_products", NON_PARTNER_UPLOAD_PATH, "file", file_id, "images_zip",
                         images_zip_file_id, bool(override_duplicate), docs=docs, form={"brand_name": brand},
                         echo=echo)

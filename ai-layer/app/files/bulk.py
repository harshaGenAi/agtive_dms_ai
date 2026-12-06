"""Bulk upload results: parse the backend response and explain each rejected row in plain language.

Explanations come from a fixed table keyed on the backend's own reason strings. Nothing is guessed:
a reason that matches no pattern is passed through verbatim with a generic hint.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.files.sheets import mask_cell
from app.session.context import UserContext
from app.core.trimmer import _mask
from tools._base import fetch_json

LOOKUP_PATHS = {
    "category": "/categories/",
    "subcategory": "/categories/",
    "child_category": "/categories/",
    "brand": "/brands/",
    "uom": "/uoms/",
    "license_type": "/dealers/license-types",
}

_NO_SUGGESTIONS = {"subcategory", "child_category"}
GENERIC_HINT ="Check this row's values against the template."


@dataclass
class RowError:
    row: int
    name: str
    reason: str
    explanation: str
    fix_hint: str
    lookup: str | None


@dataclass
class BulkOutcome:
    kind: str
    saved: int
    failed: int
    total: int
    errors: list[RowError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    partial: bool = False


_EMAIL = re.compile(r"[^\s'\"<>@]+@[^\s'\"<>]+")
# People type these with spaces or hyphens ("98765 43210", "1234-5678-9012") and in any letter case ("abcde1234f").
_SEP = r"[\s-]?"
_MOBILE = re.compile(r"(?<!\d)(?:\+?91" + _SEP + r")?\d(?:" + _SEP + r"\d){9}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)\d{4}" + _SEP + r"\d{4}" + _SEP + r"\d{4}(?!\d)")
_GST = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", re.I)
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)


def scrub(text: str) -> str:
    """The single scrubber for anything that reaches the model or logs: masks GST, PAN, emails,
    Aadhaar (12 digits) and mobiles (10 digits, +91/91 prefixed forms)."""
    text = _GST.sub("***", text)
    text = _PAN.sub("***", text)
    text = _EMAIL.sub(lambda m: _mask(m.group(0)), text)
    text = _AADHAAR.sub("***", text)
    return _MOBILE.sub(lambda m: _mask(m.group(0)), text)


# (regex on the reason, explanation, fix hint, lookup key). `{0}` is the first captured group.
_P = [
    # --- products (bulk_upload_products) ---
    (r"Product Name is required", "The product name is empty.", "Fill in the Product Name for this row.", None),
    (r"Product Name '(.*)' already exists", "A product named '{0}' already exists.",
     "Use a different Product Name, or remove this row if it is already uploaded.", None),
    (r"Child-Category '(.*)' is ambiguous.*", "The child category '{0}' exists under more than one sub-category.",
     "Fill in the Sub-Category column so the child category can be told apart.", None),
    (r"Category '(.*)' not found", "The category '{0}' does not exist.",
     "Use one of the existing categories exactly as spelled in the system.", "category"),
    (r"Sub-Category '(.*)' not found", "The sub-category '{0}' does not exist.",
     "Use one of the existing sub-categories exactly as spelled in the system.", "subcategory"),
    (r"Child-Category '(.*)' not found", "The child category '{0}' does not exist.",
     "Use one of the existing child categories exactly as spelled in the system.", "child_category"),
    (r"Brand '(.*)' not found or not mapped to this partner",
     "The brand '{0}' does not exist or is not linked to your account.",
     "Use a brand that is mapped to your account.", "brand"),
    (r"UOM '(.*)' not found", "The unit of measure '{0}' does not exist.",
     "Use one of the existing units of measure.", "uom"),
    (r"Ceiling Price is required", "The ceiling price is empty.", "Fill in the Ceiling Price for this row.", None),
    (r"Region-Specific Suitability '(.*)' is invalid.*must be one of: (.*)",
     "'{0}' is not an allowed region suitability.", "Use one of: {1}.", None),
    (r"Invalid data: (.*)", "A value in this row is not valid ({0}).", "Correct the value in this row and upload again.", None),
    (r"(Selling price/DSP .* cannot be greater than MRP .*|Ceiling price .* cannot be greater than MRP .*|"
     r"Selling price/DSP .* cannot be greater than ceiling price .*)",
     "The prices break the rule DSP <= Ceiling Price <= MRP: {0}", "Correct DSP, Ceiling Price and MRP so DSP <= Ceiling <= MRP.", None),
    # --- partners (bulk_upload_partners) ---
    (r"Required: (.*)", "Required columns are empty: {0}.", "Fill in these columns for this row.", None),
    (r"No provisioned database named '(.*)' .*", "There is no provisioned partner database named '{0}'.",
     "Use the exact database name shown in Manage Partner DB; the database must be created there first.", None),
    (r"Mobile number '.*' already registered", "This mobile number is already registered.",
     "Use a different mobile number, or remove this row if the partner already exists.", None),
    (r"License 'valid to' cannot be before 'valid from'\.", "The licence end date is before its start date.",
     "Correct the License Valid From and License Valid To dates.", None),
    (r"License has expired .*", "The licence has already expired.", "Enter a licence that is still valid.", None),
    # --- dealer brand products (bulk_upload_non_partner_products) ---
    (r"Missing required field\(s\): (.*)", "Required columns are empty: {0}.", "Fill in these columns for this row.", None),
    (r"MRP and GST % are required", "The MRP or the GST % is empty.", "Fill in both MRP and GST % for this row.", None),
    (r"Product SKU Count and Authorization Start/End Date are required",
     "The product SKU count or an authorization date is empty.",
     "Fill in Product SKU Count, Authorization Start Date and Authorization End Date.", None),
    # --- dealers (bulk_upload_dealers) ---
    (r"Organization Name is required", "The organization name is empty.", "Fill in the Organization Name for this row.", None),
    (r"Missing required fields: (.*)", "Required columns are empty: {0}.", "Fill in these columns for this row.", None),
    (r"At least one license .*", "No complete license was given for this row.",
     "Provide at least one license with Category, Number, Holder, Issue Date and Expiry Date.", None),
    (r"Invalid Network Type '(.*)'.*", "The network type '{0}' is not valid.",
     "Use Dealer, Sub-Dealer or Retailer.", None),
    (r"Parent Dealer ID '(.*)' is not a valid ID", "The parent dealer ID '{0}' is not in a valid format.",
     "Copy the parent dealer ID exactly as shown in the system.", None),
    (r"Parent Dealer ID '(.*)' not found", "No dealer with the parent dealer ID '{0}' exists.",
     "Check the parent dealer ID.", None),
    (r"Partner ID '(.*)' not found", "No partner with the ID '{0}' exists.", "Check the Partner ID.", None),
    (r"DB error: (.*)", "The database rejected this row ({0}).", "Try this row again; if it keeps failing, contact support.", None),
    (r"License (\d+): Category, Number, Holder, Issue Date, and Expiry Date must all be provided together",
     "License {0} is only partly filled in.", "Fill in all of Category, Number, Holder, Issue Date and Expiry Date, or leave them all empty.", None),
    (r"License (\d+): Category '(.*)' not found", "The category '{1}' for license {0} does not exist.",
     "Use an existing license category.", None),
    (r"License (\d+): Type '(.*)' not found", "The license type '{1}' for license {0} does not exist.",
     "Use an existing license type.", "license_type"),
    (r"License (\d+): Issue Date/Expiry Date is not a valid date", "A date for license {0} is not a valid date.",
     "Enter the dates in a valid date format.", None),
    (r"License (\d+): Expiry Date must be after Issue Date", "The expiry date of license {0} is not after its issue date.",
     "Correct the license dates.", None),
    (r"(PAN|Aadhar|GST|Email|Mobile) '.*' already registered", "This {0} is already registered.",
     "Use a different {0}, or remove this row if the record already exists.", None),
    (r"This (PAN|Aadhaar|GST) number is already registered to another .*", "That {0} number is already registered to another record.",
     "Use a different {0} number, or remove this row.", None),
    (r"Duplicate entry .*", "This record duplicates one that already exists.",
     "Check the unique fields (PAN, Aadhaar, GST, email, mobile) for duplicates.", None),
]
PATTERNS = [(re.compile(rf"^(?:{p})$", re.S), e, f, k) for p, e, f, k in _P]


def explain(kind: str, reason: str) -> tuple[str, str, str | None]:
    """(explanation, fix_hint, lookup_key) for a backend reason string. Deterministic; no invented causes."""
    return _explain(scrub(str(reason or "").strip()))


def _explain(reason: str) -> tuple[str, str, str | None]:
    """Table lookup on an already-scrubbed reason."""
    for rx, explanation, hint, lookup in PATTERNS:
        m = rx.match(reason)
        if m:
            g = m.groups()
            # patterns with a wrapping group (price rules) keep it as group 0
            return explanation.format(*g), hint.format(*g), lookup
    return f"The system rejected this row: {reason}", GENERIC_HINT, None


def _int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _warning(w: Any, row_map: dict[int, int] | None) -> str:
    """Warnings arrive as strings or as {row, product, reason}; always return scrubbed text."""
    if not isinstance(w, dict):
        return scrub(str(w))
    row = _int(w.get("row"))
    if row_map:
        row = row_map.get(row, row)
    name = mask_cell("name", str(w.get("product") or w.get("organization") or w.get("name") or ""))
    where = f"Row {row}" if row else "Row ?"
    if name:
        where += f" ({name})"
    return scrub(f"{where}: {w.get('reason') or ''}".strip())


MAX_EXTRA_WARNINGS, MAX_EXTRA_CHARS = 10, 200


def _not_saved_entry(item: Any, row_map: dict[int, int] | None) -> str:
    """One submission/document error (a string or a dict such as {folder, file, reason} or
    {row, organization, dealer_code, reason}) as "reason (row N / folder F)". Never echoes the
    organization or file name (cell values)."""
    if not isinstance(item, dict):
        return str(item)
    where = []
    row = _int(item.get("row"))
    if row:
        where.append(f"row {row_map.get(row, row) if row_map else row}")
    if item.get("folder"):
        where.append(f"folder {item['folder']}")
    reason = str(item.get("reason") or "unknown reason")
    return f"{reason} ({' / '.join(where)})" if where else reason


def _dealer_extras(data: dict, row_map: dict[int, int] | None, skipped: bool = False) -> list[str]:
    """What the dealer result says did NOT happen although rows saved: licences not created, approval
    submissions and document attachments that failed. Scrubbed, each cut, at most MAX_EXTRA_WARNINGS
    entries plus a count of the rest."""
    items: list[str] = []
    if data.get("license_warning"):
        items.append(str(data["license_warning"]))
    for e in data.get("submission_errors") or []:
        items.append("Not submitted for approval: " + _not_saved_entry(e, row_map))
    docs = data.get("documents")
    if isinstance(docs, dict):
        if docs.get("error"):
            items.append("Documents not attached: " + str(docs["error"]))
        for e in docs.get("errors") or []:
            items.append("Document not attached: " + _not_saved_entry(e, row_map))
        for e in (docs.get("skipped") or []) if skipped else []:  # a file whose name matches no document type
            items.append("Document skipped: " + _not_saved_entry(e, row_map))
    out = [scrub(i)[:MAX_EXTRA_CHARS] for i in items[:MAX_EXTRA_WARNINGS]]
    if len(items) > MAX_EXTRA_WARNINGS:
        out.append(f"{len(items) - MAX_EXTRA_WARNINGS} more problems like these were omitted.")
    return out


def parse_outcome(kind: str, body: dict, row_map: dict[int, int] | None = None) -> BulkOutcome:
    """Normalise a bulk-upload response (gateway envelope or bare result)."""
    data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
    data = data if isinstance(data, dict) else {}
    errors: list[RowError] = []
    for e in data.get("errors") or []:
        if not isinstance(e, dict):
            continue
        row = _int(e.get("row"))
        if row_map:
            row = row_map.get(row, row)
        name = str(e.get("product") or e.get("organization") or e.get("name") or "")
        reason = scrub(str(e.get("reason") or "").strip())
        explanation, hint, lookup = _explain(reason)
        errors.append(RowError(row, mask_cell("name", name), reason, explanation, hint, lookup))
    saved, failed = _int(data.get("success")), _int(data.get("failed"))
    if "success" not in data and isinstance(data.get("created"), list):
        saved = len(data["created"])  # a dealer body may carry only the list of created dealers
    total = _int(data.get("total")) or saved + failed
    warnings = [_warning(w, row_map) for w in data.get("warnings") or []]
    if kind in ("dealers", "partners"):
        warnings += _dealer_extras(data, row_map, skipped=kind == "partners")
    return BulkOutcome(kind, saved, failed, total, errors, warnings, saved > 0 and failed > 0)


def _names(body: Any) -> list[str]:
    data = body.get("data", body) if isinstance(body, dict) else body
    if isinstance(data, dict):
        data = data.get("items", [])
    if not isinstance(data, list):
        return []
    return [str(i["name"]) for i in data if isinstance(i, dict) and i.get("name")]


async def valid_values(ctx: UserContext, http: httpx.AsyncClient, lookups: set[str],
                       limit: int = 15) -> dict[str, list[str]]:
    """First `limit` valid names per lookup. One request per distinct path; a failure yields []."""
    # /categories/ is a paginated flat list of every level, so only root names are known to be
    # category names. Sub-/child-category values cannot be derived from it with certainty: [].
    fetchable = {k for k in lookups if k in LOOKUP_PATHS and k not in _NO_SUGGESTIONS}
    paths = {LOOKUP_PATHS[k] for k in fetchable}

    async def one(path: str) -> list[str]:
        try:
            params = {"only_roots": "true", "limit": 200} if path == LOOKUP_PATHS["category"] else None
            return _names(await fetch_json(ctx, http, path, params))[:limit]
        except Exception:
            return []

    found = dict(zip(paths, await asyncio.gather(*(one(p) for p in paths))))
    return {k: found.get(LOOKUP_PATHS[k], []) if k in fetchable else [] for k in lookups}

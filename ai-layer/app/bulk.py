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

from app.sheets import mask_cell
from app.session import UserContext
from app.trimmer import _mask
from tools._base import fetch_json

LOOKUP_PATHS = {
    "category": "/categories/",
    "subcategory": "/categories/",
    "child_category": "/categories/",
    "brand": "/brands/",
    "uom": "/uoms/",
    "license_type": "/dealers/license-types",
}

GENERIC_HINT = "Check this row's values against the template."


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
_MOBILE = re.compile(r"(?<!\d)\d{10}(?!\d)")


def _redact_text(text: str) -> str:
    """Mask emails and 10-digit mobiles in free text (same masking as the trimmer)."""
    return _MOBILE.sub(lambda m: _mask(m.group(0)), _EMAIL.sub(lambda m: _mask(m.group(0)), text))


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
    (r"(PAN|Aadhar|GST|Email|Mobile) '(.*)' already registered", "The {0} '{1}' is already registered.",
     "Use a different {0}, or remove this row if the record already exists.", None),
    (r"This (PAN|Aadhaar|GST) number is already registered to another .*", "That {0} number is already registered to another record.",
     "Use a different {0} number, or remove this row.", None),
    (r"Duplicate entry .*", "This record duplicates one that already exists.",
     "Check the unique fields (PAN, Aadhaar, GST, email, mobile) for duplicates.", None),
]
PATTERNS = [(re.compile(rf"^(?:{p})$", re.S), e, f, k) for p, e, f, k in _P]


def explain(kind: str, reason: str) -> tuple[str, str, str | None]:
    """(explanation, fix_hint, lookup_key) for a backend reason string. Deterministic; no invented causes."""
    reason = _redact_text(str(reason or "").strip())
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
        reason = _redact_text(str(e.get("reason") or ""))
        explanation, hint, lookup = explain(kind, reason)
        errors.append(RowError(row, mask_cell("name", name), reason, explanation, hint, lookup))
    saved, failed = _int(data.get("success")), _int(data.get("failed"))
    total = _int(data.get("total")) or saved + failed
    warnings = [w if isinstance(w, str) else _redact_text(str(w)) for w in data.get("warnings") or []]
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
    paths = {LOOKUP_PATHS[k] for k in lookups if k in LOOKUP_PATHS}

    async def one(path: str) -> list[str]:
        try:
            return _names(await fetch_json(ctx, http, path))[:limit]
        except Exception:
            return []

    found = dict(zip(paths, await asyncio.gather(*(one(p) for p in paths))))
    return {k: found.get(LOOKUP_PATHS.get(k, ""), []) for k in lookups}

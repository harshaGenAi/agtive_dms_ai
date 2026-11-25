"""Edit policy and working-copy editing for chat bulk upload.

Pure functions over bytes. Never logs cell values or file bytes.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from app.config import settings
from app.sheets import Sheet, set_cell_text

LOOKUP_COLUMNS: dict[str, dict[str, str]] = {
    "products": {
        "Category": "category",
        "Sub-Category": "subcategory",
        "Child-Category": "child_category",
        "Brand": "brand",
        "UOM": "uom",
    },
    "dealers": {},
}
FIXED_CHOICES: dict[str, dict[str, list[str]]] = {
    "dealers": {"Network Type": ["Dealer", "Sub-Dealer", "Retailer"]},
    "products": {},
}

# Long words match anywhere; short ones (pan, id, ...) only as whole words so that
# "Company" or "Valid" are not caught but "Parent Dealer ID" / "PAN Number" are.
BLOCKED_COLUMN_PATTERN = re.compile(
    r"price|mrp|dsp|gst|aadhar|aadhaar|license number|date|mobile|email|name|description"
    r"|account|ifsc|(?<![a-z])(?:pan|id)(?![a-z])",
    re.IGNORECASE,
)

_BLOCKED_REASON = "Prices and identity numbers can only be changed by the user"


@dataclass
class Edit:
    row: int
    column: str
    old: str
    new: str
    reason: str


def _norm(s: str) -> str:
    return " ".join(str(s).split()).casefold()


def _allow_listed(column: str, kind: str) -> bool:
    n = _norm(column)
    return any(_norm(c) == n for c in LOOKUP_COLUMNS.get(kind, {})) or any(
        _norm(c) == n for c in FIXED_CHOICES.get(kind, {})
    )


def is_blocked(column: str, kind: str) -> bool:
    """True if the column may never be auto-edited. The allow-list wins over the pattern."""
    if _allow_listed(column, kind):
        return False
    return bool(BLOCKED_COLUMN_PATTERN.search(column or ""))


def _find(mapping: dict, column: str):
    n = _norm(column)
    for k, v in mapping.items():
        if _norm(k) == n:
            return v
    return None


def validate_edits(
    kind: str, sheet: Sheet, edits: list[dict], valid: dict[str, list[str]]
) -> tuple[list[Edit], list[dict]]:
    accepted: list[Edit] = []
    rejected: list[dict] = []
    rows = {r.number: r for r in sheet.rows}
    headers = {_norm(h): h for h in sheet.headers}
    seen: set[tuple[int, str]] = set()
    cap = settings.MAX_EDITS_PER_PROPOSAL

    for item in edits or []:
        row_no = item.get("row") if isinstance(item, dict) else None
        col_in = item.get("column") if isinstance(item, dict) else None

        def reject(reason: str) -> None:
            rejected.append({"row": row_no, "column": col_in, "reason": reason})

        if isinstance(row_no, bool) or not isinstance(row_no, int) or not isinstance(col_in, str):
            reject("Edit must name a row number and a column")
            continue
        new = item.get("new")
        if not isinstance(new, str):
            reject("The new value must be text")
            continue
        row = rows.get(row_no)
        column = headers.get(_norm(col_in))
        if row is None:
            reject("That row does not exist in the file")
            continue
        if column is None:
            reject("That column does not exist in the file")
            continue
        old = row.values.get(column, "")
        if new == old:
            reject("The new value is the same as the current value")
            continue
        if (row_no, column) in seen:
            reject("This cell already has a proposed edit")
            continue
        if len(accepted) >= cap:
            reject(f"Too many edits in one proposal (maximum {cap})")
            continue

        lookup_key = _find(LOOKUP_COLUMNS.get(kind, {}), column)
        choices = _find(FIXED_CHOICES.get(kind, {}), column)
        final: str | None = None
        reason = ""
        if lookup_key is not None:
            canon = {_norm(v): v for v in (valid or {}).get(lookup_key, [])}
            final = canon.get(_norm(new))
            reason = "Matched an existing " + column
            if final is None:
                reject(f"{column} must be an existing name in the system")
                continue
        elif choices is not None:
            if new not in choices:
                reject(f"{column} must be one of the allowed choices")
                continue
            final, reason = new, "Matched an allowed choice"
        elif is_blocked(column, kind):
            reject(_BLOCKED_REASON)
            continue
        elif new.strip().casefold() == old.strip().casefold():
            final, reason = new, "Whitespace or case fix"
        else:
            reject("Only whitespace or case fixes are allowed on this column")
            continue
        if final == old:
            reject("The new value is the same as the current value")
            continue
        seen.add((row_no, column))
        accepted.append(Edit(row=row_no, column=column, old=old, new=final, reason=reason))
    return accepted, rejected


def apply_edits(content: bytes, filename: str, edits: list[Edit]) -> bytes:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig")
        table = list(csv.reader(io.StringIO(text, newline="")))
        if not table:
            return content
        header = table[0]
        while header and not header[-1]:
            header.pop()
        for e in edits:
            if e.column not in header or not (1 <= e.row <= len(table)):
                continue
            idx = header.index(e.column)
            cells = table[e.row - 1]
            cells.extend([""] * (idx + 1 - len(cells)))
            cells[idx] = e.new
        buf = io.StringIO(newline="")
        csv.writer(buf).writerows(table)
        return buf.getvalue().encode("utf-8")
    if name.endswith(".xlsx"):
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(content))  # normal mode: editable, formulas kept
        ws = wb.worksheets[0]
        header = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
        for e in edits:
            if e.column not in header:
                continue
            set_cell_text(ws, e.row, header.index(e.column) + 1, e.new)
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()
    raise ValueError("Only .csv and .xlsx files are supported")

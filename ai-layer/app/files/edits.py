"""Edit policy and working-copy editing for chat bulk upload.

Pure functions over bytes. Never logs cell values or file bytes.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass

from app.core.config import settings
from app.files.sheets import Sheet, _cell_text, set_cell_text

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

# Whitespace/case-only fixes are accepted ONLY on these columns (explicit allow-list).
FREE_TEXT_COLUMNS: dict[str, frozenset[str]] = {
    "products": frozenset(
        {"Product Type", "Item Form", "Marketing Company", "Crops", "Storage Guidelines"}
    ),
    "dealers": frozenset(
        {"Dealer Type", "City", "State", "Country", "Address Line 1", "Address Line 2", "Constitution"}
    ),
}

# Extra deny layer, checked first for rule (c). Long words match anywhere; `pan`, `id`
# and `uid` only as whole words so "Company" or "Guidelines" are not caught while
# "Parent Dealer ID" / "PAN Number" are. Applied to the normalised header and to the
# header with all separators removed (so "M.R.P" is caught).
BLOCKED_COLUMN_PATTERN = re.compile(
    r"price|mrp|dsp|gst|aadhar|aadhaar|license ?number|date|mobile|email|name|description"
    r"|account|ifsc|reg(?:istration)? ?number|receipt|credit|deposit|limit|postal|pin ?code"
    r"|location ?code|value|investment|assets|score|year|period|risk|bank|facility|holder"
    r"|rate|amount|cost|discount|tax|phone"
    r"|(?<![a-z])(?:pan|id|uid)(?![a-z])",
    re.IGNORECASE,
)

BLOCKED_REASON = "Only the user can change this column (prices and identity numbers are never edited automatically)"
WHITESPACE_ONLY_REASON = "Only whitespace or case fixes are allowed on this column"
# Rejections the model cannot fix by proposing something else: the user must change these cells.
USER_ONLY_REASONS = frozenset({BLOCKED_REASON, WHITESPACE_ONLY_REASON})


@dataclass
class Edit:
    row: int
    column: str
    old: str
    new: str
    reason: str


def _norm(s: str) -> str:
    """Header normalisation shared by the allow-lists and the deny pattern."""
    t = unicodedata.normalize("NFKC", str(s))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = re.sub(r"[._]", " ", t)
    return " ".join(t.split()).casefold()


def _squash(s: str) -> str:
    return _norm(s).replace(" ", "")


def _allow_listed(column: str, kind: str) -> bool:
    n = _norm(column)
    return any(_norm(c) == n for c in LOOKUP_COLUMNS.get(kind, {})) or any(
        _norm(c) == n for c in FIXED_CHOICES.get(kind, {})
    )


def is_blocked(column: str, kind: str) -> bool:
    """True if the column may never be auto-edited. The allow-list wins over the pattern."""
    if _allow_listed(column, kind):
        return False
    col = column or ""
    return bool(BLOCKED_COLUMN_PATTERN.search(_norm(col)) or BLOCKED_COLUMN_PATTERN.search(_squash(col)))


def _is_free_text(column: str, kind: str) -> bool:
    n = _norm(column)
    return any(_norm(c) == n for c in FREE_TEXT_COLUMNS.get(kind, ()))


def match_column(mapping: dict, column: str):
    """The value for `column` in a header-keyed mapping, matched on the normalised header; None if absent."""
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
    dup_norms = {n for n in headers if sum(1 for h in sheet.headers if _norm(h) == n) > 1}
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
        if _norm(col_in) in dup_norms:
            reject("This column name appears more than once")
            continue
        old = row.values.get(column, "")
        # (an unchanged value is rejected below, after the blocked-column check: otherwise "same as the current value"
        # would tell the model whether a guess at a protected value such as a PAN is right)
        if (row_no, column) in seen:
            reject("This cell already has a proposed edit")
            continue
        if len(accepted) >= cap:
            reject(f"Too many edits in one proposal (maximum {cap})")
            continue

        lookup_key = match_column(LOOKUP_COLUMNS.get(kind, {}), column)
        choices = match_column(FIXED_CHOICES.get(kind, {}), column)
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
        elif is_blocked(column, kind) or not _is_free_text(column, kind):
            reject(BLOCKED_REASON)
            continue
        elif new.strip().casefold() == old.strip().casefold():
            final, reason = new, "Whitespace or case fix"
        else:
            reject(WHITESPACE_ONLY_REASON)
            continue
        if final == old:
            reject("The new value is the same as the current value")
            continue
        seen.add((row_no, column))
        accepted.append(Edit(row=row_no, column=column, old=old, new=final, reason=reason))
    return accepted, rejected


def _target(header: list[str], e: Edit) -> int:
    hits = [i for i, h in enumerate(header) if h == e.column]
    ref = f"row {e.row}, column '{e.column}'"
    if not hits:
        raise ValueError(f"Column not found for edit ({ref})")
    if len(hits) > 1:
        raise ValueError(f"Column name appears more than once ({ref})")
    if e.row < 2:
        raise ValueError(f"Row not found for edit ({ref})")
    return hits[0]


def _header_cells(raw: list) -> list[str]:
    header = [_cell_text(c) for c in raw]  # same normalisation as parse_sheet
    while header and not header[-1]:
        header.pop()
    return header


def apply_edits(content: bytes, filename: str, edits: list[Edit]) -> bytes:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig")
        table = list(csv.reader(io.StringIO(text, newline="")))
        header = _header_cells(table[0]) if table else []
        for e in edits:
            idx = _target(header, e)
            if e.row > len(table):
                raise ValueError(f"Row not found for edit (row {e.row}, column '{e.column}')")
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
        header = _header_cells([c.value for c in ws[1]])
        for e in edits:
            idx = _target(header, e)
            if e.row > ws.max_row:
                raise ValueError(f"Row not found for edit (row {e.row}, column '{e.column}')")
            set_cell_text(ws, e.row, idx + 1, e.new)
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()
    raise ValueError("Only .csv and .xlsx files are supported")

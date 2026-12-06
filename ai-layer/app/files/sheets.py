"""CSV/XLSX parsing, template inspection and row-file building for chat bulk upload.

Pure functions over bytes. Never logs cell values or file bytes.
"""
from __future__ import annotations

import csv
import datetime as _dt
import io
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Literal

from app.core.trimmer import _MASK_KEYS, _SECRET_KEYS, _mask

MATCH_MIN = 0.6
MATCH_GAP = 0.2
# Parse bounds: a compressed XLSX can expand to millions of rows, and parsing runs on the one event loop.
MAX_DATA_ROWS = 10_000
MAX_COLUMNS = 200
MAX_BLANK_RUN = 1_000  # stop after this many consecutive blank rows (styled empty rows at the end)
MAX_HEADER_CHARS = 100  # a column name longer than this is not a column name: it would reach the model as a row key
HEADER_TOO_LONG = (f"A column name in the first row is longer than {MAX_HEADER_CHARS} characters. "
                   "Column names must be short labels: check that row 1 holds the headers.")
TOO_BIG = (f"The sheet is too large: at most {MAX_DATA_ROWS:,} data rows and {MAX_COLUMNS} columns "
           "can be checked here. Split it into smaller files.")


class SheetError(Exception):
    """Message is safe to show to the user."""


@dataclass
class SheetRow:
    number: int
    values: dict[str, str]


@dataclass
class Sheet:
    headers: list[str]
    rows: list[SheetRow]
    fmt: Literal["csv", "xlsx"]
    sheet_name: str | None
    empty_rows: int


def _cell_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, _dt.datetime):
        return v.date().isoformat()
    if isinstance(v, _dt.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _build(raw_rows: Iterable[Iterable[Any]], fmt: str, sheet_name: str | None) -> Sheet:
    headers: list[str] = []
    rows: list[SheetRow] = []
    empty = 0
    blank_run = 0
    blank_header = False
    saw_content = False
    for idx, raw in enumerate(raw_rows, start=1):
        cells = [_cell_text(c) for c in raw]
        if idx == 1:
            while cells and not cells[-1]:
                cells.pop()
            if len(cells) > MAX_COLUMNS:
                raise SheetError(TOO_BIG)
            if any(len(c) > MAX_HEADER_CHARS for c in cells):
                raise SheetError(HEADER_TOO_LONG)
            headers = cells
            blank_header = not any(cells)
            if blank_header:
                empty += 1
            continue
        if not any(cells):
            empty += 1
            blank_run += 1
            if blank_run >= MAX_BLANK_RUN:
                break  # never scan the rest of a long run of (styled) blank rows
            continue
        blank_run = 0
        if blank_header:
            saw_content = True
            continue
        if len(rows) >= MAX_DATA_ROWS:
            raise SheetError(TOO_BIG)
        cells = (cells + [""] * len(headers))[: len(headers)]
        rows.append(SheetRow(number=idx, values=dict(zip(headers, cells))))
    if blank_header:
        # Header not in row 1 (or no content at all): empty_rows == 0 means nothing at all.
        headers = []
        rows = []
        empty = empty if saw_content else 0
    return Sheet(headers=headers, rows=rows, fmt=fmt, sheet_name=sheet_name, empty_rows=empty)  # type: ignore[arg-type]


def parse_sheet(content: bytes, filename: str) -> Sheet:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise SheetError("The CSV file must be UTF-8 encoded") from None
        try:
            return _build(csv.reader(io.StringIO(text, newline="")), "csv", None)
        except csv.Error:
            raise SheetError("The CSV file could not be read") from None
    if name.endswith(".xlsx"):
        import openpyxl

        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception:
            raise SheetError("The XLSX file could not be read") from None
        try:
            ws = wb.worksheets[0] if wb.worksheets else None
            if ws is None:
                raise SheetError("The workbook has no sheets")
            # max_col bounds every row's width (one past the limit, so a too-wide header is seen);
            # read-only iter_rows streams the XML, so stopping early stops the parse.
            return _build(ws.iter_rows(values_only=True, max_col=MAX_COLUMNS + 1), "xlsx", ws.title)
        except SheetError:
            raise
        except Exception:
            raise SheetError("The XLSX file could not be read") from None
        finally:
            wb.close()
    raise SheetError("Only .csv and .xlsx files are supported")


def _norm(s: str) -> str:
    return " ".join(str(s).split()).lower()


def template_match(headers: list[str], templates: dict[str, list[str]]) -> dict:
    file_set = {_norm(h) for h in headers if _norm(h)}
    scored = []
    for kind, cols in templates.items():
        tset = {_norm(c) for c in cols}
        score = len(file_set & tset) / len(tset) if tset else 0.0
        scored.append((score, kind, cols))
    scored.sort(key=lambda t: -t[0])
    result: dict = {"kind": None, "score": 0.0, "missing": [], "extra": []}
    if not scored:
        return result
    top_score, top_kind, top_cols = scored[0]
    tset = {_norm(c) for c in top_cols}
    result.update(
        score=top_score,
        missing=[c for c in top_cols if _norm(c) not in file_set],
        extra=[h for h in headers if _norm(h) and _norm(h) not in tset],
    )
    runner = scored[1][0] if len(scored) > 1 else None
    if top_score >= MATCH_MIN:
        if runner is None or top_score - runner >= MATCH_GAP - 1e-9:
            result["kind"] = top_kind
        elif runner >= MATCH_MIN:
            result["ambiguous"] = True
    return result


def _needs_companion(sheet: Sheet, kind: str | None) -> bool:
    if kind == "non_partner_products":
        # the backend refuses this upload without the product images ZIP (and without the brand documents)
        return True
    if kind == "products":
        pat = re.compile(r"^(image|document)\s+\d+\s+filename$", re.I)
        cols = [h for h in sheet.headers if pat.match(h.strip())]
    else:
        # dealers / partners: the backend's documents ZIP is optional, so it is never required (see _folder_names_filled)
        return False
    return any(r.values.get(c, "") for r in sheet.rows for c in cols)


def _folder_names_filled(sheet: Sheet, kind: str | None) -> bool:
    if kind not in ("dealers", "partners"):
        return False
    cols = [h for h in sheet.headers if _norm(h) == "document folder name"]
    return any(r.values.get(c, "") for r in sheet.rows for c in cols)


def _repeated_headers(headers: list[str]) -> list[str]:
    """Non-blank header names that appear more than once (case/space-insensitive), first spelling kept."""
    seen: dict[str, str] = {}
    repeated: dict[str, str] = {}
    for h in headers:
        key = _norm(h)
        if not key:
            continue
        if key in seen:
            repeated.setdefault(key, seen[key])
        else:
            seen[key] = h
    return list(repeated.values())


def inspect_sheet(sheet: Sheet, templates: dict[str, list[str]], allowed_kinds: set[str],
                  unavailable_kinds: Iterable[str] = ()) -> dict:
    m = template_match(sheet.headers, templates) if templates else None
    kind = m["kind"] if m else None
    problem: str | None = None
    if not allowed_kinds:
        problem = "role_not_allowed"
    elif not templates:
        problem = "template_unavailable"
    elif not sheet.headers:
        problem = "no_template_match" if sheet.empty_rows else "empty"
    elif kind is None and not m.get("ambiguous") and unavailable_kinds:
        problem = "template_unavailable"  # an allowed kind's template could not be loaded
    elif kind is None:
        problem = "ambiguous" if m.get("ambiguous") else "no_template_match"
    elif kind not in allowed_kinds:
        problem = "role_not_allowed"
    elif not sheet.rows:
        problem = "empty"
    repeated = _repeated_headers(sheet.headers)
    if problem is None and repeated:
        problem = "duplicate_headers"  # the working copy would write one column's value into its twin
    missing = list(m["missing"]) if m and kind else []
    extra = list(m["extra"]) if m and kind else []
    warnings: list[str] = []
    if missing:
        warnings.append(f"Missing columns: {', '.join(missing)}")
    if extra:
        warnings.append(f"Unrecognised columns: {', '.join(extra)}")
    if sheet.empty_rows:
        warnings.append(f"{sheet.empty_rows} blank row(s) were skipped")
    if _folder_names_filled(sheet, kind):
        noun = "partners" if kind == "partners" else "dealers"
        warnings.append("Document Folder Name is filled in. Attach a ZIP with one folder per name to upload "
                        f"the documents; without it the {noun} are created with no documents.")
    if repeated:
        warnings.append(f"Columns named more than once: {', '.join(repeated)}. Rename or remove the repeats.")
    return {
        "kind": kind,
        "rows": len(sheet.rows),
        "header_match": kind is not None and not missing and not extra,
        "missing_columns": missing,
        "extra_columns": extra,
        "empty_rows": sheet.empty_rows,
        "allowed": problem is None,
        "problem": problem,
        "needs_companion": _needs_companion(sheet, kind),
        # a dealer's brand products also need the brand-authorization and agency-credentials PDFs
        "needs_documents": kind == "non_partner_products",
        "warnings": warnings,
    }


def set_cell_text(ws: Any, row: int, col: int, val: Any) -> None:
    """Write a value; strings are stored as literal text, never as formulas."""
    cell = ws.cell(row=row, column=col, value=val)
    if isinstance(val, str):
        cell.data_type = "s"


def build_rows_file(sheet: Sheet, row_numbers: Iterable[int], fmt: Literal["csv", "xlsx"]) -> bytes:
    wanted = set(row_numbers)
    table = [sheet.headers] + [
        [r.values.get(h, "") for h in sheet.headers] for r in sheet.rows if r.number in wanted
    ]
    if fmt == "csv":
        buf = io.StringIO(newline="")
        csv.writer(buf).writerows(table)
        return buf.getvalue().encode("utf-8")
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    for r_idx, row in enumerate(table, start=1):
        for c_idx, val in enumerate(row, start=1):
            set_cell_text(ws, r_idx, c_idx, val)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# A GST registration number is personal data, whatever the header calls it ("GSTIN No", "GST IN",
# "Corporate GSTIN", "DealerGST"...). Only a tax rate ("GST %", "GST Rate", "GST Pct") stays readable.
_GST_RATE_TOKENS = frozenset({"rate", "percent", "percentage", "pct"})


def _header_tokens(column: str) -> list[str]:
    """Words of a header: NFKC, invisible format characters and dots removed ("G.S.T" -> "GST"), camelCase
    and letter->digit boundaries split on the original text ("DealerGST" -> "Dealer GST"), lowercased,
    split on anything that is not a letter or digit."""
    text = unicodedata.normalize("NFKC", str(column or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf").replace(".", "")
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)", " ", text)
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t]


def _is_gst_number(column: str) -> bool:
    """A word starting with "gst" (gst, gstin, gstno, gstnumber), unless the header is a rate: it has a "%"
    or a word that is exactly rate / percent / percentage / pct (whole words: "Corporate" is not "rate")."""
    tokens = _header_tokens(column)
    if not any(t.startswith("gst") for t in tokens):
        return False
    has_percent = "%" in unicodedata.normalize("NFKC", str(column or ""))
    return not (has_percent or any(t in _GST_RATE_TOKENS for t in tokens))


def mask_cell(column: str, value: str) -> str:
    key = re.sub(r"[\s\-/]+", "_", (column or "").strip().lower())
    if _SECRET_KEYS.search(key) or _is_gst_number(column):
        return "***"
    if _MASK_KEYS.match(key) or any(_MASK_KEYS.match(p) for p in key.split("_")):
        return _mask(value)
    return value

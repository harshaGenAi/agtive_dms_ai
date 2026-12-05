"""Export one stored assistant answer as an XLSX or a PDF.

Input is the answer text (a short markdown subset: headings, bullets, **bold**, tables written with pipes) and its
`blocks` (table and chart blocks, see app/chat/blocks.py). Pure functions over data: nothing here reads the backend or
the database, and nothing is logged.

XLSX: one "Answer" sheet with the text, one sheet per table (markdown or block), and for a chart block a small data
sheet with a native chart. PDF: the text, tables as tables, charts as their data table (no image rendering).
Text from the answer is never trusted as a formula: a string cell starting with = + - @ tab or CR gets an apostrophe.
The PDF uses the built-in Latin font, so characters outside Latin-1 may not draw.
"""
from __future__ import annotations

import io
import json
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MAX_ROWS = 5000          # rows per sheet
MAX_PDF_PAGES = 30
PDF_START_ROWS = 400     # rows per table in the PDF; halved until the document fits MAX_PDF_PAGES
MAX_COLUMNS = 50
SHEET_NAME_MAX = 31
CHART_KINDS = {"bar": BarChart, "line": LineChart, "pie": PieChart}
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # openpyxl refuses these in a cell
_BOLD = re.compile(r"\*\*(.+?)\*\*")


class ExportError(Exception):
    """Nothing to export. The message is safe to show."""


# ---- the markdown subset ------------------------------------------------------------------------------
def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator(line: str) -> bool:
    cells = _cells(line)
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def parse_markdown(text: str) -> list[dict[str, Any]]:
    """Elements: {"kind": "heading", "level", "text"}, {"kind": "bullet"|"para", "text"} and
    {"kind": "table", "header", "rows"}."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped:
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and _is_separator(lines[i + 1]):
            header, rows = _cells(stripped), []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = _cells(lines[i])
                rows.append((row + [""] * len(header))[: len(header)])
                i += 1
            out.append({"kind": "table", "header": header, "rows": rows})
        elif m := re.match(r"(#{1,6})\s+(.*)", stripped):
            out.append({"kind": "heading", "level": len(m.group(1)), "text": m.group(2).strip()})
            i += 1
        elif m := re.match(r"[-*•]\s+(.*)", stripped):
            out.append({"kind": "bullet", "text": m.group(1).strip()})
            i += 1
        else:
            out.append({"kind": "para", "text": stripped})
            i += 1
    return out


def _plain(text: str) -> str:
    return _BOLD.sub(r"\1", text).replace("`", "")


# ---- what the blocks carry ----------------------------------------------------------------------------
def _tables(blocks: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Normalised tables from the table blocks: {"title", "header", "rows", "note"}."""
    out = []
    for b in blocks or []:
        if not isinstance(b, dict) or b.get("type") != "table":
            continue
        cols = [c for c in (b.get("columns") or []) if isinstance(c, dict) and c.get("key") is not None][:MAX_COLUMNS]
        rows = [r for r in (b.get("rows") or []) if isinstance(r, dict)]
        note = ""
        if b.get("truncated") and b.get("total_rows"):
            note = f"Showing {len(rows)} of {b['total_rows']} rows."
        out.append({"title": str(b.get("title") or "Table"), "header": [str(c.get("label") or c["key"]) for c in cols],
                    "rows": [[r.get(c["key"]) for c in cols] for r in rows], "note": note})
    return out


def _charts(blocks: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out = []
    for b in blocks or []:
        if not isinstance(b, dict) or b.get("type") != "chart":
            continue
        labels = [str(x) for x in (b.get("labels") or [])]
        series = [s for s in (b.get("series") or []) if isinstance(s, dict)]
        if not labels or not series:
            continue
        out.append({"title": str(b.get("title") or "Chart"), "kind": b.get("kind") if b.get("kind") in CHART_KINDS else "bar",
                    "labels": labels, "unit": str(b.get("unit") or ""),
                    "series": [{"name": str(s.get("name") or "Series"), "values": list(s.get("values") or [])} for s in series]})
    return out


def _chart_table(c: dict[str, Any]) -> dict[str, Any]:
    unit = f" ({c['unit']})" if c["unit"] else ""
    header = ["Label"] + [s["name"] + unit for s in c["series"]]
    rows = [[lab] + [s["values"][i] if i < len(s["values"]) else None for s in c["series"]]
            for i, lab in enumerate(c["labels"])]
    return {"title": c["title"], "header": header, "rows": rows, "note": ""}


# ---- XLSX ---------------------------------------------------------------------------------------------
def safe_cell(value: Any) -> Any:
    """A value fit for a spreadsheet cell: numbers stay numbers, text can never start a formula."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    text = _CONTROL.sub("", str(value))
    return "'" + text if text.startswith(_FORMULA_START) else text


def sheet_name(wanted: str, taken: set[str]) -> str:
    """A valid, unique sheet name of at most 31 characters (Excel compares names without case)."""
    base = _BAD_SHEET_CHARS.sub(" ", wanted).strip().strip("'") or "Sheet"
    base = " ".join(base.split())[:SHEET_NAME_MAX].rstrip() or "Sheet"
    name, n = base, 2
    while name.lower() in taken:
        suffix = f" ({n})"
        name = base[: SHEET_NAME_MAX - len(suffix)].rstrip() + suffix
        n += 1
    taken.add(name.lower())
    return name


def _write_table(ws: Any, t: dict[str, Any]) -> None:
    ws.append([safe_cell(h) for h in t["header"]])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in t["rows"][:MAX_ROWS]:
        ws.append([safe_cell(v) for v in row][:MAX_COLUMNS])
    if len(t["rows"]) > MAX_ROWS:
        ws.append([f"Only the first {MAX_ROWS} of {len(t['rows'])} rows are included."])
    elif t["note"]:
        ws.append([t["note"]])
    for i, h in enumerate(t["header"], 1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max(len(str(h)) + 4, 12), 40)


def _add_chart(ws: Any, c: dict[str, Any], rows: int) -> None:
    chart = CHART_KINDS[c["kind"]]()
    chart.title = c["title"][:200]
    data = Reference(ws, min_col=2, max_col=1 + len(c["series"]), min_row=1, max_row=1 + rows)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=1 + rows))
    chart.height, chart.width = 8, 16
    ws.add_chart(chart, f"{ws.cell(row=1, column=len(c['series']) + 3).column_letter}2")


def build_xlsx(answer: str, blocks: list[dict[str, Any]] | None = None) -> bytes:
    elements = parse_markdown(answer)
    tables, charts = _tables(blocks), _charts(blocks)
    if not elements and not tables and not charts:
        raise ExportError("There is nothing to export in this message.")
    wb = Workbook()
    taken: set[str] = set()
    ws = wb.active
    ws.title = sheet_name("Answer", taken)
    ws.column_dimensions["A"].width = 100
    lines = 0
    for el in elements:
        if el["kind"] == "table" or lines >= MAX_ROWS:
            continue
        text = _plain(el["text"])
        ws.append([safe_cell(("• " if el["kind"] == "bullet" else "") + text)])
        if el["kind"] == "heading":
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=14 if el["level"] == 1 else 12)
        lines += 1
    md_tables = [{"title": f"Table {i}", "header": [_plain(h) for h in e["header"]],
                  "rows": [[_plain(c) for c in r] for r in e["rows"]], "note": ""}
                 for i, e in enumerate((e for e in elements if e["kind"] == "table"), 1)]
    for t in md_tables + tables:
        _write_table(wb.create_sheet(sheet_name(t["title"], taken)), t)
    for c in charts:
        t = _chart_table(c)
        t["rows"] = t["rows"][:MAX_ROWS]
        sheet = wb.create_sheet(sheet_name(c["title"], taken))
        _write_table(sheet, t)
        _add_chart(sheet, c, len(t["rows"]))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---- PDF ----------------------------------------------------------------------------------------------
class _TooLong(Exception):
    pass


def _esc(text: Any) -> str:
    """Text for a reportlab Paragraph, which reads a small XML: escape it, then turn **bold** into <b>."""
    s = _CONTROL.sub("", "" if text is None else str(text))
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return _BOLD.sub(r"<b>\1</b>", s).replace("`", "")


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return "" if v is None else str(v)


def _pdf_table(t: dict[str, Any], style: ParagraphStyle, width: float, row_budget: int) -> list[Any]:
    cols = max(len(t["header"]), 1)
    head = ParagraphStyle("th", parent=style, fontName="Helvetica-Bold")
    data = [[Paragraph(_esc(h), head) for h in t["header"]]]
    for row in t["rows"][:row_budget]:
        data.append([Paragraph(_esc(_fmt(v) if not isinstance(v, str) else v), style) for v in row[:cols]])
    table = Table(data, colWidths=[width / cols] * cols, repeatRows=1)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8efe8")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out: list[Any] = [table]
    if len(t["rows"]) > row_budget:
        out.append(Paragraph(_esc(f"Only the first {row_budget} of {len(t['rows'])} rows are shown."), style))
    elif t["note"]:
        out.append(Paragraph(_esc(t["note"]), style))
    return out


def _pdf_story(title: str, elements: list[dict[str, Any]], tables: list[dict[str, Any]], width: float,
               row_budget: int) -> list[Any]:
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=9, leading=12)
    story: list[Any] = [Paragraph(_esc(title), ss["Title"]), Spacer(1, 4 * mm)]
    for el in elements:
        if el["kind"] == "heading":
            story.append(Paragraph(_esc(el["text"]), ss["Heading2" if el["level"] > 1 else "Heading1"]))
        elif el["kind"] == "bullet":
            story.append(Paragraph(_esc(el["text"]), body, bulletText="•"))
        elif el["kind"] == "table":
            story += _pdf_table({"header": el["header"], "rows": el["rows"], "note": ""}, body, width, row_budget)
            story.append(Spacer(1, 3 * mm))
        else:
            story.append(Paragraph(_esc(el["text"]), body))
    for t in tables:
        story += [Spacer(1, 4 * mm), Paragraph(_esc(t["title"]), ss["Heading2"])]
        story += _pdf_table(t, body, width, row_budget)
    return story


def build_pdf(answer: str, blocks: list[dict[str, Any]] | None = None, title: str = "") -> bytes:
    elements = parse_markdown(answer)
    tables = _tables(blocks) + [_chart_table(c) for c in _charts(blocks)]
    if not elements and not tables:
        raise ExportError("There is nothing to export in this message.")
    heading = next((e["text"] for e in elements if e["kind"] == "heading"), "")
    title = _plain(title or heading or "Answer")[:120]
    page = landscape(A4) if any(len(t["header"]) > 6 for t in tables) or any(
        e["kind"] == "table" and len(e["header"]) > 6 for e in elements) else A4
    margin = 15 * mm
    budget = PDF_START_ROWS
    while True:
        counter = {"pages": 0}

        def on_page(canvas: Any, doc: Any) -> None:
            counter["pages"] += 1
            if counter["pages"] > MAX_PDF_PAGES:
                raise _TooLong

        out = io.BytesIO()
        doc = SimpleDocTemplate(out, pagesize=page, leftMargin=margin, rightMargin=margin, topMargin=margin,
                                bottomMargin=margin, title=title, author="", pageCompression=0)
        try:
            doc.build(_pdf_story(title, elements, tables, page[0] - 2 * margin, budget), onFirstPage=on_page,
                      onLaterPages=on_page)
            return out.getvalue()
        except _TooLong:
            if budget <= 5:  # the text alone is too long: keep the first pages
                raise ExportError("This answer is too long to export as a PDF.")
            budget //= 2

"""Export of an answer: build the files, read them back, and the route (owner only, safe name, 503 without a database)."""
import asyncio
import io
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.files import export as ex
from app.history import NullHistory, create_history
from app.routes import export as export_routes
from app.session.context import UserContext

ANSWER = """# Sales summary

You sold **120 orders** this month.

- Top dealer: Green Agro
- Overdue: 4

| Dealer | Orders |
|---|---|
| Green Agro | 40 |
| =HYPERLINK("http://evil") | 3 |
"""

TABLE = {"type": "table", "title": "Orders by dealer", "columns": [{"key": "dealer", "label": "Dealer", "kind": "text"},
                                                                    {"key": "amount", "label": "Amount", "kind": "money"}],
         "rows": [{"dealer": "Green Agro", "amount": 125000.5}, {"dealer": "+91 trick", "amount": -5}],
         "total_rows": 2, "truncated": False}
CHART = {"type": "chart", "kind": "bar", "title": "Sales by month", "labels": ["Oct", "Nov"],
         "series": [{"name": "Sales", "values": [100, 80]}], "unit": "INR"}


def sheet_rows(data: bytes, name: str):
    return [list(r) for r in load_workbook(io.BytesIO(data))[name].iter_rows(values_only=True)]


# ---- the markdown subset ----
def test_markdown_parts():
    parts = ex.parse_markdown(ANSWER)
    assert [p["kind"] for p in parts] == ["heading", "para", "bullet", "bullet", "table"]
    assert parts[4]["header"] == ["Dealer", "Orders"] and parts[4]["rows"][0] == ["Green Agro", "40"]


# ---- XLSX ----
def test_xlsx_round_trip_with_tables_and_a_chart():
    data = ex.build_xlsx(ANSWER, [TABLE, CHART])
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Answer", "Table 1", "Orders by dealer", "Sales by month"]
    answer = [r[0] for r in sheet_rows(data, "Answer")]
    assert answer[0] == "Sales summary" and "You sold 120 orders this month." in answer and "• Top dealer: Green Agro" in answer
    assert sheet_rows(data, "Orders by dealer")[:2] == [["Dealer", "Amount"], ["Green Agro", 125000.5]]
    assert sheet_rows(data, "Sales by month") == [["Label", "Sales (INR)"], ["Oct", 100], ["Nov", 80]]
    assert len(wb["Sales by month"]._charts) == 1


def test_no_cell_can_start_a_formula():
    data = ex.build_xlsx(ANSWER, [TABLE])
    wb = load_workbook(io.BytesIO(data))
    assert sheet_rows(data, "Table 1")[2][0] == "'=HYPERLINK(\"http://evil\")"
    assert sheet_rows(data, "Orders by dealer")[2] == ["'+91 trick", -5]  # numbers stay numbers
    for ws in wb:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (ws.title, c.coordinate)
    for bad in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"):
        assert ex.safe_cell(bad) == "'" + bad
    assert ex.safe_cell("plain") == "plain" and ex.safe_cell(None) == "" and ex.safe_cell(7) == 7


def test_sheet_names_are_clean_unique_and_short():
    taken: set[str] = set()
    names = [ex.sheet_name(n, taken) for n in ("Sales: Q1/Q2 [draft]?", "sales: q1/q2 [draft]?", "x" * 80, "x" * 80, "", "'")]
    assert all(1 <= len(n) <= 31 for n in names) and len({n.lower() for n in names}) == len(names)
    assert not any(ch in n for n in names for ch in "[]:*?/\\")


def test_row_cap_per_sheet():
    big = {"type": "table", "title": "Big", "columns": [{"key": "n", "label": "N"}], "rows": [{"n": i} for i in range(ex.MAX_ROWS + 50)]}
    rows = sheet_rows(ex.build_xlsx("x", [big]), "Big")
    assert len(rows) == 1 + ex.MAX_ROWS + 1 and rows[-1][0].startswith("Only the first 5000 of 5050")


def test_odd_blocks_are_skipped_and_empty_input_is_refused():
    odd = [None, {"type": "chart", "labels": [], "series": []}, {"type": "unknown"}, {"type": "table"}]
    assert load_workbook(io.BytesIO(ex.build_xlsx("hello", odd))).sheetnames[0] == "Answer"
    with pytest.raises(ex.ExportError):
        ex.build_xlsx("", [])
    with pytest.raises(ex.ExportError):
        ex.build_pdf("   ", None)


# ---- PDF ----
def test_pdf_starts_with_the_header_and_holds_the_title_and_table_text():
    data = ex.build_pdf(ANSWER, [TABLE, CHART])
    assert data.startswith(b"%PDF")
    assert b"Sales summary" in data and b"Orders by dealer" in data and b"Green Agro" in data
    assert b"Sales by month" in data and b"INR" in data  # the chart as its data table


def test_pdf_escapes_markup_in_text():
    data = ex.build_pdf("# T\n\n<b>unclosed & <script>", None)
    assert data.startswith(b"%PDF") and b"unclosed" in data


def test_pdf_page_cap():
    big = {"type": "table", "title": "Big", "columns": [{"key": "n", "label": "N"}, {"key": "t", "label": "Text"}],
           "rows": [{"n": i, "t": "word " * 30} for i in range(3000)]}
    data = ex.build_pdf("# Many rows", [big])
    assert data.count(b"/Type /Page\n") <= ex.MAX_PDF_PAGES and b"Only the first" in data


# ---- the route ----
_db = {"url": ""}


@pytest.fixture
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'export.db').as_posix()}"
        yield


def make_app(history):
    async def current_context(authorization: str | None = Header(default=None)):
        user = (authorization or "").removeprefix("Bearer ")
        return UserContext(token="t", user_id=user, org_id="o", org_type="PARTNER", allowed_modules=set())

    app = FastAPI()
    app.state.history = history
    app.include_router(export_routes.make_router(current_context))
    return app


def auth(user):
    return {"Authorization": f"Bearer {user}"}


def seed():
    async def go():
        h = await create_history(_db["url"])
        await h.record_turn(ctx=UserContext(token="t", user_id="u1", org_id="o", org_type="PARTNER", allowed_modules=set()),
                            session_id="s1", question="sales?", answer=ANSWER, sources=None, files=0, duration_ms=1,
                            blocks=[TABLE, CHART])
        return h
    return asyncio.run(go())


def test_route_returns_a_download_with_a_generated_name(database):
    h = seed()
    with TestClient(make_app(h)) as c:
        r = c.post("/export", json={"session_id": "s1", "message_index": 1, "format": "xlsx"}, headers=auth("u1"))
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
        assert r.headers["content-disposition"].startswith('attachment; filename="answer-20') and \
            r.headers["content-disposition"].endswith('.xlsx"')
        assert "Orders by dealer" in load_workbook(io.BytesIO(r.content)).sheetnames
        p = c.post("/export", json={"session_id": "s1", "message_index": 1, "format": "pdf"}, headers=auth("u1"))
        assert p.status_code == 200 and p.content.startswith(b"%PDF") and p.headers["content-disposition"].endswith('.pdf"')
    asyncio.run(h.close())


def test_route_is_owner_only_and_validates(database):
    h = seed()
    with TestClient(make_app(h)) as c:
        ok = {"session_id": "s1", "message_index": 1, "format": "xlsx"}
        assert c.post("/export", json=ok, headers=auth("u2")).status_code == 404  # someone else's chat
        assert c.post("/export", json={**ok, "session_id": "nope"}, headers=auth("u1")).status_code == 404
        assert c.post("/export", json={**ok, "message_index": 9}, headers=auth("u1")).status_code == 404
        assert c.post("/export", json={**ok, "message_index": 0}, headers=auth("u1")).status_code == 400  # the question
        for bad in ({**ok, "format": "docx"}, {**ok, "message_index": -1}, {**ok, "session_id": ""}, {"format": "pdf"}):
            assert c.post("/export", json=bad, headers=auth("u1")).status_code == 422
    asyncio.run(h.close())


def test_route_answers_503_when_history_is_off():
    with TestClient(make_app(NullHistory())) as c:
        r = c.post("/export", json={"session_id": "s1", "message_index": 1, "format": "pdf"}, headers=auth("u1"))
        assert r.status_code == 503

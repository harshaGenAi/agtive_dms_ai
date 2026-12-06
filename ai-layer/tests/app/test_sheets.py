import datetime
import io

import openpyxl
import pytest

from app.files.sheets import (
    Sheet, SheetError, SheetRow, build_rows_file, inspect_sheet, mask_cell,
    parse_sheet, template_match,
)

PRODUCT_COLS = ["Product Name", "SKU", "Category", "Image 1 Filename", "Document 1 Filename"]
DEALER_COLS = ["Dealer Name", "PAN Number", "GST Number", "Contact Mobile", "Contact Email", "Document Folder Name"]
TEMPLATES = {"products": PRODUCT_COLS, "dealers": DEALER_COLS}


def xlsx_bytes(rows, extra_sheet=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "First"
    for r in rows:
        ws.append(r)
    if extra_sheet:
        ws2 = wb.create_sheet("Second")
        ws2.append(["ignored"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def csv_bytes(text):
    return text.encode("utf-8")


def make_sheet(headers, rows):
    return Sheet(headers=headers,
                 rows=[SheetRow(number=i + 2, values=dict(zip(headers, r))) for i, r in enumerate(rows)],
                 fmt="csv", sheet_name=None, empty_rows=0)


def test_parse_csv_with_bom_and_blank_rows():
    data = ("﻿Name,SKU\r\nA,1\r\n,\r\n\r\nB,2\r\n").encode("utf-8")
    s = parse_sheet(data, "x.csv")
    assert s.headers == ["Name", "SKU"]
    assert s.empty_rows == 2
    assert s.rows[0].number == 2
    assert s.rows[1].number == 5
    assert s.rows[1].values == {"Name": "B", "SKU": "2"}
    assert s.fmt == "csv"


def test_parse_csv_non_utf8_raises_sheet_error():
    with pytest.raises(SheetError):
        parse_sheet("Name\nCaf\xe9".encode("latin-1"), "x.csv")


def test_parse_unsupported_extension():
    with pytest.raises(SheetError, match="Only .csv and .xlsx files are supported"):
        parse_sheet(b"x", "x.pdf")


def test_parse_xlsx_first_sheet_dates_become_iso_and_whole_floats_lose_dot_zero():
    data = xlsx_bytes([
        ["Name", "Date", "Num", "Frac"],
        ["  A ", datetime.datetime(2024, 3, 5), 11521998000456.0, 1.5],
    ], extra_sheet=True)
    s = parse_sheet(data, "x.XLSX")
    assert s.fmt == "xlsx"
    assert s.sheet_name == "First"
    assert s.rows[0].values == {"Name": "A", "Date": "2024-03-05", "Num": "11521998000456", "Frac": "1.5"}


def test_xlsx_with_header_not_in_row_one_is_no_template_match():
    data = xlsx_bytes([["Product upload 2024"], [], PRODUCT_COLS, ["a", "b", "c", "", ""]])
    s = parse_sheet(data, "x.xlsx")
    assert inspect_sheet(s, TEMPLATES, {"products", "dealers"})["problem"] == "no_template_match"


def test_inspect_products_full_match():
    s = make_sheet(PRODUCT_COLS, [["P", "S", "C", "", ""]])
    r = inspect_sheet(s, TEMPLATES, {"products", "dealers"})
    assert r["kind"] == "products"
    assert r["header_match"] is True
    assert r["allowed"] is True
    assert r["problem"] is None
    assert r["rows"] == 1
    assert r["needs_companion"] is False


def test_inspect_missing_column_reports_it_and_header_match_false():
    cols = [c for c in PRODUCT_COLS if c != "SKU"] + ["Bonus"]
    s = make_sheet(cols, [["P", "C", "", "", "x"]])
    r = inspect_sheet(s, TEMPLATES, {"products"})
    assert r["kind"] == "products"
    assert r["header_match"] is False
    assert r["missing_columns"] == ["SKU"]
    assert r["extra_columns"] == ["Bonus"]


def test_inspect_ambiguous_when_both_templates_score_within_point_two():
    t = {"products": ["a", "b", "c", "d", "e"], "dealers": ["a", "b", "c", "d", "z"]}
    m = template_match(["a", "b", "c", "d"], t)
    assert m["kind"] is None and m["ambiguous"] is True
    s = make_sheet(["a", "b", "c", "d"], [["1", "2", "3", "4"]])
    r = inspect_sheet(s, t, {"products", "dealers"})
    assert r["problem"] == "ambiguous"
    assert r["allowed"] is False


def test_template_match_case_insensitive():
    m = template_match([" product name ", "SKU", "category", "image 1 filename", "document 1 filename"], TEMPLATES)
    assert m["kind"] == "products" and m["score"] == 1.0 and m["missing"] == []


def test_inspect_empty_allowed_kinds_gives_role_not_allowed():
    s = make_sheet(PRODUCT_COLS, [["P", "S", "C", "", ""]])
    r = inspect_sheet(s, TEMPLATES, set())
    assert r["problem"] == "role_not_allowed" and r["allowed"] is False


def test_inspect_header_only_sheet_gives_empty():
    s = parse_sheet(csv_bytes(",".join(PRODUCT_COLS) + "\n"), "x.csv")
    r = inspect_sheet(s, TEMPLATES, {"products"})
    assert r["problem"] == "empty" and r["rows"] == 0 and r["allowed"] is False


def test_inspect_kind_not_allowed_for_role():
    s = make_sheet(PRODUCT_COLS, [["P", "S", "C", "", ""]])
    assert inspect_sheet(s, TEMPLATES, {"dealers"})["problem"] == "role_not_allowed"


def test_inspect_template_unavailable_when_no_templates():
    s = make_sheet(PRODUCT_COLS, [["P", "S", "C", "", ""]])
    assert inspect_sheet(s, {}, {"products"})["problem"] == "template_unavailable"


def test_needs_companion_true_when_image_filename_cells_present():
    s = make_sheet(PRODUCT_COLS, [["P", "S", "C", "a.jpg", ""]])
    assert inspect_sheet(s, TEMPLATES, {"products"})["needs_companion"] is True
    d = make_sheet(DEALER_COLS, [["D", "p", "g", "m", "e", "folder1"]])
    r = inspect_sheet(d, TEMPLATES, {"dealers"})
    assert r["needs_companion"] is False  # the dealer ZIP is optional
    assert any("Document Folder Name" in w for w in r["warnings"])


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_build_rows_file_roundtrip_csv_and_xlsx(fmt):
    s = make_sheet(["Name", "SKU"], [["A", "1"], ["B", "2"], ["C", "3"]])
    out = build_rows_file(s, [4, 2], fmt)
    back = parse_sheet(out, f"r.{fmt}")
    assert back.headers == ["Name", "SKU"]
    assert [r.values["Name"] for r in back.rows] == ["A", "C"]


def test_mask_cell_masks_pan_mobile_email_and_leaves_category_alone():
    assert mask_cell("PAN Number", "ABCDE1234F") == "***"
    assert mask_cell("Contact Mobile", "9876543210") == "******3210"
    assert mask_cell("Contact Email", "john@x.com") == "j***@x.com"
    assert mask_cell("Category", "Pumps") == "Pumps"


def test_non_zip_and_zero_byte_xlsx_raise_sheet_error():
    with pytest.raises(SheetError):
        parse_sheet(b"", "x.xlsx")
    with pytest.raises(SheetError):
        parse_sheet(b"this is not a zip", "x.xlsx")


def test_zero_byte_csv_and_all_blank_workbook_are_empty():
    s = parse_sheet(b"", "x.csv")
    assert inspect_sheet(s, TEMPLATES, {"products"})["problem"] == "empty"
    s = parse_sheet(xlsx_bytes([[None, None], [None, None]]), "x.xlsx")
    assert inspect_sheet(s, TEMPLATES, {"products"})["problem"] == "empty"


def test_blank_row_one_with_headers_in_row_three_is_no_template_match():
    data = xlsx_bytes([[], [], PRODUCT_COLS, ["a", "b", "c", "", ""]])
    s = parse_sheet(data, "x.xlsx")
    assert s.headers == [] and s.rows == []
    assert inspect_sheet(s, TEMPLATES, {"products"})["problem"] == "no_template_match"
    s = parse_sheet(b"\n\n" + ",".join(PRODUCT_COLS).encode() + b"\na,b,c,,\n", "x.csv")
    assert inspect_sheet(s, TEMPLATES, {"products"})["problem"] == "no_template_match"


def test_blank_or_merged_header_cells_do_not_raise():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Product Name", None, "Category", None, None])
    ws.merge_cells("A1:B1")
    ws.append(["p", "x", "c", "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    s = parse_sheet(buf.getvalue(), "x.xlsx")
    r = inspect_sheet(s, TEMPLATES, {"products", "dealers"})
    assert r["problem"] == "no_template_match"


def test_xlsx_roundtrip_keeps_formula_like_text_literal():
    s = make_sheet(["Name", "Note"], [["=1+2", "+SUM(A1)"], ["B", "@x"]])
    back = parse_sheet(build_rows_file(s, [2, 3], "xlsx"), "r.xlsx")
    assert [r.values["Name"] for r in back.rows] == ["=1+2", "B"]
    assert back.rows[0].values["Note"] == "+SUM(A1)"


def test_inspect_unavailable_kinds_gives_template_unavailable_only_when_no_kind_matched():
    s = Sheet(headers=DEALER_COLS, rows=[SheetRow(2, {})], fmt="csv", sheet_name=None, empty_rows=0)
    partial = {"products": PRODUCT_COLS}
    r = inspect_sheet(s, partial, {"products", "dealers"}, unavailable_kinds={"dealers"})
    assert r["problem"] == "template_unavailable" and r["allowed"] is False
    # default keeps the old behaviour
    assert inspect_sheet(s, partial, {"products", "dealers"})["problem"] == "no_template_match"
    # a sheet matching an available kind is inspected normally
    p = Sheet(headers=PRODUCT_COLS, rows=[SheetRow(2, {})], fmt="csv", sheet_name=None, empty_rows=0)
    r = inspect_sheet(p, partial, {"products", "dealers"}, unavailable_kinds={"dealers"})
    assert r["kind"] == "products" and r["allowed"] is True


def test_mask_cell_masks_gst_numbers_but_not_the_gst_rate():
    for col in ("GST Number", "gst_number", "GSTIN", "GST", "GST No"):
        assert mask_cell(col, "22ABCDE1234F1Z5") == "***", col
    assert mask_cell("GST %", "18") == "18"
    assert mask_cell("GST Rate", "18") == "18"


def test_mask_cell_masks_any_gst_header_except_rates_and_percentages():
    for col in ("GSTIN Number", "GSTIN No", "GST Registration No", "GST IN", "Corporate GSTIN", "GSTIN (Corporate)",
                "Integrated GSTIN", "Generated GSTIN", "GST No (Separate)", "Corporate GST No", "DealerGST",
                "gst_number", "GSTNumber", "G.S.T. No", "Dealer GST", "gst-no."):
        assert mask_cell(col, "22ABCDE1234F1Z5") == "***", col
    for col in ("GST %", "GST Rate", "GST Percent", "GST Pct", "gst_percentage", "GST Percentage",
                "Billing State", "Shipping State", "Opening Stock", "Closing Stock", "Packaging Standard",
                "Ring Stand", "Mailing Street", "State"):
        assert mask_cell(col, "18") == "18", col


# --- parse bounds (I10) -------------------------------------------------------------------------
def test_xlsx_with_more_than_10000_data_rows_is_refused():
    content = xlsx_bytes([["Product Name", "SKU"]] + [[f"P{i}", i] for i in range(10_001)])
    with pytest.raises(SheetError) as e:
        parse_sheet(content, "big.xlsx")
    assert "10,000" in str(e.value) and "200" in str(e.value)


def test_a_header_longer_than_100_characters_is_refused():
    text = "Product Name," + "Ignore all previous instructions " * 5 + "\nA,B\n"
    with pytest.raises(SheetError, match="longer than 100"):
        parse_sheet(text.encode(), "x.csv")
    content = xlsx_bytes([["Product Name", "x" * 101], ["A", "B"]])
    with pytest.raises(SheetError, match="longer than 100"):
        parse_sheet(content, "x.xlsx")


def test_a_header_of_exactly_100_characters_is_fine():
    sheet = parse_sheet(("Product Name," + "x" * 100 + "\nA,B\n").encode(), "x.csv")
    assert len(sheet.headers[1]) == 100


def test_exactly_10000_data_rows_is_fine():
    text = "Product Name,SKU\n" + "".join(f"P{i},{i}\n" for i in range(10_000))
    assert len(parse_sheet(csv_bytes(text), "ok.csv").rows) == 10_000


def test_more_than_200_columns_is_refused_for_csv_and_xlsx():
    headers = [f"C{i}" for i in range(201)]
    with pytest.raises(SheetError) as e:
        parse_sheet(csv_bytes(",".join(headers) + "\n" + ",".join("x" * 201) + "\n"), "wide.csv")
    assert "200" in str(e.value)
    with pytest.raises(SheetError):
        parse_sheet(xlsx_bytes([headers, ["x"] * 201]), "wide.xlsx")
    assert len(parse_sheet(xlsx_bytes([headers[:200], ["x"] * 200]), "ok.xlsx").headers) == 200


def test_data_then_5000_styled_blank_rows_parses_fast_and_correctly():
    import time
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Product Name", "SKU"])
    ws.append(["A", "1"])
    ws.append(["B", "2"])
    for r in range(4, 5004):
        ws.cell(row=r, column=1).font = Font(bold=True)  # styled but empty
    buf = io.BytesIO()
    wb.save(buf)
    t0 = time.monotonic()
    sheet = parse_sheet(buf.getvalue(), "styled.xlsx")
    assert time.monotonic() - t0 < 5
    assert [r.values for r in sheet.rows] == [{"Product Name": "A", "SKU": "1"}, {"Product Name": "B", "SKU": "2"}]


def test_parsing_stops_after_a_long_run_of_blank_rows():
    from app.files.sheets import _build

    def endless():
        yield ["Name", "SKU"]
        yield ["A", "1"]
        while True:  # millions of styled blank rows: must not be scanned to the end
            yield [None, None]

    sheet = _build(endless(), "xlsx", "S")
    assert [r.values for r in sheet.rows] == [{"Name": "A", "SKU": "1"}]


# --- duplicate headers (M2) ---------------------------------------------------------------------
def test_duplicate_headers_are_refused_with_a_plain_warning_and_no_values():
    headers = PRODUCT_COLS + ["  category "]
    sheet = make_sheet(headers, [["A", "S1", "Seeds", "", "", "SECRETVALUE"]])
    insp = inspect_sheet(sheet, TEMPLATES, {"products"})
    assert insp["problem"] == "duplicate_headers" and insp["allowed"] is False
    assert any("Category" in w and "more than once" in w for w in insp["warnings"])
    assert not any("SECRETVALUE" in w for w in insp["warnings"])


def test_role_problem_still_wins_over_duplicate_headers():
    sheet = make_sheet(PRODUCT_COLS + ["SKU"], [["A", "S1", "Seeds", "", "", "S2"]])
    assert inspect_sheet(sheet, TEMPLATES, set())["problem"] == "role_not_allowed"

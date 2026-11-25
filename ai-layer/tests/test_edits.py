import csv
import io

import openpyxl
import pytest

from app import edits as ed
from app.config import settings
from app.sheets import parse_sheet

PRODUCT_HEADERS = ["Product Name", "Category", "Sub-Category", "Brand", "UOM", "MRP", "Remarks"]
VALID = {
    "category": ["Urea 46%", "Seeds"],
    "subcategory": ["Hybrid"],
    "child_category": [],
    "brand": ["Acme"],
    "uom": ["Kg"],
}


def _csv(headers, rows) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _xlsx(headers, rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _products_sheet():
    rows = [["Wheat Seed", "urea 46", "Hybrid", "Acme", "Kg", "100", "  note "]]
    return parse_sheet(_csv(PRODUCT_HEADERS, rows), "p.csv")


def _one(kind, sheet, column, new, valid=VALID, row=2):
    acc, rej = ed.validate_edits(kind, sheet, [{"row": row, "column": column, "new": new}], valid)
    return acc, rej


def test_category_edit_to_known_name_is_accepted_and_canonicalised():
    acc, rej = _one("products", _products_sheet(), "Category", "urea 46%")
    assert rej == []
    assert len(acc) == 1
    assert acc[0].new == "Urea 46%"
    assert acc[0].old == "urea 46"
    assert acc[0].row == 2 and acc[0].column == "Category"


def test_category_edit_to_unknown_name_is_rejected():
    acc, rej = _one("products", _products_sheet(), "Category", "Fertilizers X")
    assert acc == []
    assert rej[0]["row"] == 2 and rej[0]["column"] == "Category" and rej[0]["reason"]


@pytest.mark.parametrize(
    "col",
    ["MRP", "Ceiling Price", "GST %", "PAN Number", "Fertilizer License Expiry Date",
     "Product Name", "Contact Mobile"],
)
def test_price_mrp_gst_pan_date_and_name_edits_are_always_rejected(col):
    sheet = parse_sheet(_csv([col], [["abc"]]), "x.csv")
    # even a whitespace/case-only change is rejected for a blocked column
    acc, rej = _one("products", sheet, col, " ABC ")
    assert acc == []
    assert "user" in rej[0]["reason"]
    acc, rej = _one("products", sheet, col, "999")
    assert acc == [] and len(rej) == 1


def test_whitespace_or_case_only_change_on_free_text_column_is_accepted():
    acc, rej = _one("products", _products_sheet(), "Remarks", "NOTE")
    assert rej == []
    assert acc[0].new == "NOTE"


def test_real_value_change_on_free_text_column_is_rejected():
    acc, rej = _one("products", _products_sheet(), "Remarks", "something else")
    assert acc == [] and len(rej) == 1


def test_network_type_must_be_one_of_the_fixed_choices():
    sheet = parse_sheet(_csv(["Network Type"], [["dealer"]]), "d.csv")
    acc, rej = _one("dealers", sheet, "Network Type", "Retailer", valid={})
    assert len(acc) == 1 and rej == []
    acc, rej = _one("dealers", sheet, "Network Type", "Wholesaler", valid={})
    assert acc == [] and len(rej) == 1


def test_more_than_max_edits_are_rejected_beyond_the_cap(monkeypatch):
    monkeypatch.setattr(settings, "MAX_EDITS_PER_PROPOSAL", 3)
    rows = [["x", f"cat{i}"] for i in range(6)]
    sheet = parse_sheet(_csv(["Product Name", "Remarks"], rows), "c.csv")
    items = [{"row": i + 2, "column": "Remarks", "new": f"CAT{i}"} for i in range(6)]
    acc, rej = ed.validate_edits("products", sheet, items, {})
    assert len(acc) == 3
    assert len(rej) == 3


def test_edit_for_missing_row_or_column_is_rejected():
    sheet = _products_sheet()
    acc, rej = ed.validate_edits(
        "products",
        sheet,
        [
            {"row": 99, "column": "Category", "new": "Seeds"},
            {"row": 2, "column": "Nope", "new": "Seeds"},
            {"row": "x", "column": "Category", "new": "Seeds"},
            {"row": 2, "column": "Category", "new": "urea 46"},  # unchanged
        ],
        VALID,
    )
    assert acc == [] and len(rej) == 4


@pytest.mark.parametrize(
    "col", ["Brand", "Sub-Category", "UOM", "Child-Category", "Category", "Status", "Package Size"]
)
def test_ambiguous_product_headers_are_not_falsely_blocked(col):
    assert not ed.is_blocked(col, "products")


def test_network_type_is_not_blocked_for_dealers():
    assert not ed.is_blocked("Network Type", "dealers")


@pytest.mark.parametrize(
    "col", ["Parent Dealer ID", "Product Name", "Dealer ID", "IFSC Code", "Bank Account No", "Email"]
)
def test_identity_like_headers_are_blocked(col):
    assert ed.is_blocked(col, "dealers")


def test_free_text_header_with_pan_inside_word_is_not_blocked():
    assert not ed.is_blocked("Company Notes", "dealers")
    assert not ed.is_blocked("Status", "dealers")


def test_lookup_column_wins_over_blocked_pattern(monkeypatch):
    monkeypatch.setitem(ed.LOOKUP_COLUMNS["products"], "Brand ID", "brand")
    assert not ed.is_blocked("Brand ID", "products")


def test_apply_edits_roundtrip_csv_and_xlsx_changes_only_the_edited_cells():
    headers = ["Product Name", "Category", "MRP", "Code"]
    rows = [["A", "urea 46", "100", "=1+1"], ["B", "seeds", "200", "007"]]
    edits = [ed.Edit(row=2, column="Category", old="urea 46", new="Urea 46%", reason="lookup"),
             ed.Edit(row=3, column="Code", old="007", new="=SUM(A1)", reason="x")]

    out = ed.apply_edits(_csv(headers, rows), "f.csv", edits)
    got = list(csv.reader(io.StringIO(out.decode("utf-8"), newline="")))
    assert got[0] == headers
    assert got[1] == ["A", "Urea 46%", "100", "=1+1"]
    assert got[2] == ["B", "seeds", "200", "=SUM(A1)"]

    out = ed.apply_edits(_xlsx(headers, [["A", "urea 46", 100, "x"], ["B", "seeds", 200, "007"]]),
                         "f.xlsx", edits)
    ws = openpyxl.load_workbook(io.BytesIO(out)).active
    assert [c.value for c in ws[1]] == headers
    assert [c.value for c in ws[2]] == ["A", "Urea 46%", 100, "x"]  # untouched numeric stays numeric
    assert ws["D3"].value == "=SUM(A1)"
    assert ws["D3"].data_type == "s"  # literal text, never a formula
    assert [c.value for c in ws[3]][:3] == ["B", "seeds", 200]

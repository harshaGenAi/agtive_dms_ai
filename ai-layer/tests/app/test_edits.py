import csv
import io

import openpyxl
import pytest

from app.files import edits as ed
from app.core.config import settings
from app.files.sheets import parse_sheet

PRODUCT_HEADERS = ["Product Name", "Category", "Sub-Category", "Brand", "UOM", "MRP", "Storage Guidelines"]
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
    acc, rej = _one("products", _products_sheet(), "Storage Guidelines", "NOTE")
    assert rej == []
    assert acc[0].new == "NOTE"


def test_real_value_change_on_free_text_column_is_rejected():
    acc, rej = _one("products", _products_sheet(), "Storage Guidelines", "something else")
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
    sheet = parse_sheet(_csv(["Product Name", "Crops"], rows), "c.csv")
    items = [{"row": i + 2, "column": "Crops", "new": f"CAT{i}"} for i in range(6)]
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


# --- review fixes -----------------------------------------------------------
# Copied from dms_backend-UAT/services/partner_service/product_service.py
# BULK_UPLOAD_TEMPLATE_COLUMNS (read-only source; 5 image, 3 document, 2 season slots).
REAL_PRODUCT_HEADERS = (
    ["Product Name", "Category", "Sub-Category", "Child-Category", "Brand",
     "MRP", "Ceiling Price", "DSP", "GST %", "UOM", "Status",
     "Product Type", "Item Form", "Marketing Company", "Crops", "Package Size",
     "Short Description", "Long Description", "Problem Statement", "Primary Benefits",
     "Storage Guidelines", "Region-Specific Suitability", "Limitations / Warnings",
     "Compatibility", "Method of Application", "Stage of Application", "Dosage",
     "Pests/Diseases", "Regulatory Approvals", "Product Video Links"]
    + [f"Image {i} Filename" for i in range(1, 6)]
    + [f"Document {i} Filename" for i in range(1, 4)]
    + [h for n in (1, 2) for h in (
        f"Season {n} ID", f"Season {n} Price", f"Season {n} Start Date", f"Season {n} End Date",
        f"Season {n} Festival", f"Season {n} States (comma-separated)")]
)
# Copied from dms_backend-UAT/bulk_upload_templates/dealer_bulk_upload_template.csv (header row).
REAL_DEALER_HEADERS = (
    "Partner ID,Organization Name,Document Folder Name,Network Type,Parent Dealer ID,Contact Mobile,"
    "Contact Name,Contact Email,Dealer Type,Territory ID,Address Line 1,Address Line 2,City,State,"
    "Postal Code,Country,Constitution,Dealership Reg Number,Retail Account Number,mFMS ID (R),"
    "Wholesale Account Number,mFMS ID (W),PAN Number,Aadhar Number,GST Number,Fertilizer License Number,"
    "Fertilizer License Holder,Fertilizer License Issue Date,Fertilizer License Expiry Date,"
    "Pesticide License Number,Pesticide License Holder,Pesticide License Issue Date,"
    "Pesticide License Expiry Date,Shop/Trade License Number,Shop/Trade License Holder,"
    "Shop/Trade License Issue Date,Shop/Trade License Expiry Date,Any Other Info,Persons Names,"
    "Year of Establishment,Lines of Business,Urea (MT),DAP (MT),Complex Fertilizer (MT),MOP (MT),"
    "WSF (MT),MN (MT),SCP (MT),Other Fertilizer Name,Other Fertilizer Qty (MT),Pesticides Value,"
    "Seeds Value,Implements Value,Other Agri-Input Name,Other Agri-Input Value,Branch Names,"
    "Godown Names,Servicing Godown Names,Investment Fertilizers (Lakhs),Investment Others (Lakhs),"
    "Value of Assets (Lakhs),Bank Facility Names,Bank Facility Types,"
    "Bank Facility Sanctioned Limits (Lakhs),Bank Facility Account Numbers,Bank Facility IFSC Codes,"
    "Credit Limit Company Names,Recommended Credit Limit,Approved Credit Limit,Credit Period,"
    "Credit Score,Risk Level,Income Tax Last Assessment Year,Declaration Mandal,Declaration District,"
    "Declaration State,Declaration Date,Deposit Mode,Deposit Date,Deposit Amount (₹),Deposit Bank,"
    "TSM Name,TSM Date,TSM Territory,TSM Cluster,ZM Endorsement,DSH Endorsement,MHO Endorsement,"
    "SD Receipt Number,Location Code,Processed Date"
).split(",")


def _autoeditable(kind, headers):
    """Headers on which a case-only change would be accepted."""
    out = []
    for h in headers:
        sheet = parse_sheet(_csv([h], [["abc"]]), "x.csv")
        acc, _ = ed.validate_edits(kind, sheet, [{"row": 2, "column": h, "new": "ABC"}], VALID)
        if acc:
            out.append(h)
    return out


def test_real_template_headers_only_allow_listed_columns_are_auto_editable():
    # lookup columns drop out here because a case-only "ABC" is not a canonical valid name
    assert set(_autoeditable("products", REAL_PRODUCT_HEADERS)) == set(ed.FREE_TEXT_COLUMNS["products"])
    assert set(_autoeditable("dealers", REAL_DEALER_HEADERS)) == set(ed.FREE_TEXT_COLUMNS["dealers"])
    assert set(ed.FREE_TEXT_COLUMNS["products"]) <= set(REAL_PRODUCT_HEADERS)
    assert set(ed.FREE_TEXT_COLUMNS["dealers"]) <= set(REAL_DEALER_HEADERS)


@pytest.mark.parametrize("col", ["M.R.P", "ＭＲＰ", "M​RP", "M_R_P", "Rate", "Amount",
                                 "Cost", "Discount", "Tax", "Pincode", "Phone", "UID", "Unknown Extra"])
def test_variant_and_extra_headers_are_not_auto_editable(col):
    assert _autoeditable("products", [col]) == []


@pytest.mark.parametrize("col", ["M.R.P", "ＭＲＰ", "M​RP", "Rate", "Pincode", "UID"])
def test_variant_headers_are_blocked_by_pattern(col):
    assert ed.is_blocked(col, "products")


@pytest.mark.parametrize("col", [
    "Dealership Reg Number", "SD Receipt Number", "Location Code", "Postal Code",
    "Recommended Credit Limit", "Approved Credit Limit", "Credit Period", "Credit Score", "Risk Level",
    "Deposit Amount (₹)", "Bank Facility Sanctioned Limits (Lakhs)", "Value of Assets (Lakhs)",
    "Pesticides Value", "Year of Establishment", "Income Tax Last Assessment Year", "Deposit Bank",
    "Bank Facility Types", "Fertilizer License Holder",
])
def test_named_business_critical_dealer_columns_are_blocked(col):
    assert ed.is_blocked(col, "dealers")
    assert _autoeditable("dealers", [col]) == []


def test_free_text_allow_list_columns_are_not_blocked_by_pattern():
    for kind, cols in ed.FREE_TEXT_COLUMNS.items():
        for c in cols:
            assert not ed.is_blocked(c, kind), c


def test_duplicate_header_edit_is_rejected_by_validate_edits():
    sheet = parse_sheet(_csv(["Crops", "Crops"], [["a", "b"]]), "d.csv")
    acc, rej = ed.validate_edits("products", sheet, [{"row": 2, "column": "Crops", "new": "B"}], {})
    assert acc == []
    assert "more than once" in rej[0]["reason"]


def test_canonical_equal_lookup_edit_is_rejected():
    sheet = parse_sheet(_csv(["Category"], [["Urea 46%"]]), "d.csv")
    acc, rej = ed.validate_edits("products", sheet, [{"row": 2, "column": "Category", "new": "urea 46%"}], VALID)
    assert acc == [] and len(rej) == 1


def test_a_guess_at_a_protected_value_does_not_say_whether_it_is_right():
    """The same rejection whether or not the guess equals the real PAN, so it cannot be probed one guess at a time."""
    sheet = parse_sheet(_csv(["Organization Name", "PAN"], [["Acme", "ABCDE1234F"]]), "d.csv")
    right = ed.validate_edits("dealers", sheet, [{"row": 2, "column": "PAN", "new": "ABCDE1234F"}], {})[1]
    wrong = ed.validate_edits("dealers", sheet, [{"row": 2, "column": "PAN", "new": "ZZZZZ9999Z"}], {})[1]
    assert right[0]["reason"] == wrong[0]["reason"] == ed.BLOCKED_REASON


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_apply_edits_raises_for_missing_row_or_column(fmt):
    data = _csv(["A", "B"], [["x", "y"]]) if fmt == "csv" else _xlsx(["A", "B"], [["x", "y"]])
    name = "f." + fmt
    with pytest.raises(ValueError):
        ed.apply_edits(data, name, [ed.Edit(row=2, column="Nope", old="x", new="X", reason="r")])
    with pytest.raises(ValueError):
        ed.apply_edits(data, name, [ed.Edit(row=9, column="A", old="x", new="X", reason="r")])


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_apply_edits_raises_for_duplicate_header(fmt):
    data = _csv(["A", "A"], [["x", "y"]]) if fmt == "csv" else _xlsx(["A", "A"], [["x", "y"]])
    with pytest.raises(ValueError):
        ed.apply_edits(data, "f." + fmt, [ed.Edit(row=2, column="A", old="x", new="X", reason="r")])


def test_apply_edits_rejects_unknown_file_type():
    with pytest.raises(ValueError):
        ed.apply_edits(b"", "f.txt", [])


def test_apply_edits_csv_header_with_surrounding_whitespace_still_edits():
    data = _csv([" Crops ", "B"], [["a", "b"]])
    sheet = parse_sheet(data, "f.csv")
    acc, rej = ed.validate_edits("products", sheet, [{"row": 2, "column": "Crops", "new": "A"}], {})
    assert len(acc) == 1 and rej == []
    out = ed.apply_edits(data, "f.csv", acc)
    assert list(csv.reader(io.StringIO(out.decode(), newline="")))[1] == ["A", "b"]

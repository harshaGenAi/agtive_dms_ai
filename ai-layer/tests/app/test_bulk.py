"""Bulk upload result parser, plain-language error explanations and lookup values."""
import asyncio

import httpx
import pytest

from app.files.bulk import LOOKUP_PATHS, BulkOutcome, RowError, explain, parse_outcome, scrub, valid_values
from app.session.context import UserContext

CTX = UserContext(token="user-token-123", org_id="o1", org_type="PARTNER")
GENERIC = "The system rejected this row:"


def run(coro):
    return asyncio.run(coro)


def test_explain_category_not_found_quotes_the_value_and_names_the_lookup():
    explanation, hint, lookup = explain("products", "Category 'Urea' not found")
    assert lookup == "category"
    assert "Urea" in explanation
    assert hint


KNOWN = [
    ("products", "Product Name is required", None),
    ("products", "Product Name 'Neem Oil' already exists", None),
    ("products", "Category 'Urea' not found", "category"),
    ("products", "Sub-Category 'Foo' not found", "subcategory"),
    ("products", "Child-Category 'Bar' not found", "child_category"),
    ("products", "Child-Category 'Bar' is ambiguous — add the Sub-Category column to disambiguate", None),
    ("products", "Brand 'Acme' not found or not mapped to this partner", "brand"),
    ("products", "UOM 'Bag' not found", "uom"),
    ("products", "Ceiling Price is required", None),
    ("products", "Region-Specific Suitability 'Moon' is invalid — must be one of: North, South", None),
    ("products", "Invalid data: bad value", None),
    ("products", "Selling price/DSP (₹200.00) cannot be greater than MRP (₹100.00).", None),
    ("products", "Ceiling price (₹200.00) cannot be greater than MRP (₹100.00).", None),
    ("products", "Selling price/DSP (₹200.00) cannot be greater than ceiling price (₹150.00).", None),
    ("dealers", "Organization Name is required", None),
    ("dealers", "Missing required fields: PAN, GST", None),
    ("dealers", "At least one license (Category, Number, Holder, Issue Date, and Expiry Date) is required", None),
    ("dealers", "Invalid Network Type 'X' — must be Dealer, Sub-Dealer, or Retailer", None),
    ("dealers", "Parent Dealer ID 'abc' is not a valid ID", None),
    ("dealers", "Parent Dealer ID 'abc' not found", None),
    ("dealers", "Partner ID 'p1' not found", None),
    ("dealers", "DB error: connection lost", None),
    ("dealers", "License 1: Category, Number, Holder, Issue Date, and Expiry Date must all be provided together", None),
    ("dealers", "License 2: Category 'Seed' not found", None),
    ("dealers", "License 1: Type 'Retail' not found", "license_type"),
    ("dealers", "License 1: Issue Date/Expiry Date is not a valid date", None),
    ("dealers", "License 1: Expiry Date must be after Issue Date", None),
    ("dealers", "PAN 'ABCDE1234F' already registered", None),
    ("dealers", "Aadhar '123412341234' already registered", None),
    ("dealers", "GST '22ABCDE1234F1Z5' already registered", None),
    ("dealers", "Email 'a@b.com' already registered", None),
    ("dealers", "Mobile '9876543210' already registered", None),
    ("dealers", "This PAN number is already registered to another Dealer, Sub-Dealer or Retailer.", None),
    ("dealers", "Duplicate entry — integrity constraint violated", None),
]


@pytest.mark.parametrize("kind,reason,lookup", KNOWN)
def test_explain_every_known_reason_from_the_backend(kind, reason, lookup):
    explanation, hint, key = explain(kind, reason)
    assert not explanation.startswith(GENERIC), reason
    assert key == lookup
    assert explanation and hint


def test_explain_unknown_reason_is_passed_through_without_invented_cause():
    explanation, hint, key = explain("products", "Something odd happened")
    assert explanation == "The system rejected this row: Something odd happened"
    assert hint == "Check this row's values against the template."
    assert key is None


def test_explain_masks_emails_and_mobiles():
    explanation, _, _ = explain("dealers", "Email 'alice@example.com' already registered")
    assert "alice@example.com" not in explanation
    explanation, _, _ = explain("dealers", "weird 9876543210")
    assert "9876543210" not in explanation


def test_parse_outcome_products_partial_success():
    body = {"success": 40, "failed": 2, "errors": [
        {"row": 5, "product": "Urea", "reason": "Category 'Urea' not found"},
        {"row": 9, "product": "—", "reason": "Product Name is required"}], "warnings": ["w"]}
    out = parse_outcome("products", body)
    assert isinstance(out, BulkOutcome) and isinstance(out.errors[0], RowError)
    assert (out.saved, out.failed, out.total) == (40, 2, 42)
    assert out.partial is True
    assert out.errors[0].lookup == "category" and out.errors[0].name == "Urea"
    assert out.warnings == ["w"]


def test_parse_outcome_dealers_reads_organization_and_created():
    body = {"total": 3, "success": 2, "failed": 1, "created": [{"x": 1}, {"x": 2}],
            "errors": [{"row": 4, "organization": "Acme", "reason": "Partner ID 'p1' not found"}]}
    out = parse_outcome("dealers", body)
    assert out.saved == 2 and out.total == 3 and out.errors[0].name == "Acme"


def test_parse_outcome_tolerates_rows_without_numbers():
    body = {"total": 2, "success": 0, "failed": 2, "errors": [
        {"folder": "f", "file": "a.pdf", "reason": "bad zip"},
        {"row": "?", "organization": "Acme", "reason": "DB error: x"}]}
    out = parse_outcome("dealers", body)
    assert [e.row for e in out.errors] == [0, 0]


def test_parse_outcome_translates_rows_through_row_map():
    body = {"success": 0, "failed": 1, "errors": [{"row": 2, "product": "A", "reason": "Ceiling Price is required"}]}
    assert parse_outcome("products", body, {2: 14}).errors[0].row == 14
    assert parse_outcome("products", body, {3: 14}).errors[0].row == 2


def test_parse_outcome_all_failed_and_all_saved_flags():
    failed = parse_outcome("products", {"success": 0, "failed": 3, "errors": []})
    assert failed.partial is False and failed.saved == 0
    saved = parse_outcome("products", {"success": 3, "failed": 0, "errors": []})
    assert saved.partial is False and saved.failed == 0


def test_parse_outcome_accepts_envelope_and_bare_result():
    bare = {"success": 1, "failed": 1, "errors": [{"row": 2, "product": "A", "reason": "UOM 'x' not found"}]}
    assert parse_outcome("products", {"data": bare}) == parse_outcome("products", bare)


def test_parse_outcome_masks_contacts_in_reasons():
    body = {"success": 0, "failed": 1, "errors": [
        {"row": 2, "organization": "A", "reason": "Email 'bob@example.com' already registered"}]}
    e = parse_outcome("dealers", body).errors[0]
    assert "bob@example.com" not in e.reason and "bob@example.com" not in e.explanation


def test_valid_values_one_request_per_path_and_failures_give_empty_list():
    calls = []
    queries = {}

    def handler(req):
        calls.append(req.url.path)
        queries[req.url.path] = dict(req.url.params)
        if req.url.path.endswith("/brands/"):
            return httpx.Response(500)
        if req.url.path.endswith("/uoms/"):
            return httpx.Response(200, json={"data": {"items": [{"name": f"U{i}"} for i in range(30)]}})
        return httpx.Response(200, json={"data": [{"name": "Seeds"}, {"name": "Tools"}, {"id": 1}]})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await valid_values(CTX, http, {"category", "subcategory", "child_category", "brand", "uom"}, limit=15)

    out = run(go())
    assert out["category"] == ["Seeds", "Tools"]
    assert out["subcategory"] == [] and out["child_category"] == []
    assert out["brand"] == []
    assert len(out["uom"]) == 15
    assert len(calls) == 3
    assert next(q for p, q in queries.items() if p.endswith("/categories/"))["only_roots"] == "true"
    assert LOOKUP_PATHS["brand"] == "/brands/"


PERSONAL = ["ABCDE1234F", "22ABCDE1234F1Z5", "123412341234", "1234 1234 1234", "+919876543210", "919876543210",
            "9876543210", "bob@example.com"]


@pytest.mark.parametrize("value", PERSONAL)
@pytest.mark.parametrize("template", [
    "PAN '{v}' already registered", "GST '{v}' already registered", "Aadhar '{v}' already registered",
    "Mobile '{v}' already registered", "Email '{v}' already registered",
    "DB error: duplicate key value ({v}) violates constraint", "something odd {v}"])
def test_personal_values_never_reach_any_row_error_field(template, value):
    reason = template.format(v=value)
    body = {"success": 0, "failed": 1, "errors": [{"row": 2, "organization": "A", "reason": reason}]}
    e = parse_outcome("dealers", body).errors[0]
    for text in (e.reason, e.explanation, e.fix_hint, e.name):
        assert value not in text, (template, text)
    explanation, hint, _ = explain("dealers", reason)
    assert value not in explanation and value not in hint


def test_already_registered_does_not_quote_the_value():
    explanation, hint, _ = explain("dealers", "PAN 'ABCDE1234F' already registered")
    assert "ABCDE" not in explanation + hint and "PAN" in explanation


def test_parse_outcome_dict_warning_translates_row_and_scrubs_reason():
    body = {"success": 1, "failed": 0, "errors": [],
            "warnings": [{"row": 2, "product": "Urea", "reason": "bad link; mail bob@example.com"}]}
    out = parse_outcome("products", body, {2: 14})
    assert len(out.warnings) == 1
    w = out.warnings[0]
    assert isinstance(w, str) and "14" in w and "Urea" in w and "bad link" in w
    assert "bob@example.com" not in w and "{" not in w


def test_parse_outcome_string_warning_is_scrubbed():
    out = parse_outcome("products", {"success": 1, "failed": 0, "warnings": ["call 9876543210 or ABCDE1234F"]})
    assert "9876543210" not in out.warnings[0] and "ABCDE1234F" not in out.warnings[0]


# --- I5: dealer result fields that say what did NOT save ----------------------------------------------
LICENSE_WARNING = ("License details were provided in the sheet but no documents ZIP was uploaded — "
                   "license records were not created. Re-upload with the documents ZIP to attach them.")


def test_dealer_license_warning_submission_and_document_errors_become_warnings():
    # shapes from dealer_service/service.py bulk_upload_dealers / _bulk_upload_documents_zip
    body = {"code": 200, "data": {
        "total": 2, "success": 2, "failed": 0, "errors": [],
        "created": [{"dealer_id": "1", "dealer_code": "D1", "name": "Acme Agro", "network_type": "Dealer"}],
        "license_warning": LICENSE_WARNING,
        "submission_errors": [{"organization": "Acme Agro", "dealer_code": "D1",
                               "reason": "workflow down, contact ops@example.com"}],
        "documents": {"folders_matched": 1, "folders_unmatched": [], "errors": [
            {"folder": "acme", "file": "acme/PAN ABCDE1234F.pdf", "reason": "storage unavailable"},
            "plain string error"]},
    }}
    out = parse_outcome("dealers", body)
    text = " | ".join(out.warnings)
    assert LICENSE_WARNING in out.warnings
    assert "workflow down" in text and "ops@example.com" not in text
    assert "Acme Agro" not in text                     # organization is a cell value: never echoed
    assert "storage unavailable (folder acme)" in text
    assert "ABCDE1234F" not in text and "PAN ABCDE" not in text  # file names are not echoed
    assert "plain string error" in text
    assert out.saved == 2


def test_documents_zip_error_string_is_a_warning():
    out = parse_outcome("dealers", {"success": 1, "failed": 0,
                                    "documents": {"error": "The documents file isn't a valid ZIP archive."}})
    assert any("valid ZIP archive" in w for w in out.warnings)


def test_extra_dealer_warnings_are_cut_bounded_and_counted():
    sub = [{"organization": "O", "dealer_code": f"D{i}", "reason": "r" * 500} for i in range(15)]
    out = parse_outcome("dealers", {"success": 15, "failed": 0, "submission_errors": sub,
                                    "errors": [], "warnings": ["backend warning"]})
    assert out.warnings[0] == "backend warning"
    extra = out.warnings[1:]
    assert len(extra) == 11 and all(len(w) <= 200 for w in extra[:10])
    assert "5 more" in extra[10]


def test_row_numbers_in_dict_errors_go_through_the_row_map():
    out = parse_outcome("dealers", {"success": 1, "failed": 0, "submission_errors": [
        {"row": 3, "organization": "O", "reason": "could not submit"}]}, row_map={3: 7})
    assert any("could not submit (row 7)" in w for w in out.warnings)


# --- M8 -------------------------------------------------------------------------------------------
def test_saved_is_derived_from_created_when_success_count_is_missing():
    out = parse_outcome("dealers", {"failed": 0, "errors": [], "created": [{"dealer_id": "1"}, {"dealer_id": "2"}]})
    assert out.saved == 2 and out.total == 2
    # an explicit success count always wins
    assert parse_outcome("dealers", {"success": 1, "failed": 0, "created": [{}, {}]}).saved == 1


# --- the scrubber: personal numbers typed in the ways people really type them ---
@pytest.mark.parametrize("text", [
    "abcde1234f", "ABCDE1234F", "AbCdE1234f",                      # PAN in any letter case
    "9876543210", "98765 43210", "98765-43210", "987 654 3210",    # mobile with separators
    "+91 98765 43210", "+91-98765-43210", "91 9876543210",
    "123456789012", "1234 5678 9012", "1234-5678-9012",            # Aadhaar
    "27aapfu0939f1zv", "27AAPFU0939F1ZV",                          # GST
])
def test_scrub_masks_personal_numbers_however_they_are_written(text):
    out = scrub(f"value {text} end")
    assert "*" in out and text not in out


def test_scrub_leaves_ordinary_numbers_and_words_alone():
    for text in ("Order SO-2026-00395 for 12 bags", "Total 94,500.50 on 06 Dec 2026", "quantity 250 kg", "PIN 560001"):
        assert scrub(text) == text

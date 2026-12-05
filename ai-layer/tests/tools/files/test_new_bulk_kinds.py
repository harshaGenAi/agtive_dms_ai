"""Bulk uploads added after products and dealers: partners (platform admins) and a dealer's brand products.

Every refusal must happen before any backend request; the mock transport records every request.
"""
import re

import httpx
import pytest

from app.files.attachments import confirm_cards
from app.files.bulk import parse_outcome
from app.session.context import UserContext
from app.files.sheets import inspect_sheet, parse_sheet
from tools.files import uploads as up

from tests.tools.files.test_file_tools import Backend, new_store, ok_body, run

SUPER_ADMIN = UserContext(token="t", user_id="u1", org_type="PLATFORM", role="Super Admin")
DEALER = UserContext(token="t", user_id="u1", org_id="DLR1", org_type="DEALER", role="Dealer Admin")

PARTNERS_CSV = b"Partner DB,Trade/Brand Name,Document Folder Name\nacme_db,Acme,acme\n"
PRODUCTS_CSV = b"Product Name,Series Name,Category,MRP\nUrea,S1,Fertilizer,450\nNeem,S2,Pesticide,320\n"
PDF = b"%PDF-1.4 test"


def sheet_file(store, kind="non_partner_products", name="brand.csv", confirmed=True, content=PRODUCTS_CSV):
    f = store.put("u1", name, content)
    f.inspection = {"kind": kind, "rows": 2, "allowed": True, "problem": None, "header_match": True,
                    "needs_companion": kind == "non_partner_products", "needs_documents": kind == "non_partner_products",
                    "warnings": []}
    f.confirmed = confirmed
    return f


def brand_files(store, owner="u1"):
    return {"zip": store.put(owner, "images.zip", b"PK\x03\x04img", kind="companion"),
            "auth": store.put(owner, "brand-auth.pdf", PDF, kind="companion"),
            "agency": store.put(owner, "agency.pdf", PDF + b" agency", kind="companion"),
            "licence": store.put(owner, "licence.pdf", PDF + b" licence", kind="companion")}


def brand_args(f, files, **over):
    args = {"file_id": f.file_id, "brand_name": "Acme Agro", "brand_authorization_file_ids": [files["auth"].file_id],
            "agency_credentials_file_ids": [files["agency"].file_id], "images_zip_file_id": files["zip"].file_id}
    args.update(over)
    return args


def run_brand(args, backend, store, ctx=DEALER):
    return run(up.bulk_upload_non_partner_products, args, backend, store, ctx)


# --- sheet inspection ---------------------------------------------------------------------------
def test_partner_sheet_is_recognised_and_warns_about_a_filled_folder_name_without_a_zip():
    templates = {"partners": ["Partner DB", "Trade/Brand Name", "Document Folder Name"]}
    insp = inspect_sheet(parse_sheet(PARTNERS_CSV, "p.csv"), templates, {"partners"})
    assert insp["kind"] == "partners" and insp["allowed"] and insp["header_match"]
    assert insp["needs_companion"] is False and insp["needs_documents"] is False
    assert any("without it the partners are created with no documents" in w for w in insp["warnings"])


def test_brand_products_sheet_always_needs_the_zip_and_the_brand_documents():
    templates = {"non_partner_products": ["Product Name", "Series Name", "Category", "MRP"]}
    insp = inspect_sheet(parse_sheet(PRODUCTS_CSV, "b.csv"), templates, {"non_partner_products"})
    assert insp["kind"] == "non_partner_products" and insp["allowed"]
    assert insp["needs_companion"] is True and insp["needs_documents"] is True  # no image column is even filled


def test_a_user_without_the_kind_cannot_upload_that_sheet():
    templates = {"dealers": ["Organization Name", "Network Type"]}
    insp = inspect_sheet(parse_sheet(b"Partner DB,Trade/Brand Name\nx,y\n", "p.csv"), templates, {"dealers"})
    assert insp["allowed"] is False


# --- the confirm card waits for everything the upload needs -------------------------------------
def test_brand_products_card_needs_the_zip_and_two_pdfs_in_the_same_turn():
    store = new_store()
    sheet, files = sheet_file(store), brand_files(store)

    def cards(*names):
        return confirm_cards([sheet, *(files[n] for n in names)], store, "u1")

    assert cards() == [] and cards("zip") == [] and cards("zip", "auth") == []
    assert cards("auth", "agency") == []                      # the images ZIP is missing
    [card] = cards("zip", "auth", "agency")
    assert card["kind"] == "non_partner_products" and card["label"] == "Upload 2 products now"


def test_partner_sheet_card_needs_no_companion():
    store = new_store()
    [card] = confirm_cards([sheet_file(store, kind="partners", name="p.csv", content=PARTNERS_CSV)], store, "u1")
    assert card["label"] == "Upload 2 partners now"


# --- partner upload -----------------------------------------------------------------------------
def test_partner_upload_posts_to_the_partner_route_with_the_documents_zip_and_nothing_else():
    store = new_store()
    f = sheet_file(store, kind="partners", name="p.csv", content=PARTNERS_CSV)
    z = store.put("u1", "docs.zip", b"PKzip", kind="companion")
    backend = Backend({"/partners/bulk-upload": ok_body(1, 0)})
    content, artifact = run(up.bulk_upload_partners, {"file_id": f.file_id, "documents_zip_file_id": z.file_id},
                            backend, store, SUPER_ADMIN)
    assert content["ok"] is True and content["saved"] == 1
    [req] = backend.requests
    assert req.method == "POST" and req.url.path.endswith("/partners/bulk-upload")
    assert req.headers["authorization"] == "Bearer t"
    assert b'name="file"' in req.content and b'name="documents_zip"' in req.content
    assert b"partner_id" not in req.content and b"brand_name" not in req.content
    assert artifact["endpoint"] == "POST /partners/bulk-upload"


def test_partner_upload_needs_the_users_confirmation_first():
    store = new_store()
    f = sheet_file(store, kind="partners", name="p.csv", content=PARTNERS_CSV, confirmed=False)
    backend = Backend()
    content, _ = run(up.bulk_upload_partners, {"file_id": f.file_id}, backend, store, SUPER_ADMIN)
    assert content["ok"] is False and backend.requests == [] and f.consumed is False


def test_partner_result_explains_the_database_error_and_reports_skipped_documents():
    body = {"data": {"success": 1, "failed": 1, "total": 2,
                     "errors": [{"row": 3, "organization": "Beta",
                                 "reason": "No provisioned database named 'beta_db' — create it via Manage Partner DB first"}],
                     "documents": {"uploaded": 2, "skipped": [{"folder": "acme", "file": "x.pdf",
                                                              "reason": "Filename doesn't match a known document type"}],
                                   "errors": []}}}
    out = parse_outcome("partners", body)
    assert out.saved == 1 and out.failed == 1 and out.partial
    assert "provisioned partner database named 'beta_db'" in out.errors[0].explanation
    assert any(w.startswith("Document skipped:") for w in out.warnings)


def test_partner_mobile_already_registered_is_explained():
    out = parse_outcome("partners", {"data": {"success": 0, "failed": 1, "errors": [
        {"row": 2, "organization": "A", "reason": "Mobile number '9876543210' already registered"}]}})
    assert "already registered" in out.errors[0].explanation and "9876543210" not in out.errors[0].explanation


# --- brand products upload: the request ---------------------------------------------------------
def test_brand_upload_sends_the_sheet_zip_pdfs_and_brand_name_to_the_right_route():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend({"/non-partner-products/bulk-upload": ok_body(2, 0)})
    content, artifact = run_brand(brand_args(f, files, license_file_ids=[files["licence"].file_id]), backend, store)
    assert content["ok"] is True and content["saved"] == 2
    [req] = backend.requests
    assert req.method == "POST" and req.url.path.endswith("/non-partner-products/bulk-upload")
    assert req.headers["authorization"] == "Bearer t"
    body = req.content
    for field in ("file", "images_zip", "brand_auth_documents", "agency_credentials_documents", "license_documents",
                  "brand_name"):
        assert f'name="{field}"'.encode() in body, field
    assert re.search(rb'name="brand_name"\r\n\r\nAcme Agro\r\n', body)
    assert b"dealer_id" not in body and b"partner_id" not in body
    assert artifact["endpoint"] == "POST /non-partner-products/bulk-upload"
    # the answer can state exactly what was sent
    assert content["brand_name"] == "Acme Agro"
    assert content["brand_auth_documents_sent"] == ["brand-auth.pdf"]
    assert content["agency_credentials_documents_sent"] == ["agency.pdf"]
    assert content["license_documents_sent"] == ["licence.pdf"]


def test_several_pdfs_for_one_slot_go_out_under_the_same_field_and_the_licence_slot_is_optional():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    second = store.put("u1", "brand-auth-2.pdf", PDF + b" two", kind="companion")
    backend = Backend({"/non-partner-products/bulk-upload": ok_body(2, 0)})
    ids = [files["auth"].file_id, second.file_id, files["auth"].file_id]  # a repeated id is sent once
    content, _ = run_brand(brand_args(f, files, brand_authorization_file_ids=ids), backend, store)
    assert content["ok"] is True
    body = backend.requests[0].content
    assert body.count(b'name="brand_auth_documents"') == 2 and b'name="license_documents"' not in body


def test_brand_name_is_trimmed_and_collapsed():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend({"/non-partner-products/bulk-upload": ok_body(2, 0)})
    content, _ = run_brand(brand_args(f, files, brand_name="  Acme   Agro \n"), backend, store)
    assert content["brand_name"] == "Acme Agro"


# --- brand products upload: refusals, all before any request ------------------------------------
@pytest.mark.parametrize("brand", ["   ", "x" * 101, "Acme\x00Agro", "Acme\x07"])
def test_an_unusable_brand_name_is_refused(brand):
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files, brand_name=brand), backend, store)
    assert content["ok"] is False and "brand name" in content["error"].lower()
    assert backend.requests == [] and f.consumed is False


def test_a_missing_images_zip_is_refused():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files, images_zip_file_id="nope"), backend, store)
    assert content["ok"] is False and backend.requests == []


def test_the_images_companion_must_be_a_zip():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files, images_zip_file_id=files["auth"].file_id), backend, store)
    assert content["ok"] is False and ".zip" in content["error"] and backend.requests == []


@pytest.mark.parametrize("slot", ["brand_authorization_file_ids", "agency_credentials_file_ids"])
def test_a_document_slot_must_hold_a_pdf_the_user_attached(slot):
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    not_pdf = store.put("u1", "notes.csv", b"a,b", kind="companion")
    zipped = files["zip"]
    for bad in (not_pdf, zipped):
        backend = Backend()
        content, _ = run_brand(brand_args(f, files, **{slot: [bad.file_id]}), backend, store)
        assert content["ok"] is False and ".pdf" in content["error"] and backend.requests == [], bad.name


def test_a_pdf_that_is_a_sheet_upload_or_another_users_file_is_refused():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    foreign = store.put("someone-else", "theirs.pdf", PDF + b" theirs", kind="companion")
    as_upload = store.put("u1", "sneaky.pdf", PDF + b" up")  # kind "upload", not a companion
    for bad in (foreign.file_id, as_upload.file_id, "no-such-id"):
        backend = Backend()
        content, _ = run_brand(brand_args(f, files, brand_authorization_file_ids=[bad]), backend, store)
        assert content["ok"] is False and backend.requests == [], bad


def test_too_many_pdfs_for_one_slot_are_refused():
    from app.files.store import FileStore
    store = FileStore(ttl=1800, max_per_user=30)
    f, files = sheet_file(store), brand_files(store)
    many = [store.put("u1", f"a{i}.pdf", PDF + bytes([i]), kind="companion").file_id for i in range(up.MAX_DOCS_PER_SLOT + 1)]
    backend = Backend()
    content, _ = run_brand(brand_args(f, files, license_file_ids=many), backend, store)
    assert content["ok"] is False and backend.requests == []


def test_an_empty_pdf_list_is_refused_by_the_argument_schema():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files, brand_authorization_file_ids=[]), backend, store)
    assert content["ok"] is False and backend.requests == []


def test_an_unconfirmed_brand_sheet_is_not_uploaded():
    store = new_store()
    f, files = sheet_file(store, confirmed=False), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files), backend, store)
    assert content["ok"] is False and "confirmation" in content["error"] and backend.requests == []


def test_a_products_sheet_cannot_go_through_the_brand_product_tool():
    store = new_store()
    f, files = sheet_file(store, kind="products"), brand_files(store)
    backend = Backend()
    content, _ = run_brand(brand_args(f, files), backend, store)
    assert content["ok"] is False and "products sheet" in content["error"] and backend.requests == []


def test_brand_upload_is_never_retried_and_a_second_try_needs_a_new_click():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend({"/non-partner-products/bulk-upload": ok_body(2, 0)})
    assert run_brand(brand_args(f, files), backend, store)[0]["ok"] is True
    again, _ = run_brand(brand_args(f, files), backend, store)
    assert again["ok"] is False and len(backend.requests) == 1  # confirmation was used up by the first send


def test_a_backend_refusal_of_the_documents_is_shown_and_the_file_stays_usable():
    store = new_store()
    f, files = sheet_file(store), brand_files(store)
    backend = Backend({"/non-partner-products/bulk-upload": httpx.Response(400, json={"detail": "Only PDF documents are allowed"})})
    content, _ = run_brand(brand_args(f, files), backend, store)
    assert content["ok"] is False and "Only PDF documents are allowed" in content["error"]
    assert f.consumed is False and f.confirmed is True  # nothing was saved: the user may try again

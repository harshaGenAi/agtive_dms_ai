"""File tools: template download and the confirmed bulk upload (the first write path).

Every refusal must happen before any backend request; the mock transport records every request.
"""
import asyncio
import json

import httpx

from app.files.store import FileStore
from app.session.context import UserContext
from app.files.sheets import parse_sheet
from tools import REGISTRY, FILE_REGISTRY, file_tools_for
from tools.files import uploads as up

CTX = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER", role="Partner Admin",
                  allowed_modules={"PRT003"})
PRODUCTS_CSV = b"Product Name,UOM\nA,kg\nB,xx\nC,kg\n"
DEALERS_CSV = b"Organization Name,Network Type\nAcme,Sub-Dealer\n"
READERS = {"sheet_info", "read_rows", "find_rows", "propose_edits"}  # sheet tools, same gating
NAMES = {"get_product_template", "get_dealer_template", "bulk_upload_products", "bulk_upload_dealers",
         "get_partner_template", "bulk_upload_partners", "get_non_partner_product_template",
         "bulk_upload_non_partner_products"} | READERS


class Backend:
    """MockTransport handler that records requests and answers per path suffix."""

    def __init__(self, routes=None, default=None):
        self.routes = routes or {}
        self.default = default
        self.requests: list[httpx.Request] = []

    def __call__(self, req: httpx.Request):
        self.requests.append(req)
        for suffix, answer in self.routes.items():
            if req.url.path.endswith(suffix):
                return answer(req) if callable(answer) else answer
        if self.default is not None:
            return self.default(req) if callable(self.default) else self.default
        raise AssertionError(f"unexpected request {req.method} {req.url.path}")

    def paths(self):
        return [r.url.path for r in self.requests]


def new_store():
    return FileStore(ttl=1800, max_per_user=10)


def stored(store, owner="u1", kind="products", confirmed=True, needs_companion=False, content=PRODUCTS_CSV,
           name="products.csv", allowed=True):
    f = store.put(owner, name, content)
    f.inspection = {"kind": kind, "rows": 3, "allowed": allowed, "problem": None if allowed else "role_not_allowed",
                    "needs_companion": needs_companion, "warnings": []}
    f.confirmed = confirmed
    return f


def run(tool, args, backend, store, ctx=CTX):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            msg = await tool.ainvoke({"type": "tool_call", "id": "c1", "name": tool.name, "args": args},
                                     config={"configurable": {"user_ctx": ctx, "http": http, "files": store}})
            return json.loads(msg.content), msg.artifact
    return asyncio.run(go())


def ok_body(success, failed, errors=(), warnings=()):
    return httpx.Response(200, json={"code": 200, "data": {
        "success": success, "failed": failed, "total": success + failed,
        "errors": list(errors), "warnings": list(warnings)}})


# --- registry and gating ------------------------------------------------------------------------
def test_file_tools_are_not_in_the_get_only_registry_and_are_gated_by_role():
    assert NAMES == {t.name for t in FILE_REGISTRY}
    assert NAMES.isdisjoint({t.name for t in REGISTRY})

    def names(org, modules, role):
        return {t.name for t in file_tools_for(org, modules, role)}

    product = {"get_product_template", "bulk_upload_products"}
    dealer = {"get_dealer_template", "bulk_upload_dealers"} | READERS
    partners = {"get_partner_template", "bulk_upload_partners"}
    brand_products = {"get_non_partner_product_template", "bulk_upload_non_partner_products"}
    assert product <= names("PARTNER", {"PRT003"}, "Partner Admin")
    assert product.isdisjoint(names("PARTNER", set(), "Partner Admin"))
    assert dealer <= names("PARTNER", set(), "Partner Admin")
    for role in ("Super Admin", "Platform Admin", "Admin"):  # platform admins: dealers (partner per row) + partners
        assert names("PLATFORM", set(), role) == dealer | partners, role
    assert names("PLATFORM", {"PRT003"}, "Support Executive") == set()
    assert names("PARTNER", set(), "Partner Admin") & partners == set()  # a Partner Admin does not create partners
    assert names("DEALER", set(), "Dealer") == dealer | brand_products
    assert names("DEALER", set(), "Dealer Admin") == dealer | brand_products
    assert names("SUB_DEALER", set(), "Sub-Dealer Admin") == dealer  # no brand products, no partners
    assert names("RETAILER", set(), "Retailer Admin") == set()
    assert names("DEALER", set(), "Farmer") == set()
    assert names("FARMER", set(), "Farmer") == set()
    assert names("DEALER", set(), None) == set()


# --- templates ------------------------------------------------------------------------------------
def test_get_product_template_stores_file_and_returns_it_in_artifact_files():
    store = new_store()
    backend = Backend({"/partner/products/bulk-upload/template": httpx.Response(
        200, content=PRODUCTS_CSV, headers={"content-type": "text/csv",
                                            "content-disposition": 'attachment; filename="product_template.csv"'})})
    content, artifact = run(up.get_product_template, {}, backend, store)

    assert [r.headers["authorization"] for r in backend.requests] == ["Bearer t"]
    assert content["ok"] is True
    fid = content["file"]["file_id"]
    f = store.get("u1", fid)
    assert f.kind == "template" and f.content == PRODUCTS_CSV and f.name == "product_template.csv"
    assert artifact["ok"] is True
    assert artifact["endpoint"] == "GET /partner/products/bulk-upload/template"
    assert artifact["files"] == [{"file_id": fid, "name": "product_template.csv", "size": len(PRODUCTS_CSV),
                                  "kind": "template"}]
    assert content["file"] == artifact["files"][0]


def test_get_dealer_template_fetches_dealer_path_and_maps_403():
    store = new_store()
    backend = Backend({"/dealers/bulk-upload/template": httpx.Response(403)})
    content, artifact = run(up.get_dealer_template, {}, backend, store)
    assert content["ok"] is False and "access" in content["error"]
    assert artifact["ok"] is False and "files" not in artifact


# --- upload gates (no backend request on any refusal) --------------------------------------------
def test_upload_refused_without_confirmation_and_no_backend_request():
    store = new_store()
    f = stored(store, confirmed=False)
    backend = Backend()
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "confirmation" in content["error"]
    assert backend.requests == [] and f.consumed is False
    # override_duplicate never skips the confirmation check
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": True}, backend, store)
    assert content["ok"] is False and "confirmation" in content["error"] and backend.requests == []


def test_upload_refused_for_file_of_another_user_or_unknown_id_and_no_backend_request():
    store = new_store()
    other = stored(store, owner="u2")
    backend = Backend()
    for fid in (other.file_id, "nope"):
        content, _ = run(up.bulk_upload_products, {"file_id": fid, "override_duplicate": True}, backend, store)
        assert content["ok"] is False and "not found" in content["error"].lower()
    # a companion owned by someone else is refused too
    mine = stored(store, needs_companion=True)
    zip_other = store.put("u2", "media.zip", b"PK", kind="companion")
    content, _ = run(up.bulk_upload_products, {"file_id": mine.file_id, "media_zip_file_id": zip_other.file_id},
                     backend, store)
    assert content["ok"] is False and "not found" in content["error"].lower()
    assert backend.requests == [] and other.consumed is False and mine.consumed is False


def test_upload_refused_when_kind_does_not_match_the_inspected_kind():
    store = new_store()
    dealers = stored(store, kind="dealers", content=DEALERS_CSV, name="dealers.csv")
    not_allowed = stored(store, allowed=False)
    uninspected = store.put("u1", "x.csv", PRODUCTS_CSV)
    uninspected.confirmed = True
    backend = Backend()
    content, _ = run(up.bulk_upload_products, {"file_id": dealers.file_id}, backend, store)
    assert content["ok"] is False and "dealers" in content["error"]
    content, _ = run(up.bulk_upload_dealers, {"file_id": stored(store).file_id}, backend, store)
    assert content["ok"] is False and "products" in content["error"]
    for f in (not_allowed, uninspected):
        content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
        assert content["ok"] is False
    assert backend.requests == []


def test_upload_refused_when_companion_needed_but_missing():
    store = new_store()
    f = stored(store, needs_companion=True)
    backend = Backend()
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "ZIP" in content["error"]
    # a companion that is not a .zip is refused as well
    not_zip = store.put("u1", "media.csv", b"a,b", kind="companion")
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "media_zip_file_id": not_zip.file_id},
                     backend, store)
    assert content["ok"] is False
    assert backend.requests == [] and f.consumed is False


# --- the request --------------------------------------------------------------------------------
def test_upload_posts_multipart_with_user_token_to_exact_bulk_path():
    store = new_store()
    f = stored(store, needs_companion=True)
    z = store.put("u1", "media.zip", b"PK\x03\x04zip", kind="companion")
    backend = Backend({"/partner/products/bulk-upload": ok_body(3, 0)})
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id, "media_zip_file_id": z.file_id},
                            backend, store)
    assert content["ok"] is True
    [req] = backend.requests
    assert req.method == "POST" and req.url.path.endswith("/partner/products/bulk-upload")
    assert req.headers["authorization"] == "Bearer t"
    body = req.content
    assert b'name="file"' in body and b'filename="products.csv"' in body and PRODUCTS_CSV in body
    assert b'name="media_zip"' in body and b'filename="media.zip"' in body
    assert b"partner_id" not in body and b"org_id" not in body
    assert artifact["endpoint"] == "POST /partner/products/bulk-upload"


def test_dealer_upload_posts_to_dealer_path_with_documents_zip_field():
    store = new_store()
    f = stored(store, kind="dealers", content=DEALERS_CSV, name="dealers.csv")
    z = store.put("u1", "docs.zip", b"PKzip", kind="companion")
    backend = Backend({"/dealers/bulk-upload": ok_body(1, 0)})
    content, _ = run(up.bulk_upload_dealers, {"file_id": f.file_id, "documents_zip_file_id": z.file_id},
                     backend, store)
    assert content["ok"] is True
    [req] = backend.requests
    assert req.url.path.endswith("/dealers/bulk-upload") and b'name="documents_zip"' in req.content
    assert b"partner_id" not in req.content


# --- results ------------------------------------------------------------------------------------
def test_partial_success_returns_counts_errors_with_explanations_and_a_working_file():
    store = new_store()
    f = stored(store)
    backend = Backend({
        "/partner/products/bulk-upload": ok_body(1, 2, errors=[
            {"row": 3, "product": "B", "reason": "UOM 'xx' not found"},
            {"row": 4, "product": "C", "reason": "Product Name 'C' already exists"}]),
        "/uoms/": httpx.Response(200, json={"data": [{"name": "kg"}, {"name": "litre"}]})})
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)

    assert content["ok"] is True
    assert (content["saved"], content["failed"], content["total"], content["partial"]) == (1, 2, 3, True)
    assert [e["row"] for e in content["errors"]] == [3, 4]
    uom = content["errors"][0]
    assert uom["explanation"] and uom["fix_hint"] and uom["valid_values_sample"] == ["kg", "litre"]
    assert content["errors"][1]["valid_values_sample"] == []
    assert content["errors_truncated"] is False

    w = store.get("u1", content["working_file_id"])
    assert w.kind == "working" and w.source_id == f.file_id and w.confirmed is False
    assert w.row_map == {2: 3, 3: 4}
    # the same checks as the original, but the row count is the working copy's own (the confirm card shows it)
    assert w.inspection == {**f.inspection, "rows": 2, "empty_rows": 0} and w.inspection is not f.inspection
    sheet = parse_sheet(w.content, w.name)
    assert sheet.headers == ["Product Name", "UOM"]
    assert [r.values["Product Name"] for r in sheet.rows] == ["B", "C"]
    assert {"file_id": w.file_id, "name": w.name, "size": len(w.content), "kind": "working"} in artifact["files"]
    assert f.consumed is True and f.outcome_unknown is False


def test_reupload_of_working_copy_maps_rows_back_to_the_original():
    store = new_store()
    f = stored(store)
    first = Backend({"/partner/products/bulk-upload": ok_body(1, 2, errors=[
        {"row": 3, "product": "B", "reason": "Ceiling Price is required"},
        {"row": 4, "product": "C", "reason": "Ceiling Price is required"}])})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, first, store)
    w = store.get("u1", content["working_file_id"])
    w.confirmed = True
    # in the working copy, C is sheet row 3; it maps back to original row 4
    second = Backend({"/partner/products/bulk-upload": ok_body(1, 1, errors=[
        {"row": 3, "product": "C", "reason": "Ceiling Price is required"}])})
    content, _ = run(up.bulk_upload_products, {"file_id": w.file_id}, second, store)
    assert [e["row"] for e in content["errors"]] == [4]
    w2 = store.get("u1", content["working_file_id"])
    assert w2.source_id == w.file_id and w2.row_map == {2: 4}
    assert [r.values["Product Name"] for r in parse_sheet(w2.content, w2.name).rows] == ["C"]


def test_all_saved_returns_no_working_file():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": ok_body(3, 0, warnings=["Row 2: image skipped"])})
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is True and content["saved"] == 3 and content["failed"] == 0
    assert content["working_file_id"] is None and content["partial"] is False
    assert content["warnings"] == ["Row 2: image skipped"]
    assert artifact.get("files", []) == []
    assert all(x.kind != "working" for x in store._files.values())


def test_errors_shown_are_limited_to_20():
    store = new_store()
    rows = b"Product Name,UOM\n" + b"".join(b"P%d,kg\n" % i for i in range(25))
    f = stored(store, content=rows)
    errors = [{"row": i + 2, "product": f"P{i}", "reason": "Ceiling Price is required"} for i in range(25)]
    backend = Backend({"/partner/products/bulk-upload": ok_body(0, 25, errors=errors)})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert len(content["errors"]) == 20 and content["errors_truncated"] is True
    w = store.get("u1", content["working_file_id"])
    assert len(parse_sheet(w.content, w.name).rows) == 25


# --- duplicates, timeouts, refusals ---------------------------------------------------------------
def test_second_upload_of_same_file_is_refused_unless_override_duplicate():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": ok_body(3, 0)})
    run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert len(backend.requests) == 1 and f.consumed is True

    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "already uploaded" in content["error"]
    assert len(backend.requests) == 1

    # the same content attached again under a new id is a duplicate too
    again = stored(store)
    content, _ = run(up.bulk_upload_products, {"file_id": again.file_id}, backend, store)
    assert content["ok"] is False and "already uploaded" in content["error"]
    assert len(backend.requests) == 1

    # sending the file used up its confirmation: override_duplicate alone never uploads it again
    assert f.confirmed is False
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": True}, backend, store)
    assert content["ok"] is False and "confirmation" in content["error"] and len(backend.requests) == 1

    # a fresh click on the duplicate card confirms it again: then exactly one more upload
    f.confirmed = True
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": True}, backend, store)
    assert content["ok"] is True and len(backend.requests) == 2
    assert f.confirmed is False and f.consumed is True
    for override in (False, True):
        content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": override},
                         backend, store)
        assert content["ok"] is False and "confirmation" in content["error"]
    assert len(backend.requests) == 2


def test_unknown_outcome_needs_a_fresh_confirmation_before_upload_anyway():
    store = new_store()
    f = stored(store)
    answers = iter([httpx.Response(502, json={"message": "upstream"}), ok_body(3, 0)])
    backend = Backend({"/partner/products/bulk-upload": lambda req: next(answers)})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and f.outcome_unknown is True and f.confirmed is False
    for override in (False, True):
        content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": override},
                         backend, store)
        assert content["ok"] is False and "confirmation" in content["error"]
    assert len(backend.requests) == 1
    f.confirmed = True  # the user pressed the duplicate card's button
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": True}, backend, store)
    assert content["ok"] is True and len(backend.requests) == 2 and f.confirmed is False
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id, "override_duplicate": True}, backend, store)
    assert content["ok"] is False and len(backend.requests) == 2


def test_timeout_marks_outcome_unknown_consumed_and_never_retries():
    store = new_store()
    f = stored(store)

    def slow(req):
        raise httpx.ReadTimeout("slow")
    backend = Backend({"/partner/products/bulk-upload": slow})
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert len(backend.requests) == 1
    assert content["ok"] is False and "unknown" in content["error"] and "retry" in content["error"]
    assert f.consumed is True and f.outcome_unknown is True
    assert artifact["ok"] is False

    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "result is unknown" in content["error"] and "upload anyway" in content["error"]
    assert len(backend.requests) == 1


def test_success_status_with_unreadable_body_is_outcome_unknown():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": httpx.Response(200, content=b"<html>")})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "unknown" in content["error"]
    assert f.consumed is True and f.outcome_unknown is True and len(backend.requests) == 1


def test_backend_403_message_and_file_not_consumed():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": httpx.Response(403, json={"detail": "Forbidden"})})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "access" in content["error"]
    assert f.consumed is False and f.outcome_unknown is False and len(backend.requests) == 1


def test_backend_400_detail_is_shown_scrubbed_and_file_not_consumed():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": httpx.Response(
        400, json={"message": "Could not parse file: bad header near jane.doe@example.com"})})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "Could not parse file: bad header" in content["error"]
    assert "jane.doe@example.com" not in content["error"]
    assert f.consumed is False


def test_lookup_values_attached_only_for_error_kinds_present():
    store = new_store()
    f = stored(store)
    backend = Backend({
        "/partner/products/bulk-upload": ok_body(2, 1, errors=[
            {"row": 3, "product": "B", "reason": "UOM 'xx' not found"}]),
        "/uoms/": httpx.Response(200, json={"data": [{"name": "kg"}]}),
        "/brands/": httpx.Response(200, json={"data": [{"name": "Acme"}]})})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    paths = backend.paths()
    assert sum(p.endswith("/uoms/") for p in paths) == 1
    assert not any(p.endswith("/brands/") for p in paths)
    assert content["errors"][0]["valid_values_sample"] == ["kg"]


def test_no_lookup_request_when_no_error_needs_one():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": ok_body(2, 1, errors=[
        {"row": 3, "product": "B", "reason": "Ceiling Price is required"}])})
    run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert len(backend.requests) == 1


def test_no_signed_in_user_or_store_is_refused_without_request():
    store = new_store()
    f = stored(store)
    backend = Backend()
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store,
                     ctx=UserContext(token="t", org_type="PARTNER"))
    assert content["ok"] is False and backend.requests == []


# --- fix round 1: unknown outcomes on gateway errors and unrecognised bodies ----------------------
import pytest  # noqa: E402


def _unknown_then_refused(response):
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": response})
    content, artifact = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and artifact["ok"] is False
    assert "unknown" in content["error"] and "retry" in content["error"] and "check" in content["error"]
    assert f.consumed is True and f.outcome_unknown is True
    again, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert again["ok"] is False and "result is unknown" in again["error"]
    assert len(backend.requests) == 1


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_gateway_or_server_error_is_outcome_unknown_and_not_resent(status):
    _unknown_then_refused(httpx.Response(status, json={"message": "upstream"}))


@pytest.mark.parametrize("body", [
    [1, 2],
    {"message": "accepted"},
    {"data": {"note": "queued"}},
    {"code": 500, "status": False, "message": "Internal error", "data": {"success": 0, "failed": 0}},
], ids=["list", "dict-without-counts", "envelope-without-counts", "envelope-code-500"])
def test_unrecognised_success_body_is_outcome_unknown(body):
    _unknown_then_refused(httpx.Response(200, json=body))


def test_real_all_zero_result_is_reported_as_zero():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": httpx.Response(
        200, json={"code": 200, "data": {"success": 0, "failed": 0, "errors": []}})})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is True and (content["saved"], content["failed"], content["total"]) == (0, 0, 0)
    assert f.consumed is True and f.outcome_unknown is False


def test_4xx_restores_state_and_file_can_be_uploaded_again():
    store = new_store()
    f = stored(store)
    answers = iter([httpx.Response(422, json={"detail": "Missing file"}), ok_body(3, 0)])
    backend = Backend({"/partner/products/bulk-upload": lambda req: next(answers)})
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is False and "Missing file" in content["error"]
    assert f.consumed is False and f.outcome_unknown is False
    content, _ = run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)
    assert content["ok"] is True and content["saved"] == 3 and len(backend.requests) == 2


def test_concurrent_uploads_of_same_file_send_exactly_one_request():
    store = new_store()
    f = stored(store)
    backend = Backend({"/partner/products/bulk-upload": ok_body(3, 0)})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            cfg = {"configurable": {"user_ctx": CTX, "http": http, "files": store}}
            calls = [up.bulk_upload_products.ainvoke(
                {"type": "tool_call", "id": f"c{i}", "name": "bulk_upload_products", "args": {"file_id": f.file_id}},
                config=cfg) for i in range(2)]
            return [json.loads(m.content) for m in await asyncio.gather(*calls)]

    results = asyncio.run(go())
    assert len(backend.requests) == 1
    assert sorted(r["ok"] for r in results) == [False, True]


# --- the failed-rows working copy cannot always be built: say why (I9, M1) -------------------------
def _partial(store, f):
    backend = Backend({"/partner/products/bulk-upload": ok_body(1, 2, errors=[
        {"row": 3, "product": "B", "reason": "Ceiling Price is required"},
        {"row": 4, "product": "C", "reason": "Ceiling Price is required"}])})
    return run(up.bulk_upload_products, {"file_id": f.file_id}, backend, store)


def test_store_full_gives_working_file_note_and_still_reports_the_counts():
    store = FileStore(ttl=1800, max_per_user=1)
    f = stored(store)
    f.consumed = True                             # (only to make room for the next put)
    store.put("u1", "other.csv", b"a,b\n1,2\n")  # a pending file: the cap of 1 stays reached after f is sent
    f.consumed = False
    content, artifact = _partial(store, f)
    assert content["ok"] is True and (content["saved"], content["failed"]) == (1, 2)
    assert content["working_file_id"] is None and artifact["files"] == []
    assert content["working_file_note"].startswith("could not build the failed-rows file: ")


def test_unexpected_error_building_working_copy_is_not_a_tool_failure_and_logs_only_its_type(monkeypatch, caplog):
    from openpyxl.utils.exceptions import IllegalCharacterError

    def boom(*a, **k):
        raise IllegalCharacterError("secret-cell-value \x01")
    monkeypatch.setattr(up, "build_rows_file", boom)
    store = new_store()
    f = stored(store)
    with caplog.at_level("INFO"):
        content, _ = _partial(store, f)
    assert content["ok"] is True and content["saved"] == 1 and content["failed"] == 2
    assert content["working_file_id"] is None
    assert content["working_file_note"].startswith("could not build the failed-rows file: ")
    assert "secret-cell-value" not in content["working_file_note"]
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "secret-cell-value" not in logged and "IllegalCharacterError" in logged


def test_working_file_note_absent_when_the_working_copy_was_built():
    store = new_store()
    content, _ = _partial(store, stored(store))
    assert content["working_file_id"] and content["working_file_note"] is None


# --- M4: sheet readers and propose_edits follow the gating of the sheet's kind -----------------------
PRODUCT_ONLY = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER",
                           role="Catalog Manager", allowed_modules={"PRT003"})  # PRT003, not a dealer-upload role
DEALER_ONLY = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER",
                          role="Partner Admin", allowed_modules=set())


def test_product_uploader_without_a_dealer_role_gets_the_readers_and_propose_edits():
    names = {t.name for t in file_tools_for("PARTNER", {"PRT003"}, "Catalog Manager")}
    assert {"get_product_template", "bulk_upload_products"} | READERS <= names
    assert names.isdisjoint({"get_dealer_template", "bulk_upload_dealers"})
    assert READERS <= {t.name for t in file_tools_for("PARTNER", set(), "Partner Admin")}
    assert {t.name for t in file_tools_for("PARTNER", set(), "Catalog Manager")} == set()


def _reader(name, args, store, ctx):
    tool = next(t for t in FILE_REGISTRY if t.name == name)
    return run(tool, args, Backend(), store, ctx=ctx)[0]


def test_readers_follow_the_gating_of_the_sheet_kind():
    store = new_store()
    products = stored(store)
    dealers = stored(store, kind="dealers", content=DEALERS_CSV, name="dealers.csv")
    for name, args in (("sheet_info", {}), ("read_rows", {"start_row": 2, "end_row": 2})):
        assert _reader(name, {"file_id": products.file_id, **args}, store, PRODUCT_ONLY)["ok"] is True
        assert _reader(name, {"file_id": dealers.file_id, **args}, store, PRODUCT_ONLY)["ok"] is False
        assert _reader(name, {"file_id": dealers.file_id, **args}, store, DEALER_ONLY)["ok"] is True
        assert _reader(name, {"file_id": products.file_id, **args}, store, DEALER_ONLY)["ok"] is False


def test_propose_edits_follows_the_gating_of_the_sheet_kind():
    store = new_store()
    edits = [{"row": 2, "column": "UOM", "new": "kg", "reason": "r"}]
    for kind, content, allowed, refused in (("products", PRODUCTS_CSV, PRODUCT_ONLY, DEALER_ONLY),
                                            ("dealers", DEALERS_CSV, DEALER_ONLY, PRODUCT_ONLY)):
        w = store.put("u1", f"{kind}-failed-rows.csv", content, kind="working")
        w.inspection = {"kind": kind, "rows": 1, "allowed": True, "problem": None}
        out = _reader("propose_edits", {"file_id": w.file_id, "edits": edits}, store, refused)
        assert out["ok"] is False and "access" in out["error"]
        out = _reader("propose_edits", {"file_id": w.file_id, "edits": [{**edits[0], "column": "Nope"}]},
                      store, allowed)
        assert out["ok"] is True  # passes the gate (the edit itself is rejected by the policy)


# --- M3: one definition of who may upload what ---------------------------------------------------
def test_upload_kinds_is_defined_once_and_used_by_the_attach_endpoint():
    from app import main
    from tools import files as ft
    assert ft.PRODUCT_UPLOAD_MODULE == "PRT003" and ft.PRODUCT_UPLOAD_PORTALS == ("PARTNER",)
    assert main.allowed_kinds(CTX) == ft.upload_kinds("PARTNER", {"PRT003"}, "Partner Admin") == {"products", "dealers"}
    assert ft.upload_kinds("PARTNER", {"PRT003"}, "Catalog Manager") == {"products"}
    assert ft.upload_kinds("DEALER", set(), "dealer") == {"dealers", "non_partner_products"}
    assert ft.upload_kinds("SUB_DEALER", set(), "Sub-Dealer Admin") == {"dealers"}
    assert ft.upload_kinds("DEALER", {"PRT003"}, "Farmer") == set()
    assert ft.upload_kinds("PLATFORM", {"PRT003"}, "Super Admin") == {"dealers", "partners"}
    assert ft.upload_kinds("PLATFORM", set(), "Platform Admin") == {"dealers", "partners"}
    assert ft.upload_kinds("PARTNER", set(), "Partner Admin") == {"dealers"}
    assert ft.upload_kinds("PLATFORM", set(), "Support Executive") == set()
    for name in ("get_product_template", "bulk_upload_products"):
        meta = next(t for t in FILE_REGISTRY if t.name == name).metadata
        assert meta["module"] == ft.PRODUCT_UPLOAD_MODULE and meta["portals"] == list(ft.PRODUCT_UPLOAD_PORTALS)

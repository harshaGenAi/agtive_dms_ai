"""Backend file helpers (fetch_bytes, fetch_json, post_multipart) and the template header cache."""
import asyncio
from urllib.parse import urlsplit

import httpx
import pytest

from app.core.config import settings
from app.session.context import UserContext
from app.files.templates import TEMPLATE_PATHS, template_headers, upload_limit_mb
from tools._base import BackendError, fetch_bytes, fetch_json, post_multipart

CTX = UserContext(token="user-token-123", org_id="o1", org_type="PARTNER")
CSV = b"Name,Price\nA,1\n"


def run(coro):
    return asyncio.run(coro)


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_fetch_bytes_sends_user_token_and_reads_filename():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers["authorization"]
        seen["method"] = req.method
        seen["url"] = str(req.url)
        return httpx.Response(200, content=b"abc", headers={
            "content-type": "text/csv", "content-disposition": 'attachment; filename="tpl.csv"'})

    async def go():
        async with client(handler) as http:
            return await fetch_bytes(CTX, http, "/x/template")

    content, name, ctype = run(go())
    assert (content, name, ctype) == (b"abc", "tpl.csv", "text/csv")
    assert seen["auth"] == "Bearer user-token-123" and seen["method"] == "GET"
    assert seen["url"] == f"{settings.base_url}/x/template"


def test_fetch_bytes_filename_falls_back_to_last_path_segment():
    async def go():
        async with client(lambda r: httpx.Response(200, content=b"z")) as http:
            return await fetch_bytes(CTX, http, "/x/template.xlsx")

    assert run(go())[1] == "template.xlsx"


def test_fetch_bytes_403_raises_backend_error_with_access_message():
    async def go():
        async with client(lambda r: httpx.Response(403)) as http:
            await fetch_bytes(CTX, http, "/x")

    with pytest.raises(BackendError) as ei:
        run(go())
    assert ei.value.status == 403
    assert ei.value.message == "You don't have access to this."


def test_fetch_json_maps_404_and_transport_errors():
    async def not_found():
        async with client(lambda r: httpx.Response(404)) as http:
            await fetch_json(CTX, http, "/x")

    def boom(req):
        raise httpx.ConnectError("down")

    async def down():
        async with client(boom) as http:
            await fetch_json(CTX, http, "/x")

    with pytest.raises(BackendError) as e1:
        run(not_found())
    assert e1.value.message == "Nothing found for that request."
    with pytest.raises(BackendError) as e2:
        run(down())
    assert e2.value.message == "The backend could not be reached."


def test_fetch_json_returns_parsed_body_and_passes_params():
    seen = {}

    def handler(req):
        seen["q"] = dict(req.url.params)
        return httpx.Response(200, json={"a": 1})

    async def go():
        async with client(handler) as http:
            return await fetch_json(CTX, http, "/x", params={"k": "v"})

    assert run(go()) == {"a": 1}
    assert seen["q"] == {"k": "v"}


def test_post_multipart_sends_file_part_and_user_token_to_exact_path():
    seen = {}

    def handler(req):
        seen["method"] = req.method
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        seen["ctype"] = req.headers["content-type"]
        seen["body"] = req.content
        return httpx.Response(200, json={"ok": True})

    async def go():
        async with client(handler) as http:
            return await post_multipart(
                CTX, http, "/dealers/bulk-upload", {"file": ("rows.csv", CSV, "text/csv")})

    assert run(go()) == {"ok": True}
    assert seen["method"] == "POST"
    assert seen["url"] == f"{settings.base_url}/dealers/bulk-upload"
    assert seen["auth"] == "Bearer user-token-123"
    assert seen["ctype"].startswith("multipart/form-data")
    assert b'name="file"' in seen["body"] and b'filename="rows.csv"' in seen["body"] and CSV in seen["body"]


def test_post_multipart_timeout_raises_backend_error_status_zero():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    async def go():
        async with client(handler) as http:
            await post_multipart(CTX, http, "/p", {"file": ("a.csv", CSV, "text/csv")})

    with pytest.raises(BackendError) as ei:
        run(go())
    assert ei.value.status == 0
    assert ei.value.message == "The backend did not answer in time."


def test_post_multipart_error_status_maps_message():
    async def go():
        async with client(lambda r: httpx.Response(403)) as http:
            await post_multipart(CTX, http, "/p", {"file": ("a.csv", CSV, "text/csv")})

    with pytest.raises(BackendError) as ei:
        run(go())
    assert ei.value.status == 403
    assert ei.value.detail is None


def _post_error(response):
    async def go():
        async with client(lambda r: response) as http:
            await post_multipart(CTX, http, "/p", {"file": ("a.csv", CSV, "text/csv")})

    with pytest.raises(BackendError) as ei:
        run(go())
    return ei.value


def test_backend_error_detail_from_message_or_detail_for_400_413_422():
    e = _post_error(httpx.Response(400, json={"message": "Could not parse file: bad header"}))
    assert e.status == 400 and e.detail == "Could not parse file: bad header"
    e = _post_error(httpx.Response(413, json={"detail": "  File too large  "}))
    assert e.detail == "File too large"
    e = _post_error(httpx.Response(422, json={"detail": "Missing file"}))
    assert e.detail == "Missing file"


def test_backend_error_detail_is_scrubbed_trimmed_and_string_only():
    e = _post_error(httpx.Response(400, json={"message": "bad row for a.b@example.com mobile 9876543210"}))
    assert "a.b@example.com" not in e.detail and "9876543210" not in e.detail
    e = _post_error(httpx.Response(400, json={"message": "x" * 500}))
    assert len(e.detail) == 200
    e = _post_error(httpx.Response(422, json={"detail": [{"loc": ["body", "file"], "msg": "required"}]}))
    assert e.detail is None
    e = _post_error(httpx.Response(400, content=b"not json"))
    assert e.detail is None


def test_backend_error_detail_absent_for_other_statuses():
    assert _post_error(httpx.Response(500, json={"message": "stack trace"})).detail is None
    assert _post_error(httpx.Response(403, json={"message": "no"})).detail is None


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_template_headers_cached_within_ttl_and_refetched_after():
    calls = []

    def handler(req):
        calls.append(req.url.path.removeprefix(urlsplit(settings.base_url).path))
        return httpx.Response(200, content=CSV, headers={
            "content-disposition": 'attachment; filename="products.csv"'})

    clock, cache = Clock(), {}

    async def go():
        async with client(handler) as http:
            a = await template_headers(CTX, http, {"products"}, cache=cache, clock=clock)
            clock.t += settings.TEMPLATE_CACHE_SECONDS - 1
            b = await template_headers(CTX, http, {"products"}, cache=cache, clock=clock)
            n_before = len(calls)
            clock.t += 2
            c = await template_headers(CTX, http, {"products"}, cache=cache, clock=clock)
            return a, b, c, n_before

    a, b, c, n_before = run(go())
    assert a == b == c == {"products": ["Name", "Price"]}
    assert n_before == 1 and len(calls) == 2
    assert calls[0] == TEMPLATE_PATHS["products"]


def test_template_headers_omits_kind_when_backend_refuses():
    def handler(req):
        if req.url.path.endswith(TEMPLATE_PATHS["dealers"]):
            return httpx.Response(403)
        return httpx.Response(200, content=CSV, headers={
            "content-disposition": 'attachment; filename="products.csv"'})

    async def go():
        async with client(handler) as http:
            return await template_headers(CTX, http, {"products", "dealers"}, cache={}, clock=Clock())

    assert run(go()) == {"products": ["Name", "Price"]}


def test_upload_limit_reads_live_response_key():
    # Shape from admin_routers.read_upload_size_limit: {"data": {"file_upload_size_limit_mb": N}}
    async def go():
        async with client(lambda r: httpx.Response(
                200, json={"code": 200, "status": True, "data": {"file_upload_size_limit_mb": 25}})) as http:
            return await upload_limit_mb(CTX, http)

    assert run(go()) == 25


def test_upload_limit_falls_back_when_endpoint_fails():
    async def go():
        async with client(lambda r: httpx.Response(500)) as http:
            return await upload_limit_mb(CTX, http)

    assert run(go()) == settings.FALLBACK_UPLOAD_LIMIT_MB


def test_upload_limit_falls_back_on_unexpected_shape():
    async def go():
        async with client(lambda r: httpx.Response(200, json={"data": {"other": 1}})) as http:
            return await upload_limit_mb(CTX, http)

    assert run(go()) == settings.FALLBACK_UPLOAD_LIMIT_MB


def test_dealer_template_cache_is_per_org_type_and_role_but_products_cache_is_shared():
    # The backend serves a different dealer template per caller (Dealer -> sub-dealer template,
    # Sub-Dealer Admin -> retailer template, ...); product templates are the same for everyone.
    by_token = {"dealer-tok": b"Organization Name,PAN\nA,B\n",
                "partner-tok": b"Organization Name,Network Type,Parent Dealer ID,PAN\nA,B,C,D\n"}
    calls = []

    def handler(req):
        token = req.headers["authorization"].removeprefix("Bearer ")
        calls.append((token, req.url.path.rsplit("/bulk-upload", 1)[0].rsplit("/", 1)[-1]))
        body = by_token[token] if req.url.path.endswith(TEMPLATE_PATHS["dealers"]) else CSV
        return httpx.Response(200, content=body, headers={"content-disposition": 'attachment; filename="t.csv"'})

    dealer = UserContext(token="dealer-tok", user_id="d1", org_type="DEALER", role="Dealer")
    partner = UserContext(token="partner-tok", user_id="p1", org_type="PARTNER", role="Partner Admin")
    clock, cache = Clock(), {}

    async def go():
        async with client(handler) as http:
            a = await template_headers(dealer, http, {"dealers"}, cache=cache, clock=clock)
            b = await template_headers(partner, http, {"dealers", "products"}, cache=cache, clock=clock)
            c = await template_headers(dealer, http, {"dealers", "products"}, cache=cache, clock=clock)
            return a, b, c

    a, b, c = run(go())
    assert a["dealers"] == ["Organization Name", "PAN"]
    assert b["dealers"] == ["Organization Name", "Network Type", "Parent Dealer ID", "PAN"]
    assert c["dealers"] == a["dealers"]          # the dealer's own cached template, not the partner's
    assert b["products"] == c["products"] == ["Name", "Price"]
    # dealers fetched once per (org type, role); products once for everyone
    assert [t for t, kind in calls if kind == "dealers"] == ["dealer-tok", "partner-tok"]
    assert [t for t, kind in calls if kind == "products"] == ["partner-tok"]

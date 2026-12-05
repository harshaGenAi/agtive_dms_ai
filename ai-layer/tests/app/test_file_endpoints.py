import pytest
from fastapi.testclient import TestClient

from app import main
from app.session.context import UserContext

PRODUCT_HEADERS = ["Name", "SKU", "Price"]
CSV = b"Name,SKU,Price\nWidget,W1,10\nGadget,G1,20\n"


def _ctx(user="u1", role="Partner Admin", org="PARTNER", modules=("PRT003",)):
    return UserContext(token="t", user_id=user, org_id="o", org_type=org,
                       allowed_modules=set(modules), role=role)


@pytest.fixture
def client(monkeypatch):
    state = {"ctx": _ctx(), "limit": 1, "kinds_asked": []}

    async def fake_headers(ctx, http, kinds, *a, **k):
        state["kinds_asked"].append(set(kinds))
        return {"products": PRODUCT_HEADERS} if "products" in kinds else {}

    async def fake_limit(ctx, http):
        return state["limit"]

    monkeypatch.setattr(main, "template_headers", fake_headers)
    monkeypatch.setattr(main, "upload_limit_mb", fake_limit)

    async def ctx_dep():
        return state["ctx"]

    main.app.dependency_overrides[main.current_context] = ctx_dep
    with TestClient(main.app) as c:
        c.state = state
        yield c
    main.app.dependency_overrides.clear()


def _post(c, name="p.csv", data=CSV):
    return c.post("/chat/files", files={"file": (name, data, "application/octet-stream")})


def test_attach_csv_returns_inspection_for_products_sheet(client):
    r = _post(client)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["name"] == "p.csv" and b["size"] == len(CSV) and b["file_id"]
    assert b["inspection"]["kind"] == "products" and b["inspection"]["allowed"] is True
    assert b["inspection"]["rows"] == 2
    assert client.state["kinds_asked"] == [{"products", "dealers"}]


def test_attach_rejects_unknown_types_and_empty_and_oversize_files_before_storing(client):
    assert _post(client, "a.exe", b"MZ").status_code == 400
    assert _post(client, "a.csv", b"").status_code == 400
    r = _post(client, "big.csv", b"a" * (1024 * 1024 + 1))
    assert r.status_code == 413
    assert client.app.state.files._files == {}


def test_attach_garbled_non_utf8_csv_returns_400_with_message(client):
    r = _post(client, "g.csv", b"Name,SKU\n\xff\xfe\xfa,1\n")
    assert r.status_code == 400
    assert "UTF-8" in r.json()["detail"]


def test_attach_when_role_cannot_upload_gives_role_not_allowed(client):
    client.state["ctx"] = _ctx(role="Support Executive", org="PLATFORM", modules=())
    r = _post(client)
    assert r.status_code == 200
    assert r.json()["inspection"]["problem"] == "role_not_allowed"
    assert r.json()["inspection"]["allowed"] is False
    assert client.state["kinds_asked"] == []  # never fetch templates for kinds the user may not upload


def test_attach_same_content_after_upload_adds_duplicate_warning(client):
    first = _post(client).json()["file_id"]
    client.app.state.files.get("u1", first).consumed = True
    r = _post(client)
    assert any("already" in w.lower() for w in r.json()["inspection"]["warnings"])


def test_attach_past_the_per_user_cap_returns_429(client):
    from app.core.config import settings
    for i in range(settings.MAX_FILES_PER_USER):
        assert _post(client, "p.csv", CSV + b"x%d,1" % i).status_code == 200  # distinct bytes each time
    r = _post(client)
    assert r.status_code == 429
    assert "Too many files attached" in r.json()["detail"]


def test_download_only_for_owner(client):
    fid = _post(client, "p.csv").json()["file_id"]
    r = client.get(f"/chat/files/{fid}")
    assert r.status_code == 200 and r.content == CSV
    assert r.headers["content-disposition"].startswith("attachment")
    client.state["ctx"] = _ctx(user="u2")
    assert client.get(f"/chat/files/{fid}").status_code == 404


def test_download_filename_is_escaped(client):
    fid = _post(client, 'we"ird\u00e9\r\nx.csv').json()["file_id"]
    cd = client.get(f"/chat/files/{fid}").headers["content-disposition"]
    assert "\r" not in cd and "\n" not in cd and 'we"ird' not in cd
    assert "filename*=UTF-8''" in cd


def test_confirm_sets_flag_only_for_allowed_inspection_else_409(client):
    ok = _post(client).json()["file_id"]
    r = client.post(f"/chat/files/{ok}/confirm")
    assert r.status_code == 200 and r.json() == {"file_id": ok, "confirmed": True}
    assert client.app.state.files.get("u1", ok).confirmed is True
    # a consumed file can be confirmed again (the duplicate card asks for exactly that); it stays consumed
    used = client.app.state.files.get("u1", ok)
    used.consumed, used.confirmed = True, False
    assert client.post(f"/chat/files/{ok}/confirm").status_code == 200
    assert used.confirmed is True and used.consumed is True
    # not allowed inspection
    bad = _post(client, "b.csv", b"Foo,Bar\n1,2\n").json()["file_id"]
    assert client.post(f"/chat/files/{bad}/confirm").status_code == 409
    assert client.app.state.files.get("u1", bad).confirmed is False
    # problem set although allowed is true; and wrong kind
    f = client.app.state.files.get("u1", _post(client).json()["file_id"])
    f.inspection = {**f.inspection, "problem": "x"}
    assert client.post(f"/chat/files/{f.file_id}/confirm").status_code == 409
    f.inspection = {**f.inspection, "problem": None}
    f.kind = "template"
    assert client.post(f"/chat/files/{f.file_id}/confirm").status_code == 409
    # companion has no inspection; other user gets 404
    z = client.app.state.files.put("u1", "c.zip", b"PK", kind="companion")
    assert client.post(f"/chat/files/{z.file_id}/confirm").status_code == 409
    client.state["ctx"] = _ctx(user="u2")
    assert client.post(f"/chat/files/{ok}/confirm").status_code == 404


def test_delete_removes_file(client):
    fid = _post(client).json()["file_id"]
    assert client.delete(f"/chat/files/{fid}").status_code == 200
    assert client.get(f"/chat/files/{fid}").status_code == 404
    assert client.delete(f"/chat/files/{fid}").status_code in (200, 404)


def test_attach_strips_path_from_name(client):
    assert _post(client, "C:" + chr(92) + "x" + chr(92) + "y/z.csv").json()["name"] == "z.csv"


def test_attach_partial_template_outage_gives_template_unavailable(client, monkeypatch):
    async def only_products(ctx, http, kinds, *a, **k):
        return {"products": PRODUCT_HEADERS}

    monkeypatch.setattr(main, "template_headers", only_products)
    dealers = b"Dealer Name,PAN Number\nA,B\n"
    r = _post(client, "d.csv", dealers)
    assert r.json()["inspection"]["problem"] == "template_unavailable"
    assert r.json()["inspection"]["allowed"] is False
    assert _post(client).json()["inspection"]["kind"] == "products"


def test_every_file_endpoint_refuses_a_user_without_an_id_with_403(client):
    # a file stored under the None owner must stay unreachable too
    stray = client.app.state.files.put(None, "p.csv", CSV)
    stray.inspection = {"kind": "products", "allowed": True, "problem": None}
    client.state["ctx"] = _ctx(user=None)
    fid = stray.file_id
    calls = [
        lambda: _post(client),
        lambda: client.get(f"/chat/files/{fid}"),
        lambda: client.post(f"/chat/files/{fid}/confirm"),
        lambda: client.delete(f"/chat/files/{fid}"),
        lambda: client.post(f"/chat/files/{fid}/edits/approve", json={"proposal_id": "p"}),
        lambda: client.post(f"/chat/files/{fid}/edits/reject", json={"proposal_id": "p"}),
    ]
    for call in calls:
        r = call()
        assert r.status_code == 403, r.text
        assert "signed-in user" in r.json()["detail"]
    assert stray.confirmed is False
    assert list(client.app.state.files._files) == [fid]  # nothing stored, nothing deleted


def test_download_is_never_sniffed_as_another_content_type(client):
    fid = _post(client).json()["file_id"]
    assert client.get(f"/chat/files/{fid}").headers["x-content-type-options"] == "nosniff"


def test_readme_describes_delete_and_the_memory_footprint_truthfully():
    from pathlib import Path
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    assert "discards a file (and its companion `.zip`)" not in readme
    assert "deletes only that file" in readme
    assert "no global memory cap" in readme


def test_attach_pdf_is_stored_as_a_companion_and_never_inspected(client):
    r = _post(client, "brand-auth.pdf", b"%PDF-1.4 certificate")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["name"] == "brand-auth.pdf" and b["inspection"] is None
    stored = client.app.state.files.get("u1", b["file_id"])
    assert stored.kind == "companion" and client.state["kinds_asked"] == []  # no template fetched for a PDF


def test_attach_refuses_a_file_named_pdf_that_is_not_a_pdf(client):
    r = _post(client, "fake.pdf", b"MZ\x90 not a pdf")
    assert r.status_code == 400 and "valid PDF" in r.json()["detail"]
    assert client.app.state.files._files == {}


def test_a_chat_turn_may_carry_six_files_but_not_seven():
    import pytest
    from pydantic import ValidationError
    from app.main import ChatRequest
    assert len(ChatRequest(message="x", file_ids=[str(i) for i in range(6)]).file_ids) == 6
    with pytest.raises(ValidationError):
        ChatRequest(message="x", file_ids=[str(i) for i in range(7)])

"""Staged edit proposals on a working copy, and the approve / reject endpoints.

The model can only STAGE edits (propose_edits). Only the user's Approve button (the endpoint) changes
the working copy's bytes and confirms it; the re-upload then goes through the normal upload tool.
"""
import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app import main
from app.chat import SYSTEM_PROMPT, ChatEngine
from app.files import FileStore
from app.session import UserContext
from app.sheets import parse_sheet
from tests.test_chat import FakeChat, ask_tools
from tools import FILE_REGISTRY
from tools.files import uploads as up

CTX = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER", role="Partner Admin",
                  allowed_modules={"PRT003"})
INSPECTION = {"kind": "products", "rows": 2, "allowed": True, "problem": None, "needs_companion": False,
              "warnings": [], "header_match": True, "missing_columns": [], "extra_columns": [], "empty_rows": 0}
WORKING_CSV = (b"Product Name,UOM,Brand,MRP,Storage Guidelines\n"
               b"B,xx,Nope,10,keep dry\n"
               b"C,kg,Acme,12,cool\n")
UOMS = httpx.Response(200, json={"data": [{"name": "kg"}, {"name": "litre"}]})
BRANDS = httpx.Response(200, json={"data": [{"name": "Acme Agro"}]})


def tool(name):
    return next(t for t in FILE_REGISTRY if t.name == name)


class Backend:
    """MockTransport handler that records requests and answers per path suffix."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, req):
        self.requests.append(req)
        for suffix, answer in self.routes.items():
            if req.url.path.endswith(suffix):
                return answer(req) if callable(answer) else answer
        raise AssertionError(f"unexpected request {req.method} {req.url.path}")

    def paths(self):
        return [r.url.path for r in self.requests]


def new_store():
    return FileStore(ttl=1800, max_per_user=10)


def working(store, owner="u1", content=WORKING_CSV, row_map=None, kind="working"):
    f = store.put(owner, "p-failed-rows.csv", content, kind=kind, source_id="orig")
    f.row_map = dict(row_map or {2: 3, 3: 5})
    f.inspection = dict(INSPECTION)
    return f


def run(name, args, store, backend=None, ctx=CTX):
    backend = backend or Backend()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as http:
            msg = await tool(name).ainvoke({"type": "tool_call", "id": "c1", "name": name, "args": args},
                                           config={"configurable": {"user_ctx": ctx, "http": http, "files": store}})
            return json.loads(msg.content), msg.artifact
    return asyncio.run(go())


def propose(store, file_id, edits, backend=None, ctx=CTX):
    return run("propose_edits", {"file_id": file_id, "edits": edits}, store, backend, ctx)


def edit(row, column, new, reason="fix"):
    return {"row": row, "column": column, "new": new, "reason": reason}


# --- the tool -------------------------------------------------------------------------------------
def test_propose_edits_stages_accepted_edits_and_returns_proposal_card_with_original_row_numbers():
    store = new_store()
    w = working(store)
    backend = Backend({"/uoms/": UOMS})
    content, artifact = propose(store, w.file_id, [edit(2, "UOM", "KG", "UOM xx does not exist"),
                                                   edit(3, "storage guidelines", "Cool")], backend)

    assert content["accepted"] == 2 and content["rejected"] == [] and content["needs_user"] == []
    [lookup] = backend.requests  # only the lookup the edits touch (UOM), with the user's own token
    assert lookup.method == "GET" and lookup.url.path.endswith("/uoms/")
    assert lookup.headers["authorization"] == "Bearer t"
    # staged in WORKING-copy numbering, with the old value read from the sheet and the canonical new value
    assert [(e["row"], e["column"], e["old"], e["new"]) for e in w.staged] == [
        (2, "UOM", "xx", "kg"), (3, "Storage Guidelines", "cool", "Cool")]
    assert w.content == WORKING_CSV and w.confirmed is False  # nothing applied
    assert artifact["ok"] is True and artifact["endpoint"] == "local"
    [card] = artifact["cards"]
    assert card["type"] == "edit_proposal" and card["file_id"] == w.file_id
    assert card["label"] == "Apply fixes and re-upload 2 rows"
    # the card shows the user's ORIGINAL row numbers (row_map)
    assert [(e["row"], e["column"], e["old"], e["new"]) for e in card["edits"]] == [
        (3, "UOM", "xx", "kg"), (5, "Storage Guidelines", "cool", "Cool")]
    assert all(e["reason"] for e in card["edits"])


def test_propose_edits_rejects_blocked_columns_and_lists_them_in_needs_user():
    store = new_store()
    w = working(store)
    backend = Backend({"/brands/": BRANDS})
    content, artifact = propose(store, w.file_id, [edit(2, "MRP", "11"), edit(2, "Product Name", "b"),
                                                   edit(2, "Brand", "acme agro"), edit(3, "UOM", "gallon"),
                                                   edit(3, "Storage Guidelines", "freezer")], backend)
    assert content["accepted"] == 1
    assert sorted(content["needs_user"]) == ["MRP", "Product Name", "Storage Guidelines"]
    rejected = {(r["row"], r["column"]) for r in content["rejected"]}
    assert rejected == {(2, "MRP"), (2, "Product Name"), (3, "UOM"), (3, "Storage Guidelines")}
    assert all(r["reason"] for r in content["rejected"])
    assert [(e["column"], e["new"]) for e in w.staged] == [("Brand", "Acme Agro")]
    assert [e["row"] for e in artifact["cards"][0]["edits"]] == [3]
    # only the lookups the edits touch are fetched (no /categories/)
    assert sorted({p.rsplit("/", 2)[-2] for p in backend.paths()}) == ["brands", "uoms"]


def test_propose_edits_refuses_non_working_or_foreign_file_and_makes_no_backend_request_except_lookups():
    store = new_store()
    upload = working(store, kind="upload")
    foreign = working(store, owner="u2")
    consumed = working(store)
    consumed.consumed = True
    for f in (upload, foreign, consumed):
        backend = Backend()
        content, artifact = propose(store, f.file_id, [edit(2, "UOM", "kg")], backend)
        assert content["ok"] is False and artifact["ok"] is False and "cards" not in artifact
        assert backend.requests == [] and f.staged == []
    content, _ = propose(store, "nope", [edit(2, "UOM", "kg")])
    assert content["ok"] is False
    assert "not found" in propose(store, foreign.file_id, [edit(2, "UOM", "kg")])[0]["error"].lower()
    # no lookup is touched: no backend request at all
    mine = working(store)
    backend = Backend()
    content, _ = propose(store, mine.file_id, [edit(3, "Storage Guidelines", "COOL")], backend)
    assert content["accepted"] == 1 and backend.requests == []
    # a products working copy needs the catalog module
    no_prt003 = UserContext(token="t", user_id="u1", org_id="P", org_type="PARTNER", role="Partner Admin",
                            allowed_modules=set())
    content, _ = propose(store, mine.file_id, [edit(3, "Storage Guidelines", "Cool")], ctx=no_prt003)
    assert content["ok"] is False


def test_second_proposal_replaces_the_first():
    store = new_store()
    w = working(store)
    propose(store, w.file_id, [edit(2, "UOM", "kg"), edit(3, "Storage Guidelines", "Cool")],
            Backend({"/uoms/": UOMS}))
    assert len(w.staged) == 2
    content, artifact = propose(store, w.file_id, [edit(3, "Storage Guidelines", "COOL")])
    assert content["accepted"] == 1
    assert [(e["row"], e["new"]) for e in w.staged] == [(3, "COOL")]
    assert [e["new"] for e in artifact["cards"][0]["edits"]] == ["COOL"]
    # a proposal with nothing acceptable leaves nothing staged and no card
    content, artifact = propose(store, w.file_id, [edit(2, "MRP", "1")])
    assert content["accepted"] == 0 and w.staged == [] and artifact.get("cards", []) == []


def test_sensitive_values_shown_to_the_model_are_masked():
    from tools.files.edits import _masked
    assert _masked("Contact Mobile", "9876543210") == "******3210"
    assert _masked("GST Number", "22ABCDE1234F1Z5") == "***"
    assert _masked("UOM", "kg") == "kg"


# --- endpoints ------------------------------------------------------------------------------------
@pytest.fixture
def client():
    state = {"ctx": CTX}

    async def ctx_dep():
        return state["ctx"]

    main.app.dependency_overrides[main.current_context] = ctx_dep
    with TestClient(main.app) as c:
        c.state = state
        c.store = c.app.state.files
        yield c
    main.app.dependency_overrides.clear()


def staged_file(store):
    w = working(store)
    propose(store, w.file_id, [edit(2, "UOM", "kg"), edit(3, "Storage Guidelines", "Cool")],
            Backend({"/uoms/": UOMS}))
    assert len(w.staged) == 2
    return w


def test_approve_applies_edits_confirms_the_file_and_clears_staged(client):
    w = staged_file(client.store)
    old_sha = w.sha256
    r = client.post(f"/chat/files/{w.file_id}/edits/approve")
    assert r.status_code == 200, r.text
    assert r.json() == {"file_id": w.file_id, "applied": 2}
    rows = parse_sheet(w.content, w.name).rows
    assert [(x.values["UOM"], x.values["Storage Guidelines"]) for x in rows] == [("kg", "keep dry"), ("kg", "Cool")]
    assert w.sha256 != old_sha and w.staged == [] and w.confirmed is True and w.consumed is False
    assert w.row_map == {2: 3, 3: 5}
    # approving again: nothing staged any more
    assert client.post(f"/chat/files/{w.file_id}/edits/approve").status_code == 409


def test_approve_with_nothing_staged_is_409_and_reject_clears(client):
    store = client.store
    w = working(store)
    r = client.post(f"/chat/files/{w.file_id}/edits/approve")
    assert r.status_code == 409 and r.json()["detail"]
    w = staged_file(store)
    r = client.post(f"/chat/files/{w.file_id}/edits/reject")
    assert r.status_code == 200 and r.json() == {"file_id": w.file_id, "applied": 0}
    assert w.staged == [] and w.content == WORKING_CSV and w.confirmed is False
    assert client.post(f"/chat/files/{w.file_id}/edits/approve").status_code == 409
    # not a working copy, or already uploaded: 409, nothing changes
    up_file = working(store, kind="upload")
    up_file.staged = [{"row": 2, "column": "UOM", "old": "xx", "new": "kg", "reason": "r"}]
    assert client.post(f"/chat/files/{up_file.file_id}/edits/approve").status_code == 409
    used = staged_file(store)
    used.consumed = True
    assert client.post(f"/chat/files/{used.file_id}/edits/approve").status_code == 409
    assert len(used.staged) == 2 and used.content == WORKING_CSV and used.confirmed is False
    # apply_edits fails (ValueError): 409, content unchanged, staged kept
    bad = working(store)
    bad.staged = [{"row": 2, "column": "Ghost", "old": "", "new": "x", "reason": "r"}]
    r = client.post(f"/chat/files/{bad.file_id}/edits/approve")
    assert r.status_code == 409 and r.json()["detail"]
    assert bad.content == WORKING_CSV and len(bad.staged) == 1 and bad.confirmed is False


def test_approve_only_by_owner(client):
    w = staged_file(client.store)
    client.state["ctx"] = UserContext(token="t2", user_id="u2", org_id="PRT00002", org_type="PARTNER",
                                      role="Partner Admin", allowed_modules={"PRT003"})
    for action in ("approve", "reject"):
        r = client.post(f"/chat/files/{w.file_id}/edits/{action}")
        assert r.status_code == 404
    assert len(w.staged) == 2 and w.content == WORKING_CSV and w.confirmed is False


# --- the model has no way to apply ------------------------------------------------------------------
def _args_for(t, file_id):
    args = {}
    for name in t.tool_call_schema.model_json_schema().get("required", []):
        args[name] = {"file_id": file_id, "column": "UOM", "contains": "x",
                      "edits": [edit(2, "UOM", "kg"), edit(3, "Storage Guidelines", "Cool")]}[name]
    return args


def test_model_cannot_apply_edits_no_tool_named_apply_exists():
    names = {t.name for t in FILE_REGISTRY}
    assert "propose_edits" in names
    assert not any(w in n for n in names for w in ("apply", "approve", "confirm", "commit"))
    store = new_store()
    w = working(store)
    any_backend = Backend({"": httpx.Response(200, json={"code": 200, "data": [{"name": "kg"}]})})
    for t in FILE_REGISTRY:
        run(t.name, _args_for(t, w.file_id), store, any_backend)
        assert w.content == WORKING_CSV and w.confirmed is False and w.consumed is False, t.name
    assert len(w.staged) == 2  # propose_edits staged, nothing applied
    # and no tool ever POSTs anything but the bulk-upload paths (refused here: not confirmed)
    assert not any(r.method == "POST" for r in any_backend.requests)


def test_propose_edits_tool_schema_has_edit_items_with_row_column_new_reason():
    t = tool("propose_edits")
    schema = t.tool_call_schema.model_json_schema()
    assert set(schema["required"]) == {"file_id", "edits"}
    assert "config" not in schema["properties"]
    item = schema["properties"]["edits"]["items"]
    if "$ref" in item:
        item = schema["$defs"][item["$ref"].rsplit("/", 1)[-1]]
    assert set(item["required"]) == {"row", "column", "new", "reason"}
    assert "working copy" in t.description.lower()
    from langchain_core.utils.function_calling import convert_to_openai_tool
    params = convert_to_openai_tool(t)["function"]["parameters"]
    assert params["properties"]["edits"]["type"] == "array"


# --- engine cards and prompt -------------------------------------------------------------------------
def test_engine_returns_edit_proposal_card_and_streams_it_after_files(monkeypatch):
    store = new_store()
    w = working(store)
    edits = [edit(3, "Storage Guidelines", "Cool")]

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(Backend())) as http:
            llm = FakeChat(replies=[ask_tools(("propose_edits", {"file_id": w.file_id, "edits": edits}),
                                              ("propose_edits", {"file_id": w.file_id, "edits": edits})),
                                    AIMessage("Here is a fix for you to approve.")])
            return await ChatEngine(llm, http, files=store).answer(CTX, [], "fix it")
    res = asyncio.run(go())
    cards = [c for c in res["cards"] if c["type"] == "edit_proposal"]
    assert len(cards) == 1 and cards[0]["file_id"] == w.file_id      # de-duplicated
    assert cards[0]["edits"][0]["row"] == 5
    assert not any("cards" in s for s in res["sources"])               # cell values not repeated in sources
    # a later proposal that staged nothing withdraws the card
    async def go2():
        async with httpx.AsyncClient(transport=httpx.MockTransport(Backend())) as http:
            llm = FakeChat(replies=[ask_tools(("propose_edits", {"file_id": w.file_id, "edits": edits}),
                                              ("propose_edits", {"file_id": w.file_id,
                                                                 "edits": [edit(2, "MRP", "1")]})),
                                    AIMessage("Only you can change the MRP.")])
            return await ChatEngine(llm, http, files=store).answer(CTX, [], "fix it")
    assert asyncio.run(go2())["cards"] == []

    # SSE: done, followups, then the card
    async def fake_build(token, client=None):
        return CTX
    monkeypatch.setattr(main, "build_context", fake_build)
    monkeypatch.setattr(main.settings, "ANTHROPIC_API_KEY", "k")
    llm = FakeChat(replies=[ask_tools(("propose_edits", {"file_id": "X", "edits": edits})), AIMessage("Approve?")])
    monkeypatch.setattr(main, "create_llm", lambda: llm)
    main._sessions.clear()
    with TestClient(main.app) as c:
        w2 = working(main.app.state.files)
        llm.replies[0] = ask_tools(("propose_edits", {"file_id": w2.file_id, "edits": edits}))
        r = c.post("/chat/stream", json={"message": "fix it"}, headers={"Authorization": "Bearer t"})
    lines = r.text.splitlines()
    kinds = [l[7:] for l in lines if l.startswith("event: ")]
    assert kinds == ["session", "tool", "token", "done", "followups", "card"]
    data = [json.loads(l[6:]) for l in lines if l.startswith("data: ")]
    assert data[-1]["card"]["type"] == "edit_proposal" and data[-1]["card"]["file_id"] == w2.file_id
    assert data[3]["cards"] == [data[-1]["card"]]


def test_system_prompt_covers_readers_and_edit_rules():
    p = SYSTEM_PROMPT
    for phrase in ("read_rows", "find_rows", "propose_edits"):
        assert phrase in p, phrase
    low = p.lower()
    for phrase in ("prices", "mrp", "gst", "dates", "licence", "names", "descriptions", "approve",
                   "never say an edit", "same working-copy file id", "whitespace", "case"):
        assert phrase in low, phrase


# --- the whole loop ---------------------------------------------------------------------------------
ORIGINAL_CSV = b"Product Name,UOM\nA,kg\nB,xx\nC,kg\nD,kg\n"


def upload_body(success, failed, errors):
    return httpx.Response(200, json={"code": 200, "data": {"success": success, "failed": failed,
                                                         "total": success + failed, "errors": errors,
                                                         "warnings": []}})


def test_full_loop_partial_upload_then_propose_then_approve_then_reupload_sends_only_corrected_rows(client):
    store = client.store
    original = store.put("u1", "products.csv", ORIGINAL_CSV)
    original.inspection = {**INSPECTION, "rows": 4}
    original.confirmed = True

    # 1. first upload: B (row 3) and D (row 5) fail
    first = Backend({"/partner/products/bulk-upload": upload_body(2, 2, [
        {"row": 3, "product": "B", "reason": "UOM 'xx' not found"},
        {"row": 5, "product": "D", "reason": "Ceiling Price is required"}]), "/uoms/": UOMS})
    out, _ = run("bulk_upload_products", {"file_id": original.file_id}, store, first)
    assert (out["saved"], out["failed"]) == (2, 2)
    wid = out["working_file_id"]
    w = store.get("u1", wid)
    assert w.row_map == {2: 3, 3: 5} and w.confirmed is False
    assert out["working_row_map"] == {"2": 3, "3": 5}  # how the model finds working-copy rows

    # 2. the model proposes the UOM fix (B is working row 2); not yet uploadable
    content, artifact = propose(store, wid, [edit(2, "UOM", "kg")], Backend({"/uoms/": UOMS}))
    assert content["accepted"] == 1 and artifact["cards"][0]["edits"][0]["row"] == 3
    refused, _ = run("bulk_upload_products", {"file_id": wid}, store, Backend())
    assert refused["ok"] is False and "confirmation" in refused["error"]

    # 3. the user presses Approve
    assert client.post(f"/chat/files/{wid}/edits/approve").json() == {"file_id": wid, "applied": 1}

    # 4. re-upload the same working copy: only B (corrected) and D go out
    second = Backend({"/partner/products/bulk-upload": upload_body(1, 1, [
        {"row": 3, "product": "D", "reason": "Ceiling Price is required"}])})
    out, _ = run("bulk_upload_products", {"file_id": wid}, store, second)
    [post] = [r for r in second.requests if r.method == "POST"]
    sent = parse_sheet(w.content, w.name)
    assert w.content in post.content
    assert [(r.values["Product Name"], r.values["UOM"]) for r in sent.rows] == [("B", "kg"), ("D", "kg")]
    assert b"xx" not in post.content and b"\nA," not in post.content and b"\nC," not in post.content
    assert (out["saved"], out["failed"]) == (1, 1)
    assert [e["row"] for e in out["errors"]] == [5]          # ORIGINAL numbering through both copies
    w2 = store.get("u1", out["working_file_id"])
    assert w2.row_map == {2: 5} and w.consumed is True

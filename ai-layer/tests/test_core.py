import asyncio
import json
import re
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.session import UserContext, _view_modules
from app.trimmer import trim
from tools import REGISTRY, tools_for

CTX = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER", allowed_modules={"PRT005", "PRT011"})
BY_NAME = {t.name: t for t in REGISTRY}
BASE_PATH = urlparse(settings.base_url).path


def invoke(name, args, handler, ctx=CTX):
    """Run one tool the way the chat loop does: a tool call dict plus the run-time config."""
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            call = {"name": name, "args": args, "id": "call1", "type": "tool_call"}
            return await BY_NAME[name].ainvoke(call, {"configurable": {"user_ctx": ctx, "http": http}})
    return asyncio.run(go())


def ok_handler(request):
    return httpx.Response(200, json={"data": [], "total": 0})


class Recorder:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return ok_handler(request)


def test_shipped_tools_are_registered_and_well_formed():
    assert len(REGISTRY) >= 60
    assert len(BY_NAME) == len(REGISTRY), "duplicate tool names"
    for t in REGISTRY:
        assert re.fullmatch(r"[a-z0-9_]{1,64}", t.name)
        assert t.description.strip(), f"{t.name} has no docstring"
        prefixes = {"PARTNER": "PRT", "DEALER": "DLR", "SUB_DEALER": "SDL", "RETAILER": "RET"}
        portal = t.metadata["portals"][0]
        if t.metadata["module"]:
            assert t.metadata["module"].startswith(prefixes[portal]), f"{t.name}: module {t.metadata['module']} does not match {portal}"
        else:  # role-only portals (and menu-less tools) must be locked by role
            assert t.metadata["roles"], f"{t.name}: no module and no roles"
        assert "config" not in t.tool_call_schema.model_json_schema().get("properties", {}), t.name


def test_every_tool_only_sends_a_get_with_the_user_token():
    """Call each tool with a value for every argument; whatever it builds must be a GET with the user's token."""
    def sample(spec):
        if "anyOf" in spec:
            spec = next(s for s in spec["anyOf"] if s.get("type") != "null")
        if "enum" in spec:
            return spec["enum"][0]
        return {"integer": max(spec.get("minimum", 1), 1), "boolean": True}.get(spec.get("type"), "X1")

    for t in REGISTRY:
        rec = Recorder()
        props = t.tool_call_schema.model_json_schema().get("properties", {})
        msg = invoke(t.name, {k: sample(v) for k, v in props.items()}, rec)
        assert msg.status != "error" and json.loads(msg.content)["ok"], f"{t.name}: {msg.content[:200]}"
        assert len(rec.requests) == 1 and rec.requests[0].method == "GET", t.name
        assert rec.requests[0].headers["authorization"] == "Bearer t", t.name
        assert "{" not in rec.requests[0].url.path, f"{t.name} left a placeholder unfilled"


def test_menu_lock_and_portal_lock():
    names = {t.name for t in tools_for("PARTNER", {"PRT005"})}
    assert "list_indents" in names and "list_orders" not in names
    assert tools_for("DEALER", {"PRT005", "PRT011", "PRT001", "PRT004"}) == []  # partner modules grant a dealer nothing
    assert tools_for(None, {"PRT005"}) == []


def test_each_portal_gets_only_its_own_tools():
    everything = {"PRT0%02d" % i for i in range(1, 30)} | {"DLR0%02d" % i for i in range(1, 30)}
    partner = {t.name for t in tools_for("PARTNER", everything)}
    dealer = {t.name for t in tools_for("DEALER", everything)}
    assert partner and dealer and not partner & dealer
    assert "list_indents" in partner and "list_my_indents" in dealer
    assert "list_my_indents" not in partner and "list_indents" not in dealer


def test_dealer_menu_lock():
    names = {t.name for t in tools_for("DEALER", {"DLR004"})}
    assert "list_my_indents" in names and "list_my_orders" not in names


def test_view_modules_reads_menu_shape():
    menu = [{"module_id": "PRT001", "permissions": {"view": True, "edit": False},
             "sub_links": [{"module_id": "PRT020A", "permissions": {"view": True}}]},
            {"module_id": "PRT002", "permissions": {"view": False}}]
    assert _view_modules(menu) == {"PRT001", "PRT020A"}


def test_org_id_comes_from_context_not_model():
    rec = Recorder()
    msg = invoke("get_critical_stock_alerts", {"org_id": "SOMEONE_ELSE", "limit": 5}, rec)
    assert json.loads(msg.content)["ok"]
    url = rec.requests[0].url
    assert url.path == f"{BASE_PATH}/inventories/entity/PRT00001/critical-alerts"
    assert dict(url.params) == {"limit": "5"}


def test_unknown_args_dropped_and_enum_checked():
    rec = Recorder()
    invoke("list_invoices", {"status": "over_due", "evil": "x"}, rec)
    assert dict(rec.requests[0].url.params) == {"status": "over_due"}

    rec = Recorder()
    msg = invoke("list_invoices", {"status": "bogus"}, rec)
    assert rec.requests == [] and json.loads(msg.content)["ok"] is False


def test_limit_above_the_backend_maximum_is_refused_before_any_request():
    rec = Recorder()
    msg = invoke("list_orders", {"limit": 5000}, rec)
    assert rec.requests == [] and json.loads(msg.content)["ok"] is False


def test_path_param_is_url_quoted():
    rec = Recorder()
    invoke("get_order", {"order_id": "../../users"}, rec)
    assert rec.requests[0].url.raw_path.decode().split("?")[0] == f"{BASE_PATH}/orders/get-order/..%2F..%2Fusers"


def test_missing_required_param_is_refused_before_any_request():
    rec = Recorder()
    msg = invoke("get_indent", {}, rec)
    assert rec.requests == [] and json.loads(msg.content)["ok"] is False


def test_tool_without_org_id_in_account_is_refused():
    no_org = UserContext(token="t", user_id="u1", org_type="PARTNER", allowed_modules={"PRT005"})
    rec = Recorder()
    msg = invoke("get_stock_report", {}, rec, ctx=no_org)
    assert rec.requests == [] and json.loads(msg.content)["ok"] is False


def test_trim_limits_rows_and_redacts():
    payload = {"total": 50, "data": [{"id": i, "mobile": "9876543210", "password_hash": "x", "name": "n"} for i in range(30)]}
    data, note = trim(payload, None, 20)
    assert len(data) == 20 and note == {"rows_shown": 20, "rows_total": 50}
    assert "password_hash" not in data[0] and data[0]["mobile"].endswith("3210") and data[0]["mobile"].startswith("*")


def test_tool_result_carries_the_citation_in_the_artifact():
    msg = invoke("list_indents", {"status": "Pending"}, ok_handler)
    assert msg.artifact["endpoint"] == "GET /indents/list-indents" and msg.artifact["ok"] is True
    assert msg.artifact["fetched_at"]


def test_backend_403_is_mapped_without_leaking_the_body():
    def handler(request):
        return httpx.Response(403, json={"detail": "secret internal info"})

    msg = invoke("list_indents", {}, handler)
    out = json.loads(msg.content)
    assert out["ok"] is False and "secret" not in msg.content


def test_backend_down_is_a_readable_error_not_a_crash():
    def handler(request):
        raise httpx.ConnectError("boom")

    out = json.loads(invoke("list_indents", {}, handler).content)
    assert out["ok"] is False and "could not be reached" in out["error"]


DEALER_CTX = UserContext(token="t", user_id="u9", org_id="DLR00007", org_type="DEALER", allowed_modules={"DLR001", "DLR008"})


def test_dealer_dashboard_uses_the_dealers_own_id():
    rec = Recorder()
    invoke("get_my_dashboard", {"period": 90, "org_id": "DLR99999"}, rec, ctx=DEALER_CTX)
    assert rec.requests[0].url.path == f"{BASE_PATH}/dealers/DLR00007/dashboard-overview"
    assert dict(rec.requests[0].url.params) == {"period": "90"}


def test_parent_dealer_id_comes_from_the_login_not_the_model():
    """GET /dealers/sub-dealer-summary takes the parent id as a query parameter. It must be the
    caller's own, whatever the model sends."""
    rec = Recorder()
    invoke("list_my_sub_dealers", {"parent_dealer_id": "SOMEONE_ELSE", "status": "pending"}, rec, ctx=DEALER_CTX)
    params = dict(rec.requests[0].url.params)
    assert params["parent_dealer_id"] == "DLR00007" and params["status"] == "pending"


def test_dealer_tools_never_use_the_unscoped_dealer_routes():
    """GET /dealers/ and GET /dealers/{id} are unscoped for non-partner callers and return PAN and
    bank data (doc 12). A dealer tool may use /dealers/{org_id}/... or the sub-dealer summary only."""
    def sample(spec):
        if "anyOf" in spec:
            spec = next(x for x in spec["anyOf"] if x.get("type") != "null")
        return spec["enum"][0] if "enum" in spec else {"integer": 7, "boolean": True}.get(spec.get("type"), "X1")

    for t in REGISTRY:
        if t.metadata["portals"] != ["DEALER"]:
            continue
        rec = Recorder()
        props = t.tool_call_schema.model_json_schema().get("properties", {})
        invoke(t.name, {k: sample(v) for k, v in props.items()}, rec, ctx=DEALER_CTX)
        path = rec.requests[0].url.path.removeprefix(BASE_PATH)
        if path.startswith("/dealers"):
            assert path.startswith("/dealers/DLR00007/") or path == "/dealers/sub-dealer-summary", f"{t.name}: {path}"

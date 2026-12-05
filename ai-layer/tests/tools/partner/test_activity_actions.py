"""The activity approval tools are built but must stay unbound (never offered to the model)."""
import asyncio
import json

import httpx

from app.session.context import UserContext
from tools import REGISTRY, tools_for
from tools.partner.activities import actions as aa

CTX = UserContext(token="t", user_id="u1", org_id="PRT00001", org_type="PARTNER", allowed_modules={"PRT006"})
NAMES = {"approve_activity", "reject_activity", "complete_activity", "reject_activity_completion"}


def _run(tool, args, handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await tool.ainvoke(args, config={"configurable": {"user_ctx": CTX, "http": http}})
    return asyncio.run(go())


def test_action_tools_are_not_registered_or_bound():
    assert NAMES.isdisjoint({t.name for t in REGISTRY})
    assert NAMES.isdisjoint({t.name for t in tools_for("PARTNER", {"PRT006"})})


def test_approve_posts_with_the_user_token_and_remarks():
    seen = {}

    def handler(req):
        seen.update(method=req.method, path=req.url.path, auth=req.headers["authorization"], body=json.loads(req.content))
        return httpx.Response(200, json={"data": {"activity_id": "ACT00001"}})
    out = _run(aa.approve_activity, {"activity_id": "ACT00001", "remarks": "ok"}, handler)
    assert seen["method"] == "POST" and seen["path"].endswith("/activities/ACT00001/approve")
    assert seen["auth"] == "Bearer t" and seen["body"] == {"remarks": "ok"}
    assert "ACT00001" in str(out)


def test_reject_requires_a_reason_before_any_request():
    def handler(req):
        raise AssertionError("no request expected")
    out = _run(aa.reject_activity, {"activity_id": "ACT00001"}, handler)
    assert "reason" in str(out)


def test_backend_403_is_a_permission_message():
    out = _run(aa.complete_activity, {"activity_id": "ACT00001"}, lambda req: httpx.Response(403, json={"detail": "x"}))
    assert "permission" in str(out)

"""Shared helpers for the tool tests: a default partner context and a way to run one tool the way the chat loop does."""
import asyncio
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.session.context import UserContext
from tools import REGISTRY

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

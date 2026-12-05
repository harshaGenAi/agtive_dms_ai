"""Saved reports: pin an answer and run it again with fresh data. No model is used (needs DATABASE_URL).

POST /reports, GET /reports, GET /reports/{id}, POST /reports/{id}/run, DELETE /reports/{id}
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, ConfigDict, Field

import tools
from app.history.reports import MAX_CALLS

logger = logging.getLogger(__name__)

SESSION_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,128}$"
REPORT_ID_PATTERN = r"^[0-9a-fA-F-]{36}$"


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    message_index: int = Field(ge=0, le=100000)  # index of the assistant message among the conversation messages
    title: str = Field(min_length=1, max_length=200)


def _parse(content: Any) -> Any:
    try:
        return json.loads(content) if isinstance(content, str) else content
    except ValueError:
        return {"text": str(content)}


async def run_calls(calls: list[dict[str, Any]], ctx: Any, request: Request) -> list[dict[str, Any]]:
    """Run each stored call again. The user's role and menu lock apply as in chat: a tool the user may no longer
    use is skipped. The tool cache is not passed, so the numbers are fresh. Never raises."""
    allowed = {t.name: t for t in tools.tools_for(ctx.org_type, ctx.allowed_modules, ctx.role)}
    state = request.app.state
    config = {"configurable": {"user_ctx": ctx, "http": state.http, "flight": getattr(state, "flight", None)}}
    results: list[dict[str, Any]] = []
    for i, call in enumerate(calls[:MAX_CALLS]):
        name, args = call.get("tool"), call.get("args") or {}
        tool = allowed.get(name)
        if tool is None:
            results.append({"tool": name, "ok": False, "data": None, "note": "Skipped: you can no longer use this tool"})
            continue
        try:
            message = await tool.ainvoke({"name": name, "args": args, "id": f"report{i}", "type": "tool_call"}, config)
        except Exception:
            logger.warning("report_call_failed", extra={"tool": name}, exc_info=True)
            results.append({"tool": name, "ok": False, "data": None, "note": "The call could not be run"})
            continue
        artifact = getattr(message, "artifact", None)
        data = _parse(getattr(message, "content", message))
        ok = bool(artifact.get("ok")) if isinstance(artifact, dict) else bool(isinstance(data, dict) and data.get("ok"))
        note = data.get("error") or data.get("note") if isinstance(data, dict) else None
        results.append({"tool": name, "ok": ok and getattr(message, "status", None) != "error", "data": data,
                        "note": note if isinstance(note, str) else None})
    return results


def make_router(current_context: Callable[..., Any]) -> APIRouter:
    router = APIRouter()

    def repo(request: Request):
        features = getattr(request.app.state, "features", None)
        if features is None:
            raise HTTPException(503, "Chat history is not configured")
        return features.reports

    @router.post("/reports", status_code=201)
    async def save_report(req: ReportRequest, request: Request, ctx=Depends(current_context)):
        """Pin an answer of the caller's own chat. Needs an answer that used tools whose arguments were recorded."""
        status, report = await repo(request).create(ctx.user_id, req.session_id, req.message_index, req.title.strip())
        if status == "not_found":
            raise HTTPException(404, "Conversation or message not found")
        if status == "not_an_answer":
            raise HTTPException(422, "Only an assistant answer can be saved")
        if status == "not_rerunnable":
            raise HTTPException(422, "This answer cannot be saved as a report: no data lookup in it can be repeated "
                                     "(it has no tool call with recorded arguments).")
        if status == "too_many":
            raise HTTPException(409, "You have reached the limit of saved reports; delete one first")
        if report is None:
            raise HTTPException(503, "The report could not be saved")
        return report

    @router.get("/reports")
    async def list_reports(request: Request, ctx=Depends(current_context)):
        """{items: [{id, title, question, tools, created_at, last_run_at}]}, newest first."""
        return {"items": await repo(request).list(ctx.user_id)}

    @router.get("/reports/{report_id}")
    async def get_report(request: Request, report_id: str = Path(pattern=REPORT_ID_PATTERN),
                         ctx=Depends(current_context)):
        """One report with the answer as saved and its calls. Missing and someone else's both answer 404."""
        report = await repo(request).get(ctx.user_id, report_id)
        if report is None:
            raise HTTPException(404, "Report not found")
        return report

    @router.post("/reports/{report_id}/run")
    async def run_report(request: Request, report_id: str = Path(pattern=REPORT_ID_PATTERN),
                         ctx=Depends(current_context)):
        """Run the saved calls again: {title, question, ran_at, results: [{tool, ok, data, note}]}."""
        reports = repo(request)
        report = await reports.get(ctx.user_id, report_id)
        if report is None:
            raise HTTPException(404, "Report not found")
        results = await run_calls(report["calls"], ctx, request)
        await reports.touch(ctx.user_id, report_id)
        return {"title": report["title"], "question": report["question"],
                "ran_at": datetime.now(timezone.utc).isoformat(), "results": results}

    @router.delete("/reports/{report_id}")
    async def delete_report(request: Request, report_id: str = Path(pattern=REPORT_ID_PATTERN),
                            ctx=Depends(current_context)):
        if not await repo(request).delete(ctx.user_id, report_id):
            raise HTTPException(404, "Report not found")
        return {"deleted": True}

    return router

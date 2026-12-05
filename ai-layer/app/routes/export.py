"""POST /export: download one stored assistant answer as an XLSX or a PDF.

Reads the user's own conversation from the history (needs DATABASE_URL), so only the owner can export it and nothing
the client sends is put in the file. The file name is generated, never taken from user text.
"""
from __future__ import annotations

import asyncio
from datetime import date
from typing import Any, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.files.export import ExportError, build_pdf, build_xlsx

TYPES = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "pdf": "application/pdf"}


class ExportBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    message_index: int = Field(ge=0, le=100_000)  # position in the conversation's messages, as GET /conversations/{id} lists them
    format: Literal["xlsx", "pdf"]


def make_router(current_context: Callable) -> APIRouter:
    router = APIRouter(tags=["export"])

    @router.post("/export")
    async def export_answer(body: ExportBody, request: Request, ctx: Any = Depends(current_context)) -> Response:
        history = getattr(request.app.state, "history", None)
        if history is None or not getattr(history, "enabled", False):
            raise HTTPException(503, "Exporting needs the database, which is not configured.")
        conv = await history.get_conversation(ctx.user_id, body.session_id)
        if conv is None:  # missing and someone else's look the same
            raise HTTPException(404, "Conversation not found.")
        messages = conv.get("messages") or []
        if body.message_index >= len(messages):
            raise HTTPException(404, "Message not found.")
        msg = messages[body.message_index]
        if msg.get("role") != "assistant":
            raise HTTPException(400, "Only an answer can be exported.")
        text, blocks = msg.get("content") or "", msg.get("blocks") or []
        build = build_xlsx if body.format == "xlsx" else build_pdf
        try:
            data = await asyncio.to_thread(build, text, blocks)
        except ExportError as e:
            raise HTTPException(422, str(e))
        return Response(data, media_type=TYPES[body.format], headers={
            "Content-Disposition": f'attachment; filename="answer-{date.today().isoformat()}.{body.format}"',
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    return router

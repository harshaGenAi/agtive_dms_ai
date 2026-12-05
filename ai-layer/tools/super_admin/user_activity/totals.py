"""Reading every page of the live-activity route, whose rows sit one level down ({"data": {"data": [...], "total": n}}).

The shared order scan expects the rows at the top, so this reader handles both shapes and never raises on an odd reply.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from typing import Any

from tools._base import call

PAGE = 100
MAX_PAGES = 20


@dataclass
class LiveScan:
    rows: list[dict[str, Any]]
    total: int
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self) -> dict[str, Any]:
        out = {"sessions_read": len(self.rows), "sessions_matching": self.total, "complete": self.complete}
        if not self.complete:
            out["warning"] = f"only the newest {len(self.rows)} of {self.total} sessions were read, so the figures are partial"
        return {"scan": out}


def _page(body: Any) -> tuple[list[dict[str, Any]], int | None]:
    data = body.get("data") if isinstance(body, dict) else None
    total = None
    if isinstance(data, dict):
        total = data.get("total") if isinstance(data.get("total"), int) else None
        for key in ("data", "items", "rows"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if total is None and isinstance(body, dict):
        total = body.get("note", {}).get("rows_total") if isinstance(body.get("note"), dict) else None
    rows = [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []
    return rows, total if isinstance(total, int) else None


async def scan_live(config, path: str, args: dict[str, Any], fields: list[Any]):
    """(LiveScan, None) or (None, the first failed call's result)."""
    base = {k: v for k, v in args.items() if k not in ("skip", "limit")}
    first = await call(config, path, {**base, "skip": 0, "limit": PAGE}, fields=fields)
    body = json.loads(first[0])
    if not body.get("ok"):
        return None, first
    rows, total = _page(body)
    total = total if total is not None else len(rows)
    pages = min(math.ceil(total / PAGE), MAX_PAGES)
    rest = await asyncio.gather(*(call(config, path, {**base, "skip": i * PAGE, "limit": PAGE}, fields=fields) for i in range(1, pages)))
    for result in rest:
        page = json.loads(result[0])
        if not page.get("ok"):
            return None, result
        rows.extend(_page(page)[0])
    return LiveScan(rows=rows, total=total, source=body.get("source", {})), None

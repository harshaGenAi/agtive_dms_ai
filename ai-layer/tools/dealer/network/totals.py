"""Reading every page of a dealer list route inside a tool (network and catalog).

The sub-dealer list and the catalog product list return at most 100 rows a page (the catalog route has no upper limit,
the tool still asks for 100). A question such as "how many of my sub-dealers are still pending" or "which products have
no farmer price" needs all the matching rows, not one page. These helpers read the pages here, so the model gets finished
totals. Reading is capped (MAX_PAGES pages of PAGE rows); the result says so when the cap is hit.

Both routes answer `data: {<rows key>: [...], total, ...}`. The rows are slimmed to `fields` while they are read.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.core.trimmer import _project

from tools._base import call

PAGE = 100
MAX_PAGES = 20


@dataclass
class Pages:
    rows: list[dict[str, Any]]
    total: int
    extra: dict[str, Any] = field(default_factory=dict)        # the other keys of the first page (counts, categories)
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.rows) >= self.total

    def note(self, what: str = "rows") -> dict[str, Any]:
        return {"scan": {f"{what}_read": len(self.rows), f"{what}_matching": self.total, "complete": self.complete,
                         **({} if self.complete else {"warning": f"only the first {len(self.rows)} of {self.total} {what} "
                                                               "were read, so the figures are partial"})}}


async def read_pages(config: RunnableConfig, path: str, args: dict[str, Any], key: str, fields: list[Any] | None = None,
                     context_query: dict[str, str] | None = None, max_pages: int = MAX_PAGES):
    """Read every page of `path` for `args`. Returns (Pages, None), or (None, failure) where `failure` is the tool
    result of the first call that failed, ready to hand back to the model."""
    base = {k: v for k, v in args.items() if k not in ("skip", "limit")}
    rows: list[dict[str, Any]] = []
    total, extra, source, skip = 0, {}, {}, 0
    for page in range(max_pages):
        result = await call(config, path, {**base, "skip": skip, "limit": PAGE},
                             context_query=context_query, record=True)
        body = json.loads(result[0])
        if not body.get("ok"):
            return None, result
        data = body["data"] if isinstance(body["data"], dict) else {}
        got = [r for r in data.get(key) or [] if isinstance(r, dict)]
        if page == 0:
            total, source = int(data.get("total") or len(got)), result[1]
            extra = {k: v for k, v in data.items() if k not in (key, "total")}
        rows.extend(_project(r, fields) for r in got) if fields else rows.extend(got)
        skip += PAGE
        if not got or len(rows) >= total:
            break
    return Pages(rows, total, extra, source), None

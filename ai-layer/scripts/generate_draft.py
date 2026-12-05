"""Draft tool entries from the gateway's OpenAPI, for a person to review.

Usage:  python scripts/generate_draft.py  [--out tools/tools.draft.yaml]

NOTE: the tools are now Python (see tools/). This script is only a way to list the gateway's
GET endpoints with a risk flag, as a checklist when writing a new tool.

Reads GET operations from <BACKEND_BASE_URL minus /api/v1>/openapi.json and writes
every one as `enabled: false` with empty portals. Nothing here is ever loaded by the
service: write the tools you approve as @partner_tool functions in the tools/ package.
Entries matching RISKY are marked so reviewers look twice (doc 21 and sensitive routes).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings  # noqa: E402

RISKY = re.compile(
    r"(debug|download|export|image|/qr|qr-codes|retailer-parent-orders|audit-logs|"
    r"/auth/|/users|password|otp|secure|documents|media)", re.I)


def build(openapi: dict) -> list[dict]:
    out = []
    for path, ops in sorted((openapi.get("paths") or {}).items()):
        get = ops.get("get")
        if not get:
            continue
        params = {}
        for p in get.get("parameters", []):
            if p.get("in") in ("query", "path"):
                schema = p.get("schema") or {}
                params[p["name"]] = {
                    "type": schema.get("type") if schema.get("type") in ("integer", "number", "boolean") else "string",
                    "description": p.get("description", ""),
                    **({"required": True} if p.get("in") == "path" or p.get("required") else {}),
                }
        name = re.sub(r"\W+", "_", f"{get.get('operationId') or path}").strip("_")[:64]
        out.append({
            "name": name, "description": get.get("summary", ""), "path": path.removeprefix("/api/v1"),
            "portals": [], "module": None, "params": params, "enabled": False,
            **({"review_flag": "RISKY: sensitive or unscoped, review carefully"} if RISKY.search(path) else {}),
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="tools/tools.draft.yaml")
    args = ap.parse_args()
    root = re.sub(r"/api/v1$", "", settings.base_url)
    spec = httpx.get(f"{root}/openapi.json", timeout=60).raise_for_status().json()
    tools = build(spec)
    Path(args.out).write_text(yaml.safe_dump({"tools": tools}, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"wrote {len(tools)} GET drafts ({sum('review_flag' in t for t in tools)} flagged) to {args.out}")


if __name__ == "__main__":
    main()

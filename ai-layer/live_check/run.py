"""Run the order questions against the real chat endpoint.

    python -m live_check.run --list                      what would be asked (no network)
    python -m live_check.run --dry-run                   read the live data and show the exact prompts and facts (no LLM calls)
    python -m live_check.run --only A1,B2,C4             ask just these
    python -m live_check.run                             ask all of them

Needs the chat service running (default http://localhost:8019) and a partner login: --account (a label in
test_accounts.working.json) or a token in LIVE_TOKEN. The chat service uses its own LLM settings.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from live_check import report
from live_check.checks import FAIL, INFO, SKIP, judge
from live_check.client import Backend, Chat, load_account, login
from live_check.context import build
from live_check.judge import fact_lines, second_opinion
from live_check.questions import QUESTIONS, Q

RESULTS = Path(__file__).resolve().parent / "results"


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--chat-url", default=os.environ.get("LIVE_CHAT_URL", "http://localhost:8019"))
    p.add_argument("--backend-url", default=os.environ.get("LIVE_BACKEND_URL"), help="the gateway incl. /api/v1; default: BACKEND_BASE_URL from .env")
    p.add_argument("--account", default=os.environ.get("LIVE_ACCOUNT", "Partner"), help="part of a label in the accounts file")
    p.add_argument("--accounts-file", type=Path)
    p.add_argument("--only", help="comma-separated question ids, for example A1,B2")
    p.add_argument("--group", help="comma-separated groups, for example A,C")
    p.add_argument("--limit", type=int, help="ask at most this many questions")
    p.add_argument("--repeat", type=int, default=1, help="ask each question this many times (the model is not deterministic)")
    p.add_argument("--parallel", type=int, default=1, help="questions asked at the same time")
    p.add_argument("--judge", action="store_true", help="add a one-line second opinion from the model to each answer")
    p.add_argument("--list", action="store_true", help="list the questions and exit")
    p.add_argument("--dry-run", action="store_true", help="read the live data and show the prompts and facts; ask nothing")
    p.add_argument("--out", type=Path, help="where to write the report (default live_check/results/<time>)")
    return p.parse_args(argv)


def select(args: argparse.Namespace) -> list[Q]:
    chosen = QUESTIONS
    if args.only:
        wanted = {x.strip().upper() for x in args.only.split(",")}
        chosen = [q for q in chosen if q.id in wanted]
    if args.group:
        groups = {x.strip().upper() for x in args.group.split(",")}
        chosen = [q for q in chosen if q.id[0] in groups]
    return chosen[: args.limit] if args.limit else chosen


async def one(q: Q, ctx: Any, chat: Chat, use_judge: bool) -> dict[str, Any]:
    built = q.build(ctx)
    if built is None:
        return {"id": q.id, "text": q.text, "prompt": "", "verdict": SKIP, "reasons": ["the live data has nothing to ask about"],
                "answer": "", "tools": [], "facts": [], "seconds": None}
    prompt, facts = built
    result = await chat.ask(prompt)
    outcome = judge(result.answer, result.ok, result.sources, set(q.expect_tools), facts or [], q.must_admit, truth_known=facts is not None)
    record = {"id": q.id, "text": q.text, "prompt": prompt, "answer": result.answer, "error": result.error, "verdict": outcome.verdict,
              "reasons": outcome.reasons, "tools": outcome.tools_called, "tool_errors": outcome.tool_errors, "seconds": result.seconds,
              "http_status": result.http_status, "tool_call_count": result.tool_calls,
              "tool_calls": [{"tool": s.get("tool"), "endpoint": s.get("endpoint"), "ok": s.get("ok")} for s in result.sources],
              "facts": [{"label": f.label, "found": f.found, "detail": f.detail} for f in outcome.facts]}
    if use_judge and result.answer:
        record["judge"] = await second_opinion(prompt, fact_lines(facts or []), result.answer)
    return record


async def main(args: argparse.Namespace) -> int:
    chosen = select(args)
    if args.list:
        for q in chosen:
            print(f"{q.id:4} {q.text}")
        print(f"{len(chosen)} questions")
        return 0

    async with httpx.AsyncClient() as http:
        token = os.environ.get("LIVE_TOKEN")
        account = "token from LIVE_TOKEN"
        if not token:
            acct = load_account(args.account, args.accounts_file)
            account = acct["label"]
            token = await login(args.chat_url, acct, http)
        backend_url = args.backend_url
        if not backend_url:
            from app.core.config import settings
            backend_url = settings.BACKEND_BASE_URL
        print(f"Reading the live orders ({backend_url}) ...", flush=True)
        ctx = await build(Backend(backend_url, token, http))
        print(f"  {len(ctx.orders)} orders, {len(ctx.audit)} audit entries, {len(ctx.tracking)} status histories", flush=True)
        for warning in ctx.warnings():
            print(f"  WARNING: {warning}", flush=True)

        if args.dry_run:
            for q in chosen:
                built = q.build(ctx)
                print(f"\n{q.id}  {q.text}")
                if built is None:
                    print("   SKIP: the live data has nothing to ask about")
                    continue
                prompt, facts = built
                print(f"   asks: {prompt}")
                print(f"   expects tools: {sorted(q.expect_tools) or '-'}" + ("   (the answer must say it cannot)" if q.must_admit else ""))
                for f in facts or []:
                    print(f"   must contain: {f.label}" + (f" = {f.value}" if f.kind == 'number' else ""))
                if facts is None:
                    print("   no truth to compare with: the answer is recorded only")
            return 0

        chat = Chat(args.chat_url, token, http)
        gate = asyncio.Semaphore(max(args.parallel, 1))

        async def guarded(q: Q) -> dict[str, Any]:
            async with gate:
                rec = await one(q, ctx, chat, args.judge)
                print(f"  {rec['id']:4} {rec['verdict']:8} {rec.get('seconds') or '-'}s  {'; '.join(rec['reasons'])[:100]}", flush=True)
                return rec

        jobs = [q for q in chosen for _ in range(max(args.repeat, 1))]
        print(f"Asking {len(jobs)} questions of {args.chat_url} ...", flush=True)
        records = list(await asyncio.gather(*(guarded(q) for q in jobs)))

    started = report.stamp()
    out = args.out or RESULTS / started
    meta = {"started": started, "chat_url": args.chat_url, "account": account, "orders": len(ctx.orders), "warnings": ctx.warnings()}
    _, md = report.write(records, out, meta)
    print(f"\n{report.summary_line(records)}\nReport: {md}")
    return 1 if any(r["verdict"] == FAIL for r in records) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(parse())))

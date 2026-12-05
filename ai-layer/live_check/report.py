"""The run report: a markdown file for people and a JSON file for tools. Neither holds the token."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from live_check.checks import FAIL, INFO, PARTIAL, PASS, SKIP

ORDER = [PASS, PARTIAL, FAIL, INFO, SKIP]


def summary_line(records: list[dict[str, Any]]) -> str:
    c = Counter(r["verdict"] for r in records)
    return f"{len(records)} questions: " + ", ".join(f"{c[v]} {v.lower()}" for v in ORDER if c[v])


def write(records: list[dict[str, Any]], out: Path, meta: dict[str, Any]) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    json_path, md_path = out / "results.json", out / "report.md"
    json_path.write_text(json.dumps({"meta": meta, "results": records}, indent=2, default=str), encoding="utf-8")

    asked = [r for r in records if r["verdict"] != SKIP]
    seconds = [r["seconds"] for r in asked if r.get("seconds")]
    lines = [
        f"# Live order-question run, {meta['started']}", "",
        f"Chat endpoint: `{meta['chat_url']}`. Account: {meta['account']}. Model: {meta.get('model', 'as configured on the chat service')}.",
        f"Orders read for the truth: {meta['orders']}.", "",
        *[f"> **Warning:** {w}" for w in meta.get("warnings", [])], *([""] if meta.get("warnings") else []),
        f"**{summary_line(records)}.**" + (f" Median answer time {sorted(seconds)[len(seconds) // 2]:.0f}s, slowest {max(seconds):.0f}s." if seconds else ""), "",
        "- **PASS**: every fact from the live data is in the answer, no tool failed.",
        "- **PARTIAL**: some facts missing, or the expected tool was not the one used.",
        "- **FAIL**: no answer, a tool failed, or none of the facts is in the answer.",
        "- **INFO**: no truth to compare with; the answer is recorded for reading.",
        "- **SKIP**: the live data has nothing to ask about (for example no cancelled order).", "",
        "| # | Question | Verdict | Tools used | Seconds | Problem |", "|---|---|---|---|---|---|",
    ]
    for r in records:
        problem = "; ".join(r["reasons"])[:160].replace("|", "/") if r["reasons"] else ""
        lines.append(f"| {r['id']} | {r['text']} | {r['verdict']} | {', '.join(dict.fromkeys(r['tools'])) or ''} | {r.get('seconds') or ''} | {problem} |")

    lines += ["", "## Answers that need a look", ""]
    for r in records:
        if r["verdict"] in (PARTIAL, FAIL, INFO):
            lines += [f"### {r['id']}: {r['text']} ({r['verdict']})", "", f"**Asked:** {r['prompt']}", "",
                      f"**Answer:** {r['answer'] or r.get('error') or '(none)'}", ""]
            for f in r["facts"]:
                lines.append(f"- {'found' if f['found'] else 'MISSING'}: {f['label']}" + (f" ({f['detail']})" if f["detail"] else ""))
            if r.get("judge"):
                lines.append(f"- second opinion from a model: {r['judge']}")
            lines.append("")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H%M%S")

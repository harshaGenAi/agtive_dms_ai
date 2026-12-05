"""Put several runs together: the latest result of every question, in one report.

    python -m live_check.merge live_check/results/full-run-2026-11-30 live_check/results/rerun-2026-11-30 --out live_check/results/merged

Folders are read in the order given, so a later run replaces an earlier answer to the same question. A question asked
several times in its last run (--repeat) is reported with how many of its answers passed, and counts as FLAKY unless
they all agree.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from live_check.checks import FAIL, INFO, PARTIAL, PASS, SKIP
from live_check.report import ORDER

FLAKY = "FLAKY"


def load(folder: Path) -> list[dict[str, Any]]:
    return json.loads((folder / "results.json").read_text(encoding="utf-8"))["results"]


def merge(folders: list[Path]) -> list[dict[str, Any]]:
    """Latest records per question id. Returns one summary record per question, in question order."""
    latest: dict[str, list[dict[str, Any]]] = {}
    for folder in folders:
        by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in load(folder):
            by_id[record["id"]].append({**record, "run": folder.name})
        latest.update(by_id)

    def order(qid: str) -> tuple[str, int]:
        return qid[0], int(qid[1:])

    merged = []
    for qid in sorted(latest, key=order):
        records = latest[qid]
        verdicts = Counter(r["verdict"] for r in records)
        verdict = records[-1]["verdict"] if len(verdicts) == 1 or len(records) == 1 else FLAKY
        summary = {**records[-1], "verdict": verdict, "runs": len(records), "passes": verdicts[PASS]}
        if verdict == FLAKY:
            summary["reasons"] = [f"{verdicts[PASS]} of {len(records)} answers passed; the others: "
                                  + "; ".join(sorted({r for rec in records if rec['verdict'] != PASS for r in rec['reasons']}))[:300]]
        merged.append(summary)
    return merged


def write(merged: list[dict[str, Any]], out: Path, sources: list[Path]) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    counts = Counter(r["verdict"] for r in merged)
    order = [PASS, FLAKY, PARTIAL, FAIL, INFO, SKIP]
    lines = ["# Live order questions, latest result of each", "",
             "Runs merged, oldest first: " + ", ".join(f"`{s.name}`" for s in sources) + ".", "",
             f"**{len(merged)} questions: " + ", ".join(f"{counts[v]} {v.lower()}" for v in order if counts[v]) + ".**", "",
             "| # | Question | Result | Tools used | Note |", "|---|---|---|---|---|"]
    for r in merged:
        note = "; ".join(r["reasons"])[:200].replace("|", "/")
        runs = f" ({r['passes']}/{r['runs']} passed)" if r["runs"] > 1 else ""
        lines.append(f"| {r['id']} | {r['text']} | {r['verdict']}{runs} | {', '.join(dict.fromkeys(r['tools']))} | {note} |")
    path = out / "merged.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "merged.json").write_text(json.dumps(merged, indent=2, default=str), encoding="utf-8")
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    merged = merge(args.folders)
    print(write(merged, args.out, args.folders))
    counts = Counter(r["verdict"] for r in merged)
    print(", ".join(f"{counts[v]} {v.lower()}" for v in [PASS, FLAKY, PARTIAL, FAIL, INFO, SKIP] if counts[v]))


if __name__ == "__main__":
    main()

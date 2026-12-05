"""Write the rated answers as JSONL: the seed of the regression question set. An operator tool, no HTTP route.

    python scripts/export_feedback.py --i-understand-this-contains-business-data --out feedback.jsonl [--rating down] [--limit 500]

One JSON object per line: {question, answer, tools, rating, reason}. Questions and answers are business data, so the
script refuses to run without the flag, and it writes no user ids. Reads DATABASE_URL like the service does.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings  # noqa: E402
from app.history import create_history  # noqa: E402
from app.history.feedback import FeedbackRepo  # noqa: E402

FLAG = "--i-understand-this-contains-business-data"


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(FLAG, dest="confirmed", action="store_true", help="required: the file holds questions and answers")
    p.add_argument("--out", default="feedback.jsonl", help="file to write (default feedback.jsonl)")
    p.add_argument("--rating", choices=["up", "down"], help="only this rating (default both)")
    p.add_argument("--limit", type=int, default=500, help="most recent N rated answers (default 500)")
    return p.parse_args(argv)


async def export(url: str, out: Path, rating: str | None, limit: int) -> int:
    history = await create_history(url)
    if not history.enabled:
        raise SystemExit("DATABASE_URL is not set: there is nothing to export.")
    try:
        rows = await FeedbackRepo(history.engine).regression_rows(limit, rating)
    finally:
        await history.close()
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if not args.confirmed:
        print(f"Refusing to run: the export contains business questions and answers. Add {FLAG} to confirm.",
              file=sys.stderr)
        return 2
    count = asyncio.run(export(settings.DATABASE_URL, Path(args.out), args.rating, max(1, args.limit)))
    print(f"wrote {count} rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

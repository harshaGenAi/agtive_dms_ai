"""The React UI and the service must agree on file kinds, card fields and inspection problems.

There is no JS test runner, so these checks read the TypeScript sources: cheap, and they fail when one
side changes a contract the other side relies on.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend-multi" / "src"


def src(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_every_file_kind_the_service_offers_for_download_is_downloadable_in_the_chip():
    # templates (get_*_template) and the failed-rows working copy (bulk upload result) reach the UI as files
    chip = src("components/FileChip.tsx")
    m = re.search(r"DOWNLOADABLE = new Set<FileKind>\(\[([^\]]*)\]\)", chip)
    assert m, "FileChip must list its downloadable kinds in DOWNLOADABLE"
    kinds = set(re.findall(r'"(\w+)"', m.group(1)))
    assert {"template", "working"} <= kinds
    assert "Failed rows" in chip


def test_edit_proposal_card_carries_rows_and_the_button_uses_them():
    types = src("api/types.ts")
    card = types[types.index("export interface EditProposalCard"):]
    card = card[: card.index("}")]
    assert re.search(r"\brows: number;", card)
    button = src("components/EditProposalCard.tsx")
    assert "re-upload {rows}" in button and "re-upload {n}" not in button


def test_inspection_problem_union_knows_every_problem_inspect_sheet_returns():
    sheets = (Path(__file__).resolve().parent.parent / "app" / "sheets.py").read_text(encoding="utf-8")
    problems = set(re.findall(r'problem = "(\w+)"', sheets))
    assert "duplicate_headers" in problems
    types = src("api/types.ts")
    union = re.search(r"problem: null \|([^;]*);", types).group(1)
    assert problems <= set(re.findall(r'"(\w+)"', union))

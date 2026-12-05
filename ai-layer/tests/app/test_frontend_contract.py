"""The React UI and the service must agree on file kinds, card fields and inspection problems.

There is no JS test runner, so these checks read the TypeScript sources: cheap, and they fail when one
side changes a contract the other side relies on.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend-multi" / "src"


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
    sheets = (Path(__file__).resolve().parents[2] / "app" / "files" / "sheets.py").read_text(encoding="utf-8")
    problems = set(re.findall(r'problem = "(\w+)"', sheets))
    assert "duplicate_headers" in problems
    types = src("api/types.ts")
    union = re.search(r"problem: null \|([^;]*);", types).group(1)
    assert problems <= set(re.findall(r'"(\w+)"', union))


def test_ui_knows_every_upload_kind_the_service_can_return():
    from tools.files import upload_kinds
    roles = [("PARTNER", "Partner Admin"), ("DEALER", "Dealer Admin"), ("SUB_DEALER", "Sub-Dealer Admin"),
             ("PLATFORM", "Super Admin")]
    kinds = set().union(*(upload_kinds(org, {"PRT003"}, role) for org, role in roles))
    assert {"products", "dealers", "partners", "non_partner_products"} <= kinds
    union = re.search(r"export type UploadKind =([^;]*);", src("api/types.ts")).group(1)
    assert kinds <= set(re.findall(r'"(\w+)"', union))


def test_ui_attach_rules_match_what_the_service_accepts():
    from app import main
    ui = src("lib/attachments.ts")
    exts = set(re.findall(r'"(\.\w+)"', re.search(r"ATTACH_EXTENSIONS = \[([^\]]*)\]", ui).group(1)))
    assert exts == set(main.FILE_EXTENSIONS)
    max_staged = int(re.search(r"MAX_STAGED = (\d+);", ui).group(1))
    assert main.ChatRequest.model_fields["file_ids"].metadata[0].max_length == max_staged

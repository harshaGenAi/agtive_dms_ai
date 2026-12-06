"""How well does the tool router keep the right tool? Offline: no model, no backend. Run from ai-layer:

    python scripts/check_tool_routing.py [--show-misses]

Uses the question -> tool pairs we already have: the starter questions of the web app (one tool each) and the 59 partner
order questions of live_check. For each pair the router gets the tools of the portal that owns the tool, with every menu
open (the worst case for size), and we check the expected tool is still offered.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools  # noqa: E402
from app.chat.tool_router import route  # noqa: E402
from tools import tools_for  # noqa: E402

PORTALS = ["PARTNER", "DEALER", "SUB_DEALER", "RETAILER", "FARMER", "FPO", "INFLUENCER", "PLATFORM"]


def all_modules() -> set[str]:
    return {(t.metadata or {}).get("module") for t in tools.REGISTRY if (t.metadata or {}).get("module")}


def portal_tools(portal: str):
    """The tools of the portal for the role that is offered the most of them, with every menu open."""
    roles = {r for t in tools.REGISTRY if portal in (t.metadata or {}).get("portals", []) for r in (t.metadata or {}).get("roles", [])}
    return max((tools_for(portal, all_modules(), role) for role in roles or {None}), key=len)


def pairs() -> list[tuple[str, str, str, str]]:
    """(source, portal, question, expected tool)."""
    found = []
    by_name = {t.name: t for t in tools.REGISTRY}
    consts = (ROOT.parent / "dms_ui" / "src" / "features" / "ai-assistant" / "constants.js").read_text(encoding="utf-8")
    for tool, q in re.findall(r"\['([a-z_]+)',\s*'([^']+)'\]", consts):
        t = by_name.get(tool)
        for portal in (t.metadata or {}).get("portals", []) if t else []:
            found.append(("starter", portal, q, tool))
    from live_check.questions import QUESTIONS
    for q in QUESTIONS:
        for tool in q.expect_tools:
            found.append(("live_check", "PARTNER", q.text, tool))
    return found


def main() -> None:
    show = "--show-misses" in sys.argv
    sets = {p: portal_tools(p) for p in PORTALS}
    total = hit = full_fallback = 0
    sizes = []
    misses = []
    for source, portal, question, expected in pairs():
        offered = route(sets[portal], question)
        total += 1
        sizes.append(len(offered) / max(1, len(sets[portal])))
        full_fallback += len(offered) == len(sets[portal])
        if expected in {t.name for t in offered}:
            hit += 1
        else:
            misses.append((source, portal, question, expected))
    print(f"{total} question -> tool pairs")
    print(f"expected tool still offered: {hit}/{total} = {100 * hit / total:.1f}%")
    print(f"kept all tools (no clear match or few tools): {full_fallback}/{total}")
    print(f"average share of the tools offered: {100 * sum(sizes) / len(sizes):.0f}%")
    if show:
        for m in misses:
            print("MISS", m)


if __name__ == "__main__":
    main()

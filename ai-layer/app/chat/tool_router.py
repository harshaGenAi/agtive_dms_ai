"""Picks the tools worth showing the model for one question.

Every tool definition costs tokens on every model call (about 400 tokens each; a partner with every menu has 150). Most
questions need two or three of them. The router scores each tool the user may use against the question and keeps the
best few. It is deliberately cautious:

* When no tool matches clearly, it returns every tool (today's behaviour), so a question it cannot read is never worse off.
* A short follow-up ("and last month?") also uses the user's previous question, so the same tools stay in play.
* A tool that matches shares its module's other tools only when the module is the clear winner, so a list tool and its
  summary or totals sibling are offered together.

Matching is by words: the question against each tool's name, the start of its description and its argument names.
There is no model call, no network and no state, so it is fast and gives the same answer for the same input.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from langchain_core.tools import BaseTool

MAX_TOOLS = 16             # most tools offered when routing applies
MIN_TOOLS_TO_ROUTE = 20    # with fewer tools than this there is little to save: offer them all
CONFIDENT_SCORE = 3.0      # the best tool must score at least this, else all tools are offered
SHORT_QUESTION_WORDS = 5   # a question this short also borrows the previous question's words

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset("""a an and are as at be by can do does for from get give has have how i in is it its me my of on or our show
tell that the their them there these this those to was we what when where which who whom why will with you your list all any
some please need want about between during over per than then also just only most more less many much latest recent current
""".split())


def words(text: str, keep_stop: bool = False) -> list[str]:
    """Lower-case words with a plural 's' removed, stop words dropped (unless `keep_stop`): 'overdue invoices' -> ['overdue', 'invoice']."""
    out = []
    for w in _WORD.findall((text or "").lower().replace("_", " ")):
        if (w in _STOP and not keep_stop) or len(w) < 2:
            continue
        if len(w) > 3 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if len(w) > 5 and w.endswith("ing"):
            w = w[:-3]
        elif len(w) > 4 and w.endswith("ed"):
            w = w[:-2] if not w.endswith("ied") else w[:-3] + "y"

        out.append(w)
    return out


# Words people use for something a tool describes in other words. A question word adds these to the query (at half
# weight), so "approved or cancelled" still finds the audit log and "revenue per product" the totals tool.
RELATED = {
    "approve": ("audit", "history", "status"), "cancel": ("audit", "history", "status"), "reject": ("audit", "history", "status"),
    "step": ("track", "history", "audit"), "happen": ("track", "history", "audit"), "timeline": ("track", "history", "audit"),
    "change": ("audit", "history"), "who": ("audit",), "when": ("history", "audit"),
    "revenue": ("total", "sale"), "sale": ("total", "summary"), "sold": ("total", "sale"), "spent": ("total",), "spend": ("total",),
    "amount": ("total",), "value": ("total",), "compare": ("analytic", "total", "summary"), "trend": ("analytic", "total"),
    "growth": ("analytic", "total"), "rate": ("total", "summary"), "percentage": ("total", "summary"),
    "breakdown": ("total", "summary"), "per": ("total",), "most": ("total", "summary"), "count": ("summary", "total"),
    "many": ("summary", "total"), "much": ("total", "summary"),
}


@dataclass(frozen=True)
class _Doc:
    tool: BaseTool
    weights: dict[str, float]   # word -> how strongly this tool is about it


def _first_sentences(text: str, n: int = 2) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:n])


def _document(tool: BaseTool) -> _Doc:
    weights: Counter[str] = Counter()
    for w in words(tool.name):
        weights[w] += 3.0
    description = tool.description or ""
    for w in words(_first_sentences(description)):
        weights[w] += 2.0
    for w in words(description):
        weights[w] += 0.5
    args = getattr(tool, "args", None) or {}
    for name in args:
        for w in words(name):
            weights[w] += 1.0
    return _Doc(tool, dict(weights))


def route(tools: Sequence[BaseTool], question: str, previous_question: str = "") -> list[BaseTool]:
    """The tools to offer for `question`, in the order they were given. All of them when there are few or none stands out."""
    tools = list(tools)
    if len(tools) < MIN_TOOLS_TO_ROUTE:
        return tools
    query = Counter(words(question))
    for w in set(words(question, keep_stop=True)):
        for extra in RELATED.get(w, ()):
            query[extra] += 0.5
    if previous_question and len(words(question)) <= SHORT_QUESTION_WORDS:
        for w in words(previous_question):
            query[w] += 0.5
    if not query:
        return tools

    docs = [_document(t) for t in tools]
    df = Counter(w for d in docs for w in d.weights)
    n = len(docs)
    idf = {w: math.log(1 + n / df[w]) for w in df}

    scores: list[float] = []
    for d in docs:
        scores.append(sum(weight * d.weights[w] * idf[w] for w, weight in query.items() if w in d.weights))
    ranked = sorted(range(n), key=lambda i: scores[i], reverse=True)
    if scores[ranked[0]] < CONFIDENT_SCORE:
        return tools

    chosen = set(ranked[:MAX_TOOLS - 8])
    # the leading modules (list, one record, summary, totals, history): a question about "order X" can need any of them.
    # A module that scores close to the leader is included too, since a question often spans two ("dealer" + "orders").
    module_score: dict[str, float] = {}
    for i in ranked:
        module = (docs[i].tool.metadata or {}).get("module")
        if module:
            module_score[module] = max(module_score.get(module, 0.0), scores[i])
    leaders = [m for m, s in module_score.items() if s >= 0.6 * scores[ranked[0]]][:2]
    for module in leaders:
        siblings = [i for i in ranked if (docs[i].tool.metadata or {}).get("module") == module and scores[i] > 0]
        chosen.update(siblings[:8])
    chosen.update(i for i in ranked[:MAX_TOOLS] if len(chosen) < MAX_TOOLS)
    return [tools[i] for i in range(n) if i in chosen]

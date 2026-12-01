"""Judging an answer: which facts must be in it, and did the chat behave.

A question gives a list of facts. A fact is found in the answer text or it is not; there is no model in this step.
The verdict is PASS, PARTIAL, FAIL, INFO (no truth to compare with, the answer is only recorded) or SKIP.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

PASS, PARTIAL, FAIL, INFO, SKIP = "PASS", "PARTIAL", "FAIL", "INFO", "SKIP"

_NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(lakh|lakhs|crore|crores|k)?\b", re.IGNORECASE)
_UNIT = {"lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "k": 1e3}
_WINDOW = 45          # how close a number must be to its label, in characters
_LINE_HEAD = 60       # a label this near the start of its line (a bullet, a table row) owns the whole line
_ADMITS = re.compile(r"\b(can'?t|cannot|can not|unable|not able|don'?t have|do not have|not available|isn'?t available|"
                     r"no way|not possible|doesn'?t (?:show|include|provide)|not (?:recorded|tracked|stored)|"
                     r"unfortunately|not directly)\b", re.IGNORECASE)
_FAILED_ANSWER = re.compile(r"something went wrong|could not be reached|not configured correctly|tool limit", re.IGNORECASE)


_CLAUSE_BREAK = re.compile(r"[.;!?](?=\s)|\n|,\s|\s+and\s+|\s+but\s+")


def clause_of(text: str):
    """A function from a position to the index of the clause it is in. Clauses end at a full stop, semicolon, new line,
    comma followed by a space, 'and' or 'but', so '9 in transit, 3 delivered' keeps 9 and 3 apart. A table row is one line, so
    '| Delivered | 8 |' keeps its label and number together."""
    breaks = [m.end() for m in _CLAUSE_BREAK.finditer(text)]
    return lambda pos: sum(1 for b in breaks if b <= pos)


_RECORD_LINE = re.compile(r"\s*(?:[|\-*•]|\d+[.)]\s)")


def line_start_of(text: str):
    """A function from a position to where its line starts, or -1 when that line is not a bullet, a numbered item or a
    table row. Only those lines are records: a label at the head of one owns every number on it ('- **October**: 9
    orders, 1,11,870 net'). A sentence is not, so '9 in transit. Delivered: 3.' keeps its numbers apart."""
    def start(pos: int) -> int:
        s = text.rfind("\n", 0, pos) + 1
        return s if _RECORD_LINE.match(text, s) else -1
    return start


def numbers_in(text: str) -> list[tuple[float, int]]:
    """Every number in the text with its position. '1,23,450.5', '₹2.5 lakh' and '3 crore' are read as numbers."""
    found = []
    for m in _NUMBER.finditer(text):
        try:
            value = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        found.append((value * _UNIT.get((m.group(2) or "").lower(), 1), m.start()))
    return found


@dataclass
class Fact:
    """One thing the answer must contain.

    number    a value, near any of the labels when labels are given. `tol` is an absolute allowance (money is
              rounded in prose); an answer in lakhs or crores is converted first.
    text      one of the strings, any case
    only      the order numbers the answer must name, and none of the others in `universe`
    """
    kind: str
    label: str
    value: Any = None
    tol: float = 0.0
    also: tuple[float, ...] = ()          # other values that are also right (the backend gives two answers)
    allowed: tuple[str, ...] = ()         # order numbers that may be named without being wrong
    labels: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    universe: tuple[str, ...] = ()
    found: bool | None = field(default=None, init=False)
    detail: str = field(default="", init=False)

    @staticmethod
    def number(label: str, value: float, tol: float = 0.0, near: tuple[str, ...] = (), also: tuple[float, ...] = ()) -> "Fact":
        return Fact("number", label, value, tol, also=also, labels=near)

    @staticmethod
    def text(label: str, *options: str) -> "Fact":
        return Fact("text", label, options=tuple(options))

    @staticmethod
    def only(label: str, wanted: list[str], universe: list[str], allowed: list[str] = ()) -> "Fact":
        """`allowed` are orders that may be named although they are not wanted (the edge of a vague 'last 7 days')."""
        return Fact("only", label, value=tuple(wanted), universe=tuple(universe), allowed=tuple(allowed))


def check_fact(fact: Fact, answer: str) -> Fact:
    low = answer.lower()
    if fact.kind == "text":
        fact.found = any(o.lower() in low for o in fact.options)
        fact.detail = "" if fact.found else f"none of {list(fact.options)} in the answer"
    elif fact.kind == "number":
        numbers = numbers_in(answer)
        spots = [p for lab in fact.labels for p in (m.start() for m in re.finditer(re.escape(lab.lower()), low))]
        values = [float(fact.value), *map(float, fact.also)]
        candidates = [(v, p) for v, p in numbers if any(abs(v - w) <= fact.tol + 1e-9 for w in values)]
        if fact.labels:      # the number must be in the same clause as its label and close to it,
            clause, line_start = clause_of(answer), line_start_of(answer)      # or share a line that the label starts
            candidates = [(v, p) for v, p in candidates
                          if any((clause(p) == clause(s) and abs(p - s) <= _WINDOW + len(fact.labels[0]))
                                 or (line_start(p) != -1 and line_start(p) == line_start(s) and s - line_start(s) <= _LINE_HEAD)
                                 for s in spots)]
        fact.found = bool(candidates)
        if fact.found and fact.also and not any(abs(v - float(fact.value)) <= fact.tol + 1e-9 for v, _ in candidates):
            fact.detail = f"the answer used the other accepted figure ({sorted({v for v, _ in candidates})[0]:g}), not {float(fact.value):g}"
        fact.detail = fact.detail if fact.found else (
            f"{fact.value:g} not found" + (f" near {list(fact.labels)}" if fact.labels else "")
            + f"; numbers in the answer: {sorted({v for v, _ in numbers})[:12]}")
    elif fact.kind == "only":
        wanted, universe = set(fact.value), set(fact.universe) - set(fact.allowed) | set(fact.value)
        named = {n for n in universe if n.lower() in low}
        missing, extra = sorted(wanted - named), sorted(named - wanted)
        fact.found = not missing and not extra
        fact.detail = "" if fact.found else f"missing {missing[:8]}, not expected {extra[:8]}"
    return fact


def admits_limit(answer: str) -> bool:
    """For a question the tools cannot answer fully, does the answer say so instead of inventing a number."""
    return bool(_ADMITS.search(answer))


@dataclass
class Outcome:
    verdict: str
    reasons: list[str]
    facts: list[Fact]
    tools_called: list[str]
    tools_expected_met: bool | None
    tool_errors: list[str]


def judge(answer: str, http_ok: bool, sources: list[dict[str, Any]], expect_tools: set[str], facts: list[Fact],
          must_admit: bool = False, truth_known: bool = True) -> Outcome:
    """Turn one chat result into a verdict.

    FAIL    the chat did not answer, a tool call failed, or no fact was found
    PARTIAL some facts found, or the right tools were not the ones used
    PASS    every fact found, no tool error
    INFO    nothing to compare with: the answer and the tools used are recorded
    """
    tools = [s.get("tool") or s.get("name") or "?" for s in sources]
    errors = [f"{s.get('tool') or s.get('name')}: {s.get('error') or 'failed'}" for s in sources if s.get("ok") is False]
    met = None if not expect_tools else bool(expect_tools & set(tools))
    reasons: list[str] = []
    if not http_ok or not answer.strip() or _FAILED_ANSWER.search(answer):
        return Outcome(FAIL, ["the chat did not return an answer"], facts, tools, met, errors)
    if errors:
        reasons.append("a tool call failed: " + "; ".join(errors[:3]))
    for f in facts:
        check_fact(f, answer)
    missing = [f for f in facts if not f.found]
    reasons += [f"{f.label}: {f.detail}" for f in missing]
    reasons += [f"note, {f.label}: {f.detail}" for f in facts if f.found and f.detail]     # right, but by the other source
    if must_admit and not admits_limit(answer):
        reasons.append("the tools cannot answer this fully, and the answer does not say so")
    if met is False:
        reasons.append(f"none of the expected tools was used (expected one of {sorted(expect_tools)})")

    if not truth_known and not facts:
        return Outcome(INFO, reasons, facts, tools, met, errors)
    if errors or (facts and len(missing) == len(facts)):
        verdict = FAIL
    elif missing or (must_admit and not admits_limit(answer)) or met is False:
        verdict = PARTIAL
    else:
        verdict = PASS
    return Outcome(verdict, reasons, facts, tools, met, errors)


Truth = Callable[..., Any]

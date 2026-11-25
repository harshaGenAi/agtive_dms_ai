"""Follow-up suggestions: the model ends its reply with a hidden block

    <followups>
    - first question?
    - second question?
    </followups>

`FollowupFilter` keeps that block off the screen while the reply streams; `split_followups` separates
the finished reply into the clean answer and the questions. A missing or broken block just means no
questions: it never changes the answer.
"""
from __future__ import annotations

OPEN = "<followups>"
CLOSE = "</followups>"
MAX_FOLLOWUPS = 3


def split_followups(text: str) -> tuple[str, list[str]]:
    """(answer without the block, up to 3 unique questions). An unclosed block gives no questions."""
    start = text.find(OPEN)
    if start < 0:
        return text.strip(), []
    answer = text[:start].strip()
    body = text[start + len(OPEN):]
    end = body.find(CLOSE)
    if end < 0:
        return answer, []
    questions: list[str] = []
    for line in body[:end].splitlines():
        q = line.strip().removeprefix("-").strip()
        if q and q not in questions:
            questions.append(q)
    return answer, questions[:MAX_FOLLOWUPS]


class FollowupFilter:
    """Passes streamed text through, except the follow-up block (and anything that might become its start).

    Trailing whitespace is held back with the rest, so the answer never ends in a stray blank before the block.
    """

    def __init__(self) -> None:
        self._held = ""
        self._hiding = False

    def feed(self, chunk: str) -> str:
        """The part of `chunk` (plus anything held earlier) that is safe to show now."""
        if self._hiding:
            return ""
        buf = self._held + chunk
        at = buf.find(OPEN)
        if at >= 0:
            self._hiding, self._held = True, ""
            return buf[:at].rstrip()
        lt = buf.rfind("<")
        hold = lt if lt >= 0 and OPEN.startswith(buf[lt:]) else len(buf)
        shown = buf[:hold].rstrip()
        self._held = buf[len(shown):]
        return shown

    def flush(self) -> str:
        """Called when the reply ends: whatever was held back turned out to be ordinary text."""
        held, self._held = ("" if self._hiding else self._held.rstrip()), ""
        return held

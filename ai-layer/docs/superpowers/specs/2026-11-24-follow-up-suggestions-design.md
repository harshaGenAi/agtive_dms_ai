# Follow-up suggestions (short design)

Status: awaiting user approval (approach 1 chosen by user 2026-11-24).

## Intent and why
After each answer the assistant offers up to 3 follow-up questions as tappable chips just above the message box, so the user can tap instead of typing (important on a phone).

## Goals
- Suggestions come from the same model call that writes the answer, so they are based on the data it just read and on the tools this user actually has (answerable by design).
- Chips appear under the latest answer only, above the composer; tapping one sends it as the next question.

## Non-goals / anti-goals
- No second model call, no extra cost or delay per answer.
- A missing or malformed suggestion block must never break, delay or alter the answer: that answer just shows no chips.
- The marker text must never be visible to the user, never stored in history, never shown in the final answer.
- No edits to `dms_backend-UAT`; no edits to the old `frontend/`.

## Approaches
1. **Same model call, hidden block (chosen).** Prompt asks the model to end with a `<followups>` block; server hides it while streaming and sends it as a `followups` event.
2. Second small-model call: rejected (extra cost and latency; unaware of the user's tools).
3. `suggest_followups` tool: rejected (extra round trip, uses the tool-call budget).

## Design
Backend (`app/chat/engine.py`, `app/main.py`):
- System prompt: replace the "end with one short follow-up question" line with: after the answer, add `<followups>` + 2-3 lines starting `- ` + `</followups>`; each a short question (under 60 chars) the user can ask next, answerable with the tools available, in the user's own phrasing ("my orders", not "your orders"); omit the block when the answer is an error or nothing sensible follows.
- A small stream filter holds back text from a possible `<followups` start and drops everything after it, so no marker characters reach `token` events. Text before a tool call is discarded anyway (existing behavior).
- `done.result` keeps `answer` clean (block removed, trimmed) and gains `followups: string[]` (max 3, de-duplicated, empty list when none or unparsable). History stores only the clean answer.
- New SSE event `followups` ({questions}) is sent right after `done`; `/chat` returns the same `followups` field.

Frontend (`frontend-multi`; the native app reuses the same event later):
- `streamChat` handles `followups`; `useChat` keeps them on the latest assistant message.
- New `FollowUps` chip row rendered between the message list and the composer: only while not busy and the last message is a finished answer; cleared when a new question starts or on retry/new chat. Tap sends immediately (same as the starter chips).

## Builder's calls (mine, not asked)
- Max 3 chips; plain `- ` lines inside the tag, not JSON (more forgiving of model slips).
- Tests: unit tests for the stream filter (tag split across chunks, no tag, unclosed tag) and parsing; extend `tests/app/test_chat.py`.

## Left to the builder
Chip styling, wrapping and horizontal scroll behavior, exact prompt wording.

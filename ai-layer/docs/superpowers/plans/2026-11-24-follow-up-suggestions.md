# Follow-up Suggestions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After each answer, offer up to 3 tappable follow-up questions above the composer.

**Architecture:** The model ends its reply with a hidden `<followups>` block. A pure helper module splits it off (stream filter + final parser); `ChatEngine` emits clean tokens, puts `followups` in the done result; `/chat/stream` sends a `followups` SSE event after `done`. `frontend-multi` stores them on the latest assistant message and renders a chip row above the composer.

**Tech Stack:** Python/FastAPI/LangChain, pytest; React 19 + TypeScript + Vite.

**Spec:** `docs/superpowers/specs/2026-11-24-follow-up-suggestions-design.md`

## Global Constraints

- Max 3 follow-ups, de-duplicated, plain `- ` lines inside `<followups>...</followups>`, each under 60 characters.
- A missing or malformed block must never break or alter the answer; result `followups` is `[]`.
- Marker text never reaches `token` events, `answer`, or stored history.
- Never edit `dms_backend-UAT` or `ai-chat-service/frontend/`.

## Review Focus

- Tag split across stream chunks (`<follo` + `wups>`): no marker characters shown.
- Answer text containing a lone `<` (e.g. "stock < 10"): shown intact, not swallowed.
- Unclosed `<followups>` block (model cut off): answer clean, `followups == []`.
- Answer that is only the block / empty before it: falls back to the existing empty-answer message.
- Tool preamble followed by a final answer: only the final answer's block is used.

---

### Task 1: Follow-up splitting helpers

**Files:**
- Create: `app/chat/followups.py`
- Test: `tests/app/test_followups.py`

**Interfaces:**
- Produces: `split_followups(text: str) -> tuple[str, list[str]]` (clean answer, questions); `class FollowupFilter` with `feed(chunk: str) -> str` (text safe to show) and `flush() -> str`.

- [ ] **Step 1: Write failing tests** in `tests/app/test_followups.py`: `split_followups("Hi\n<followups>\n- A?\n- B?\n- A?\n- C?\n- D?\n</followups>")` returns `("Hi", ["A?","B?","C?"])`; no block returns `(text, [])`; unclosed block `"Hi<followups>\n- A?"` returns `("Hi", ["A?"])` is NOT required, it returns `("Hi", [])`; lone `"stock < 10"` unchanged. Filter: feeding `"Hi <foll"`, `"owups>\n- A?\n</followups>"` then `flush()` yields concatenated output `"Hi"` (trailing whitespace trimmed at flush); feeding `"stock <"`, `" 10"` then flush yields `"stock < 10"`.
- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/app/test_followups.py -v`; expect FAIL (module missing).
- [ ] **Step 3: Implement** both in `app/chat/followups.py`. Filter holds back from the last `<` only while the held text is a prefix of `<followups>`; once the full open tag appears it swallows everything after.
- [ ] **Step 4: Run** the same command; expect PASS.
- [ ] **Step 5: Commit** `feat: follow-up block splitting helpers`.

### Task 2: Engine, prompt and endpoints

**Files:**
- Modify: `app/chat/engine.py` (SYSTEM_PROMPT last bullet; `_events`), `app/main.py` (`chat_stream`)
- Test: `tests/app/test_chat.py`

**Interfaces:**
- Consumes: `split_followups`, `FollowupFilter` from Task 1.
- Produces: `done` result gains `followups: list[str]`; SSE event `followups` with `{"questions": [...]}` sent right after `done`; `/chat` result includes `followups`.

- [ ] **Step 1: Write failing tests** in `tests/app/test_chat.py` using `FakeChat` and `run(...)`: reply `AIMessage("42 orders.\n<followups>\n- Show pending?\n- Top items?\n</followups>")` gives `res["answer"] == "42 orders."` and `res["followups"] == ["Show pending?","Top items?"]`; a plain reply gives `followups == []`; a stream test collects `token` texts and asserts none contains `"<"` or `"followups"` and joined tokens equal the answer; an unclosed block gives clean answer and `[]`; a block-only reply gives `EMPTY_ANSWER`.
- [ ] **Step 2: Run** `pytest tests/app/test_chat.py -v`; expect new tests FAIL.
- [ ] **Step 3: Implement.** In `app/chat/engine.py` replace the "If the question is vague..." bullet with the follow-up instruction (spec "Design → Backend"). In `_events`, create a `FollowupFilter` per model turn, yield `token` only for `feed()` output, and on the final turn build the result from `split_followups(answer_text(ai))` (answer = clean text or `EMPTY_ANSWER`). In `main.py`, after yielding `done`, yield `sse("followups", {"questions": ev["result"]["followups"]})`; remember only the clean answer.
- [ ] **Step 4: Run** `pytest tests -v` (excluding the two known-uncollectable files); expect PASS.
- [ ] **Step 5: Commit** `feat: model-written follow-up suggestions over SSE`.

### Task 3: Chips in frontend-multi

**Files:**
- Modify: `frontend-multi/src/api/types.ts` (`StreamHandlers.onFollowups?(q: string[])`, `ChatResult.followups?: string[]`), `src/api/client.ts` (handle `followups` event), `src/hooks/useChat.ts` (`ChatMessage.followups?: string[]`), `src/components/UserPanel.tsx`, `src/styles/index.css`
- Create: `frontend-multi/src/components/FollowUps.tsx`

**Interfaces:**
- Produces: `FollowUps({ questions: string[]; onPick: (q: string) => void })`, rendered between `MessageList` and `Composer` only when `!busy` and the last message is a finished (`status === "done"`) assistant message with questions.

- [ ] **Step 1: Implement** types, client (`event === "followups"` calls `handlers.onFollowups?.(d.questions)`), and `useChat` (`onFollowups` patches the last message; a new `ask`/`retry`/`reset` clears them because the last message changes).
- [ ] **Step 2: Implement** `FollowUps.tsx` (a `.followups` row of `.chip` buttons, `aria-label="Suggested follow-up questions"`) and CSS: horizontal wrap, chips reuse `.chip` look, tighter spacing above the composer.
- [ ] **Step 3: Verify** `npm run build` in `frontend-multi` passes, then check in the browser against the running chat service that chips appear after an answer, tapping sends, and they vanish on the next question.
- [ ] **Step 4: Commit** `feat: follow-up chips above the composer`.

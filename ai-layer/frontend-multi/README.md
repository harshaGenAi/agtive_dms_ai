# Multi-user chat test UI

One page, one chat panel per logged-in user, all live at once. Separate from `../frontend` (which is untouched).

## Run

1. Start the chat service: `.venv\Scripts\uvicorn app.main:app --port 8019` (from `ai-chat-service`).
2. In this folder: `npm install` (first time), then `npm run dev`.
3. Open http://localhost:5174.

To use a different chat service address: `VITE_API_TARGET=http://host:port npm run dev`.

## Use

- **Add user**: email and password, adds a panel. The same account can be added twice (two independent chats).
- **Log in all**: logs in every account in `../test_accounts.working.json` that has no open panel, in file order. Always clickable: when a session ends (panel closed, or its token expired and the panel closed itself), click it to bring that user back. Open panels and their chats are left alone. Shown only under `npm run dev`; the dev server reads that file and serves it at `/__saved-accounts` (the passwords reach the browser to sign in, so keep this on a trusted machine). Accounts that fail to sign in are listed next to the button.
- **Send to all**: asks every panel the same question. A panel that is still answering skips it.
- **Close**: removes that panel. A panel whose token expires closes itself; the others keep working.

## Storage

Tokens are kept in `sessionStorage` (key `agtive.multi.sessions`), so panels survive a reload but not a closed tab. Passwords are never stored.

Attach button: the composer can attach a .csv, .xlsx or .zip. The assistant answers questions with read-only tools, can upload an attached spreadsheet after the user clicks the confirm card, and can propose fixes that the user approves with a button. See `../README.md` ("Uploading files from chat").

## Answers, history, alerts and settings

New in the full-screen view of one user (the dev proxy in `vite.config.ts` forwards the new routes to the service):

- `components/blocks/`: `BlockList` renders the `blocks` of a finished answer. `TableBlock` (click a header to sort, number, money, percent and date formats, "Showing N of total" when cut), `ChartBlock` (bar, line and pie as inline SVG, with a Show as table toggle for the exact values) and `InsightCard` (severity as a text badge). Block text is always plain text; only the answer markdown goes through DOMPurify.
- `AnswerActions`: Copy, Helpful / Not helpful (with an optional reason), Export (xlsx or pdf, saved under the server's file name) and Save as report. `lib/messageIndex.ts` works out each answer's `message_index` among the stored messages.
- `HistoryDrawer` (`hooks/useConversations`, `hooks/useReports`): past chats (paged, open and continue, delete with a confirmation) and saved reports (run with fresh data: lists of rows show as tables, other data as text; delete).
- `SettingsPopover` (`hooks/usePreferences`): answer language (13 codes, named in their own script) and default period; favourite questions are chips on the empty chat. `language` is sent with a chat only after the user picks one in this session.
- `AlertsBell` (`hooks/useAlerts`): `GET /alerts` on open and every 5 minutes while the tab is visible; Snooze 1 or 7 days, Dismiss, and Ask about it (fills the message box).
- No database on the service: the first `GET /conversations` answers 503 and the history-dependent actions (feedback, export, reports, history, saved preferences, snooze) are hidden, with no error shown.
- Chat errors: HTTP 429 shows "You are asking too fast, try again in N seconds" (from `Retry-After`) or the daily-limit text of the response; 409 shows its detail. `/chat/stream` is never retried by the client and sends no `Idempotency-Key`.
- API calls are in `src/api/features.ts`; every shape is typed in `src/api/types.ts`.

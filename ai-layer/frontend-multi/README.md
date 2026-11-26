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

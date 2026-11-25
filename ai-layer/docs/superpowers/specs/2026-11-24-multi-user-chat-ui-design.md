# Multi-user chat test UI (short design)

Status: approved by user 2026-11-24.

## Intent and why
The user has many test users (Partner, Dealer, Sub-Dealer, Retailer, Farmer, Influencer, FPO, ...). They want one page with a chat panel per user, all logged in at once, so they can test side by side without logging out and in. The existing chat frontend holds a single session.

## Goals
- One page, many panels, each an independent logged-in chat (own token, own session id).
- Compare what each role's chat can answer; "send to all panels" asks every user the same question.

## Non-goals / anti-goals
- No edits to `frontend/` (old UI) or `app/` (backend), and never to `dms_backend-UAT`.
- Not the real DMS portals (`dms_ui-main`).
- Must not store passwords or clash with the old app's `agtive.session` key.

## Constraints
- Backend is token-per-request (`Authorization: Bearer`), so no backend change is needed.
- Endpoints used: `POST /auth/login`, `GET /tools`, `POST /chat/stream` (SSE).

## Approaches
1. **New standalone folder `frontend-multi/` (chosen).** Leaves old UI and backend untouched.
2. Multi-panel mode inside old frontend: rejected, violates "don't touch the old one".
3. Separate browser windows/profiles: no code, but no single view and no broadcast.

## Decisions (user-approved)
- Location `ai-chat-service/frontend-multi/`; React + Vite + TypeScript; needed pieces copied from the old frontend, not imported.
- "Add user" form (email + password) adds a panel to a side-by-side grid. Header shows username, role, org type, close/sign-out.
- Vite dev proxy forwards `/auth`, `/tools`, `/chat` to the chat service; port is a one-line setting.

## Builder's calls (claude, not asked)
- Tokens in `sessionStorage` (survive reload, not tab close); passwords never stored.
- "Send to all panels" box above the grid.
- No tests; verify by build plus login with real UAT accounts.

## Left to the builder
Styling, grid wrapping/scroll behavior, error display per panel.

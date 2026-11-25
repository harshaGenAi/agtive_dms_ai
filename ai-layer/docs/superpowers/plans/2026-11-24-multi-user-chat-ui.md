# Multi-user chat test UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A standalone page in `ai-chat-service/frontend-multi/` that shows one chat panel per logged-in user, all live at once, with a "send to all panels" box.

**Architecture:** Copy the needed API/chat/markdown code from `frontend/` (never edit it). A `useSessions` hook holds a list of logged-in sessions in `sessionStorage`. `App` renders one `Panel` per session in a horizontal grid. Each `Panel` runs its own `useChat` (own token, own session id). A broadcast message is passed down as `{id, text}`; each panel sends it when `id` changes.

**Tech Stack:** React 19, Vite, TypeScript (same versions as `frontend/package.json`), dompurify + marked. Backend is the existing FastAPI chat service on port 8019, unchanged.

**Spec:** `docs/superpowers/specs/2026-11-24-multi-user-chat-ui-design.md`

## Global Constraints

- Do not modify anything under `ai-chat-service/frontend/`, `ai-chat-service/app/`, or `dms_backend-UAT/`.
- Passwords are never stored (not in state beyond the login call, not in storage).
- Tokens live in `sessionStorage` under key `agtive.multi.sessions`, never in `localStorage` and never under `agtive.session`.
- Endpoints used: `POST /auth/login`, `GET /tools`, `POST /chat/stream`. Dev proxy to `VITE_API_TARGET` default `http://localhost:8019`; dev server port `5174` (old UI uses 5173).
- Project is not a git repository: there are no commit steps.

## Review Focus

- Same account added twice: two independent panels, each with its own session id (no merge, no crash).
- Wrong password: error shown in the add-user form, no panel added.
- A token that expires (401) mid-chat: only that panel closes; the others keep working.
- Broadcast while one panel is still answering: that panel skips it (`useChat.send` ignores when busy); the others send. Show nothing broken.
- Reload with sessionStorage empty or corrupt JSON: page loads with zero panels, no exception.

---

### Task 1: Scaffold project and copy shared code

**Files:**
- Create: `frontend-multi/package.json`, `frontend-multi/tsconfig.json`, `frontend-multi/vite.config.ts`, `frontend-multi/index.html`, `frontend-multi/src/main.tsx`
- Copy unchanged from `frontend/src/` to `frontend-multi/src/`: `api/client.ts`, `api/sse.ts`, `api/types.ts`, `hooks/useChat.ts`, `lib/markdown.ts`, `lib/suggestions.ts`, `components/Composer.tsx`, `components/CopyButton.tsx`, `components/Markdown.tsx`, `components/MessageBubble.tsx`, `components/MessageList.tsx`, `components/Suggestions.tsx`, `styles/markdown.css`, and `styles/index.css` (as a base to extend in Task 3)

**Interfaces:**
- Produces (copied, unchanged): `Session {accessToken, username, role, orgType}`, `login(email, password): Promise<Session>`, `fetchTools(token): Promise<ToolInfo[]>`, `useChat(token, onUnauthorized) -> {messages, busy, send(text), retry()}`, `suggestionsFor(tools)`, `FALLBACK_SUGGESTIONS`, `ApiError`.

- [ ] **Step 1:** Copy files with `cp` (keep sub-folders). Skip all `*.test.ts` files and `storage.ts`/`useAuth.ts`/`ChatScreen.tsx`/`LoginForm.tsx`/`App.tsx` (replaced in Tasks 2-3).
- [ ] **Step 2:** Create `package.json` as a copy of the old one with `name: "agtive-assistant-multi"`; drop `jsdom`, `vitest` and the `test` script. Create `tsconfig.json` identical to the old one. Create `index.html` identical with title `Agtive Assistant (multi-user)`.
- [ ] **Step 3:** Create `vite.config.ts`: `@vitejs/plugin-react`, `server.port = 5174`, proxy `/auth`, `/chat`, `/tools`, `/health` to `process.env.VITE_API_TARGET ?? "http://localhost:8019"`.
- [ ] **Step 4:** Create `src/main.tsx` rendering `<App />` (from `./App`) into `#root`, importing `./styles/index.css` and `./styles/markdown.css`. Check the old `frontend/src/main.tsx` for the exact imports and mirror them.
- [ ] **Step 5:** Run `npm install` in `frontend-multi`. Expected: succeeds.

(`App` does not exist yet, so typecheck is run in Task 3.)

### Task 2: Session store and Add-user form

**Files:**
- Create: `frontend-multi/src/hooks/useSessions.ts`, `frontend-multi/src/components/AddUserForm.tsx`

**Interfaces:**
- Produces:
  - `type Panel = Session & { id: string }` (id from `crypto.randomUUID()`).
  - `useSessions(): { panels: Panel[]; add(email: string, password: string): Promise<void>; remove(id: string): void }`. `add` calls `login`, appends a Panel, writes the Panel list to `sessionStorage["agtive.multi.sessions"]`; it rethrows login errors so the form can show them. Initial state is read from storage inside try/catch and falls back to `[]` on missing or invalid JSON. All storage reads and writes are wrapped in try/catch.
  - `AddUserForm({ onAdd }: { onAdd: (email: string, password: string) => Promise<void> })`: email and password inputs, submit button ("Adding..." while busy), error text with `role="alert"`; clears the password field after success; keeps the email.

- [ ] **Step 1:** Implement `useSessions.ts` as above.
- [ ] **Step 2:** Implement `AddUserForm.tsx`, modelled on the old `LoginForm.tsx` but compact (single row, no `<main>`/card).

### Task 3: Panel, grid, broadcast, styles, App

**Files:**
- Create: `frontend-multi/src/components/UserPanel.tsx`, `frontend-multi/src/components/BroadcastBar.tsx`, `frontend-multi/src/App.tsx`
- Modify: `frontend-multi/src/styles/index.css` (append multi-panel rules)

**Interfaces:**
- Consumes: `useSessions`, `AddUserForm`, `useChat`, `fetchTools`, `suggestionsFor`, `Composer`, `MessageList`, `Suggestions` (check their prop names in the copied files).
- Produces:
  - `UserPanel({ panel, onClose, broadcast }: { panel: Panel; onClose: () => void; broadcast: { id: number; text: string } | null })`. Same body as old `ChatScreen`, but the header shows `username`, `role`, `orgType` (and the tool count from `fetchTools`) with a Close button calling `onClose`; `useChat(panel.accessToken, onClose)` so a 401 closes only this panel. A `useEffect` on `broadcast?.id` calls `send(broadcast.text)` when `broadcast` is non-null.
  - `BroadcastBar({ onSend, disabled }: { onSend: (text: string) => void; disabled: boolean })`: text input and "Send to all" button; disabled when there are no panels; clears after send.
  - `App`: top bar with `AddUserForm` and `BroadcastBar`, then a grid of `UserPanel`s keyed by `panel.id`. Keeps `broadcast` state, bumping `id` on each send. Empty state text: "Add a user to start."
- CSS: grid is `display:flex; overflow-x:auto; gap`, each panel `flex: 0 0 380px; height: calc(100vh - <top bar>)`, internal message list scrolls. Reuse the old class names where the copied components rely on them.

- [ ] **Step 1:** Implement the three components.
- [ ] **Step 2:** Append the CSS.
- [ ] **Step 3:** Run `npx tsc --noEmit` in `frontend-multi`. Expected: no errors. Then `npm run build`. Expected: build succeeds.

### Task 4: Verify with real accounts and document

**Files:**
- Create: `frontend-multi/README.md` (how to run: backend `uvicorn app.main:app --port 8019`, then `npm run dev` in `frontend-multi`, open `http://localhost:5174`; mention sessionStorage and no stored passwords)

- [ ] **Step 1:** Ensure the chat service is running on 8019; start `npm run dev` in `frontend-multi`.
- [ ] **Step 2:** Using the browser tool, add two or more UAT accounts supplied by the user (credentials come from the user; never written to files). Expected: one panel each, headers show the right role.
- [ ] **Step 3:** Ask each panel a question and confirm separate answers; use "Send to all" and confirm every idle panel answers.
- [ ] **Step 4:** Check the Review Focus items: wrong password, same account twice, reload keeps panels, corrupt storage value (set `sessionStorage["agtive.multi.sessions"]="x"`, reload).
- [ ] **Step 5:** Confirm `frontend/` was not changed (compare file timestamps with `ls -l --time-style=full-iso` against the earlier listing; nothing newer than today's start).

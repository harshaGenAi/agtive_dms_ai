# Open issues and decisions

Saved 2026-11-24 from the session that built the AI chat tools and `Endpoint_Reference.docx`. Nothing here has been acted on yet. Read top to bottom, decide, then tell Claude which items to do.

Backend rule that still applies: `d:\Projects\poc\project-analyzer\dms_backend-UAT` is **read-only**. Findings about it are reported to the backend owners, not fixed from this project. Only `ai-chat-service` may be changed.

## 1. Where things are

| What | Where |
|---|---|
| Endpoint reference (1,164 endpoints, one card each) | `ai-chat-service/docs/Endpoint_Reference.docx` |
| Build scripts and saved data for that document | `ai-chat-service/docs/endpoint_reference_build/` (scripts) and `.../data/` (traced outputs, access corrections, menus, final.json) |
| Chat tools (376 registered, 4 built but not bound) | `ai-chat-service/tools/` (`partner`, `dealer`, `sub_dealer`, `retailer`, `farmer`, `influencer`, `fpo`) |
| Role lock and decorators | `ai-chat-service/tools/_base.py`, `app/session/context.py` (role read from `/users/me`) |
| Unbound write tools (4 activity approvals) | `ai-chat-service/tools/partner/activity_actions.py` |
| Tests | `ai-chat-service/tests/` (69 pass; `test_auth.py` and `test_chat_errors.py` not run, see item 3.1) |

To rebuild the document without re-tracing: copy `data/*` back next to the scripts and run `assemble.py`, `add_recon.py`, then `node build_docx.js <out.docx>`. The scripts read and write files in their own folder, so run them from a working copy. `login_menu.py` takes credentials from an `ACCOUNTS` environment variable and stores none.

## 2. Decisions for you (most important first)

1. **Menu module ids do not match the live menus.** The tools gate on module ids taken from the code seeds. The live UAT menus for the test accounts differ, so most tools would not be offered:
   - Sub-Dealer (Sub-Dealer Admin account): 4 of 48 tools offered. Its live menu has only SDL012 and SDL013.
   - Retailer (second account, Retailer Admin): 7 of 36 offered. Live menu: RET001, RET009, RET010.
   - Dealer: 41 of 47 (tools use DLR001 and DLR012, which the live menu lacks).
   - Partner: 115 of 116 (PRT017 is missing from the live menu).
   - Farmer, Influencer, FPO are gated by role only, so all are offered.

   This may be test-account setup, not production. Decide: (a) confirm the real menus per role with the backend owners, then (b) change the module ids in the tools, or gate Sub-Dealer and Retailer by role only like the end users. Detail: Appendix D of the document.
2. **Territory tools.** `get_territory_overview` and `get_top_territories` were flagged as showing other partners' data on the old backend. On UAT the overview is now scoped to the caller's partner. `get_top_territories` (`territory_performance_repository.get_top_for_period`) was **not re-checked** on UAT. Check it, then keep or unbind.
3. **Sensitive data reaching the model.** Keep or drop each:
   - `get_my_fpo_farmer`: a member's land, crops, bank detail and KYC (limited to the FPO's own roster).
   - `list_influencer_farmers`: each roster farmer's mobile and phone.
   - `get_two_factor_settings` (partner) and `list_my_login_sessions`: session ids and IP addresses. Recommended: drop.
4. **Module ids chosen by guess.** Warehouse tools use PRT005, onboarding uses PRT007, geography uses PRT013. The live Partner menu shows PRT012 Onboarding, PRT014 Inventory Management, PRT018 Loyalty Management. A wrong id only hides a tool, never exposes one. Confirm the right ids after item 1.
5. **Internal roles have no tools.** Area Sales Manager, Zonal Manager, Divisional Sales Head and Marketing Head Office could not be logged in (credentials refused), so their org type, menu and guards were never checked. Needs working credentials, then a decision on whether they get tools.
6. **Write tools.** `approve_activity`, `reject_activity`, `complete_activity`, `reject_activity_completion` exist but are unbound. Before binding any write tool, add a confirmation step to the chat loop ("show the change, wait for an explicit yes"). Also decide whether to build more writes (record invoice payment, credit and debit notes).
7. **Loyalty tools.** None were built. The loyalty service has no real authentication and trusts the `X-Partner-Code` header, which `call()` cannot send. Needs a backend change (token-based tenant) before a partner Loyalty tool is safe.
8. **Task Management.** No such module exists in the backend or the old doc. Confirm it is not planned.

## 3. Follow-up work (no decision needed, just not done)

1. Install `langchain` in `ai-chat-service/.venv`, then run `tests/app/test_auth.py` and `tests/app/test_chat_errors.py`. They failed at collection (missing package) and were excluded all session. This also covers the new `tools_for(..., ctx.role)` call path in `app/chat/engine.py`.
2. Log in once per real user type through the chat service and confirm `/users/me` returns the role names the tools expect. Observed on UAT: Partner Admin, Dealer, Sub-Dealer Admin, Retailer Admin, Farmer, Influencer, Fpo (matches). A mismatch fails closed: the user gets no tools.
3. Add sample questions per new tool to `docs/sample_questions.md`. It covers only the original tools.
4. Test accounts quirk: the Farmer test account carries the Partner portal menu in the database. Probably test data, but worth confirming.
5. Role ids differ between the seed data and live UAT (live R007 is Farmer, R009 Influencer, R309 Fpo; the seed says R007 Dealer, R009 Sub-Dealer). The document's "Who can call what" section says so. Backend owners should know that any guard listing role ids may mean other roles on UAT.
6. Update this note and the document after any backend change: the UAT code moves, and the document is a snapshot of 2026-11-23.

## 4. Backend problems to pass to the backend owners

Full list with routes and explanations: Appendix C of `Endpoint_Reference.docx` (49 findings). None of these are exposed by the chat tools, because the tools pass the caller's own id from the login. Highest priority:

- **QR service has no authentication.** Tenant comes from `partner_code` (query or body) or the `X-Partner-Code` header. Includes print jobs, key rotate and revoke, batch recall, blacklist, counterfeit review.
- **Loyalty service** trusts a client header; contract routes default the partner to `dms_partner_001`.
- **Any Partner Admin can delete or change any partner or dealer** (`DELETE /partners/{id}`, `DELETE /dealers/{id}`, approve, reject, status, update).
- **Any logged-in user can read other tenants' data by changing an id:** `/partners/{id}/dashboard` and the other `/partners/{id}/...` reads, `GET /dealers/{id}` (PAN and bank facilities), `/orders/{partner,dealer}/{id}/analytics`, `/returns/{partner,dealer}/{id}/category-coverage`, inventory turnover and warehouse routes, `/users/{id}`, `/users/portal-user`.
- **`GET /cart/coupons` with `source=LOCAL`** calls `ADMIN_ONLY.has_role(...)`, which does not exist, so it fails for everyone.
- **Admin roles and permissions** (`/admin/roles` actions and permissions) can be edited by Partner Admin, Dealer, Sub-Dealer Admin and Retailer Admin.
- **Public or open routes:** `/admin/build-version` (including writes), geography and content reads, `/products/public/{sku}`.
- **Farmer role** is allowed to create, edit and delete coupons and to publish legal documents.
- **`POST /admin/influencers/{id}/onboarding/approve`** returns a temporary password in plain text.
- **Not confirmed:** one agent said `GET /users/me` and `GET /users/{id}` return the password hash; a second check did not confirm it. Check directly.

## 5. What was and was not verified

- Verified: 1,164 endpoints extracted from the UAT code; every one of the 202 tool paths matches a UAT endpoint; two independent review samples (first 16 of 27 correct, second 27 of 30 correct, after fixes; no access errors in the second); document passes Word schema validation.
- Not verified: the document was never rendered to pages (no LibreOffice here), so layout is unchecked; 116 outputs are `partial` and 1 `unclear`; "Seen in UI" is a text search of a Nov 19 copy of the frontend, not a live crawl; no tool has been run against a live backend.
- Credentials the user shared in chat were used only in login requests and were not saved anywhere.

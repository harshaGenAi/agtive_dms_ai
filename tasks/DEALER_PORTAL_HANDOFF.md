# Handoff: AI layer module rework (for a new session)

Updated 2026-12-04, after the farmer, retailer and FPO portals. (The file name is from the dealer stage; it is now the handoff for the whole rework.) Read `tasks/MODULE_WORKFLOW.md` first: it is the method. This file says where things stand and how to carry on.

## Where things stand

| Portal | Tools (before -> now) | Done | Committed | Module files |
|---|---|---|---|---|
| partner | 16 modules | 2026-11-30 and 12-01 | yes (`1eebfa9`) | `tasks/2026-11-30/`, `tasks/2026-12-01/partner-*` |
| dealer | 51 -> 68, 10 modules | 2026-12-01 | yes (`48d04dc`) | `tasks/2026-12-01/dealer-*` |
| farmer | 36 -> 47, 5 modules | 2026-12-04 | **no** | `tasks/2026-12-04/farmer-*` (folders use `frm` + module name: the farmer portal has no menu codes tied to modules) |
| retailer | 39 -> 52, 8 modules | 2026-12-04 | **no** | `tasks/2026-12-04/retailer-*-ret00x` |
| sub_dealer | 51 -> 74, 12 modules | 2026-12-04 | **no** | `tasks/2026-12-04/sub_dealer-*-sdl0xx` (backend-fix prefixes SD-O/R/S/B/I/P/T/N/D/V/C/H) |
| influencer | 44 -> 55, 9 modules | 2026-12-04 | **no** | `tasks/2026-12-04/influencer-*-inf*` (prefixes IN-O/F/W/C/A/N/D/P/S) |
| super_admin | 54 -> 69, 8 modules | 2026-12-05 | **no** | `tasks/2026-12-04/super_admin-*-adm*` (prefixes AD-A/U/P/E/I/C/R/S) |
| fpo | 37 -> 48, 6 modules | 2026-12-04 | **no** | `tasks/2026-12-04/fpo-*` (no menu codes; folders `fpo-<module>-fpo<module>`) |

- **Full suite: 3,354 tests pass** (`cd ai-layer && python -m pytest -q`, about 1 to 2 minutes).
- **Nothing from farmer, retailer or FPO is committed.** That work is about 90 changed or new files in `ai-layer/` and `tasks/`, next to unrelated uncommitted changes that were already there (`.gitignore`, `ai-layer/frontend-multi/src/components/AddUserForm.tsx`, plus the LLM provider switch and chat bulk-upload work on `feat/chat-bulk-upload`). Do not commit, stash or revert over those without asking.
- **Only partner Orders was checked live** (real chat, real LLM). Everything else was checked on made-up data with a fake backend. The live check is not part of the flow.
- **Backend fixes are recorded, not made.** Each module file has its own list (id prefixes: partner PB/PS/PN/CP/EM/CT/AC/GE/ST/AU/SU/CN/RP/DB, dealer see its files, farmer FO/FA/FC/FL/FP, retailer RO/RR/RS/RI/RP/RD/RN/RC, fpo FPO-O/M/P/A/C/S).

## What is left

| Portal | Tools | Files in `ai-layer/tools/<portal>/` | Notes |
|---|---|---|---|
| **sub_dealer** | 51 | catalog, dashboard, indents, inventory, invoices, network, onboarding, orders, reports, returns, settings, support | Next. Closest to dealer and retailer: reuse their helpers. It buys from a dealer or partner and sells to retailers and farmers: check the direction of each route. Has menu codes (see its `__init__.py`). |
| **influencer** | 44 | activities, campaigns, dashboard, farmers, notifications, orders, profile, support, wallet | Farmers it onboards, campaigns, wallet. Privacy-heavy (farmer rows). Routes in `services/influencer_service/routers/`. |
| **super_admin** | 54 | analytics, catalog, end_users, influencers, partner_directory, promotions, settings, user_activity | Cross-organisation: scoping is very different, so verify each route. Most privacy-sensitive (end users). Do last. |

`tools/files/` (12 tools: uploads, edits, sheet_read) is the chat upload layer, not a portal. Not part of this rework.

A good split for three agents (count the tools per file first; the counts here are not yet checked):
- sub_dealer: A = orders, returns, support, onboarding; B = invoices, reports, settings, network; C = indents, inventory, catalog, dashboard.
- influencer: A = orders, farmers, wallet; B = campaigns, activities, notifications; C = dashboard, profile, support.
- super_admin: A = analytics, user_activity; B = end_users, influencers, partner_directory; C = catalog, promotions, settings.

Other gaps, not started: PRT018 "My Scanned QR Codes" has no partner tools. Gaps each module file lists (for example: farmer cart line shop, coupon history; retailer farmer invoice list; FPO returns, credit and debit notes, catalogue search) are written in the module files.

## How to reuse earlier work

Helpers hold the field lists and arithmetic. Import them, do not copy; never change another portal's file from a new module.
- Orders, invoices, returns: `partner/orders/metrics.py`, `order_totals.py`, `invoice_metrics.py`, `invoice_totals.py`, `return_metrics.py`, `return_totals.py`; buyer-side versions in `farmer/farmer_orders_*.py`, `retailer/retailer_orders_*.py`, `retailer_invoices_*.py`, `retailer_returns_*.py`, `fpo/fpo_orders_*.py`.
- Support, activities, content, catalog, indents, stock, dashboard: the `*_metrics.py` files in `partner/`, `dealer/` (`dealer_activity_metrics.py`), `farmer/`, `retailer/`, `fpo/`.
- Shared helper weakness: `partner/orders/scan.py` `scan_orders` raises on a reply with no rows. Each portal wrapped it (`safe_scan`, `scan_list`, `fpo_orders_scan`). Reuse one of those wrappers; do not edit the partner file.
- **Check, do not assume, what differs per portal** by reading the backend scoping for that `org_type`. What differed so far: the direction of a row (bought or sold; a retailer and a dealer are both), who the seller is (FPO: partner if verified, else dealer), fields other portals dropped as always-empty that are filled here, summary routes that miss statuses (Approved, Ready for Pickup, Cancelled), and routes that leak contacts (delivery PIN, phones, GST, bank).

## The three-agent pattern (worked three times in a row, no usage limit hit)

Each agent owns its own files so they never collide. Brief each with: the goal, the portal specifics, the two docs to read, one or two finished examples most like its modules, the files it owns, the files it must not edit, and the privacy rules.

- **It owns:** its tool files in `tools/<portal>/`, new helpers named `<portal>_<area>_metrics.py` / `_totals.py`, its tests (`tests/test_<portal>_<area>*.py`) and fixture, and its folder `tasks/<date>/<portal>-<module>-<code>/` with ONE module file (`<portal>-<module>-<code>-<date>.md`, the per-tool entry from `MODULE_WORKFLOW.md`) and `tools-md-rows.md`. Give each a backend-fix id prefix.
- **It must NOT edit:** `tools/<portal>/TOOLS.md`, `tools/<portal>/__init__.py`, `tools/_base.py`, `app/core/trimmer.py`, any other portal's files, `tests/tools/test_core.py`, `tests/tools/test_new_reads.py`, `tests/tools/test_order_list_fields.py`, other agents' files, `live_check/`.
- **Rows files:** ask for real field lists in the Output column of `tools-md-rows.md`. Retailer agents wrote a pointer ("see the module file") instead; farmer and FPO have real lists. Say it in the brief.
- **Tests:** each agent runs only its own tests plus `test_core.py`, `test_new_reads.py` and the portal's existing tool test; it reports breaks without editing. Tools must tolerate a list, None or an odd shape without raising (`test_core.py` sends every tool an empty reply).
- **Privacy, in every brief:** never expose phone numbers, emails, PAN, GST, Aadhaar, bank details, OTPs or delivery PINs; do not rely on the trimmer (it masks only keys named exactly `mobile`, `email`, `phone`, `contact_number`); keep only a name when a person field may be an object; mask text fields (notifications, tickets, content) that may hold contacts. Tests should assert nothing sensitive reaches the output.
- **When all three finish, the lead does (about 10 minutes):**
  1. Merge the `tools-md-rows.md` files into `tools/<portal>/TOOLS.md` with a small script: replace a row by tool name, append new tools after the last row of the same module section, update the "N read-only tools" header count. (The script used each time is a 30-line Python snippet; rebuild it from this description.)
  2. Fix the shared tests that the new portal breaks, which are always the same two: the tool-count cap in `tests/test_<portal>_tools.py` (raise it), and `tests/tools/test_order_list_fields.py::test_all_six_order_list_tools_use_a_field_list` (take the portal off the shared `ORDER_LIST_FIELDS` loop; farmer and dealer have their own assertion there, and `sub_dealer` is the only portal still in the loop).
  3. Run the full suite, check for a duplicate tool name across agents (it happened once: `get_retailer_indent_analytics` in two files), and run `python -c "import tools"`.
  4. Update the memory note `ai-layer-module-rework`.
- **If an agent stops** (usage limit or a stall): its work stays on disk. Resume it with `SendMessage` to its agent id and ask it to check its files first. A half-written tool file breaks `import tools` and so every test: check it after a stop.

## Decisions still open

1. **Committing.** Nothing from farmer, retailer, FPO is committed. Suggest staging by portal: tools and helpers, then tests, then `tasks/`. Leave the unrelated files (`.gitignore`, `AddUserForm.tsx`, provider switch, bulk upload) out.
2. **`app/core/trimmer.py`:** mask any key ending in `mobile`, `phone` or `email`, and leave booleans alone. Nearly every module worked around it in its own field lists.
3. **`app/files/bulk.py` `scrub()`:** it misses phone numbers written in groups ("98765 43210"). Support modules added their own masks.
4. **`tools/_base.py`:** a public raw-read helper (inventory work uses two private ones), and a read-only POST helper (FPO catalogue search, `POST /products/by-type`, FPO-C5).
5. **FPO-C4:** the product page sends each dealer's mobile, email and GPS to an unverified FPO. The tools drop them; decide if the portal should show them.
6. **FPO `registration_number`** is kept in the basic details as a public corporate id; remove it from `BASIC_FIELDS` in `tools/fpo/profile/metrics.py` if it must be hidden.
7. **High backend problems** to hand to the backend team: order detail and tracking routes send delivery PIN, phones, GST and addresses to retailers (RO1, RO2); `GET /fpo/farmers/{id}` returns PAN, Aadhaar, bank and GPS to the FPO (FPO-M4); FPO `get-indent` shows the supplier's stock (FPO-O3); the retailer debit-note summary always returns 0 (RI1); the `my-catalog` routes take an entity id with no ownership check (RC1).
8. **Old partner task file** (`tasks/2026-11-30/partner-orders-task-2026-11-30.md`) has stale parts. Not fixed.

## Opening message for the new session

> Continue the AI layer module rework. Read `tasks/DEALER_PORTAL_HANDOFF.md` and `tasks/MODULE_WORKFLOW.md`. Partner and dealer are done and committed; farmer, retailer and FPO are done but uncommitted (3,354 tests passing). Now do the sub_dealer portal (51 tools, 12 files), reusing the dealer and retailer helpers and checking the direction of each route. Use three agents at a time with the file-ownership rules in the handoff, no live check, and a module folder and file per module under today's dated folder in `tasks/`. Then influencer, then super_admin.

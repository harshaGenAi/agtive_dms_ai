# Handoff: rework the dealer portal tools (for a new session)

Written 2026-12-01, 22:12 IST, at the end of the partner portal work. Read `tasks/MODULE_WORKFLOW.md` first: it is the method. This file says where things stand and how to carry on with the dealer portal.

## Where things stand

- **The partner portal is reworked** (all modules that have tools): Orders (PRT011, 30 Nov, with a live check), then on 1 Dec Invoices (PRT004), Indent & Stock (PRT005), Purchase Return (PRT008), Dealer & Sub-dealer (PRT007), Campaigns (PRT019), Employees (PRT002), Catalog (PRT003), Activity (PRT006, PRT017), Geography & Territory (PRT013), Settings (PRT010), Audit (PRT021), Support (PRT015), Content (PRT020), Reports (PRT009), Dashboard (PRT001). Each has a module folder with its file under `tasks/2026-11-30/` or `tasks/2026-12-01/`.
- **The full test suite passed: 1,920 tests** (`cd ai-layer && python -m pytest -q`, about 2 minutes).
- **Nothing is committed.** The work is spread over many new and changed files in `ai-layer/` and `tasks/`, next to unrelated uncommitted changes that were already there (an LLM provider switch and the chat bulk-upload work). Do not commit, stash or revert over those without asking.
- **Only Orders was checked live** (real chat, real LLM). Every other module was checked on made-up data with a fake backend. The live check is not part of the flow now.
- **Backend fixes are recorded, not made.** Each module file has its own list (ids like PB1, PS1, PN1, CP1, EM1, CT1, AC1, GE1, ST1, AU1, SU1, CN1, RP1, DB1).

## The job: the dealer portal (51 tools, 10 files in `ai-layer/tools/dealer/`)

| Dealer module | Menu | Tools | Backend routes (what the tools call today) | Partner module it mirrors |
|---|---|---|---|---|
| orders | DLR006, DLR010 | 5 | `/orders/order-summary`, `list-orders`, `get-order/{id}`, `tracking/{id}`, `analytics` | PRT011 Orders (same routes) |
| invoices | DLR009, DLR010 | 11 | `/orders/invoices/...`, `/credit-notes/...`, `/debit-notes/...` | PRT004 Invoices (same routes) |
| indents | DLR004, DLR010 | 7 | `/indents/indent-summary`, `list-indents`, `get-indent`, `my-parents`, `analytics`, `my-partners`, `partner-products` | PRT005 indents (same routes) |
| inventory | DLR003, DLR010 | 8 | `/inventories/dashboard`, `entity/{org_id}/critical-alerts`, `stock-aging`, `stock-report`, `stock-adjustments`, `stock-transfers`, `warehouses`, `analytics` | PRT005 inventory (same routes) |
| returns | DLR007 | 4 | `/returns/list-returns`, `get-return`, `orders`, `orders/{id}` | PRT008 Returns (same routes, plus the returnable-orders pair) |
| support | DLR014 | 4 | `/support/tickets/dashboard`, `lookups`, list, detail | PRT015 Support (same routes) |
| activities | DLR012 | 4 | `/activities/dealer/my-activities`, `.../summary`, `.../{id}`, `/activities/dealer/events` | PRT006 Activity (different, dealer-side routes) |
| catalog | DLR005 | 3 | `/dealers/{org_id}/my-catalog`, `my-catalog-products`, `end-user-price` | PRT003 Catalog (different routes) |
| dashboard | DLR001 | 2 | `/dealers/{org_id}/dashboard-overview`, `/performance` | PRT001 Dashboard (different routes) |
| network | DLR008 | 3 | `/dealers/sub-dealer-summary`, `{org_id}/network-summary`, `{org_id}/sub-dealer-requests` | PRT007 Dealer & Sub-dealer (the dealer's own sub-dealers) |

The user's instruction: **first complete the dealer modules that are like the partner ones, then the rest of the dealer modules.**

- **Wave 1, the mirrors (39 tools):** orders, invoices, indents, inventory, returns, support.
- **Wave 2, the dealer-only ones (12 tools):** activities, catalog, dashboard, network.

A good split for three agents at a time: wave 1 as (orders + returns + support, 13 tools), (invoices, 11), (indents + inventory, 15). Wave 2 as (activities + dashboard), (catalog + network), run when wave 1 is done.

## How to reuse the partner work

The partner helpers already hold the field lists and the arithmetic: `order_metrics.py`, `order_scan.py`, `order_totals.py`, `invoice_metrics.py`, `invoice_totals.py`, `stock_metrics.py`, `indent_metrics.py`, `return_metrics.py`, `support_metrics.py`, `activity_metrics.py` and the others in `ai-layer/tools/partner/`. A dealer tool can import from them and call the same `enrich` function. **Check, do not assume, what differs for a dealer** by reading the backend scoping for `org_type == "DEALER"`. Things to look at:

- A dealer is both a buyer (from its partner) and a seller (to its sub-dealers, retailers and farmers). Orders, invoices and notes can show both directions, and the invoice and note routes take a `view` of `received` or `issued` for the two tabs. A computed field saying which way a row goes may be needed (for example from `requester_type`).
- Some fields the partner tools dropped as "always empty" are filled for a dealer (the invoice list's `seller_name`, `seller_code` and `seller_type` are filled for the dealer portals). Re-check each removed field against the dealer's own rows.
- Some partner-only inputs (`dealer_id` drill-downs, geography filters) are not exposed for dealers on purpose (see the docstring of `tools/dealer/orders.py`).
- The dealer tool names stay as they are (`get_my_*`, `list_my_*`). Add new tools inside the existing dealer files.
- Do not change the partner files from a dealer module. If a shared helper needs a change, work around it in a new `dealer_*` helper and write the need in the module file.

## The three-agent pattern that worked (and what went wrong)

Use forks (they inherit the context) or a clear brief. Each agent owns its own files so they never collide:

- It owns its dealer tool files in `tools/dealer/`, new helpers named `dealer_<area>_metrics.py` / `dealer_<area>_totals.py`, its tests (`tests/test_dealer_<area>*.py`) and fixture, and its folder `tasks/<date>/dealer-<area>-<menu code>/` with ONE module file per module (the per-tool entry from `MODULE_WORKFLOW.md`: backend total fields, kept, removed with reasons, added, result in numbers, notes; questions with results; backend fixes with its own id prefix).
- It must NOT edit `tools/dealer/TOOLS.md`, `tools/dealer/__init__.py`, `tools/_base.py`, `app/trimmer.py`, the partner files, `tests/test_core.py`, `tests/test_new_reads.py`, `tests/test_order_list_fields.py` or `live_check/`. It writes its `TOOLS.md` rows to `tools-md-rows.md` in its module folder, and the lead merges them (a small script that replaces a row by tool name and appends new ones after the last row of the same snippet).
- It runs only its own tests, then `tests/test_core.py` and `tests/test_new_reads.py`, and reports any test its change breaks without editing it. The lead fixes those shared tests after. Known ones to expect for dealers: `tests/test_order_list_fields.py` asserts the dealer orders tool still uses the shared `ORDER_LIST_FIELDS`; `tests/test_new_reads.py` has dealer cases (`list_my_returnable_orders`, `get_my_returnable_order`); `tests/test_core.py` has a generic test that sends every tool an empty-list reply, so a tool must tolerate a list, None or an unexpected shape without raising.
- When each agent finishes the lead runs the full suite.
- Privacy, in every brief: never expose phone numbers, emails, PAN, GST, bank details, OTPs or PINs; do not rely on the trimmer (it masks only keys named exactly `mobile`, `email`, `phone`, `contact_number`); keep only a name when a person field may be an object (`om._person`).

**What went wrong last time, so plan for it:**
- Three large agents together hit the account's **5-hour usage limit** (it resets at 9pm IST) and all three stopped. Keep agents smaller, or run fewer at once, and write files in small steps. A stopped agent's work stays on disk: resume it with `SendMessage` (to its agent id) and ask it to check its files first.
- One agent stalled for 10 minutes with no progress. Resume it the same way.
- A half-written tool file can break `import tools` and so every test. Check `python -c "import tools"` after a stop.

## Decisions still open (from the partner work)

1. **`app/trimmer.py`:** mask any key ending in `mobile`, `phone` or `email`, and leave booleans alone. Nearly every module worked around it in its own field lists.
2. **`app/bulk.py` `scrub()`:** it misses phone numbers written in groups ("98765 43210"). Support added its own mask (`support_metrics.clean_text`).
3. **`tools/_base.py`:** a public raw-read helper to replace two private ones the inventory work uses.
4. **Committing:** nothing is committed yet. Suggest staging it (tools and helpers by module, tests, then `tasks/`).
5. **Yesterday's task file** (`tasks/2026-11-30/partner-orders-task-2026-11-30.md`) has stale parts: the "tools built so far" list, the old decisions, an old question-check number. Not fixed.
6. **PRT018 "My Scanned QR Codes"** has no partner tools. A gap, not started.

## Opening message for the new session

> Continue the AI layer module rework. Read `tasks/DEALER_PORTAL_HANDOFF.md` and `tasks/MODULE_WORKFLOW.md`. The partner portal is done (nothing committed, 1,920 tests passing). Now do the dealer portal, wave 1 first (orders, invoices, indents, inventory, returns, support: the modules that mirror the partner ones, reusing the partner helpers), then wave 2 (activities, catalog, dashboard, network). Use three agents at a time with the file-ownership rules in the handoff, no live check, and a module folder and file per module under today's dated folder in `tasks/`.

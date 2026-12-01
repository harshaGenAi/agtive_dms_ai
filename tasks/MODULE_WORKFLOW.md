# AI layer module workflow

The process we follow for every module of the AI layer. The first worked example is the partner orders module in `tasks/2026-11-30/` (five files, written before this layout was settled). From 2026-12-01 each module has one folder and one file, as below.

## Goal of each module

Finish the module so that no question a user is likely to ask is left unanswered. Tools return ready-made answers (totals, counts, delays, balances) as computed fields, so the model does not have to read and calculate over whole endpoint responses. Every field the tool leaves out is written down, so it can be added later if it is really needed.

## Folder and file layout

For each working day, create a folder under `tasks/` named with the date. Inside it, one folder per module, and in that folder one file for the module. The file name ends with the date.

```
tasks/
  MODULE_WORKFLOW.md                                   <- this file
  2026-12-01/
    partner-invoices-prt004/
      partner-invoices-prt004-2026-12-01.md            <- everything about the module
```

Folder name: `<portal>-<module>-<menu code>`. File name: `<portal>-<module>-<menu code>-<date>.md`. A module that spans several days keeps its folder; the new day gets a new file in a new dated folder that links to the old one.

## What the module file holds

1. **Goal** and scope: what is in, what is out (writes, file exports, routes with no ownership check).
2. **Base endpoint**: the full URL of each mount, and the auth header.
3. **All backend endpoints** of the module, sorted by how users use them (the portal screens first), each marked Tool, Todo or Skipped.
4. **Tools before the rework**: every tool in `ai-layer/tools/<portal>/` for the module, with the endpoint it calls.
5. **Tool by tool**: one entry per tool, in the order below.
6. **New tools**, each with its reason, in the same entry format.
7. **Questions**: a list of questions a user would ask, each mapped to the tool that answers it.
8. **Backend fixes**: every backend problem found, with the file and line, the impact and what the AI layer does about it today.
9. **Checklist** and the result of the question check.

## The entry for one tool

Every tool, existing or new, gets the same entry, so what was left out can be found later:

- **Endpoint and inputs**: the route, and every input the tool takes (new inputs marked). Say which backend inputs are not exposed.
- **Total fields from the backend**: the count, for one row and for each nested list.
- **Kept**: the fields, listed.
- **Removed (not added)**: the fields, listed and grouped by why (internal ids, phone numbers, address blocks, duplicates, always empty, write hints). This is the list to look at when a field turns out to be needed.
- **Added after processing**: each computed field and what it means.
- **Result in numbers**: kept + added, against the backend count.
- **Tool note**: anything put in the note instead of the rows (page totals, scan counts).
- **Notes and open points**: limits, and the backend problems that affect this tool (with their numbers from the backend-fixes section).

## Steps

1. **Create the dated folder, the module folder and the file.** Write the goal.
2. **Collect every endpoint** of the module. Read the backend routers, not only the GETs: reads, writes, exports and other portals' routes. Record the method, the path and the mount prefix.
3. **Record the tools that exist** for the module, and the menu code they carry.
4. **Sort the endpoints** by how users use them. Portal screens first, then reads not on a screen, then routes skipped on purpose, then other portals' routes.
5. **Go through the tools one by one.** For each tool: read the router and the repository, count the fields the backend sends, decide kept, removed and added, change the tool, add its tests, update its row in `ai-layer/tools/<portal>/TOOLS.md`, and write its entry in the module file. Log every backend problem found in the backend-fixes section as you go.
6. **Find the extra tools.** Endpoints with no tool, and questions that need a total or a grouping the routes cannot give, become new tools. Each new tool goes through the same entry.
7. **Generate the questions** a user would ask, in groups, and map each to its tool. Mark each: **Tool**, **Compute**, **Combine** or **Gap**.
8. **Check the questions offline.** Run the real tools against a fake backend with made-up data, work out the true answer from the data in plain code, and compare. A WRONG is a bug to fix. A Gap or Partial is written down with its reason. If the check shows a missing tool or field, go back to step 5 or 6.
9. **Close out.** `TOOLS.md` is up to date, the tests pass, the checklist is ticked, and the backend fixes are written. Nothing is committed unless asked.

There is no live check against the real LLM in this flow.

## Status words

- **Tool**: answered by an existing tool.
- **Compute**: the data exists, but the answer needs a calculation, so the tool returns it as a computed field.
- **Combine**: needs more than one endpoint in one tool.
- **Gap**: no tool yet.
- **Skipped**: deliberately not exposed, with the reason (no ownership check, lists across organisations, a write, a file export).

Backend problems: impact **High** (wrong or missing answers, or exposes something it should not), **Medium** (forces a workaround or limits answers), **Low** (cleanup). Status **Open**, **To verify**, **Fixed**.

## Rules to keep in mind

- List routes return a limited page (at most 100 rows). Never total a period by adding up one page. Read every page inside the tool (up to a cap, and say when the cap is hit), or use an analytics route that already totals.
- A list tool asks for 25 rows when the model gives no limit, not the backend's default of 10.
- The deployed backend can differ from the repo code. When a field arrives in a different shape, handle both.
- Never put an email, a phone number or a delivery PIN into a tool note. Counts and groupings use names only.
- Writes need a confirmation step before they run, and are out of scope until decided.
- Never expose a route that takes a caller-supplied id with no ownership check.

## Done means

- Every question has a tool that answers it, or is recorded as a gap with a reason.
- Computed fields are in the tool output, and every removed field is listed in the module file.
- `TOOLS.md` is updated and the tests pass.

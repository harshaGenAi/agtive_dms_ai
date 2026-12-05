# Agent C: chat engine notes (blocks, usage, language, focus, gate)

Tests: `python -m pytest -q -p no:cacheprovider tests/app tests/tools/test_core.py` -> 663 passed (all of tests/app at the time of the run).
New test files: tests/app/test_blocks.py (16), tests/app/test_focus.py (13), tests/app/test_engine_extras.py (19).

## What was built and where

| Item | File |
|---|---|
| Tables and charts | `app/chat/blocks.py` (`build_blocks(results)`) |
| Follow-up focus | `app/chat/focus.py` (`derive_focus`, `focus_note`) |
| Engine: usage, args in sources, language, focus note, gate, blocks | `app/chat/engine.py` |
| Session stores keep focus | `app/session/store.py` |

Engine additions: `LANGUAGES`, `language_name(code)`, `language_rule(code)`, `parsed_result()`, `usage_of()`;
`build_system_prompt(ctx, uploads, language=None, focus=None)` and `build_messages(..., language=None, focus=None)`.
The language rule and the focus note are appended to the SAME system message (some providers only allow a system
message first). `ChatEngine(..., gate=None)`; `answer()` and `stream()` take `language=None, focus=None`.
Blocks are built from the parsed tool messages and are never put in the model prompt. A bug in `build_blocks`
is logged (`blocks_failed`) and gives `[]`; it never fails an answer.

## Result shape (the `done` event result and the return of `answer()`)

```
{answer, followups, sources, tool_calls, files, cards, blocks, usage, focus}
```

### result["blocks"] (0 to 3 items, most informative first: time series, shares, tables, top-N bars)

Table (only for list results with at least 2 row-dicts and 2 columns; at most 25 rows, at most 6 columns;
`kind` is one of text|number|money|date|percent; dates are `YYYY-MM-DD`; booleans, ids, nested data and contact or
secret fields are never included; `total_rows` is the note's `rows_total` when known; `null` cells are possible):

```json
{"type": "table", "title": "Orders",
 "columns": [{"key": "order_number", "label": "Order number", "kind": "text"},
             {"key": "order_status", "label": "Order status", "kind": "text"},
             {"key": "created_at", "label": "Created at", "kind": "date"},
             {"key": "net_amount", "label": "Net amount", "kind": "money"}],
 "rows": [{"order_number": "ORD-1", "order_status": "Delivered", "created_at": "2026-10-01", "net_amount": 1000.5}],
 "total_rows": 42, "truncated": true}
```

Chart, line (a time series with 3 or more points; 2 points give a bar):

```json
{"type": "chart", "kind": "line", "title": "Net amount by month",
 "labels": ["2026-08", "2026-09", "2026-10"],
 "series": [{"name": "Net amount", "values": [250000.0, 310000.5, 350000.0]}], "unit": "INR"}
```

Chart, bar (top-N lists, up to 10 labels; or months; several series possible: Invoiced / Paid / Outstanding):

```json
{"type": "chart", "kind": "bar", "title": "Top dealers by net amount",
 "labels": ["Ravi Agro", "Kisan Seeds"],
 "series": [{"name": "Net amount", "values": [500000.0, 410000.0]}], "unit": "INR"}
```

Chart, pie (shares of a whole, 2 to 6 slices, non-negative):

```json
{"type": "chart", "kind": "pie", "title": "Amount by status",
 "labels": ["Paid", "Over due", "Partially paid"],
 "series": [{"name": "Amount", "values": [300000.0, 120000.0, 80000.0]}], "unit": "INR"}
```

`unit` is `"INR"`, `"qty"` or `"count"`. A pie always has one series. Section names prefix titles when the data is
nested, for example "Received: Invoiced / Paid / Outstanding by month" (dealer invoices) or "Onboarding: by month".

Shapes covered by detectors (each has a sample test): partner order totals (by_month, by_status, by_payment_terms,
by_dealer.top_by_value, by_product.top_by_quantity), partner invoice totals (by_month, by_status, aging,
by_payment_mode), partner dashboard (trend, stock), dealer invoice totals (received/issued nesting), farmer order
totals (by_retailer.top_by_spend), returns totals (by_reason, by_month), dealer network totals (onboarding.by_month
dict, territory.by_territory top-N). They are structural (the keys `by_*`, `trend`, `aging`, `top_*`, `stock`), so
every other totals tool that reuses these shapes (retailer, FPO, influencer, super admin) gets charts for free.

### result["usage"]

```json
{"model": "qwen/qwen3-max", "input_tokens": 250, "output_tokens": 50, "total_tokens": 310, "llm_calls": 2,
 "tool_ms": [{"tool": "list_indents", "ms": 12}]}
```

Summed over every model call of the turn (the empty-reply retry counts too). Missing `usage_metadata` counts as 0.
`total_tokens` is the sum of each call's total (falling back to input + output when a call reports none).

### result["focus"]

```json
{"period": {"from": "2026-10-01", "to": "2026-10-31"},
 "entities": [{"kind": "dealer", "value": "Ravi Agro"}, {"kind": "search", "value": "Urea"}]}
```

`period` is `{"from","to"}` (either may be missing), or `{"range": "last_month"}` when the tool took a preset range;
`month` + `year` are turned into the month's first and last day. `entities` is newest first, at most 6, one per kind,
values at most 80 chars. Kinds: search, product, partner, territory, zone, supplier, warehouse, state, dealer, retailer,
farmer (name args) and, for plain business ids, dealer, retailer, farmer, partner, order, invoice, campaign, sku,
warehouse, territory. Values that look like a phone number (7 or more digits) or an email are dropped. Older keys are
kept when the turn sets nothing new. `{}` when nothing is known. Always plain JSON.

### Citation `args`

Each item of `result["sources"]` now has `"args"`: the model's tool arguments with None, "", [] and {} dropped, for
example `{"search": "Ravi", "date_from": "2026-10-01"}`. It is also present on refused or failed calls.

## Exact wiring the lead must add to app/main.py

1. Pass `language`, `focus` and `gate` where the engine is built and called. `ChatRequest` needs an optional
   `language: str | None = None` (the engine ignores unknown codes, so no validation is required; a short pattern such as
   `^[a-z]{2}$` is enough).

   ```python
   # engine creation (lifespan), gate from app/core/limits.py
   ChatEngine(llm, http, tracing=..., files=..., cache=..., flight=..., gate=gate)

   # both the answer and the stream calls
   engine.answer(ctx, history, question, sid, file_ids=..., language=req.language, focus=sess.get("focus"))
   engine.stream(ctx, history, question, sid, file_ids=..., language=req.language, focus=sess.get("focus"))
   ```

2. Save the focus when remembering the turn. Change the helper and its two call sites:

   ```python
   async def remember(sid: str, sess: dict, question: str, answer: str, focus: dict | None = None) -> None:
       await app.state.sessions.remember(sid, sess, question, answer, focus=focus)

   # after the engine returns `result`:
   await remember(sid, sess, question, result["answer"], focus=result.get("focus"))
   ```

3. Seeding from the database (optional): `sessions.seed(sid, sess, turns, focus=None)` now accepts a `focus`. If the
   history store keeps the focus of the last turn (agent writing app/history), pass it: `seed(sid, sess, turns, focus=saved_focus)`.
   Otherwise an expired Redis session simply restarts with an empty focus.

4. `result["blocks"]`, `result["usage"]` and `result["focus"]` are already in the `done` event result; `record_turn` can read
   `result["usage"]` for the usage table and `result["sources"][i]["args"]` for saved reports. The API response model
   (if `ChatResponse` is a pydantic model) needs `blocks: list[dict] = []`, `usage: dict | None = None` and
   `focus: dict | None = None` (or let the frontend ignore usage and focus: only `blocks` is needed by the UI).
   Do not log or persist `blocks` rows with the audit log if they could be large: 25 rows x 6 columns at most.

5. Session dicts now have `"focus"` (`{}` by default): any other code building a session dict by hand needs that key
   (the stores do it themselves).

6. The gate contract: the engine calls `async with gate.llm():` around each model call and puts the gate in
   `config["configurable"]["gate"]` for tools/_base.py (which uses `gate.backend(user_id)`). The engine imports nothing
   from app.core.limits.

## README paragraph (Project layout / chat section)

> **Answers with charts and tables.** After the tools have run, `app/chat/blocks.py` turns their output into at most three
> structured blocks (tables of list results, bar/line/pie charts of the groupings the totals tools already compute)
> and returns them as `blocks` next to `sources`. They come from tool output only, never from the model's text, and carry
> no ids, contact details or secrets. Each turn also returns `usage` (tokens of every model call, model name and the time of
> each tool call), a `focus` (the last period and the names or business ids looked up, from `app/chat/focus.py`, kept in
> the session store next to the turns so "last month?" and "and for him?" work), and every source carries the model's
> tool `args`. `language` (en, hi, bn, ta, te, kn, ml, mr, gu, pa, or, as, ur) makes the assistant answer in that language
> (names, codes and numbers stay as they are); without it the assistant replies in the language the user wrote in.
> `ChatEngine(gate=...)` wraps each model call in `gate.llm()` (see `app/core/limits.py`).

## Open points

- Not charted: per-row lists inside summaries (dashboard `pending_indents_list`, `by_order`, `largest_limits`'s
  non-label fields) and dict sections whose keys are not `by_*` (for example `sales`, `pickup`, `decisions` scalars).
  `by_dealer.top_by_value` is charted by one measure only (the money one).
- Time lists are recognised by the label key (month, week, day, date, period, or a `bucket` of ISO dates); a tool that
  names its period column differently (for example `label`) gets a bar instead of a line.
- A table is made for any list result with 2 or more rows, including detail-like lists (history, audit). The frontend can
  hide tables it considers noise by `title`.
- Table dates are cut to `YYYY-MM-DD`; there is no time of day.
- `focus` ignores arguments the tools name differently from the lists in `app/chat/focus.py` (for example `names`,
  `requester_type`). Adding one is a single line in `_NAME_ARGS` or `_ID_ARGS`.
- The focus note is not translated (it is a prompt, not shown to the user).
- Tokens are yielded inside `async with gate.llm()`, so a client that reads slowly keeps its LLM slot until the model call ends;
  the slot is released before the tools run.

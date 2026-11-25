# Output-extraction spec (read once, then work)

You document the RESPONSE of backend endpoints. The backend is `d:\Projects\poc\project-analyzer\dms_backend-UAT` (FastAPI). It is STRICTLY READ-ONLY: never edit, create or delete anything there, never run its code, servers or database. Use Read, Grep and Glob only. The only file you create is your output JSON (path in your prompt).

## Your input
A brief file `briefs/batchN.json` (path in your prompt): a JSON list, one object per endpoint:
- `id`: "METHOD /api/v1/path" (key you must use in your output; keep it byte-exact).
- `h`: handler `file:line function` (file relative to the backend root).
- `in`: input names (already extracted; do not re-verify).
- `acc`: draft of who can call it. `verify_access`: reasons it needs your check (only then, resolve the real guard).
- `env`: response helper the handler returns (`success_response`, `created_response`, `paginated_response`); `data`: the expression passed as `data=`; `calls`: service/repository calls behind it as `call -> file:line, ...` (definitions to open); `rm`: response_model if any; `returns`: other return helpers if no envelope.
- `need_purpose` (+ `seed`): you must write the purpose only when this is true.

## What to produce, per endpoint
1. **Outputs, exact fields.** Envelope: `success_response`/`created_response` = `{code, status, message, data}`; `paginated_response` = same plus top-level `total`. Open the handler region, then the service method(s) in `calls`, then follow repositories, `_to_dict` / `_enrich` / `_fmt` / mapper helpers and Pydantic schemas until you can list the exact keys of `data`, with types and nesting. For an ORM object serialised whole (`jsonable_encoder(model)`), read the model class and list its columns. Say `file: <content-type>` for downloads, `message only` when `data` is null, and note when the handler returns raw JSON or a custom shape.
2. **Confidence:** `exact` (you read all builders), `partial` (some keys built dynamically, `**kwargs`, `.model_dump()` of unknown models, or JSON columns with free-form content: list the known keys and say what is free-form), `unclear` (could not trace; say why in one phrase).
3. **Purpose** (one sentence, plain language, what a user gets or does) ONLY when `need_purpose` is true.
4. **Access note** `an` (optional, max 25 words): a service- or repository-level role or ownership check you saw while tracing (e.g. "service filters by caller's partner_id", "approver or requester only"). Also say "any id works" when the route takes an id with no ownership filter. Skip if you saw nothing.
5. **Access fix** `af` (optional, max 30 words): only when `verify_access` is present or you find the draft `acc` is wrong. Give the true rule in plain words (org types, role names, or "any logged-in user"). Name the guard.

## Efficiency rules (important, this work is large)
- Read each file region once. Use Grep with line numbers, then Read with offset/limit around the definition. Never read a whole large file.
- Many endpoints share one builder. Define a shared output once in `shapes` and reference it as `@ShapeName` in rows. Use it for any object shape used by 2 or more rows. Rows may also say `same as <other row id>`.
- Be terse. No prose in outputs. Notation below. Do not add fields you did not see.
- Do not re-derive inputs. Do not comment on code quality. Do not look at tests.

## Output notation
Field lists use `name:type`. Nested object `{...}`, list `[{...}]`, optional `name?:type`, nullable `type|null`, enum `"a"|"b"`. Example:
`data:[{history_id:int, action:str, actor_id:str, actor_name:str, actor_role:str, remarks:str|null, acted_at:datetime}]`
Add `total:int` after the data when the envelope is paginated. For free-form JSON write `object (free-form)`.

## Output file
Write ONE JSON file (use the Write tool) with exactly this shape:
```
{"shapes": {"ShapeName": "{field:type, ...}"},
 "rows": {"<id>": {"o": "<outputs string, envelope first>", "c": "exact|partial|unclear", "p": "<purpose or omit>", "an": "<or omit>", "af": "<or omit>"}}}
```
Every `id` in the brief must appear in `rows`. Never leave `o` empty. Write the file when you are done (or in two or three pieces if long: write the whole file again each time with all rows so far; the last write must be complete).

## Final reply (max 6 lines, no tables)
Counts of exact / partial / unclear rows, any ids whose handler pointer was wrong, and anything surprising (public routes, missing ownership checks). Do not paste the JSON.

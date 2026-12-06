# Prompt order for LLM prompt caching (plan, not built yet)

Written 2026-12-06. Goal: cut input tokens and latency by keeping the start of every model request byte-identical
between calls, so a provider that caches prefixes can reuse it. Nothing here is implemented.

## Update 2026-12-06: tool routing changes the picture

`TOOL_ROUTING` (app/chat/tool_router.py, on by default) now offers only the 5 to 16 tools that match the question, and
`app/chat/tool_schema.py` shrinks each definition. On the 59 live order questions input tokens fell from 5.69M to 1.20M
(-79%) with the same pass rate. Two consequences for this plan:

- The tool list now differs between questions, so it no longer sits in a shared cached prefix. With about 4k tokens of
  tools instead of 20k, caching is worth less. Re-measure the tokens per question before building any of this.
- If caching is still wanted, steps 2 and 3 below (move date, language, focus out of the system message; portal-neutral
  system text) still help the system prompt itself, which is now the larger fixed part.

## The rule

A prefix cache matches from the first token and stops at the first difference. So the request is ordered from
"never changes" to "changes every call", and nothing that changes may sit above something that does not.

## Today (measured 2026-12-06, partner portal, real model)

| Part | Size | Changes |
|---|---|---|
| System prompt, line 1 holds `{portal}` and `{today}` | about 1.7k tokens | per portal AND per day, from character ~90, so no two portals share any prefix |
| Answer-language rule, appended to the system message | small | per user preference or request |
| Focus note (carried period/filters), appended to the system message | small | per turn |
| Tool definitions (48 for a partner with its menu) | about 20k tokens | per user menu; order is stable (checked) |
| History turns | grows | append-only, good |
| New question, with the attached-files block in front of it | small | every call |

Per LLM call about 22k input tokens, and one tool-using question makes 2 or more calls (about 130k logged). About 90% is
the tool definitions, which are identical on every call of a request and across a user's requests.

## Target order (top = most stable)

1. **Static rules**: the system prompt text with no variables. One text per capability (can upload, read-only), the same
   for every portal and every day. Portal-specific wording that is truly needed moves to a short portal block (step 3).
2. **Tool definitions**: sorted by name (not registry order), so the list is the same for any user who has the same tool set.
   Tools are per-portal and per-menu, so the cache is shared by users with the same portal and menu, not by everyone.
3. **Portal block** (small): "You are helping a {portal} user."
4. **History turns**: oldest first, append-only. Never edit or re-summarise earlier turns mid-chat; if trimming is
   needed, drop from the front in large steps (rare), not one turn per request.
5. **Volatile context, in the last user message, not the system message**: today's date, answer language, focus note,
   attached-files block, then the question. Written as one labelled block ("Context for this question:") above the question.

Reason for 5: the date, language and focus are the things that change, and today they sit in the system message at the very
top, which breaks the cache for everything below them.

## Things that must not change between the calls of one request

- `tool_choice`: after MAX_TOOL_CALLS the engine switches to `tool_choice="none"`. Some providers fold that into the cached
  prefix. Keep the tool list identical and check whether the switch costs a miss; if it does, end the loop by a plain
  instruction in the last message instead of the parameter.
- Tool-result trimming: results are already trimmed before they enter the conversation (cache stores post-trim), so a
  repeated tool call yields the same bytes. Keep it deterministic (stable key order, no timestamps in the text the model sees).
- No per-request ids, timestamps or random values anywhere above step 5.

## Does it pay off? Check before building

The provider is NVIDIA's OpenAI-compatible endpoint (nemotron). It may cache prefixes automatically, may need a
setting, or may not cache at all.

1. Send the same 22k-token request twice, a few seconds apart. Read `usage_metadata.input_token_details.cache_read`
   and the time to first token. If `cache_read` stays 0 and latency is unchanged, the provider does not cache and this
   plan saves nothing until the model or host changes. Steps 1 to 5 are still harmless, and sending fewer tools
   (separate plan) works on any provider.
2. If it does cache, record the hit rate before and after.

## Steps to build (small, in this order)

1. Add the provider probe above as `scripts/check_prompt_cache.py` and run it. Decide with the result.
2. Move `{today}`, the language rule and the focus note out of `build_system_prompt` into a context block in the last
   user message (`build_messages`). One place changes: `app/chat/engine.py`. Tests in `tests/` that read the system
   message for the date, language or focus need updating.
3. Make the system prompt text portal-neutral; move the portal name to a short block after the tools.
4. Sort tools by name when binding.
5. Test: two requests for different users on the same portal share an identical byte prefix up to the history; a different
   date, language or focus changes only the tail. Log `cache_read` in `usage_events` (new column, Alembic migration 0002)
   so the saving is visible in `/usage/me`.

## Risks

- Moving the date and language rules out of the system message may weaken how strictly the model follows them. Check with
  the live question set (`live_check/`) before and after; the language rule is the one to watch.
- Models can obey a rule in the system message more reliably than one in the user turn. If so, keep a one-line pointer
  in the system prompt ("the context block in the user message sets date, language, focus") that never changes.

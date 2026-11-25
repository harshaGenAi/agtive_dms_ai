# Access re-verification spec

Backend (STRICTLY READ-ONLY; never edit, create or delete anything there, never run it): d:\Projects\poc\project-analyzer\dms_backend-UAT (FastAPI). Use Read, Grep, Glob only. You may create exactly one file: your output JSON.

A generated reference states WHO CAN CALL each endpoint. An independent review found some of those statements wrong. Re-check each row in your brief from the code.

Brief: JSON list. Per row: `id` (METHOD /api/v1/path), `h` handler `file:line function` (path relative to backend root), `now` the current "who can call it" text, `note` the current note, `why` why it was selected, `calls` service calls behind the handler as `call -> file:line`.

For each row decide the TRUE rule by reading: the handler; every `Depends(...)` it uses (follow helper dependencies into their bodies); router-level and mount-level dependencies; decorator `dependencies=`; inline checks in the handler; and, for ownership, the service/repository method it calls (does it filter by the caller's org or id, or compare the caller with the object's owner, or accept any id?). QR and Loyalty are separate apps (services/qr_services/QRCodeManagement/app, services/loyalty_service/LoyalityManagement/app): check their middleware and header handling once, then apply it. Header names are the wire names (e.g. X-Partner-Code), and say if a value defaults when missing.

Strict rules: do not claim "any id works" unless the code really accepts any id; do not claim a header or query option that does not exist; name the real role names, org types and ownership rule; say "public" only when there is no login at all.

Efficiency: read each file region once; use Grep with line numbers then Read with offset and limit; never read whole large files; do not review inputs/outputs or style.

Output: ONE JSON file at the path in your prompt, shape:
`{"fix": {"<id>": {"access": "<true rule, max 40 words>", "note": "<ownership or scoping note, max 25 words, or empty>"}}, "ok": ["<id>", ...]}`
Put a row in `ok` when the current text is correct and complete, and in `fix` when anything is wrong or missing (including a missing ownership note). Every brief id must appear in exactly one of the two. Write the file when done (or in pieces: rewrite the whole file each time; the last write must be complete).

Final reply (max 5 lines): counts of ok and fix, plus anything surprising. Do not paste the JSON.

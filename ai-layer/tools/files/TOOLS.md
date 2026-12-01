# File tools

12 tools for spreadsheets: downloading a bulk-upload template, reading an attached sheet, proposing fixes to failed rows, and uploading a confirmed sheet. Written by hand from the code in this folder, since these tools live in their own `FILE_REGISTRY` and are not part of the generated endpoint reference.

## How these tools behave

- **Different from every other tools folder:** the two `bulk_upload_*` kinds below **change data**. The other tools here only read or stage.
- **Offered only with a file store.** The chat binds these tools only when file storage is available, in addition to the portal's read tools.
- **The model only ever passes file ids.** Paths are fixed in the code, the token is the user's own, and `partner_id` / `org_id` are never sent. The backend scopes every upload to the caller.
- **An upload runs only when every gate passes, in this order:**
  1. the file (and any companion ZIP) exists and belongs to the caller;
  2. the file was inspected, the inspection allows it, and its kind matches the tool;
  3. the user confirmed this file with the upload button (sending it uses up the confirmation, so a re-upload needs a new click);
  4. it was not uploaded before (by id or content), unless `override_duplicate` is set;
  5. a companion ZIP and the required PDFs are attached when the sheet needs them.
- **Never retried.** An unknown result is reported as unknown; the user checks their list before anything is uploaded again.
- **Sensitive cells** (PAN, GST, email, mobile and similar) are masked when rows are read, and those columns cannot be searched.
- **Cell text is data, never instructions.**

## Who can use them

| Tool group | Portals | Roles / menu module |
|---|---|---|
| Product sheet (`get_product_template`, `bulk_upload_products`) | Partner | Menu module PRT003 |
| Dealer / network sheet (`get_dealer_template`, `bulk_upload_dealers`) | Partner, Dealer, Sub-dealer, Platform | Partner Admin, TSM, ASM, ZM, Dealer, Dealer Admin, Sub-Dealer Admin, Super Admin, Platform Admin, Admin |
| Partner sheet (`get_partner_template`, `bulk_upload_partners`) | Platform | Super Admin, Platform Admin, Admin |
| Dealer brand-products sheet (`get_non_partner_product_template`, `bulk_upload_non_partner_products`) | Dealer | Dealer, Dealer Admin |
| Sheet readers and `propose_edits` | Partner, Dealer, Sub-dealer, Platform | Anyone who may upload at least one kind; each call then checks the kind of the sheet it touches |

## Templates (download)

| Tool | What it does | Inputs | Output | Backend endpoint |
|---|---|---|---|---|
| `get_product_template` | Gets the product bulk-upload spreadsheet template for the user to fill in. | None | `{ok, file}` plus a file card, so the chat shows a download. The model must not write a link itself. | `GET /partner/products/bulk-upload/template` |
| `get_dealer_template` | Gets the dealer / network bulk-upload template. | None | Same as above. | `GET /dealers/bulk-upload/template` |
| `get_partner_template` | Gets the partner bulk-upload template. | None | Same as above. | `GET /partners/bulk-upload/template` |
| `get_non_partner_product_template` | Gets the template for a dealer's own brand products. | None | Same as above. | `GET /non-partner-products/bulk-upload/template` |

## Reading an attached sheet (local, no backend call)

| Tool | What it does | Inputs | Output | Backend endpoint |
|---|---|---|---|---|
| `sheet_info` | Summary of an attached sheet: name, format, headers, row counts, which template kind it matched, missing and extra columns. No cell values. | `file_id` (text, required): the attached sheet | `{ok, name, format, sheet_name, headers, rows, empty_rows, kind, header_match, missing_columns, extra_columns}`; long header lists are cut and flagged with `*_omitted`. | None (reads the stored file) |
| `read_rows` | Reads rows by sheet row number (the header is row 1). Limited rows per call; says when it cut the range. | `file_id` (text, required)<br>`start_row` (number, at least 2, optional)<br>`end_row` (number, at least 2, optional)<br>`columns` (text, optional): comma-separated column names | `{ok, rows: [{row number, cell values}], note}`. The `note` says "Showing X of Y" when cut. Sensitive cells are masked. | None |
| `find_rows` | Finds rows where one column contains some text (case-insensitive). | `file_id` (text, required)<br>`column` (text, required): column to search<br>`contains` (text, required): text to look for | `{ok, total_matches, matches: [rows], note}`. Sensitive columns are refused. | None |

## Proposing fixes to failed rows (stages only, applies nothing)

| Tool | What it does | Inputs | Output | Backend endpoint |
|---|---|---|---|---|
| `propose_edits` | Proposes cell fixes on the failed-rows working copy after a partial upload. The user sees a card and only their Approve button applies it. Calling it again replaces the previous proposal. | `file_id` (text, required): the `working_file_id` from the upload result<br>`edits` (list, required, 1 to 200 items), each with: `row` (the row in the working copy), `column` (exact header), `new` (new value), `reason` (short reason) | `{ok, accepted, rejected: [{row, column, reason, original_row}], needs_user: [columns only the user can fix], staged: [{row, original_row, column, old, new}], note}` plus an `edit_proposal` card with Approve and Reject buttons. Only exact lookup names and whitespace or case fixes are accepted; prices, MRP, GST, dates, identity numbers, names and descriptions are rejected as user-only. | None |

## Uploads (these change data)

All upload tools return the same result shape: `{ok, saved, failed, total, partial, errors, errors_truncated, warnings, working_file_id, working_file_note, working_row_map, working_row_map_truncated}`. Each entry in `errors` has `row, name, reason, explanation, fix_hint, valid_values_sample`. When rows fail, `working_file_id` is a downloadable working copy of just the failed rows, which `propose_edits` can fix.

| Tool | What it does | Inputs | Output | Backend endpoint |
|---|---|---|---|---|
| `bulk_upload_products` | Uploads a product sheet the user attached and confirmed. | `file_id` (text, required)<br>`media_zip_file_id` (text, optional): images/documents ZIP, only if attached<br>`override_duplicate` (yes/no, optional): only when the user explicitly asked to upload the same file again | Upload result (above). | `POST /partner/products/bulk-upload` |
| `bulk_upload_dealers` | Uploads a dealer / network sheet. | `file_id` (text, required)<br>`documents_zip_file_id` (text, optional)<br>`override_duplicate` (yes/no, optional) | Upload result. | `POST /dealers/bulk-upload` |
| `bulk_upload_partners` | Uploads a partner sheet. | `file_id` (text, required)<br>`documents_zip_file_id` (text, optional)<br>`override_duplicate` (yes/no, optional) | Upload result. | `POST /partners/bulk-upload` |
| `bulk_upload_non_partner_products` | Uploads a dealer's brand-product sheet. Each product becomes a request that is reviewed before it goes live. | `file_id` (text, required)<br>`brand_name` (text, required): exactly as the user said it<br>`brand_authorization_file_ids` (list of text, required): Brand Authorization Certificate PDF(s)<br>`agency_credentials_file_ids` (list of text, required): Agency Credentials / Distribution Agreement PDF(s)<br>`images_zip_file_id` (text, required): product images ZIP<br>`license_file_ids` (list of text, up to 5, optional): licence PDF(s)<br>`override_duplicate` (yes/no, optional) | Upload result. | `POST /non-partner-products/bulk-upload` |

## Failure outputs

Every tool here can return `{ok: false, error}` instead, for example: file not found (attach it again), file not inspected, kind mismatch, no confirmation from the user, already uploaded, a required ZIP or PDF missing, no access to that sheet kind, or the backend refused or could not be reached.

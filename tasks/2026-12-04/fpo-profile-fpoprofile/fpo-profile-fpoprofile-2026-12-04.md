# FPO profile (no menu code: `fpoprofile`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. FPOs have no menu modules (`@fpo_tool(roles=("Fpo", "FPO"))`). Files: `ai-layer/tools/fpo/profile/tools.py`, helper `ai-layer/tools/fpo/profile/metrics.py`. Tests: `ai-layer/tests/tools/fpo/test_fpo_profile.py` (+ `fpo_profile_fixture.py`).

## 1. Goal and scope

Answer what an FPO asks about its own organisation record: name and registration, whether it is verified and why not, who the authorized and contact persons are, its addresses, how many farmers, how much land and which crops it declared, and whether its tax details are complete. **Out:** every write (PUT/PATCH/POST), tax document upload, submit-for-approval, `GET /users/me/details`.

**Privacy decisions (stated plainly):**
- **Contacts:** names and designations only. Phone numbers and emails are never returned; the tool only says whether a phone is on file (`has_phone`). The description tells the model it will not give them.
- **Tax:** whether a PAN is on file, whether the PAN card was uploaded, whether the FPO is GST registered, the GST jurisdiction (an office name), the GST registration date, the GST certificate status and upload date, and when it was verified, plus a `missing` list. **The PAN number, the GST number and every document link are never returned**; the description says so.
- **Registration number:** kept in the basic details. It is the FPO's public corporate registration id, not a personal identifier, and the FPO is the only caller. Decision for the lead: drop `registration_number` from `BASIC_FIELDS` if registration numbers must be hidden too.
- Addresses are the FPO's own business addresses (kept); GPS points are dropped. Logo and document links are dropped.

## 2. Base endpoint

`{BASE}/api/v1/fpo/organization/...` (fpo_service router, `fpo_router` mounted at `/fpo`). Header `Authorization: Bearer <token>`. Every route is guarded by `FPO_ONLY` (org type FPO) and reads the caller's own record by `user_id`; no id is taken from the request.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Basic details | `GET /fpo/organization/basic-details` | Tool |
| Contacts | `GET /fpo/organization/contacts` | Tool |
| Addresses | `GET /fpo/organization/addresses` | Tool |
| Operational details | `GET /fpo/organization/operational-details` | Tool (plus one call to `GET /users/me/farmer-management/summary` for the roster count) |
| Tax details | `GET /fpo/organization/tax-details` | Tool |
| Edit | `PATCH basic-details`, `PUT contacts`, `PUT addresses/{type}`, `PUT tax-details`, `PUT operational-details/farmers-land`, `PUT operational-details/crops` | Skipped (writes) |
| Tax document upload | `POST /fpo/organization/tax-details/documents` | Skipped (write, file) |
| Submit for approval | `POST /fpo/submit-for-approval` | Skipped (write) |
| Full self profile | `GET /users/me/details` | Skipped (identity, bank, PAN, Aadhaar) |
| Documents | `GET /users/me/documents` | Skipped (KYC files) |

## 4. Tools before the rework (5)

`get_my_fpo_basic_details`, `get_my_fpo_contacts`, `get_my_fpo_addresses`, `get_my_fpo_operational_details`, `get_my_fpo_tax_details`, each one `GET` with no field list. Problems: contacts returned `contactNumber` (masked only because the key is exactly `contactNumber`; the nested `email` was not masked by name), the tax tool's description promised "what is my GST number" and returned `panNumber` (removed by the trimmer's secret list) and the GST number and document links in the clear, operational details returned `contactNumber`, addresses returned GPS points, no totals.

## 5. Tool by tool

### `get_my_fpo_basic_details`
- **Endpoint and inputs:** `GET /fpo/organization/basic-details`. No inputs.
- **Total fields from the backend:** 9.
- **Kept (7):** fpoName, profileDisplayName (as display_name), registrationNumber, registrationDate, firmType, verificationStatus, remarks; createdAt is kept as `submitted_on`.
- **Removed (not added):** logoUrl (a link), the raw timestamps (createdAt becomes a date).
- **Added after processing:** `registered_years`, `submitted_on`, `days_since_submitted`, `is_verified` (status is verified or approved).
- **Result in numbers:** 11 returned against 9.
- **Notes and open points:** `remarks` is free text typed by the reviewer; it is returned as written (FPO-P3).

### `get_my_fpo_contacts`
- **Endpoint and inputs:** `GET /fpo/organization/contacts`. No inputs.
- **Total fields from the backend:** authorizedPerson 4 (firstName, lastName, designation, contactNumber), contactPerson 5 (sameAsAuthorized, firstName, lastName, designation, contactNumber) = 9.
- **Kept (7):** both persons' name (first + last joined) and designation, `same_as_authorized`.
- **Removed (not added):** both contact numbers (phone numbers). The email the backend keeps on the authorized person is not in this route's answer.
- **Added after processing:** `has_phone` per person, `contact_summary` {authorized_person_on_file, contact_person_on_file, contact_person_same_as_authorized}.
- **Result in numbers:** 7 + 3 flags against 9.
- **Notes and open points:** a person given as a plain string or an object with only a `name` is handled (name kept, nothing else).

### `get_my_fpo_addresses`
- **Endpoint and inputs:** `GET /fpo/organization/addresses`. No inputs.
- **Total fields from the backend:** 9 per address (addressLine1, landmark, pincode, city, district, state, country, latitude, longitude), two addresses = 18.
- **Kept (7 per address):** addressLine1 (address_line), landmark, city, district, state, pincode, country.
- **Removed (not added):** latitude, longitude (GPS points).
- **Added after processing:** `one_line` per address, `same_address`, `address_summary` {registered_on_file, correspondence_on_file, registered_state, registered_city}.
- **Result in numbers:** 8 per address + 3 summaries against 18.
- **Notes and open points:** city, district and state are client-typed text (FPO-P2).

### `get_my_fpo_operational_details`
- **Endpoint and inputs:** `GET /fpo/organization/operational-details`; then `GET /users/me/farmer-management/summary` (only `totalFarmers`). No inputs.
- **Total fields from the backend:** farmersAndLand 3 (totalFarmers, totalLandAreaAcres, contactNumber); 4 per crop (cropId, name, landAreaAcres, unit).
- **Kept:** declared farmers, declared land acres; per crop name, area and unit.
- **Removed (not added):** contactNumber (a phone number, which the backend fills with the contact person's mobile), cropId.
- **Added after processing:** per crop `acres` (unit converted; empty for an unknown unit); `crops_count`, `crop_names`, `crop_summary` {total_crop_acres, acres_by_crop, crops_without_area, share_of_declared_land_pct, note}; `roster` {farmers_on_roster, declared_minus_roster}.
- **Result in numbers:** 2 + 4 per crop + 5 added against 3 and 4 per crop.
- **Notes and open points:** `landAreaAcres` is named acres but carries a unit next to it (FPO-P4), so the tool converts. The declared figures are typed in the profile and can differ from the roster; the `roster` block shows the gap. If the summary call fails, `roster` is simply left out.

### `get_my_fpo_tax_details`
- **Endpoint and inputs:** `GET /fpo/organization/tax-details`. No inputs.
- **Total fields from the backend:** 7 (verifiedOn, panNumber, panCardUrl, gstRegistrationNumber, gstJurisdiction, gstRegistrationDate, gstCertificate) and 3 inside gstCertificate (documentUrl, uploadedAt, status).
- **Kept:** gstJurisdiction, gstRegistrationDate, certificate status and upload date, verifiedOn.
- **Removed (not added):** panNumber, gstRegistrationNumber (identifiers), panCardUrl, gstCertificate.documentUrl (document links).
- **Added after processing:** `pan_on_file`, `pan_card_uploaded`, `gst_registered`, `is_verified` (certificate status VERIFIED), `missing` (list of what is not on file), `privacy_note`.
- **Result in numbers:** 10 returned against 10 (the 4 identifiers and links turned into yes/no flags).
- **Notes and open points:** "what is my GST number" is answered with "it is not given by the assistant; see the profile screen". `verifiedOn` is the certificate's last update when VERIFIED (FPO-P1).

## 6. New tools

None. The roster comparison is inside the operational tool, so one call answers it.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Show my FPO profile / registration number and date | Tool | get_my_fpo_basic_details |
| Is my FPO verified? Why was it sent back? | Tool | get_my_fpo_basic_details (is_verified, remarks) |
| When did I submit my profile? | Compute | basic details (submitted_on, days_since_submitted) |
| Who is my authorized person / contact person? | Tool | get_my_fpo_contacts |
| Is my contact person the same as the authorized person? | Tool | contacts (same_as_authorized) |
| What is my contact person's phone or email? | Skipped | not exposed on purpose, the answer says so |
| What is my registered address / is the correspondence address the same? | Compute | get_my_fpo_addresses |
| How many farmers and how much land did I declare? | Tool | get_my_fpo_operational_details |
| Which crops do I deal in, how many acres per crop? | Compute | operational (crop_summary) |
| Does my declared farmer count match my members? | Combine | operational (roster) |
| Am I GST registered? Is my GST certificate verified? | Tool | get_my_fpo_tax_details |
| What tax documents are missing? | Compute | tax (missing) |
| What is my PAN or GST number? | Skipped | never returned, the description tells the model |
| Edit my address, upload a GST certificate, submit for approval | Skipped | writes |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| FPO-P1 | `get_fpo_tax_details`: no tax-verification timestamp exists; `verifiedOn` is the GST certificate row's `updatedAt` when VERIFIED, which also moves on any later edit. | Low | Open | Returned as `verified_on`; the certificate status is the real signal. |
| FPO-P2 | Address city, district and state are client-typed text, not derived from the pincode (service.py comment), so spellings can differ. | Low | Open | Returned as written. |
| FPO-P3 | `remarks` is free text and may contain a person's phone number or a name typed by a reviewer; nothing scrubs it. | Medium | To verify | Returned as written (the FPO is the only reader); a scrub like `support_metrics.clean_text` can be added if needed. |
| FPO-P4 | `landAreaAcres` in operational details and crops is named acres but a `unit` field sits next to it and can be Hectare. | Low | Open | Converted with the farmer unit table. |
| FPO-P5 | `get_fpo_operational_details` fills `contactNumber` with the contact person's mobile ("best-effort reuse"), putting a phone number in a farmers-and-land answer. | Low | Open | Dropped. |
| FPO-P6 | The contacts route has no email field, while `update_fpo_contacts` keeps the stored one; the emails live only in `get_fpo_details`. | Low | Open | Not returned. |

## 9. Checklist and result

- [x] All 5 tools reworked from whitelists; no phone, email, PAN, GST number, bank detail, link or GPS point in any answer (asserted in the tests, also for list, text and wrong-typed replies).
- [x] Tax and contacts decisions written above and in the descriptions.
- [x] Crop acres converted; declared farmers compared with the roster.
- [x] Offline check on a fake backend with plain-code expected values: `tests/tools/fpo/test_fpo_profile.py`, 6 tests passed.
- [x] `python -c "import tools"` works; `test_core.py`, `test_new_reads.py`, `test_fpo_tools.py`, `test_order_list_fields.py` and the other fpo tests pass.
- [ ] `TOOLS.md` rows: in `tools-md-rows.md` for the lead to merge.

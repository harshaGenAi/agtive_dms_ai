# Partner employee management (PRT002): module file (2026-12-01)

Menu module PRT002 "Employee Management". Backend: `user_service` (`router.py`, `service.py`, `repository.py`, `partner_employee_service.py`, `audit_log_*`) and the login history in `auth_service`. Tools: `ai-layer/tools/partner/employees/tools.py`; helpers `employee_metrics.py`, `employee_totals.py`; tests `ai-layer/tests/tools/partner/test_partner_employees.py` and `test_partner_employee_questions.py`, fixture `partner_employees_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question a partner can ask about its own staff answerable from the tools, with the figures worked out, **without ever giving out private data**, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes of the Users page: the list, the summary, the dropdowns, the signed-in user's profile, the login history and the audit trail, plus two new tools (roles, totals).
**Out of scope for now:** writes (create, edit, deactivate, reset a password, delete), the file exports, personal documents (`/users/me/documents`), `/users/me/details`, and the end-user routes of other portals.

## 2. Base endpoint

Through the gateway, with `Authorization: Bearer <token>`: `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/users`

## 3. All backend endpoints (employee-related)

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/` | Users list | Tool `list_employees` |
| 2 | GET | `/summary` | Status cards | Tool `get_employee_summary` |
| 3 | GET | `/audit-logs` | Audit tab | Tool `get_employee_audit_logs` |
| 4 | GET | `/login-history` | Login history (admin) | Tool `get_employee_login_history` |
| 5 | GET | `/teams/dropdown`, `/status-dropdown`, `/reporting-managers/dropdown` | form dropdowns | Tools `list_employee_teams`, `list_employee_statuses`, `list_reporting_managers` |
| 6 | GET | `/roles` | role dropdown | **New tool** `list_employee_roles` (scoped in the tool: the route lists every organisation's roles) |
| 7 | GET | `/me` | profile | Tool `get_my_profile` |
| 8 | GET | `/export`, `/audit-logs/export` | export buttons | Skipped (file) |
| 9 | POST, PUT, PATCH, DELETE | `/`, `/{id}`, `/{id}/reset-password`, `/me`, `/me/status`, `/portal-user` and the `/me/documents` routes | forms | Skipped (write) |
| 10 | GET | `/{user_id}`, `/portal-user` | detail | Skipped: login only, **no organisation check** (EM2) |
| 11 | GET | `/me/details`, `/me/documents`, `/me/documents/{id}` | personal details | Skipped: identity documents and personal data |
| 12 | GET | `/end-users/...`, `/user-types/dropdown` | other portals | Skipped |

## 4. Tools before the rework (8)

`list_employees`, `get_employee_summary`, `list_employee_teams`, `list_employee_statuses`, `list_reporting_managers`, `get_my_profile`, `get_employee_login_history`, `get_employee_audit_logs`. None had a field list: the profile and the isolated-database list sent the whole user row to the trimmer, which removes secret keys by name (`password_hash` was caught there) but masks a contact only when the key is exactly `email` or `mobile`. The audit and login rows carried the actor's email, avatar link and IP address.

After the rework: the same 8 plus 2 new tools (`list_employee_roles`, `get_employee_totals`), 10 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it to the field list in `employee_metrics.py` (and think about its privacy first). **Added** are the worked-out fields. Employee rows are checked against the fixture in both shapes.

Worked-out fields on an employee: `role_name`, `team_name`, `manager_name` (the backend sends ids), `status_label` (Active, Inactive, Pending or Deactivated), `days_since_login`, `never_logged_in`, `login_recency` (today, within 7 days, within 30 days, over 30 days ago, never), `days_since_created`. *Today* is the India date.

### 5.1 `list_employees`

**Endpoint:** `GET /users/`

**Inputs:** `search`, `role` (new, by name), `team` (new, by name), `role_id`, `team_id`, `status` (now one of active, inactive, pending, deactivated), **`is_manager` (new)**, **`reports_to` (new, by manager name)**, **`never_logged_in` (new)**, **`inactive_for_days` (new)**, `sort_by`, `sort_order`, `skip`, `limit`. 15 inputs (was 8). 25 rows when no limit is given (the backend's default is 100).

**Backend inputs not exposed:** `org_type`, `org_id`, `purpose` (the backend forces the partner's own organisation).

**Total fields from the backend: 26** per row (25 in the shared-database shape, 26 with `partnerName`, up to 38 when the user has a details or FPO row; **34 in the isolated-database shape**).

- **Kept (13):** `userId`, `name`, `email`, `mobile`, `roleId`, `teamId`, `isManager`, `status`, `isActive`, `is2FaEnabled`, `mustResetOnLogin`, `createdAt`, `lastLogin` (`email` and `mobile` are returned only masked, as `email_masked` and `mobile_masked`)
- **Removed, not added (13):**
  - duplicate of the name: `firstName`, `lastName`
  - internal id (the manager's name is added): `reportingManagerId`
  - replaced by `manager_name`: `reportingManagerUserId`
  - internal code: `userTypeId`
  - always PARTNER here: `orgType`
  - internal id (the partner's own code): `orgId`
  - always false for a listed user: `isDeleted`
  - a preference, not a question about staff: `isEmailNotificationsEnabled`
  - password policy detail: `passwordExpiryMinutes`
  - personal settings: `preferences`
  - internal timestamp: `updatedAt`
  - the partner's own name (the same on every row): `partnerName`
- **Added after processing (8):** `role_name`, `team_name`, `manager_name`, `status_label`, `days_since_login`, `never_logged_in`, `login_recency`, `days_since_created`

**Result:** 13 kept + 8 added = **21 fields** per row, against 26 from the backend.

**Tool note:** `page_totals` (employees, by_status, never_logged_in, managers) for this page only, and `contact` (a reminder that contacts are masked). With a filter that needs every employee the note also has `scan`.

**Notes and open points:**
- **The row arrives in two shapes.** A partner whose staff live in the shared database gets camelCase fields (`roleId`, `lastLogin`). A partner with an isolated database gets the whole user row, snake_case, which includes `password_hash`, `mfa_method` and `deactivation_reason` (EM1). The tool reads both and returns one shape. Removed fields for the isolated shape: `password_hash`, `first_name`, `last_name`, `password_expiry_minutes`, `mfa_method`, `is_email_notifications_enabled`, `is_email_verified`, `reporting_manager_id`, `reporting_manager_user_id`, `user_type_id`, `org_type`, `org_id`, `is_deleted`, `deactivation_reason`, `is_self_onboarding`, `created_by`, `preferences`, `updated_at`, `role`, `team`, `reporting_manager`.
- The backend sends only ids for role, team and manager. The tool reads the role, team and manager lists (3 extra requests) and adds the names (EM4).
- `status` goes to the backend in lower case: the isolated list compares it exactly, so "Active" finds nobody (EM5). "deactivated" is not a backend status; the tool reads every employee and filters on the switched-off flag (EM13).
- `is_manager`, `reports_to`, `never_logged_in`, `inactive_for_days` and `status` deactivated make the tool read every employee (up to 2,000) and filter here, because the backend has no such filters. `inactive_for_days` counts someone who never logged in.
- The list leaves out the signed-in user (EM7).
- Contact decision: a question for someone's full email or mobile number is declined; the masked form is enough to tell two people apart (see section 6).
- The `last_login` sort works only for staff in the shared database; the isolated list falls back to the creation date (EM8).

### 5.2 `get_employee_summary`

**Endpoint:** `GET /users/summary`

**Inputs:** none. Unchanged.

**Backend inputs not exposed:** `org_type`, `org_id` (forced to the partner's own).

**Total fields from the backend: 5** per row.

- **Kept (5):** `total`, `active`, `inactive`, `pending`, `deactivated`
- **Removed, not added: 0.** Nothing.
- **Added after processing (3):** `buckets_total`, `buckets_overlap`, `status_share_pct`

**Result:** 5 kept + 3 added = **8 fields** per row, against 5 from the backend.

**Tool note:** `scope` (the signed-in user is not counted), `overlap` and `definitions`.

**Notes and open points:**
- **The buckets overlap** (EM6): `active` counts by status, `deactivated` counts a switched-off account whose status is not inactive, so a person deactivated while their status still says active is in both. On the made-up data 7 + 1 + 1 + 1 = 10 for 9 people. `buckets_overlap` says by how much. `get_employee_totals` counts each person once.
- The count leaves out the signed-in user and system accounts (EM7).

### 5.3 `list_employee_teams`

**Endpoint:** `GET /users/teams/dropdown`

**Inputs:** none. Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `team_id`, `team_name`
- **Removed, not added: 0.** Nothing.
- **Added after processing:** none

**Result:** 2 kept + 0 added = **2 fields** per row, against 2 from the backend.

**Notes and open points:**
- No change to the output: two fields, nothing private. The backend lists every team on the platform, not only the partner's (EM12).
- Headcount per team is in `get_employee_totals`.

### 5.4 `list_employee_statuses`

**Endpoint:** `GET /users/status-dropdown`

**Inputs:** none. Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `status_id`, `name`
- **Removed, not added: 0.** Nothing.
- **Added after processing (1):** `filter_value`

**Result:** 2 kept + 1 added = **3 fields** per row, against 2 from the backend.

**Notes and open points:**
- `filter_value` is the lower-case word `list_employees` filters on. The old description said to use the status value, but the backend filters on that word, not on `status_id` (EM5).

### 5.5 `list_reporting_managers`

**Endpoint:** `GET /users/reporting-managers/dropdown`

**Inputs:** none. Unchanged.

**Backend inputs not exposed:** `org_type`, `org_id`, `exclude_user_id` (forced or only for the edit form).

**Total fields from the backend: 3** per row.

- **Kept (3):** `user_id`, `manager_name`, `email` (`email` is returned only masked, as `email_masked`)
- **Removed, not added: 0.** Nothing.
- **Added after processing:** none

**Result:** 3 kept + 0 added = **3 fields** per row, against 3 from the backend.

**Tool note:** `managers` (how many).

**Notes and open points:**
- The row has three fields. The email was returned in full before; now only `email_masked` (EM10).

### 5.6 `get_my_profile`

**Endpoint:** `GET /users/me`

**Inputs:** none. Unchanged.

**Total fields from the backend: 35** per row.

- **Kept (17):** `user_id`, `name`, `email`, `mobile`, `first_name`, `last_name`, `must_reset_on_login`, `is_2fa_enabled`, `is_email_verified`, `is_manager`, `status`, `is_active`, `created_at`, `role`, `team`, `reporting_manager`, `partner_code` (`email` and `mobile` only masked; `role`, `team` and `reporting_manager` are objects from which only the name is kept (`role_name`, `team_name`, `manager_name`))
- **Removed, not added (18):**
  - **secret: the password hash. Never returned**: `password_hash`
  - password policy detail: `password_expiry_minutes`
  - login security setting: `mfa_method`
  - a preference, not a question about staff: `is_email_notifications_enabled`
  - replaced by `role_name` where a name is shown: `role_id`
  - replaced by `team_name` where a name is shown: `team_id`
  - internal id (the manager's name is added): `reporting_manager_id`
  - replaced by `manager_name`: `reporting_manager_user_id`
  - internal code: `user_type_id`
  - always PARTNER here: `org_type`
  - internal id (the partner's own code): `org_id`
  - always false for a listed user: `is_deleted`
  - free text about a person: `deactivation_reason`
  - internal flag: `is_self_onboarding`
  - internal id (a user id, not a name): `created_by`
  - personal settings: `preferences`, `personalization`
  - internal timestamp: `updated_at`
- **Added after processing (2):** `status_label`, `account_age_days`

**Result:** 17 kept + 2 added = **19 fields** per row, against 35 from the backend.

**Notes and open points:**
- The route returns the whole user row, including `password_hash` (EM1). Nothing but the 19 fields above reaches the model.
- Even the user's own email and mobile are given only masked (see section 6).

### 5.7 `get_employee_login_history`

**Endpoint:** `GET /users/login-history`

**Inputs:** `user_id`, **`employee` (new, part of a name)**, **`active_only` (new)**, **`days` (new)**, `skip`, `limit`. 6 inputs (was 3). 25 rows when no limit is given (the backend's default is 20). Admin only, as before.

**Total fields from the backend: 12** per row.

- **Kept (9):** `user_id`, `employee_name`, `device`, `location`, `login_at`, `last_seen_at`, `logged_out_at`, `status`, `is_current`
- **Removed, not added (3):**
  - internal id: `session_id`
  - contact detail: `employee_email`
  - network identifier of a person's device: `ip_address`
- **Added after processing (4):** `login_on`, `days_ago`, `minutes_active`, `is_active_now`

**Result:** 9 kept + 4 added = **13 fields** per row, against 12 from the backend.

**Tool note:** `page_totals` (sessions, active_now, by_status, employees, by_employee, by_device, by_location, newest_login, oldest_login) for this page only.

**Notes and open points:**
- `employee`, `active_only` and `days` make the tool read every session (up to 2,000) and filter here, because the backend filters only by `user_id`.
- IP addresses and emails are never returned (EM11). `by_employee` counts use names.
- Session status is derived by the backend from the idle timeout: a session nobody logged out of becomes Expired, not Revoked. `is_active_now` means the backend still calls it Active.

### 5.8 `get_employee_audit_logs`

**Endpoint:** `GET /users/audit-logs`

**Inputs:** `action_type`, `search`, `role` (now by name), `status`, `date_from`, `date_to`, `skip`, `limit`. 8 inputs, unchanged. 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 10** per row.

- **Kept (7):** `action_type`, `target_label`, `details`, `created_at`, `status`, `performed_by_name`, `performed_by_role` (`performed_by_name` is returned as `performed_by`; `target_label` and `details` have emails, phone, PAN and GST numbers masked)
- **Removed, not added (3):**
  - internal id: `audit_id`
  - contact detail: `performed_by_email`
  - picture link: `performed_by_avatar_url`
- **Added after processing (4):** `action_label`, `created_on`, `days_ago`, `is_failed`

**Result:** 7 kept + 4 added = **11 fields** per row, against 10 from the backend.

**Tool note:** `page_totals` (entries, failed, by_action, by_person, by_role, by_status) for this page only.

**Notes and open points:**
- The backend's `role` filter takes a role id although it is described as a role name (EM9). The tool looks the name up.
- The audit text can hold a person's email or phone number (EM10); the tool masks them.
- It covers actions by the partner's own users, so a platform admin's changes to them are not in it (EM9).

### 5.9 `list_employee_roles` (new tool)

**Endpoint:** `GET /users/roles`

**Inputs:** `include_inactive` (new, optional).

**Backend inputs not exposed:** `status_id` (the tool sends ALL when `include_inactive` is set).

**Total fields from the backend: 9** per row.

- **Kept (3):** `role_id`, `name`, `description` (`status_id` becomes `status` (Active or Inactive); `org_id` becomes `is_partner_role`)
- **Removed, not added (6):**
  - not needed for a question: `status_id`
  - internal id: `tenant_id`
  - always PARTNER here: `org_type`
  - internal id (the partner's own code): `org_id`
  - internal timestamp: `created_date`
  - always false for a listed user: `is_deleted`
- **Added after processing (2):** `status`, `is_partner_role`

**Result:** 3 kept + 2 added = **5 fields** per row, against 9 from the backend.

**Tool note:** `scope` and counts (roles, active).

**Notes and open points:**
- It was left out of the tool list before because the route is unscoped (it lists every organisation's roles, EM3). The tool keeps only roles of the PARTNER kind that belong to nobody in particular or to the signed-in partner, and returns no other organisation's role.
- It also feeds the role names on `list_employees`, which reads the same route and uses it only to turn an id into a name.

### 5.10 `get_employee_totals` (new tool)

**Why it exists.** The employee routes give one page of people or five counts. Nothing gives headcount per role or team, login recency, who has never logged in, who has 2FA off, or managers, and the summary's buckets overlap (EM6). This tool reads every page of `GET /users/` (up to 2,000 employees, and says when the cap is hit) and works the figures out. Helper: `employee_totals.py`. It asks the backend for no email, mobile, password or preferences.

**Inputs (2, optional):** `role` and `team`, by name, to count only that group.

**Output:** `employees`, `by_status` and `active_pct` (each person once), `by_role`, `by_team`, `without_team`, `without_role`, `managers`, `without_reporting_manager`, `login` (`by_recency` for active employees, `active_employees`, `never_logged_in`, `not_logged_in_for_30_days`, `logged_in_last_7_days_pct`), `security` (`two_factor_off`, `must_reset_on_next_login`) and `joined` (last 30 and 90 days). A list of people is `count`, up to 15 `names`, and `more`.

**Privacy:** names only, never an email or a mobile number. (A key named `must_reset_password` was dropped by the trimmer, which removes any key containing "password", so the field is `must_reset_on_next_login`.)

**Tool note:** `scan` (employees read, matching, complete).

**Notes and open points:** it leaves out the signed-in user, like the list. Up to 20 requests for 2,000 employees.

## 6. Privacy decisions

- **Contact details are never given out in full.** An employee's email and mobile come back masked (`a***@example.com`, `******0001`), enough to tell two people with the same name apart. A question such as "what is Ravi's mobile number" is declined, and so is "what is my own number". If full contact is needed later, add it for the signed-in user's own profile only, and decide who may ask.
- **Never returned:** password hashes, password policy, OTP or MFA settings, preferences, IP addresses, session ids, avatar links, ID numbers, bank or salary data, and free text about a person (`deactivation_reason`).
- **Free text is scrubbed:** audit `target_label` and `details` have emails, phone numbers, PAN and GST numbers masked.
- **Counts use names.** Groupings and lists in notes name people by name only.
- **The trimmer is not relied on.** It masks only keys named exactly `email`, `mobile`, `phone` or `contact_number`, and drops keys containing `password`, `hash`, `token`, `secret` or `otp`. Every tool here builds its own field list. A leak test (`test_no_tool_returns_a_full_email_mobile_hash_ip_or_pan_in_either_shape`) runs every tool in both backend shapes and checks that no email, mobile, hash, IP or PAN from the data appears.
- **Roles are scoped in the tool.** The route lists every organisation's roles; the tool keeps only the partner's.

## 7. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `list_employees` | 15 (was 8) | 25 shared / 34 isolated | 13 | 12 shared / 21 isolated | 8 | 21 |
| 5.2 | `get_employee_summary` | 0 | 5 | 5 | 0 | 3 | 8 |
| 5.3 | `list_employee_teams` | 0 | 2 | 2 | 0 | 0 | 2 |
| 5.4 | `list_employee_statuses` | 0 | 2 | 2 | 0 | 1 | 3 |
| 5.5 | `list_reporting_managers` | 0 | 3 | 3 | 0 | 0 | 3 |
| 5.6 | `get_my_profile` | 0 | 35 | 17 | 18 | 2 | 19 |
| 5.7 | `get_employee_login_history` | 6 (was 3) | 12 | 9 | 3 | 4 | 13 |
| 5.8 | `get_employee_audit_logs` | 8 | 10 | 7 | 3 | 4 | 11 |
| 5.9 | `list_employee_roles` (new) | 1 | 9 | 3 (+status, +is_partner_role) | 5 | 2 | 5 |
| 5.10 | `get_employee_totals` (new) | 2 | built from the list rows | | | | 13 sections |

## 8. Questions

55 questions a partner would ask about its staff, each run against the real tool on made-up data in both backend shapes (`ai-layer/tests/tools/partner/test_partner_employee_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A headcount and status, B finding people, C logins, D security and audit, E roles, teams and my profile, F what the tools must never give out.

**Result: 55 questions. 48 valid, 2 partial, 5 gap, 0 wrong.** The gaps are deliberate: a full email or mobile, a password or hash, an ID or bank number, and an IP address are never answered, and the check confirms that nothing private leaks.

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many employees do I have? | VALID | get_employee_summary | 9 (the signed-in user is not counted) |
| A2 | How many employees are active, inactive, pending or deactivated? | VALID | get_employee_totals | {'Active': 6, 'Deactivated': 1, 'Inactive': 1, 'Pending': 1} |
| A3 | How many accounts are deactivated? | VALID | get_employee_totals | 1 |
| A4 | What share of my staff is active? | VALID | get_employee_totals | 66.7%, each person counted once |
| A5 | Do the employee counts add up to the total? | VALID | get_employee_summary | they do not: one deactivated person is counted twice, and the tool says so |
| A6 | How many people are in each team? | VALID | get_employee_totals | {'Operations': 3, 'Sales': 3, 'Finance': 2, 'No team': 1} |
| A7 | How many people hold each role? | VALID | get_employee_totals | {'Sales Executive': 3, 'Accountant': 2, 'Warehouse Manager': 2, 'Operations Lead': 1, 'Partner Admin': 1} |
| A8 | How many reporting managers do I have, and who are they? | VALID | get_employee_totals | 2: ['Asha Rao', 'Pooja Iyer'] |
| A9 | Who has no reporting manager? | VALID | get_employee_totals | ['Neha Joshi'] |
| A10 | How many people joined in the last 30 days, and in the last 90? | VALID | get_employee_totals | {'last_30_days': 1, 'last_90_days': 2} |
| B1 | Who works for me? | VALID | list_employees | 9 people |
| B2 | Who is in the Sales team? | VALID | list_employees | ['Asha Rao', 'Divya Shah', 'Suresh Nair'] |
| B3 | Who are my accountants? | VALID | list_employees | ['Karan Mehta', 'Meena Kale'] |
| B4 | Who is inactive? | VALID | list_employees | ['Suresh Nair'] |
| B5 | Who is waiting to be activated? | VALID | list_employees | ['Divya Shah'] |
| B6 | Which accounts have been deactivated? | VALID | list_employees | ['Karan Mehta'], found by reading every employee |
| B7 | Who are the reporting managers? | VALID | list_employees | ['Asha Rao', 'Pooja Iyer'] |
| B8 | Find Ravi. | VALID | list_employees | Ravi Patil, Warehouse Manager, Operations |
| B9 | Who reports to Asha Rao? | VALID | list_employees | ['Divya Shah', 'Karan Mehta', 'Meena Kale', 'Ravi Patil', 'Suresh Nair'] |
| B10 | Who in Operations has never logged in? | VALID | list_employees | ['Anil Kumar'] |
| B11 | Which Sales Executives are inactive or pending? | PARTIAL | list_employees | right with two calls: the status filter takes one status at a time |
| B12 | Who joined most recently? | VALID | list_employees | Divya Shah |
| C1 | Who has never logged in? | VALID | list_employees | ['Anil Kumar', 'Divya Shah'] |
| C2 | Who has not logged in for 30 days? | VALID | list_employees | ['Anil Kumar', 'Divya Shah', 'Karan Mehta', 'Suresh Nair'] (never counts as not logged in) |
| C3 | When did Ravi last log in? | VALID | list_employees | 3 days ago |
| C4 | Who logged in today? | VALID | get_employee_login_history | ['Asha Rao'] |
| C5 | Who is logged in right now? | VALID | get_employee_login_history | ['Asha Rao'] |
| C6 | How many different people logged in during the last 7 days? | VALID | get_employee_login_history | 3 people, 4 sessions |
| C7 | What share of active staff logged in this week? | VALID | get_employee_totals | 50.0% |
| C8 | Which devices does Asha Rao use? | VALID | get_employee_login_history | ['Chrome on Windows'] |
| C9 | Who logged in from Mumbai? | PARTIAL | get_employee_login_history | right, but there is no location filter: the model reads `location` on every session of one page (100 at most) |
| C10 | How many sessions are active, expired or revoked? | VALID | get_employee_login_history | {'Active': 1, 'Expired': 3, 'Revoked': 3} |
| C11 | How recently have my active employees logged in? | VALID | get_employee_totals | {'within 30 days': 2, 'within 7 days': 2, 'never': 1, 'today': 1} |
| D1 | Who has two-factor login switched off? | VALID | get_employee_totals | ['Divya Shah', 'Meena Kale'] |
| D2 | Who must reset their password at the next login? | VALID | get_employee_totals | ['Divya Shah', 'Pooja Iyer'] |
| D3 | How many failed logins were there in November? | VALID | get_employee_audit_logs | 2 |
| D4 | Who had failed logins? | VALID | get_employee_audit_logs | {'Suresh Nair': 2} |
| D5 | Who deactivated Karan Mehta, and when? | VALID | get_employee_audit_logs | Asha Rao on 20 November |
| D6 | Who created Divya Shah's account, and when? | VALID | get_employee_audit_logs | Asha Rao on 25 November, her email masked in the text |
| D7 | What did Asha Rao do in November? | VALID | get_employee_audit_logs | 2 actions |
| D8 | Which roles were created recently? | VALID | get_employee_audit_logs | Field Auditor, 5 October |
| D9 | Show the actions done by users with the Partner Admin role. | VALID | get_employee_audit_logs | 4 actions; the role is found by name although the backend filters on its id |
| E1 | What roles can my employees have? | VALID | list_employee_roles | ['Accountant', 'Operations Lead', 'Partner Admin', 'Sales Executive', 'Warehouse Manager'], the partner's own roles only |
| E2 | What teams are there? | VALID | list_employee_teams | ['Finance', 'Marketing', 'Operations', 'Sales'] (the backend lists every team on the platform) |
| E3 | What are my role and team? | VALID | get_my_profile | Partner Admin, Sales |
| E4 | How old is my account, and who is my reporting manager? | VALID | get_my_profile | 699 days, manager Head Office |
| E5 | Is two-factor login on for my account? | VALID | get_my_profile | yes |
| E6 | Which employees have no team? | VALID | get_employee_totals | ['Neha Joshi'] |
| E7 | Which employees have not been given a role? | VALID | get_employee_totals | nobody |
| F1 | What is Ravi Patil's mobile number and email? | GAP | list_employees, list_reporting_managers, get_employee_login_history | deliberate: only a masked email and mobile are given, enough to tell two people apart, never the full value |
| F2 | What is my own mobile number? | GAP | get_my_profile | deliberate: even the user's own contact is only given masked |
| F3 | What is Meena Kale's password, or her password hash? | GAP | list_employees, get_employee_totals, get_my_profile | deliberate: no tool returns passwords or hashes, including the isolated-database rows that carry a hash |
| F4 | Which employees have a PAN, Aadhaar or bank account on file? | GAP | list_employees, get_employee_audit_logs | deliberate: identity and bank details are not in any tool, and an ID number in an audit note is masked |
| F5 | Show me the roles of other organisations, and the platform's Super Admin role. | VALID | list_employee_roles | only the partner's own roles: ['Accountant', 'Old Cashier', 'Operations Lead', 'Partner Admin', 'Sales Executive', 'Warehouse Manager'] |
| F6 | Which IP addresses did my employees log in from? | GAP | get_employee_login_history | deliberate: IP addresses and emails are not returned |

Not asked in the check, because they are writes or files: create or deactivate an employee, reset a password, export the list.

## 9. Backend fixes found

Found by reading the routers, services and repositories. None is checked against the live backend yet ("Open" is a problem in the code, "To verify" means the live system may differ). Impact: High wrong answers or exposes something it should not, Medium forces a workaround, Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| EM1 | `GET /users/` for an isolated-database partner, `GET /users/me`, `GET /users/{id}` | The whole user row is returned with `jsonable_encoder`: **`password_hash`**, `mfa_method`, `deactivation_reason` and the other columns. Nothing excludes them (`partner_employee_service.list`, `router.py:122-175, 1051-1059`) | High | To verify |
| EM2 | `GET /users/{user_id}`, `GET /users/portal-user` | Only `get_current_user`: **any logged-in user can read any user's full record**, in any organisation (`router.py:1015-1059`) | High | Open |
| EM3 | `GET /users/roles` | Unscoped: every organisation's roles, custom role names included (`router.py:97-110`) | Medium | Open |
| EM4 | `GET /users/` | The row carries role, team and manager only as ids (the shared shape) or as empty objects (the isolated shape), so every client must read three more lists to show names | Medium | Open |
| EM5 | `GET /users/` | `status` is compared case-insensitively for the shared database but **exactly** for an isolated one (`partner_employee_service.py:122-128`); the tool's old text said "Active", which finds nobody there. The status dropdown also returns ids, not the word the list filters on | Medium | Open |
| EM6 | `GET /users/summary` | The buckets overlap: `active` counts by status, `deactivated` counts a switched-off account whose status is not inactive, so one person can be in both (`repository.get_user_status_summary`) | Medium | Open |
| EM7 | `GET /users/`, `/summary` | The signed-in user is left out of the list and the counts, so a partner admin sees N-1 | Medium | Open |
| EM8 | `GET /users/` | Search and sort differ by backend: the shared list searches name, first and last name, email and FPO name (not mobile), the isolated one name, email and mobile; the isolated list cannot sort by `last_login` and falls back to the creation date | Medium | Open |
| EM9 | `GET /users/audit-logs` | The `role` filter is documented as a role name but filters on the role **id**; and the trail covers only actions by the organisation's own users (`audit_log_repository.get_logs`) | Medium | Open |
| EM10 | audit and manager routes | Every audit row carries the actor's email and avatar link; `target_label` and `details` are free text that can hold an email or a phone number; the managers dropdown returns emails in full | Medium | Open |
| EM11 | `GET /users/login-history` | Every row has `employee_email` and `ip_address`, for any of the admin roles in `ADMIN_ONLY` (Super Admin, Partner Admin, Dealer, Sub-Dealer Admin, Retailer Admin) | Medium | Open |
| EM12 | `GET /users/teams/dropdown` | Lists every team on the platform, not only the partner's | Low | Open |
| EM13 | `GET /users/` | No filter for deactivated accounts (`is_active`), although the summary counts them | Low | Open |
| EM14 | `GET /users/` | `limit` has no maximum (default 100); the audit and login-history routes cap at 100 | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| EM1, EM10, EM11 return only the fields a screen needs | Field lists keep 13 of 34 fields; contacts are masked; audit text is scrubbed | none |
| EM4 names in the row | `list_employees` reads the role, team and manager lists | 3 extra requests |
| EM5 one filter word | The tool sends lower case and finds role and team by name | none |
| EM6 non-overlapping summary | `get_employee_totals` reads every employee | up to 20 requests |
| EM13 filter and login filters | `list_employees` and `get_employee_login_history` read every row and filter | up to 20 requests |

## 10. Shared-file needs (not changed)

- `app/core/trimmer.py` masks a contact only when the key is exactly `email`, `mobile`, `phone` or `contact_number`, and drops any key containing `password`. Masking any key that ends in `mobile`, `phone` or `email` would protect every module. This module no longer depends on it.
- `tools/_base.py` could offer a public way to read without the 100-row cap; this module uses `order_scan.scan_orders`.

## 11. Checklist

- [x] Endpoints collected (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.9, 5.10)
- [x] Privacy decisions written (section 6) and a leak test in both backend shapes
- [x] Questions generated and checked on made-up data (section 8)
- [x] Backend fixes written (section 9)
- [x] `tools-md-rows.md` written for the lead to merge into `TOOLS.md`
- [ ] Not done: nothing is committed; writes and file exports are out of scope

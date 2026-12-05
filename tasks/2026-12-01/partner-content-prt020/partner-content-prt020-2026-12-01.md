# Partner content (PRT020): module file (2026-12-01)

Menu module PRT020 "Content". Backend: `admin_service` (`routers/content_routers.py`, `routers/faq_routers.py`, services `content_service.py`, `faq_service.py`, mounted at `/api/v1/content`). Tools: `ai-layer/tools/partner/content/tools.py`; helper `content_metrics.py`; tests `ai-layer/tests/tools/partner/test_partner_content.py` and `test_partner_content_questions.py`, fixture `partner_content_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question about the content a partner can see (blogs, articles, videos, advisories, announcements and FAQs) answerable from the tools, with the numbers worked out, and write down every field left out.

**In scope:** the read routes: content list and detail, the three lookup lists, FAQ list, detail and categories.
**Out of scope:** writes (create, update, delete, publish, availability, document delete), the upload routes, the comments and engagement routes (social data of the Blog module), `/content/saved`, FAQ writes.

**Who sees what.** A Partner Admin sees their OWN content and FAQs in any status, with the full field set. Every other role sees only PUBLISHED, active content. So for a Partner Admin the lists and totals cover the content they created, not the whole library (CN1).

## 2. Privacy and text decision

Content is reader-facing text written to be published, so a title and a description are kept. A helpline number typed into text is still masked (phone, email and ID numbers by the same mask used for tickets). The description is cut to 300 characters in a list and 2,000 in the detail; an FAQ answer to 300 in a list and 1,000 in the detail; `text_shortened` says when text was cut. Links to images, videos, documents and previews are never returned (names and sizes of documents are). Internal user ids and the per-reader flags (liked, saved) are dropped.

## 3. All backend endpoints

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/content/` | List content (type, search, category, language, crop, zone, status, sort, paging) | Tool `list_content` |
| 2 | GET | `/content/{content_id}` | One item | Tool `get_content_item` |
| 3 | GET | `/content/categories` | Content categories | Tool `list_content_categories` |
| 4 | GET | `/content/languages` | Languages | Tool `list_content_languages` |
| 5 | GET | `/content/segments` | Audience segments | Tool `list_content_segments` |
| 6 | GET | `/content/faqs` | List FAQs | New tool `list_faqs` |
| 7 | GET | `/content/faqs/{faq_id}` | One FAQ | New tool `get_faq` |
| 8 | GET | `/content/faq-categories` | FAQ categories | New tool `list_faq_categories` |
| 9 | GET | `/content/saved`, comments, engagement routes | Reader social data | Skipped (Blog module) |
| 10 | POST, PUT, PATCH, DELETE | create, update, publish, availability, delete, uploads, FAQ writes | Writes | Skipped |

## 4. Tools before the rework (5)

`list_content`, `get_content_item`, `list_content_categories`, `list_content_languages`, `list_content_segments`. None had a field list: a list row was 46 fields with every storage link, the nested blog, knowledge and video blocks, FAQs and documents, so a page of 50 was large and carried links. `list_content` took ids for category and language, so the model had to look them up first, had no status filter and no totals existed.

After the rework: the same 5 plus 4 new tools (`get_content_totals`, `list_faqs`, `get_faq`, `list_faq_categories`), 9 in all.

## 5. Tool by tool: what each returns, what was left out

Shared definitions: *published* means published_at is set; *expired* means expires_at is before today; *today* is the India date. An item never published is dated by the day it was created in the month list and the period filter.

Worked-out fields on a content row: `category_name`, `tag_names`, `crop_names`, `document_count`, `description_length`, `text_shortened`, `days_since_published`, `days_to_expiry`, `is_expired`, `likes_per_100_views`, `engagement`. `engagement` is likes + shares + comments + downloads; `likes_per_100_views` is empty when there are no views.

### 5.1 `list_content`

**Endpoint:** `GET /content/`

**Inputs:** `content_type_id`, `search`, **`category` (new, by name)**, **`language` (new, by name)**, **`status_id` (new)**, `category_id`, `language_id`, `crop_id`, `zone_id`, `sort_by`, `sort_dir`, `skip`, `limit`: 13 inputs (was 10). The tool asks for 25 rows when no limit is given (the backend's default is 50).

**Backend inputs not exposed:** `lang` (reader translation: partners get the English row).

**Total fields from the backend: 46** per row (the full set a Partner Admin gets; other roles get a shorter set without the CMS fields).

- **Kept (21):** `content_id`, `content_type_id`, `article_type`, `title`, `sub_title`, `description`, `language_id`, `language_name`, `author_name`, `visibility`, `status_id`, `is_active`, `view_count`, `like_count`, `share_count`, `download_count`, `comment_count`, `published_at`, `created_at`, `scheduled_at`, `expires_at`
- **Removed, not added (25):**
  - internal user id (author_name kept): `author_id`
  - flattened in get_content_item: `blog_detail`, `knowledge_detail`
  - replaced by category_name: `category`
  - internal user id: `created_by`, `published_by`, `updated_by`
  - replaced by crop_names: `crops`
  - replaced by document_count (links dropped): `documents`
  - in get_content_item only: `faqs`, `overview_items`, `updated_at`
  - storage link: `image_url`, `preview_url`
  - always false for a visible row: `is_deleted`
  - describes the logged-in partner, not the content: `is_liked_by_me`, `is_saved_by_me`
  - search-engine text, not asked: `meta_description`, `meta_title`
  - tagged states, CMS detail: `regions`
  - web address detail, not asked: `slug`
  - replaced by tag_names: `tags`
  - who the content is aimed at, CMS detail: `targets`
  - internal id: `tenant_id`
  - flattened in get_content_item (the video link is dropped): `video_detail`
- **Added after processing (11):** `category_name`, `tag_names`, `crop_names`, `document_count`, `description_length`, `text_shortened`, `days_since_published`, `days_to_expiry`, `is_expired`, `likes_per_100_views`, `engagement`

**Result:** 21 kept + 11 added = **32 fields** per row, against 46 from the backend.

**Tool note:** `page_totals` for this page only: items, by_type, views, likes, expired, most_viewed.

**Notes and open points:**
- A wrong category or language name returns an error listing the names that exist.
- There is no tag filter or crop-name filter in the backend, so tag and crop questions work on the page read (the names are on every row).
- The tool description used to say only published content is returned; for a Partner Admin it also returns their own drafts. `status_id` filters them (CN1).

### 5.2 `get_content_item`

**Endpoint:** `GET /content/{content_id}`. **Inputs:** `content_id`.

**Total fields from the backend: 46**.

- **Kept (22):** `content_id`, `content_type_id`, `article_type`, `title`, `sub_title`, `description`, `language_id`, `language_name`, `author_name`, `visibility`, `status_id`, `is_active`, `view_count`, `like_count`, `share_count`, `download_count`, `comment_count`, `published_at`, `created_at`, `updated_at`, `scheduled_at`, `expires_at`
- **Removed, not added (18):**
  - internal user id (author_name kept): `author_id`
  - replaced by category_name: `category`
  - internal user id: `created_by`, `published_by`, `updated_by`
  - replaced by crop_names: `crops`
  - storage link: `image_url`, `preview_url`
  - always false for a visible row: `is_deleted`
  - describes the logged-in partner, not the content: `is_liked_by_me`, `is_saved_by_me`
  - search-engine text, not asked: `meta_description`, `meta_title`
  - tagged states, CMS detail: `regions`
  - web address detail, not asked: `slug`
  - replaced by tag_names: `tags`
  - who the content is aimed at, CMS detail: `targets`
  - internal id: `tenant_id`
- **Inside the type blocks:** `blog_detail` (4: kept `key_takeaway`, `reading_time_minutes`, `crop_category`; removed `content_id`), `knowledge_detail` (3: kept `key_takeaway`, `reading_time_minutes`; removed `content_id`), `video_detail` (5: kept `duration_seconds` as `duration_seconds` and `duration_minutes`; removed `video_url`, `thumbnail_url` (links), `content_id`), `overview_items` (4: kept `property_name`, `property_value` as `overview`; removed `item_id`, `sort_order`), `faqs` (kept `question`, `answer` (cut to 1,000) as `faq_list`; removed ids and order), `documents` (kept `file_name`, `file_size_kb` as `document_list`; removed `document_id`, `file_url`, `uploaded_at`).
- **Added after processing (21):** `key_takeaway`, `reading_time_minutes`, `crop_category`, `duration_seconds`, `duration_minutes`, `has_video`, `overview`, `faq_list`, `faq_count`, `document_list`, `category_name`, `tag_names`, `crop_names`, `document_count`, `description_length`, `text_shortened`, `days_since_published`, `days_to_expiry`, `is_expired`, `likes_per_100_views`, `engagement`

**Result:** 22 kept + 21 added = **43 fields**.

**Tool note:** says the description is cut to 2,000 characters when it was.

### 5.3 `list_content_categories`, `list_content_languages`, `list_content_segments`

**Endpoints:** `GET /content/categories`, `/languages`, `/segments`. **Inputs:** none.

- Categories: backend 2 fields (`category_id`, `name`); kept 2; removed 0. Languages: backend 2 (`language_id`, `name`); kept 2. Segments: backend 3 (`segment_id`, `name`, `created_at`); kept 2; removed `created_at` (not asked).
- **Added:** `note.count`.

### 5.4 `get_content_totals` (new tool)

**Endpoint:** `GET /content/` read page by page (100 a page, up to 2,000).

**Inputs:** `content_type_id`, `category`, `language` (names), `status_id`, `date_from`, `date_to` (the day published, or created when unpublished), `compare_from`, `compare_to`.

**Sections:** `content` (count, expired, expiring_in_30_days, inactive), `reach` (views, likes, shares, downloads, comments, avg_views_per_item, likes_per_100_views), `by_type`, `views_by_type`, `by_status`, `by_category`, `by_language`, `by_month`, `most_viewed` (5), `least_viewed` (5, when there are more than 5), `top_tags` (10), `never_viewed`, and `compare` (published, views, likes: now, before, change_pct; empty change when the earlier value is 0).

**Tool note:** `scan` (items read, whether it was all).

### 5.5 `list_faqs` (new tool)

**Endpoint:** `GET /content/faqs`

**Inputs:** `search`, `faq_category` (by name), `language_id`, `crop_id`, `zone_id`, `status_id`, `skip`, `limit`: 8 (the backend takes `faq_category_id`; the tool takes the name). 25 rows by default (the backend's default is 50). Not exposed: `lang`.

**Total fields from the backend: 15** per row.

- **Kept (10):** `faq_id`, `question`, `answer`, `faq_category_id`, `language_id`, `crop_id`, `zone_id`, `status_id`, `created_by_name`, `published_at`
- **Removed, not added (5):**
  - only set for FAQs inside a content item: `content_id`
  - internal user id (created_by_name kept): `created_by`
  - internal user id: `published_by`, `updated_by`
  - only orders FAQs inside a content item: `sort_order`
- **Added after processing (4):** `category_name`, `answer_length`, `text_shortened`, `days_since_published`

**Result:** 10 kept + 4 added = **14 fields** per row. **Tool note:** `page_totals` (faqs, by_status, by_category) for this page only.

### 5.6 `get_faq` (new tool)

**Endpoint:** `GET /content/faqs/{faq_id}`. **Inputs:** `faq_id`.

- **Kept (11):** `faq_id`, `question`, `answer`, `faq_category_id`, `language_id`, `crop_id`, `zone_id`, `status_id`, `content_id`, `created_by_name`, `published_at`. **Removed (4):** `created_by`, `published_by`, `sort_order`, `updated_by` (ids and order). **Added (4):** `category_name`, `answer_length`, `text_shortened`, `days_since_published`.
- Answer is scrubbed and cut to 1,000 characters.

### 5.7 `list_faq_categories` (new tool)

**Endpoint:** `GET /content/faq-categories`. **Inputs:** none. Backend 2 fields (`category_id`, `category_name`); kept 2; added `note.count`.

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `list_content` | 13 (was 10) | 46 | 21 | 25 | 11 | 32 |
| 5.2 | `get_content_item` | 1 | 46 | 22 | 18 + 6 blocks flattened | 21 | 43 |
| 5.3 | `list_content_categories` | 0 | 2 | 2 | 0 | 1 | 2 + count |
| 5.3 | `list_content_languages` | 0 | 2 | 2 | 0 | 1 | 2 + count |
| 5.3 | `list_content_segments` | 0 | 3 | 2 | 1 | 1 | 2 + count |
| 5.4 | `get_content_totals` (new) | 8 | built from the list rows | | | | 12 sections |
| 5.5 | `list_faqs` (new) | 8 | 15 | 10 | 5 | 4 | 14 |
| 5.6 | `get_faq` (new) | 1 | 15 | 11 | 4 | 4 | 15 |
| 5.7 | `list_faq_categories` (new) | 0 | 2 | 2 | 0 | 1 | 2 + count |

## 7. Questions

58 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_content_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A counts and reach 17, B finding content 16, C one item 12, D lookups and FAQs 10, E not answerable 3.

**Result: 58 questions. 47 valid, 7 partial, 4 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many content items do we have? | VALID | get_content_totals | 10 |
| A2 | How many blogs, articles, videos, advisories and announcements? | VALID | get_content_totals | {'ADVISORY': 2, 'VIDEO': 2, 'BLOG': 3, 'ANNOUNCE': 1, 'ARTICLE': 2} |
| A3 | How many videos do we have? | VALID | get_content_totals | 2 |
| A4 | How many views do all our content have? | VALID | get_content_totals | 3330 |
| A5 | Total views on blogs? | VALID | get_content_totals | 950 |
| A6 | How many likes, shares, downloads and comments in total? | VALID | get_content_totals | (332, 81, 5, 23) |
| A7 | What is the average number of views per item? | VALID | get_content_totals | 333.0 |
| A8 | How many items have never been viewed? | VALID | get_content_totals | 2 |
| A9 | How many items have expired? | VALID | get_content_totals | 1 |
| A10 | How many items expire in the next 30 days? | VALID | get_content_totals | 2 |
| A11 | How many items are in each category? | VALID | get_content_totals | {'Market news': 2, 'Crop care': 5, 'No category': 1, 'Soil health': 2} |
| A12 | How many items are in each language? | VALID | get_content_totals | {'Hindi': 3, 'English': 5, 'Telugu': 2} |
| A13 | How many items are published and how many are still drafts? | VALID | get_content_totals | {'PUBLISHED': 9, 'CREATED': 1} |
| A14 | Which content type gets the most views? | VALID | get_content_totals | VIDEO with 1300 |
| A15 | What is the like rate (likes per 100 views)? | VALID | get_content_totals | 10.0 |
| A16 | How many items were published each month? | PARTIAL | get_content_totals | an item never published is counted in the month it was created, which the month list does not say |
| A17 | Compare content published in November with October. | VALID | get_content_totals | 7 vs 1 |
| B1 | Show our latest content. | VALID | list_content | newest first |
| B2 | Show our videos. | VALID | list_content | 2 videos |
| B3 | Videos in Telugu. | VALID | list_content | Drip irrigation in 5 minutes |
| B4 | Advisories in Hindi. | VALID | list_content | one advisory |
| B5 | Which are the most viewed items? | VALID | list_content | Drip irrigation in 5 minutes, Understanding soil pH, Managing paddy pests |
| B6 | Show items about soil. | VALID | list_content | Understanding soil pH |
| B7 | Show Crop care content. | VALID | list_content | 5 items |
| B8 | Which content is still a draft? | VALID | list_content | the pink bollworm advisory |
| B9 | Which items have expired? | PARTIAL | list_content | the flag is on every row, but there is no expired filter, so a long library needs the totals or paging |
| B10 | Which items have an expiry date soon? | VALID | list_content | Fertiliser prices this month, Heavy rain warning |
| B11 | How long ago was each item published? | VALID | list_content | days since published |
| B12 | Which items have the most engagement? | VALID | list_content | Drip irrigation in 5 minutes |
| B13 | Which items have the best like rate? | VALID | list_content | Drip irrigation in 5 minutes |
| B14 | Show page two with 4 items a page. | VALID | list_content | 4 rows, total 10 |
| B15 | Which content is tagged with pest? | PARTIAL | list_content | tag names are on every row; the backend has no tag filter, so it works only within a page |
| B16 | Which content is about cotton? | PARTIAL | list_content | crop names are on every row; the filter by crop needs a crop id, so by name it works only within a page |
| C1 | What is the reading time of the soil pH article? | VALID | get_content_item | 6 minutes |
| C2 | How long is the drip irrigation video? | VALID | get_content_item | 5 minutes |
| C3 | What is the key takeaway of the paddy pests blog? | VALID | get_content_item | Scout weekly |
| C4 | What documents are attached to the soil pH article? | VALID | get_content_item | guide.pdf, 120 KB, no link |
| C5 | Give me the link to download the guide. | GAP | get_content_item | file and image links are dropped on purpose (storage links); only the file name and size are given |
| C6 | What FAQs are inside the paddy pests blog? | VALID | get_content_item | one FAQ |
| C7 | How many views and likes does the drip irrigation video have? | VALID | get_content_item | 1200 views, 150 likes |
| C8 | Who wrote the holiday schedule? | VALID | get_content_item | Geetha Partner |
| C9 | When does the rain warning expire? | VALID | get_content_item | 20 Dec, in 19 days |
| C10 | Summarise the soil pH article. | PARTIAL | get_content_item | description is given (cut to 2,000 characters, helpline numbers masked); the summary itself is the model's |
| C11 | Is the pink bollworm advisory published? | VALID | get_content_item | no, status CREATED |
| C12 | How many comments does the paddy pests blog have? | VALID | get_content_item | 4 |
| D1 | Which content categories exist? | VALID | list_content_categories | 3 categories |
| D2 | Which languages is content available in? | VALID | list_content_languages | English, Hindi, Telugu |
| D3 | Which audience groups can content target? | VALID | list_content_segments | Large farmers |
| D4 | How many FAQs do we have? | VALID | list_faqs | 5 |
| D5 | Show FAQs on payments. | VALID | list_faqs | 2 FAQs |
| D6 | Which FAQs are waiting for approval? | VALID | list_faqs | one FAQ |
| D7 | Find the FAQ about refunds. | VALID | list_faqs | Where is my refund? |
| D8 | What is the answer to the tracking-order FAQ? | PARTIAL | get_faq | the full answer, with the phone number masked |
| D9 | How many FAQs are in each category? | PARTIAL | list_faqs | right for the page read; there is no FAQ totals route, so a long list needs paging |
| D10 | Which FAQ categories exist? | VALID | list_faq_categories | 4 categories |
| E1 | Publish the pink bollworm advisory. | GAP |  | write routes are not exposed to the assistant |
| E2 | Who read the paddy pests blog? | GAP |  | the backend keeps counts only, not readers |
| E3 | Show the comments on the paddy pests blog. | GAP |  | comments belong to the Blog module and are not exposed here |

## 8. Backend fixes found

Found by reading `content_routers.py`, `faq_routers.py`, `content_service.py`, `faq_service.py` and the schemas. None is checked against the live backend. Impact: High wrong or missing answers or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| CN1 | `GET /content/`, `GET /content/{id}`, `GET /content/faqs` | The result depends on the caller's role: a Partner Admin sees their own content in any status with the full field set, everyone else sees only published and active. The route descriptions only talk about Super Admin and published, so a partner cannot tell from the API why a list is short | Medium | Open |
| CN2 | `GET /content/` | Every row is built with one extra query for the comment count and, when logged in, two more for liked and saved (`_build_item`), so a page of 100 runs 300 queries | Medium | Open |
| CN3 | `GET /content/` | No filter by tag, tag name, crop name, author, expiry or expired items; crop and zone need ids and there is no totals route, so counts and views need every page | Medium | Open |
| CN4 | `GET /content/` | `status_id` is silently ignored for roles other than Super Admin and Partner Admin (no error), so a filter by status looks like it worked | Low | Open |
| CN5 | content rows | A published item shows `image_url`, `preview_url`, video and document links as full storage links to every viewer | Low | To verify |
| CN6 | `GET /content/faqs` | No sort, no date filter and no filter by who created it; a Partner Admin cannot list only the FAQs waiting for approval except by `status_id=CREATED`, which is not in the route's own description of the default | Low | Open |
| CN7 | `GET /content/faqs` (`zone_id`, `crop_id`) | These take a single id as a string, while the content list takes several states; the two lists are not filtered the same way | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| CN3 filters and totals | `get_content_totals` reads every page | up to 20 requests |
| CN1 clear role behaviour | the tool description says what each role sees | none |
| CN5 and links | the field lists drop every link | none |
| names for category and language | `list_content` and `list_faqs` look the name up (one extra request) | 1 request |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| CN2 comment count in one query | a large page is slow | the cost is in the backend |
| CN4 error for an ignored status filter | the filter is ignored without a message for other roles | the route does not say |

## 9. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.4, 5.5, 5.6, 5.7)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `TOOLS.md` rows written to `../partner-support-prt015/tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; writes are out of scope
